"""Full-frame SDXL inpainting with one reference or a saved ReActor identity."""

from pathlib import Path
import time
import torch
import torch.nn.functional as F
import folder_paths

from . import faceid, inpaint_mask, pose_guard as pose
from .expressions import Masks
from .identity import bgr


def source(reference, model):
    if reference is None:
        return faceid.identity(model), None, None
    frame = bgr(reference[0])
    face = inpaint_mask.detect(frame)
    if face is None:
        raise ValueError(
            "No face in reference_image. Choose another photo or disconnect it to use face_model."
        )
    return faceid.identity(face), frame, face


def resize(images, size):
    return F.interpolate(
        images.movedim(-1, 1),
        size=size,
        mode="bilinear",
        align_corners=False,
        antialias=True,
    ).movedim(1, -1)


def masks_for(images, mask, parser, region, hair, padding, feather, check, targets):
    if mask is not None:
        if mask.ndim == 2:
            mask = mask.unsqueeze(0)
        if (
            mask.ndim != 3
            or len(mask) not in (1, len(images))
            or not torch.isfinite(mask).all()
        ):
            raise ValueError("Supply one finite MASK or one per original.")
        m = mask.detach().float().cpu()
        if m.shape[1:] != images.shape[1:3]:
            m = F.interpolate(
                m[:, None], size=images.shape[1:3], mode="bilinear", align_corners=False
            )[:, 0]
        return m.clamp(0, 1).expand(len(images), -1, -1)
    result = []
    for image in images:
        check()
        frame = bgr(image)
        face = inpaint_mask.detect(frame)
        if face is None:
            raise ValueError(
                "No target face found. Connect a custom mask to select the area manually."
            )
        targets.append(face)
        result.append(
            torch.from_numpy(
                inpaint_mask.automatic(
                    frame, parser, region, hair, padding, feather, face=face
                )
            )
        )
    return torch.stack(result)


