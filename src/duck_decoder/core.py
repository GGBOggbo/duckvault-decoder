from __future__ import annotations

import hashlib
import io
import struct
from pathlib import Path

import numpy as np
from PIL import Image, UnidentifiedImageError

from .models import DecodeError, DecodeErrorCode, DecodeResult, PayloadKind

MAX_HEADER_BYTES = 512 * 1024 * 1024
SUPPORTED_BITS = (2, 6, 8)


def extract_header(source: Path, bits: int) -> bytes:
    if bits not in SUPPORTED_BITS:
        raise ValueError("bits must be 2, 6, or 8")
    try:
        with Image.open(source) as image:
            pixels = np.asarray(image.convert("RGB"), dtype=np.uint8)
    except (OSError, UnidentifiedImageError) as exc:
        raise DecodeError(DecodeErrorCode.INVALID_IMAGE, "PNG 文件无法读取") from exc

    height, width, channels = pixels.shape
    usable = np.ones((height, width), dtype=bool)
    usable[: int(height * 0.08), : int(width * 0.40)] = False
    indexes = np.flatnonzero(
        np.repeat(usable[:, :, None], channels, axis=2).reshape(-1)
    )
    values = pixels.reshape(-1)[indexes] & ((1 << bits) - 1)
    unpacked = (
        np.unpackbits(values, bitorder="big")
        .reshape(-1, 8)[:, -bits:]
        .reshape(-1)
    )
    if unpacked.size < 32:
        raise DecodeError(DecodeErrorCode.TRUNCATED_DATA, "图像数据不足")

    header_length = struct.unpack(
        ">I", np.packbits(unpacked[:32], bitorder="big").tobytes()
    )[0]
    capacity = (unpacked.size - 32) // 8
    if header_length <= 0 or header_length > capacity or header_length > MAX_HEADER_BYTES:
        raise DecodeError(
            DecodeErrorCode.NOT_COMPATIBLE,
            "不是兼容的鸭鸭图或数据已损坏",
        )
    return np.packbits(
        unpacked[32 : 32 + header_length * 8], bitorder="big"
    ).tobytes()


def _keystream(password: str, salt: bytes, length: int) -> bytes:
    material = (password + salt.hex()).encode("utf-8")
    output = bytearray()
    counter = 0
    while len(output) < length:
        output.extend(hashlib.sha256(material + str(counter).encode("utf-8")).digest())
        counter += 1
    return bytes(output[:length])


def _parse_header(header: bytes, password: str) -> tuple[bytes, str]:
    cursor = 0
    if not header:
        raise DecodeError(DecodeErrorCode.TRUNCATED_DATA, "文件头损坏")
    protected = header[cursor] == 1
    cursor += 1
    password_hash = salt = b""
    if protected:
        if len(header) < cursor + 48:
            raise DecodeError(DecodeErrorCode.TRUNCATED_DATA, "密码信息不完整")
        password_hash = header[cursor : cursor + 32]
        cursor += 32
        salt = header[cursor : cursor + 16]
        cursor += 16
    if len(header) <= cursor:
        raise DecodeError(DecodeErrorCode.TRUNCATED_DATA, "扩展名信息不完整")

    extension_length = header[cursor]
    cursor += 1
    if len(header) < cursor + extension_length + 4:
        raise DecodeError(DecodeErrorCode.TRUNCATED_DATA, "载荷信息不完整")
    try:
        extension = header[cursor : cursor + extension_length].decode("utf-8").lower()
    except UnicodeDecodeError as exc:
        raise DecodeError(DecodeErrorCode.TRUNCATED_DATA, "扩展名信息损坏") from exc
    cursor += extension_length
    payload_length = struct.unpack(">I", header[cursor : cursor + 4])[0]
    cursor += 4
    payload = header[cursor:]
    if len(payload) != payload_length:
        raise DecodeError(DecodeErrorCode.TRUNCATED_DATA, "载荷长度不匹配")

    if protected:
        if not password:
            raise DecodeError(DecodeErrorCode.PASSWORD_REQUIRED, "此文件需要密码")
        expected = hashlib.sha256((password + salt.hex()).encode("utf-8")).digest()
        if expected != password_hash:
            raise DecodeError(DecodeErrorCode.WRONG_PASSWORD, "密码错误")
        stream = _keystream(password, salt, len(payload))
        payload = bytes(byte ^ key for byte, key in zip(payload, stream))
    return payload, extension


def _restore_binpng(payload: bytes) -> bytes:
    try:
        with Image.open(io.BytesIO(payload)) as image:
            pixels = np.asarray(image.convert("RGB"), dtype=np.uint8)
    except (OSError, UnidentifiedImageError) as exc:
        raise DecodeError(DecodeErrorCode.TRUNCATED_DATA, "视频容器损坏") from exc
    return pixels.reshape(-1).tobytes().rstrip(b"\x00")


def _classify(extension: str) -> PayloadKind:
    return {
        "png": PayloadKind.IMAGE,
        "mp4": PayloadKind.VIDEO,
        "txt": PayloadKind.TEXT,
    }.get(extension, PayloadKind.BINARY)


def decode_file(source: Path, password: str = "") -> DecodeResult:
    source = Path(source)
    last_error: DecodeError | None = None
    for bits in SUPPORTED_BITS:
        try:
            payload, extension = _parse_header(extract_header(source, bits), password)
            if extension.endswith(".binpng"):
                payload = _restore_binpng(payload)
                extension = extension.removesuffix(".binpng") or "mp4"
            safe_extension = extension if extension in {"png", "mp4", "txt"} else "bin"
            text_preview = None
            if safe_extension == "txt":
                try:
                    text_preview = payload.decode("utf-8")
                except UnicodeDecodeError:
                    text_preview = payload.decode("gbk", errors="replace")
            return DecodeResult(
                source=source,
                payload=payload,
                extension=safe_extension,
                kind=_classify(safe_extension),
                text_preview=text_preview,
                lsb_bits=bits,
            )
        except DecodeError as exc:
            if exc.code in {
                DecodeErrorCode.PASSWORD_REQUIRED,
                DecodeErrorCode.WRONG_PASSWORD,
                DecodeErrorCode.INVALID_IMAGE,
            }:
                raise
            last_error = exc
    raise DecodeError(
        DecodeErrorCode.NOT_COMPATIBLE,
        "不是兼容的鸭鸭图或数据已损坏",
    ) from last_error
