from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class PayloadKind(str, Enum):
    IMAGE = "image"
    VIDEO = "video"
    TEXT = "text"
    BINARY = "binary"


class DecodeErrorCode(str, Enum):
    INVALID_IMAGE = "invalid_image"
    NOT_COMPATIBLE = "not_compatible"
    PASSWORD_REQUIRED = "password_required"
    WRONG_PASSWORD = "wrong_password"
    TRUNCATED_DATA = "truncated_data"
    WRITE_FAILED = "write_failed"


class DecodeError(Exception):
    def __init__(self, code: DecodeErrorCode, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class DecodeResult:
    source: Path
    payload: bytes
    extension: str
    kind: PayloadKind
    text_preview: str | None
    lsb_bits: int


class TaskStatus(str, Enum):
    WAITING = "waiting"
    RUNNING = "running"
    SUCCESS = "success"
    PASSWORD_REQUIRED = "password_required"
    WRONG_PASSWORD = "wrong_password"
    FAILED = "failed"


@dataclass
class DecodeTask:
    source: Path
    status: TaskStatus = TaskStatus.WAITING
    output: Path | None = None
    message: str = "等待中"
