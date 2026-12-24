"""Gallery metadata, cache paths and user options."""

import hashlib
import json
import os
from pathlib import Path
import folder_paths
from .gallery import listing, resolve, roots


def storage():
    base = Path(getattr(folder_paths, "base_path", Path(__file__).parents[3]))
    root = Path(
        os.environ.get("IDENTITY_SWAP_CACHE_DIR", base / "user" / "identityswap_cache")
    )
    root.mkdir(parents=True, exist_ok=True)
    return root


def identify(path):
    st = path.stat()
    return hashlib.sha256(f"{path}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()


def files(key, pictures=False):
    from .gallery import IMAGE_EXT, image_path

    raw = key.strip().strip('"')
    # Accept pasted native paths only under configured roots.
    if raw and Path(raw).is_absolute():
        for label, base in roots().items():
            try:
                sub = Path(raw).resolve().relative_to(base.resolve())
            except ValueError:
                continue
            key = label + ("/" + sub.as_posix() if sub.parts else "")
            break
        else:
            raise ValueError("Add this folder to RV_VIDEO_ROOTS")
    data = listing(key, IMAGE_EXT) if pictures else listing(key)
    data["key"] = key
    for f in data["files"]:
        stat = (image_path(f["key"]) if pictures else resolve(f["key"], True)).stat()
        f.update(size=stat.st_size, mtime=stat.st_mtime)
    return data


def options(value):
    try:
        obj = json.loads(value or "{}")
        return obj if isinstance(obj, dict) else {}
    except (ValueError, TypeError):
        return {}
