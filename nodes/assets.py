"""Pinned downloads, performed only when the selected mode requires a missing file."""

import hashlib
import json
import os
import tempfile
from threading import RLock
from tqdm import tqdm
import urllib.request
from functools import lru_cache
from pathlib import Path

LP = json.loads(Path(__file__).with_name("weights.json").read_text())
BIS = "2218b6183c26ca5c83303232d682a536c670c13ea9695f716c777d1f244eefe9"
FF = "https://github.com/facefusion/facefusion-assets/releases/download/models-3.1.0/"
HF = "https://huggingface.co/"
MANIFEST = {
    "insightface/models/buffalo_l/1k3d68.onnx": (
        "df5c06b8a0c12e422b2ed8947b8869faa4105387f199c477af038aa01f9a45cc",
        "https://huggingface.co/public-data/insightface/resolve/33c1063c49c785b7652d3fd529f86fa4f149392b/models/buffalo_l/1k3d68.onnx",
    ),
    "insightface/models/buffalo_l/2d106det.onnx": (
        "f001b856447c413801ef5c42091ed0cd516fcd21f2d6b79635b1e733a7109dbf",
        "https://huggingface.co/public-data/insightface/resolve/33c1063c49c785b7652d3fd529f86fa4f149392b/models/buffalo_l/2d106det.onnx",
    ),
    "insightface/models/buffalo_l/det_10g.onnx": (
        "5838f7fe053675b1c7a08b633df49e7af5495cee0493c7dcf6697200b85b5b91",
        "https://huggingface.co/public-data/insightface/resolve/33c1063c49c785b7652d3fd529f86fa4f149392b/models/buffalo_l/det_10g.onnx",
    ),
    "insightface/models/buffalo_l/genderage.onnx": (
        "4fde69b1c810857b88c64a335084f1c3fe8f01246c9a191b48c7bb756d6652fb",
        "https://huggingface.co/public-data/insightface/resolve/33c1063c49c785b7652d3fd529f86fa4f149392b/models/buffalo_l/genderage.onnx",
    ),
    "insightface/models/buffalo_l/w600k_r50.onnx": (
        "4c06341c33c2ca1f86781dab0e829f88ad5b64be9fba56e56bc9ebdefc619e43",
        "https://huggingface.co/public-data/insightface/resolve/33c1063c49c785b7652d3fd529f86fa4f149392b/models/buffalo_l/w600k_r50.onnx",
    ),
    "insightface/inswapper_128.onnx": (
        "a290273ed497312095dac48cdef20feec9d5208298223dd01288ab202b54bea7",
        "https://huggingface.co/facefusion/models-3.0.0/resolve/728b9659bd9691bf32cbf7f61af478d94b7ba81e/inswapper_128.onnx",
    ),
    "facerestore_models/gfpgan_1.4.onnx": (
        "accc4757b26bdb89b32b4d3500d4f79c9dff97c1dd7c7104bf9dcb95e3311385",
        "https://huggingface.co/facefusion/models-3.0.0/resolve/728b9659bd9691bf32cbf7f61af478d94b7ba81e/gfpgan_1.4.onnx",
    ),
    "facerestore_models/codeformer.onnx": (
        "21710e7ab61c82683576c428e9c1b6fe1ed419586b7b39e394c3449c294b550f",
        "https://huggingface.co/facefusion/models-3.0.0/resolve/728b9659bd9691bf32cbf7f61af478d94b7ba81e/codeformer.onnx",
    ),
    "facerestore_models/gpen_bfr_512.onnx": (
        "d5f066b9068a8b74217f9712e28e875a6144629b108a6f7355acbdb3a2832c54",
        "https://huggingface.co/facefusion/models-3.0.0/resolve/728b9659bd9691bf32cbf7f61af478d94b7ba81e/gpen_bfr_512.onnx",
    ),
    "facerestore_models/gpen_bfr_1024.onnx": (
        "bcd31aa52110a2005efc96abbab4546d57e42482648f08715b552423d96b381b",
        "https://huggingface.co/facefusion/models-3.0.0/resolve/728b9659bd9691bf32cbf7f61af478d94b7ba81e/gpen_bfr_1024.onnx",
    ),
    "ipadapter/ip-adapter-faceid_sdxl.bin": (
        "f455fed24e207c878ec1e0466b34a969d37bab857c5faa4e8d259a0b4ff63d7e",
        "https://huggingface.co/h94/IP-Adapter-FaceID/resolve/43907e6f44d079bf1a9102d9a6e56aef7a219bae/ip-adapter-faceid_sdxl.bin",
    ),
    "face_parsing/modnet.onnx": (
        "07c308cf0fc7e6e8b2065a12ed7fc07e1de8febb7dc7839d7b7f15dd66584df9",
        HF
        + "Xenova/modnet/resolve/fa2fa546052fba4c08921230a26cc69a333fca12/onnx/model.onnx",
    ),
    "face_parsing/hair_segmenter.tflite": (
        "2628cf3ce5f695f604cbea2841e00befcaa3624bf80caf3664bef2656d59bf84",
        "https://storage.googleapis.com/mediapipe-models/image_segmenter/hair_segmenter/float32/1/hair_segmenter.tflite",
    ),
    "face_parsing/bisenet_resnet_18.onnx": (BIS, FF + "bisenet_resnet_18.onnx"),
    "face_parsing/xseg_1.onnx": (
        "c4d1498b8a03b5fe2a3a5d2ef2a0402ab03bd51edaf5b2d8d5fb764702a97dd3",
        FF + "xseg_1.onnx",
    ),
    "rvstudio/mesh.onnx": (
        "7d6e82dee82a1dca5fbddb282b3cc74571833a530de317fc22ae325c3358beeb",
        HF + "senty-au/face_landmarks_detector-ONNX/resolve/main/onnx/model.onnx",
    ),
    **{k: (v, HF + "KlingTeam/LivePortrait/resolve/main/" + k) for k, v in LP.items()},
}


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


