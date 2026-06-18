from __future__ import annotations

import os
import tempfile
from pathlib import Path

from .models import DecodeError, DecodeErrorCode, DecodeResult


def _available_path(folder: Path, stem: str, extension: str) -> Path:
    candidate = folder / f"{stem}_recovered.{extension}"
    counter = 2
    while candidate.exists():
        candidate = folder / f"{stem}_recovered ({counter}).{extension}"
        counter += 1
    return candidate


def write_result(result: DecodeResult) -> Path:
    folder = result.source.parent / "解码结果"
    temp_name: str | None = None
    try:
        folder.mkdir(exist_ok=True)
        target = _available_path(folder, result.source.stem, result.extension)
        descriptor, temp_name = tempfile.mkstemp(prefix=".duck-", dir=folder)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(result.payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, target)
        return target
    except OSError as exc:
        if temp_name:
            Path(temp_name).unlink(missing_ok=True)
        raise DecodeError(
            DecodeErrorCode.WRITE_FAILED,
            "无法写入解码结果文件夹",
        ) from exc
