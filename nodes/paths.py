import os
from pathlib import Path


import folder_paths


# ============================================================
# Paths
# ============================================================


def clean_path(value):
    return os.path.abspath(
        os.path.expandvars(os.path.expanduser(str(value).strip().strip('"').strip("'")))
    )


def find_reactor():
    override = os.environ.get("REACTOR_PATH")
    roots = [Path(__file__).resolve().parents[2]]
    roots.extend(Path(p) for p in folder_paths.get_folder_paths("custom_nodes"))
    candidates = [Path(clean_path(override))] if override else []
    for root in roots:
        candidates.extend(
            root / name
            for name in (
                "comfyui-reactor",
                "ComfyUI-ReActor",
                "comfyui-reactor-node",
                "ComfyUI-ReActor-Node",
                "ComfyUI-ReActor-Node-main",
            )
        )
        if root.is_dir():
            candidates.extend(
                p for p in root.iterdir() if p.is_dir() and "reactor" in p.name.lower()
            )
    for path in candidates:
        if (path / "scripts" / "reactor_swapper.py").is_file() and (
            path / "reactor_core" / "inswap.py"
        ).is_file():
            from .assets import buffalo

            buffalo(Path(folder_paths.models_dir))
            return str(path.resolve())
    raise RuntimeError(
        "ReActor installation not found. Install ReActor in ComfyUI/custom_nodes or set REACTOR_PATH to its folder."
    )
