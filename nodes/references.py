"""CPU tensor allocation for independent photo batches."""

import mmap, os, shutil, tempfile
from pathlib import Path
import folder_paths
import numpy as np


def photo_buffer(shape):
    """Keep large CPU batches pageable, including on Windows. Torch owns the mapping."""
    import torch

    size = int(np.prod(shape))
    if size * 4 < 256 * 1024**2:
        return torch.empty(tuple(shape), dtype=torch.float32, device="cpu")

    directory = folder_paths.get_temp_directory()
    Path(directory).mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(directory).free < size * 4 + 128 * 1024**2:
        raise RuntimeError(
            "Insufficient ComfyUI temp space. Reduce the frame count or free disk space."
        )
    with tempfile.TemporaryFile(dir=directory) as file:
        if hasattr(os, "posix_fallocate"):
            import errno

            try:
                os.posix_fallocate(file.fileno(), 0, size * 4)
            except OSError as exc:
                if exc.errno not in (errno.ENOSYS, errno.EOPNOTSUPP):
                    raise
        file.truncate(size * 4)
        mapping = mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_WRITE)
    return torch.frombuffer(mapping, dtype=torch.float32).view(tuple(shape))
