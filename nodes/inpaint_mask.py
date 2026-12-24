"""Head selection at source resolution. Inference still uses the entire canvas."""

import sys
import cv2
import numpy as np
from . import hair
from .paths import find_reactor


def detect(frame):
    from .engine import largest

    path = find_reactor()
    if path not in sys.path:
        sys.path.insert(0, path)
    from scripts import reactor_swapper

    return largest(reactor_swapper.analyze_faces(frame))


def reference_hair(parser, frame, face):
    # Use the same LAB measurements as the photo add-on. Never infer hair from an ID.
    ref = hair.analyze(parser, frame, face.kps)
    if ref is None:
        return None, ""
    light, a, b = map(float, ref.tone)
    if light < 53:
        color = "black"
    elif a > 140 and b > 139:
        color = "auburn"
    elif light > 148 and b > 137:
        color = "blonde"
    elif light > 150 and abs(a - 128) + abs(b - 128) < 12:
        color = "silver"
    elif light < 105:
        color = "dark brown"
    else:
        color = "brown"
    return ref, color + " hair"


def automatic(frame, parser, region, ref, padding, feather, face=None):
    if face is None:
        face = detect(frame)
    if face is None:
        raise ValueError(
            "No target face found. Connect a custom mask to select the area manually."
        )
    from reactor_core.inswap import ARCFACE_STD_POINTS

    points = (ARCFACE_STD_POINTS + np.float32([8, 0])) * 2
    m = cv2.estimateAffinePartial2D(np.float32(face.kps), points, method=cv2.LMEDS)[0]
    if m is None:
        raise ValueError("Cannot align the target face.")
    h, w = frame.shape[:2]
    crop = cv2.warpAffine(frame, m, (256, 256))
    labels = parser.net.run(parser.input(crop)[None])[0][0].argmax(0).astype(np.uint8)
    labels = cv2.resize(labels, (256, 256), interpolation=cv2.INTER_NEAREST)
    ids = list(parser.keep)
    if region == "Full Head":
        ids.extend([7, 8, 9] if parser.standard else [8, 9])

    def restore(x):
        return cv2.warpAffine(
            x.astype(np.float32),
            m,
            (w, h),
            flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
        )

    skin = restore(np.isin(labels, ids))
    mask = skin.copy() if region != "Hair Only" else np.zeros_like(skin)
    if region != "Face Only":
        target = hair.analyze(parser, frame, face.kps)
        if target is not None:
            from .hair_segmenter import load, extend

            segmenter = load(parser.root_dir)
            if segmenter is not None:
                target = extend(segmenter, frame, target)
            mask[target.roi] = np.maximum(mask[target.roi], target.mask)
            if ref is not None:
                # Expand only the hair silhouette when a wider reference is visible.
                width = ref.extent[0] - target.extent[0]
                if np.isfinite(width) and width > 0:
                    radius = round(min(0.35, float(width)) * target.distance)
                    if radius:
                        extra = cv2.dilate(
                            target.mask, np.ones((1, 2 * radius + 1), np.uint8)
                        )
                        mask[target.roi] = np.maximum(
                            mask[target.roi], extra * (1 - target.protected)
                        )
    if mask.max() < 0.25:
        raise ValueError(
            "No usable region found. Supply a mask or select another region."
        )
    if padding:
        mask = cv2.dilate(
            mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (padding * 2 + 1,) * 2)
        )
    if feather:
        mask = cv2.GaussianBlur(mask, (2 * feather + 1,) * 2, max(0.5, feather / 2))
    if parser.xseg and region != "Hair Only":
        visibility = parser.xseg.run(crop[None].astype(np.float32) / 255)[0].squeeze()
        # XSeg only describes the inner face. Do not cut out the hairstyle.
        yy, xx = np.ogrid[:256, :256]
        inner = np.clip((1 - ((xx - 128) / 74) ** 2 - ((yy - 137) / 89) ** 2) * 5, 0, 1)
        mask *= 1 - restore(inner * np.clip((0.8 - visibility) / 0.42, 0, 1))
    return np.clip(mask, 0, 1)
