"""Native ComfyUI cross-attention conditioning for h94 FaceID SDXL."""

from functools import lru_cache
from pathlib import Path
import torch
import torch.nn.functional as F

FILE = "ip-adapter-faceid_sdxl.bin"


def identity(face):
    raw = (
        face.get("embedding")
        if isinstance(face, dict)
        else getattr(face, "embedding", None)
    )
    if raw is None:
        raise ValueError("A ReActor FACE_MODEL or reference portrait is required.")
    x = torch.as_tensor(raw, device="cpu", dtype=torch.float32).flatten()
    if x.numel() != 512 or not torch.isfinite(x).all() or x.norm() < 1e-8:
        raise ValueError("Expected a valid 512-value buffalo_l embedding.")
    return F.normalize(x, dim=0)


def blocks():
    # Diffusers processor order is down, up, then mid. Comfy uses block coordinates.
    for stage, depths in [
        ("input", [(4, 2), (5, 2), (7, 10), (8, 10)]),
        ("output", [(0, 10), (1, 10), (2, 10), (3, 2), (4, 2), (5, 2)]),
        ("middle", [(0, 10)]),
    ]:
        for n, depth in depths:
            for index in range(depth):
                yield stage, n, index


@lru_cache(maxsize=1)
def load(path, stamp):
    data = torch.load(path, map_location="cpu", weights_only=True, mmap=True)
    if not isinstance(data, dict) or not {"image_proj", "ip_adapter"} <= data.keys():
        raise ValueError(f"Install the original {FILE} from h94/IP-Adapter-FaceID.")
    return data


@lru_cache(maxsize=2)
def project(path, stamp, vector):
    data = load(path, stamp)
    w = data["image_proj"]
    a = data["ip_adapter"]
    if w["proj.2.weight"].shape != (8192, 1024):
        raise ValueError(
            f"Expected {FILE}. Plus and portrait variants need different inputs."
        )
    # Project both the normalized embedding and the unconditional zero input once.
    x = torch.tensor([vector, (0.0,) * 512], dtype=torch.float32, device="cpu")
    for i in (0, 2):
        x = F.linear(x, w[f"proj.{i}.weight"].float(), w[f"proj.{i}.bias"].float())
        if i == 0:
            x = F.gelu(x)
    x = F.layer_norm(
        x.view(2, 4, 2048), (2048,), w["norm.weight"].float(), w["norm.bias"].float()
    )
    return tuple(
        tuple(
            F.linear(x, a[f"{2 * i + 1}.to_{p}_ip.weight"].float()) for p in ("k", "v")
        )
        for i in range(70)
    )


def lora_map():
    result = {}
    for i, (stage, n, index) in enumerate(blocks()):
        prefix = "middle_block.1" if stage == "middle" else f"{stage}_blocks.{n}.1"
        for side in (0, 1):
            for part in ("q", "k", "v", "out"):
                layer = "out.0" if part == "out" else part
                result[f"{2 * i + side}.to_{part}"] = (
                    f"diffusion_model.{prefix}.transformer_blocks.{index}.attn{side + 1}.to_{layer}.weight"
                )
    return result


class Attention:
    def __init__(self, kv, weight, window):
        self.kv = kv
        self.weight = weight
        self.window = window
        self.converted = None

    def __call__(self, q, k, v, extra):
        from comfy.ldm.modules.attention import optimized_attention

        heads = extra["n_heads"]
        base = optimized_attention(
            q, k, v, heads, attn_precision=extra.get("attn_precision")
        )
        if self.window is not None:
            sigma = float(extra["sigmas"][0])
            if not self.window[0] <= sigma <= self.window[1]:
                return base
        flags = extra.get("cond_or_uncond") or [0]
        if len(q) % len(flags):
            raise ValueError("FaceID conditioning batch mismatch.")
        if (
            self.converted is None
            or self.converted[0].device != q.device
            or self.converted[0].dtype != q.dtype
        ):
            self.converted = tuple(t.to(q) for t in self.kv)

        def expand(t):
            return torch.cat(
                [
                    t[int(flag == 1)].unsqueeze(0).expand(len(q) // len(flags), -1, -1)
                    for flag in flags
                ]
            )

        ik, iv = map(expand, self.converted)
        return base + self.weight * optimized_attention(
            q, ik, iv, heads, attn_precision=extra.get("attn_precision")
        )


def apply(model, embedding, root, strength, lora_strength, start, end):
    from comfy.lora import load_lora

    path = Path(root) / "ipadapter" / FILE
    if not path.is_file():
        raise FileNotFoundError(
            f"Install https://huggingface.co/h94/IP-Adapter-FaceID/resolve/main/{FILE} at {path}"
        )
    if not 0 <= start < end <= 1:
        raise ValueError("FaceID start must be below end.")
    if (
        model.model_options.get("transformer_options", {})
        .get("patches_replace", {})
        .get("attn2")
    ):
        raise ValueError(
            "Remove the other attention replacement before applying FaceID."
        )
    stamp = path.stat().st_mtime_ns
    patched = model.clone()
    if lora_strength:
        keys = lora_map()
        weights = load(path, stamp)["ip_adapter"]
        patches = load_lora({k: v for k, v in weights.items() if "_lora." in k}, keys)
        if len(patches) != len(keys) or len(
            patched.add_patches(patches, lora_strength)
        ) != len(keys):
            raise ValueError(
                "The FaceID LoRA requires a standard SDXL base architecture."
            )
    window = None
    if start or end < 1:
        sampling = patched.get_model_object("model_sampling")
        window = (sampling.percent_to_sigma(end), sampling.percent_to_sigma(start))
    for pos, kv in zip(blocks(), project(path, stamp, tuple(embedding.tolist()))):
        patched.set_model_attn2_replace(Attention(kv, strength, window), *pos)
    return patched