@lru_cache(maxsize=24)
def verified(path, mtime, size, expected):
    if digest(path) != expected:
        raise ValueError(
            f"Identity Swap: unexpected SHA256 for {path}. Move it aside or check the model version."
        )
    return path


_download_lock = RLock()


def ensure(root, key):
    with _download_lock:
        return _ensure(Path(root), key)


def _ensure(root, key):
    expected, url = MANIFEST[key]
    path = root / key
    if path.is_file():
        st = path.stat()
        return verified(path, st.st_mtime_ns, st.st_size, expected)
    if os.getenv("RV_OFFLINE") == "1":
        raise FileNotFoundError(f"RV_OFFLINE=1. Install {url} at {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    print("[Identity Swap] Downloading", url, "to", path, flush=True)
    temp = None
    checksum = hashlib.sha256()
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            temp = Path(f.name)
            with urllib.request.urlopen(url, timeout=90) as stream:
                total = int(stream.headers.get("Content-Length") or 0) or None
                with tqdm(
                    total=total, desc=path.name, unit="B", unit_scale=True
                ) as bar:
                    for block in iter(lambda: stream.read(1024 * 1024), b""):
                        checksum.update(block)
                        f.write(block)
                        bar.update(len(block))
        if checksum.hexdigest() != expected:
            raise ValueError("SHA256 mismatch")
        if not path.exists():
            temp.replace(path)
        else:
            return verified(
                path, path.stat().st_mtime_ns, path.stat().st_size, expected
            )
    except Exception as exc:
        raise RuntimeError(
            f"Identity Swap download failed. Install {url} at {path}. {exc}"
        ) from exc
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    return path


def buffalo(root):
    for key in MANIFEST:
        if (
            key.startswith("insightface/models/buffalo_l/")
            and not (root / key).is_file()
        ):
            ensure(root, key)


def inswapper(root):
    override = os.getenv("RV_INSWAPPER")
    if override:
        return Path(override).expanduser().resolve(strict=True)
    key = "insightface/inswapper_128.onnx"
    path = root / key
    return path if path.is_file() else ensure(root, key)


def bisenet(root):
    if os.getenv("RV_PARSER"):
        return Path(os.environ["RV_PARSER"]).resolve(strict=True)
    for name in ("bisenet_resnet_18.onnx", "bisenet_resnet18.onnx", "resnet18.onnx"):
        path = root / "face_parsing" / name
        if path.is_file():
            return path
    return ensure(root, "face_parsing/bisenet_resnet_18.onnx")


if __name__ == "__main__":
    import sys

    root = Path(__file__).resolve().parents[3] / "models"
    print("Models:", root)
    for key in MANIFEST:
        if key in LP and "--liveportrait" not in sys.argv:
            continue
        if key.startswith("insightface/models/") and (root / key).is_file():
            continue
        if key.endswith("inswapper_128.onnx"):
            print(inswapper(root))
        elif key.endswith("bisenet_resnet_18.onnx"):
            print(bisenet(root))
        else:
            print(ensure(root, key))
