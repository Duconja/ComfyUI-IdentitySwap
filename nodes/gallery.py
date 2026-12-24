import asyncio
import os
from pathlib import Path
from functools import lru_cache
from aiohttp import web
import folder_paths
from server import PromptServer

EXT = {".mp4", ".m4v", ".mov", ".mkv", ".avi", ".webm", ".mpg", ".mpeg", ".ts"}
routes = PromptServer.instance.routes
slots = asyncio.Semaphore(3)


def roots():
    result = {
        "input": Path(folder_paths.get_input_directory()),
        "output": Path(folder_paths.get_output_directory()),
    }
    for i, item in enumerate(os.getenv("RV_VIDEO_ROOTS", "").split(os.pathsep)):
        if item.strip():
            result[f"extra{i + 1}"] = Path(item.strip()).expanduser()
    return result


def resolve(key, video=False):
    base, _, tail = key.partition("/")
    root = roots()[base].resolve(strict=True)
    path = (root / tail).resolve(strict=True)
    path.relative_to(root)
    if video:
        if path.suffix.lower() not in EXT or not path.is_file():
            raise ValueError("Choose a video from the gallery.")
    elif not path.is_dir():
        raise ValueError("Folder unavailable.")
    return path


def listing(key, extensions=EXT):
    if not key:
        return {
            "folders": [
                {"key": k, "label": f"{k} · {v.name}"} for k, v in roots().items()
            ],
            "files": [],
        }
    directory = resolve(key)
    folders, files = [], []
    for path in sorted(directory.iterdir(), key=lambda p: p.name.casefold()):
        if path.name.startswith(".") or path.is_symlink():
            continue
        item = {"key": key + "/" + path.name, "label": path.name}
        if path.is_dir():
            folders.append(item)
        elif path.suffix.lower() in extensions and path.is_file():
            item["v"] = str(path.stat().st_mtime_ns)
            files.append(item)
    return {"folders": folders, "files": files}


@routes.post("/identityswap/images/import")
async def import_image(request):
    import hashlib
    import tempfile
    import re

    if request.headers.get("X-RV-Import") != "1":
        raise web.HTTPForbidden()
    name = request.query.get("name", "")
    suffix = Path(name).suffix.lower()
    if suffix not in IMAGE_EXT:
        raise web.HTTPBadRequest(text="Unsupported extension")
    directory = roots()["input"] / "IdentitySwapImports"
    directory.mkdir(exist_ok=True)
    directory.resolve().relative_to(roots()["input"].resolve())
    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=directory, suffix=".part", delete=False) as f:
        temp = Path(f.name)
    try:
        with temp.open("wb") as f:
            async for block in request.content.iter_chunked(1024 * 1024):
                digest.update(block)
                await asyncio.to_thread(f.write, block)

        def validate():
            from PIL import Image

            with Image.open(temp) as photo:
                if (
                    photo.format != Image.registered_extensions().get(suffix)
                    or photo.width * photo.height > 64000000
                ):
                    raise ValueError()
                photo.load()

        try:
            await asyncio.to_thread(validate)
        except Exception:
            raise web.HTTPBadRequest(text="Invalid image")
        stem = re.sub(r"[^\w .-]", "_", Path(name).stem).strip(" .")[:60] or "photo"
        target = directory / f"{stem}_{digest.hexdigest()[:16]}{suffix}"
        if not target.exists():
            temp.replace(target)
        return web.json_response(
            {"folder": "input/IdentitySwapImports", "selected": target.name}
        )
    finally:
        temp.unlink(missing_ok=True)


IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif"}


@lru_cache(maxsize=256)
def image_thumbnail(path, version):
    from io import BytesIO
    from PIL import Image, ImageOps

    with Image.open(path) as source:
        if source.width * source.height > 64000000:
            raise ValueError("Image too large for a thumbnail")
        source.thumbnail((448, 448))
        thumb = ImageOps.exif_transpose(source).convert("RGBA")
        buf = BytesIO()
        thumb.save(buf, format="PNG", compress_level=2)
        return buf.getvalue()


def image_path(key):
    parent, _, name = key.rpartition("/")
    if not name or name.startswith(".") or "\\" in name or ":" in name:
        raise ValueError("Invalid filename")
    directory = resolve(parent)
    path = directory / name
    if path.is_symlink() or path.suffix.lower() not in IMAGE_EXT or not path.is_file():
        raise ValueError("Invalid image")
    path.resolve(strict=True).relative_to(directory)
    return path


@routes.get("/identityswap/images/{kind:list|thumb|view|info}")
async def images(request):
    from PIL import Image

    key = request.query.get("key", "")
    kind = request.match_info["kind"]
    try:
        if kind == "list":
            from .library import files

            return web.json_response(await asyncio.to_thread(files, key, True))
        path = image_path(key)
        if kind == "info":
            from .library import identify

            return web.json_response({"version": identify(path)})
        headers = {
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=3600",
        }
        if kind == "view":
            return web.FileResponse(path, headers=headers)
        async with slots:
            data = await asyncio.to_thread(
                image_thumbnail, path, path.stat().st_mtime_ns
            )
        return web.Response(body=data, content_type="image/png", headers=headers)
    except (KeyError, ValueError, OSError, SyntaxError, Image.DecompressionBombError):
        raise web.HTTPNotFound()
