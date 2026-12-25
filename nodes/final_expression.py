"""Drive a completed swap from the original, pre-generation photograph."""

import os
from pathlib import Path
import sys

import cv2
import folder_paths
import numpy as np
import torch

from .expressions import Masks
from .identity import bgr
from .paths import find_reactor


def aligned(frame, face, points):
    matrix, _ = cv2.estimateAffinePartial2D(
        np.asarray(face.kps, np.float32), points, method=cv2.LMEDS
    )
    if (
        matrix is None
        or not np.isfinite(matrix).all()
        or np.linalg.det(matrix[:, :2]) < 1e-8
    ):
        return None
    return cv2.warpAffine(
        frame, matrix, (256, 256), borderMode=cv2.BORDER_REPLICATE
    ), matrix


def select(faces, mask):
    from .engine import largest

    if mask is None:
        return largest(faces)

    def overlap(face):
        x, y, r, b = np.maximum(0, np.asarray(face.bbox[:4], dtype=int))
        return float(mask[y:b, x:r].sum())

    chosen = max(faces, key=overlap, default=None)
    return chosen if chosen is not None and overlap(chosen) > 0 else None


def driver_face(faces, target, original, swapped):
    # Match positions across resolutions. A single driver can also be a separate portrait.
    if len(faces) == 1:
        return faces[0]
    center = np.mean(target.kps, axis=0) / np.array(swapped.shape[1::-1])

    def distance(f):
        return np.linalg.norm(
            np.mean(f.kps, axis=0) / np.array(original.shape[1::-1]) - center
        )

    return min(faces, key=distance, default=None)


def composite(output, mask, matrix, base, adapted, alpha, strength):
    # Paste only the expression difference onto the full-resolution float image.
    native = matrix.copy()
    native *= 2
    native[:, 2] += 0.5
    inv = cv2.invertAffineTransform(native)
    corners = cv2.transform(
        np.float32([[[0, 0], [0, 512], [512, 0], [512, 512]]]), inv
    )[0]
    x, y = np.maximum(0, np.floor(corners.min(0)).astype(int))
    r, b = np.minimum(output.shape[1::-1], np.ceil(corners.max(0)).astype(int))
    if x >= r or y >= b:
        return
    inv[:, 2] -= (x, y)
    size = (int(r - x), int(b - y))
    weight = cv2.warpAffine(cv2.resize(alpha, (512, 512)), inv, size)
    if mask is not None:
        weight *= mask[y:b, x:r]
    weight *= min(1.0, strength * 1.25)
    delta = adapted.astype(np.float32) - cv2.resize(base, (512, 512))
    change = cv2.warpAffine(delta, inv, size)
    dst = output[y:b, x:r, :3]
    active = weight > 0
    dst[active] = np.clip(
        dst[active] + change[active, ::-1] * (weight[active, None] / 255.0), 0, 1
    )


class FinalExpression:
    CATEGORY = "Identity Swap"
    FUNCTION = "transfer"
    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("final_image",)
    DESCRIPTION = "Final LivePortrait expression pass. Connect the original before SDXL or Flux and the completed face swap. Turn off expression transfer inside FaceSwap."

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "swapped_image": (
                    "IMAGE",
                    {
                        "tooltip": "Completed face swap. This supplies identity, head pose, size and background."
                    },
                ),
                "original_image": (
                    "IMAGE",
                    {
                        "tooltip": "Original target before SDXL or Flux. Drives the expression. Use one portrait or one per result."
                    },
                ),
                "strength": (
                    "FLOAT",
                    dict(
                        default=0.85,
                        min=0.0,
                        max=1.0,
                        step=0.05,
                        tooltip="Expression transfer strength. Zero returns the swap unchanged.",
                    ),
                ),
            },
            "optional": {
                "swap_mask": (
                    "MASK",
                    {
                        "tooltip": "Optional ReActor swap mask selects and limits the edited face. Without a mask the largest face is used."
                    },
                )
            },
        }

    @torch.inference_mode()
    def transfer(self, swapped_image, original_image, strength, swap_mask=None):
        if strength == 0:
            return (swapped_image,)
        from comfy.model_management import (
            throw_exception_if_processing_interrupted as check,
        )
        from comfy.utils import ProgressBar
        from .portrait import get_portrait

        for images in (swapped_image, original_image):
            if images.ndim != 4 or not len(images) or images.shape[-1] < 3:
                raise ValueError("Expected RGB or RGBA image batches.")
        n, h, w, _ = swapped_image.shape
        if len(original_image) not in (1, n):
            raise ValueError("Supply one original or one original per swapped image.")
        if swap_mask is not None:
            if swap_mask.ndim == 2:
                swap_mask = swap_mask[None]
            if (
                swap_mask.ndim != 3
                or len(swap_mask) not in (1, n)
                or not torch.isfinite(swap_mask).all()
            ):
                raise ValueError("Supply one finite swap mask or one per result.")
            swap_mask = swap_mask.detach().cpu().float().clamp(0, 1)
            if swap_mask.shape[1:] != (h, w):
                swap_mask = torch.nn.functional.interpolate(
                    swap_mask[:, None], (h, w), mode="bilinear", align_corners=False
                )[:, 0]
            if not swap_mask.any():
                return (swapped_image,)

        check()
        path = find_reactor()
        if path not in sys.path:
            sys.path.insert(0, path)
        from scripts import reactor_swapper
        from reactor_core.inswap import ARCFACE_STD_POINTS

        points = (np.float32(ARCFACE_STD_POINTS) + np.float32([8, 0])) * 2
        root = Path(folder_paths.models_dir)
        result = swapped_image.detach().cpu().float().clone()
        bar = ProgressBar(n)
        model = parser = driver = None
        for i in range(n):
            check()
            try:
                mask = (
                    None if swap_mask is None else swap_mask[i % len(swap_mask)].numpy()
                )
                if mask is not None and not mask.any():
                    continue
                frame = bgr(result[i])
                face = select(reactor_swapper.analyze_faces(frame), mask)
                if face is None:
                    print(
                        f"[Identity Swap] LivePortrait {i + 1}/{n}: no swapped face, keeping input"
                    )
                    continue
                if driver is None or len(original_image) > 1:
                    photo = bgr(original_image[i % len(original_image)])
                    driver = (photo, reactor_swapper.analyze_faces(photo))
                photo, faces = driver
                source = driver_face(faces, face, photo, frame)
                a = aligned(photo, source, points) if source is not None else None
                b = aligned(frame, face, points)
                if a is None or b is None:
                    print(
                        f"[Identity Swap] LivePortrait {i + 1}/{n}: could not align pair, keeping input"
                    )
                    continue
                base, matrix = b
                if parser is None:
                    parser = Masks(root, True, dict(soft=True, edge=8, sensitivity=0.7))
                alpha = parser(base)[0]
                if not alpha.any():
                    continue
                check()
                if model is None:
                    model = get_portrait(root, os.getenv("RV_COMPILE") == "1")
                adapted = model.generate([a[0]], [base], strength, native=True)[0]
                composite(
                    result[i].numpy(), mask, matrix, base, adapted, alpha, strength
                )
            finally:
                bar.update_absolute(i + 1)
        return (result,)