class IdentitySwap:
    CATEGORY = "Identity Swap"
    RETURN_TYPES = ("IMAGE", "IMAGE", "MASK", "IMAGE")
    RETURN_NAMES = ("final_image", "original_image", "mask", "mask_preview")
    FUNCTION = "run"
    DESCRIPTION = "Full-frame SDXL masked generation. Reference image overrides FACE_MODEL. Uses standard FaceID SDXL with its embedded LoRA."

    @classmethod
    def INPUT_TYPES(cls):
        from comfy.samplers import KSampler

        def number(default, maximum, tip):
            return (
                "FLOAT",
                dict(default=default, min=0.0, max=maximum, step=0.05, tooltip=tip),
            )

        return {
            "required": {
                "original_image": (
                    "IMAGE",
                    {
                        "tooltip": "Target photo or batch. All images share one identity."
                    },
                ),
                "model": (
                    "MODEL",
                    {
                        "tooltip": "SDXL base or SDXL inpainting model. Apply Lightning or style LoRAs upstream."
                    },
                ),
                "clip": (
                    "CLIP",
                    {"tooltip": "SDXL text encoders from checkpoint or LoRA loader."},
                ),
                "vae": (
                    "VAE",
                    {"tooltip": "SDXL VAE for full-frame encoding and decoding."},
                ),
                "positive": (
                    "STRING",
                    dict(
                        multiline=True,
                        default="realistic portrait, natural skin texture, same pose, expression and lighting",
                        tooltip="Describe the desired result. Specify hairstyle here when using a face model.",
                    ),
                ),
                "negative": (
                    "STRING",
                    dict(
                        multiline=True,
                        default="",
                        tooltip="Negative prompt. Typically inactive at CFG 1.",
                    ),
                ),
                "seed": (
                    "INT",
                    dict(
                        default=0,
                        min=0,
                        max=2**64 - 1,
                        control_after_generate=True,
                        tooltip="Fix to reproduce the same noise. Each batch item adds its index.",
                    ),
                ),
                "steps": (
                    "INT",
                    dict(
                        default=4,
                        min=1,
                        max=100,
                        tooltip="Use 4 for a 4-step Lightning model. Try 25 for standard SDXL.",
                    ),
                ),
                "cfg": number(
                    1.0,
                    20.0,
                    "Classifier-free guidance. Use 1 for Lightning or try 5 for standard SDXL.",
                ),
                "sampler_name": (
                    list(KSampler.SAMPLERS),
                    dict(default="euler", tooltip="Sampler used by ComfyUI KSampler."),
                ),
                "scheduler": (
                    list(KSampler.SCHEDULERS),
                    dict(
                        default="sgm_uniform",
                        tooltip="Choose the noise schedule recommended for your model.",
                    ),
                ),
                "denoise": number(
                    0.55,
                    1.0,
                    "Higher values redraw more of the selected area. Pose Guard caps this at 0.55 for automatic head and face masks. Zero bypasses generation.",
                ),
                "resolution": (
                    ["768", "512", "640", "896", "1024", "Original"],
                    {
                        "tooltip": "Longest edge for the entire frame. Original keeps native scale. Output returns to source size."
                    },
                ),
                "faceid_strength": number(
                    0.85,
                    2.0,
                    "Identity attention strength. Zero disables FaceID and its LoRA.",
                ),
                "faceid_lora": number(
                    0.6,
                    1.5,
                    "Strength of the LoRA inside the official FaceID file. Do not load it twice.",
                ),
                "faceid_start": number(
                    0.0, 1.0, "Start fraction of the full diffusion schedule."
                ),
                "faceid_end": number(
                    1.0, 1.0, "End fraction of the full diffusion schedule."
                ),
                "region": (
                    ["Full Head", "Face Only", "Hair Only"],
                    {
                        "default": "Full Head",
                        "tooltip": "Automatic target selection. An external mask overrides automatic segmentation.",
                    },
                ),
                "padding": (
                    "INT",
                    dict(
                        default=12,
                        min=0,
                        max=128,
                        tooltip="Expand automatic mask in source pixels.",
                    ),
                ),
                "feather": (
                    "INT",
                    dict(
                        default=10,
                        min=0,
                        max=96,
                        tooltip="Soften automatic mask edges in source pixels.",
                    ),
                ),
                "protect_occlusions": (
                    "BOOLEAN",
                    dict(
                        default=True,
                        tooltip="Use XSeg to protect objects over the inner face in automatic mode.",
                    ),
                ),
                "diagnostics": (
                    "BOOLEAN",
                    dict(
                        default=False,
                        tooltip="Print timings and working resolution to the console.",
                    ),
                ),
            },
            "optional": {
                "pose_guard": (
                    "BOOLEAN",
                    dict(
                        default=True,
                        tooltip="Automatic Full Head and Face Only masks. Caps denoise at 0.55 and preserves target landmarks. Retries a misplaced face once, then sends the original to ReActor. Disable for unrestricted denoise.",
                    ),
                ),
                "reference_image": (
                    "IMAGE",
                    {
                        "tooltip": "The first reference photo overrides face_model. Head and hair modes estimate hair tone and width from this photo."
                    },
                ),
                "face_model": (
                    "FACE_MODEL",
                    {
                        "tooltip": "IS Identity Builder or ReActor face model. Used only without a reference photo. No stored hair information required."
                    },
                ),
                "mask": (
                    "MASK",
                    {
                        "tooltip": "White edits, black preserves. Bypasses automatic target detection, padding, feather and occlusion checks."
                    },
                ),
            },
        }

    @torch.no_grad()
    def run(
        self,
        original_image,
        model,
        clip,
        vae,
        positive,
        negative,
        seed,
        steps,
        cfg,
        sampler_name,
        scheduler,
        denoise,
        resolution,
        faceid_strength,
        faceid_lora,
        faceid_start,
        faceid_end,
        region,
        padding,
        feather,
        protect_occlusions,
        diagnostics,
        reference_image=None,
        face_model=None,
        mask=None,
        pose_guard=True,
    ):
        from comfy.model_management import (
            throw_exception_if_processing_interrupted as check,
        )
        from nodes import common_ksampler, InpaintModelConditioning

        started = time.perf_counter()
        check()
        root = Path(folder_paths.models_dir)
        if (
            original_image.ndim != 4
            or not len(original_image)
            or original_image.shape[-1] < 3
        ):
            raise ValueError("Expected an RGB image batch.")
        images = original_image.detach().float().cpu()
        n, h, w, _ = images.shape
        parser = hair = emb = None
        use_hair = reference_image is not None and region != "Face Only"
        if mask is None or use_hair:
            parser = Masks(root, mask is None and protect_occlusions, {}, gpu=False)
            parser.root_dir = root
        if faceid_strength or use_hair:
            emb, photo, face = source(reference_image, face_model)
            if use_hair:
                hair, hint = inpaint_mask.reference_hair(parser, photo, face)
                if hint:
                    positive = ", ".join(filter(None, [positive, hint]))
        targets = []
        guarded = pose_guard and mask is None and region != "Hair Only"
        masks = masks_for(
            images, mask, parser, region, hair, padding, feather, check, targets
        )
        preview = masks.unsqueeze(-1).expand(-1, -1, -1, 3)
        if denoise == 0 or not masks.any():
            return original_image, original_image, masks, preview
        config = model.model.model_config.unet_config
        channels = config.get("in_channels", 4)
        if channels not in (4, 9) or config.get("context_dim") != 2048:
            raise ValueError("Use an SDXL base or SDXL inpainting checkpoint.")
        if faceid_strength:
            if list(config.get("transformer_depth", [])) != [0, 0, 2, 2, 10, 10]:
                raise ValueError(
                    "FaceID needs a full SDXL U-Net, not a reduced-depth model."
                )
            model = faceid.apply(
                model, emb, root, faceid_strength, faceid_lora, faceid_start, faceid_end
            )

        def encode(text):
            return clip.encode_from_tokens_scheduled(clip.tokenize(text))

        pos, neg = encode(positive), encode(negative)
        scale = 1.0 if resolution == "Original" else int(resolution) / max(h, w)
        size = tuple(max(64, round(d * scale / 8) * 8) for d in (h, w))
        if diagnostics:
            print(
                f"[IS] Setup {time.perf_counter() - started:.2f}s | {size[1]}x{size[0]} | {n} image(s)"
            )
        out = images.clone()
        for i in range(n):
            check()
            t = time.perf_counter()
            alpha = masks[i : i + 1]
            if not alpha.any():
                continue
            rgb = images[i : i + 1, :, :, :3]
            pixels = resize(rgb, size)
            noise = F.interpolate(
                alpha[:, None], size=size, mode="bilinear", align_corners=False
            )[:, 0]
            if guarded:
                noise = pose.anchored_mask(noise, targets[i], h, w)
            if channels == 9:
                p, q, latent = InpaintModelConditioning().encode(
                    pos, neg, pixels, vae, noise
                )
            else:
                p, q = pos, neg
                latent = {"samples": vae.encode(pixels), "noise_mask": noise}
            # At 4 steps, int(4 / 0.85) == 4: Comfy would start at full noise.
            strength = min(denoise, 0.55) if guarded else denoise
            attempts = [strength]
            if guarded and strength > 0.36:
                attempts.append(0.36)
            if guarded and strength < denoise and i == 0:
                print(
                    f"[IS] Pose Guard limits denoise from {denoise:.2f} to {strength:.2f}"
                )
            for attempt, strength in enumerate(attempts):
                check()
                samples = common_ksampler(
                    model,
                    (seed + i) % (2**64),
                    steps,
                    cfg,
                    sampler_name,
                    scheduler,
                    p,
                    q,
                    latent,
                    denoise=strength,
                )[0]
                decoded = vae.decode(samples["samples"]).float().cpu()
                result = resize(decoded[..., :3], (h, w)).clamp(0, 1)
                blend = alpha[..., None]
                candidate = torch.where(blend > 0, torch.lerp(rgb, result, blend), rgb)
                if guarded:
                    check()
                    reason = pose.mismatch(
                        targets[i], inpaint_mask.detect(bgr(candidate[0]))
                    )
                    if reason:
                        action = (
                            "retry at 0.36"
                            if attempt + 1 < len(attempts)
                            else "keeping original for ReActor"
                        )
                        print(f"[IS] Pose Guard {i + 1}/{n}: {reason}, {action}")
                        continue
                out[i : i + 1, :, :, :3] = candidate
                break
            if diagnostics:
                print(
                    f"[IS] {i + 1}/{n} encode, sample and composite {time.perf_counter() - t:.2f}s"
                )
        return out, original_image, masks, preview
