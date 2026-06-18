import hashlib
import struct
from pathlib import Path

import numpy as np
from PIL import Image


def _keystream(password: str, salt: bytes, length: int) -> bytes:
    material = (password + salt.hex()).encode("utf-8")
    output = bytearray()
    counter = 0
    while len(output) < length:
        output.extend(hashlib.sha256(material + str(counter).encode("utf-8")).digest())
        counter += 1
    return bytes(output[:length])


def make_header(
    payload: bytes,
    extension: str,
    password: str = "",
    salt: bytes | None = None,
) -> bytes:
    encoded_ext = extension.encode("utf-8")
    if password:
        salt = salt or bytes(range(16))
        password_hash = hashlib.sha256((password + salt.hex()).encode("utf-8")).digest()
        payload = bytes(
            byte ^ key
            for byte, key in zip(payload, _keystream(password, salt, len(payload)))
        )
        prefix = b"\x01" + password_hash + salt
    else:
        prefix = b"\x00"
    return (
        prefix
        + bytes([len(encoded_ext)])
        + encoded_ext
        + struct.pack(">I", len(payload))
        + payload
    )


def make_duck_png(
    path: Path,
    payload: bytes,
    extension: str,
    bits: int,
    password: str = "",
) -> Path:
    header = make_header(payload, extension, password)
    packed = struct.pack(">I", len(header)) + header
    bit_array = np.unpackbits(np.frombuffer(packed, dtype=np.uint8), bitorder="big")
    groups = (len(bit_array) + bits - 1) // bits
    bit_array = np.pad(bit_array, (0, groups * bits - len(bit_array)))
    weights = 1 << np.arange(bits - 1, -1, -1)
    values = (bit_array.reshape(groups, bits) * weights).sum(1).astype(np.uint8)

    side = 640
    pixels = np.full((side, side, 3), 180, dtype=np.uint8)
    skip_w, skip_h = int(side * 0.40), int(side * 0.08)
    usable = np.ones((side, side), dtype=bool)
    usable[:skip_h, :skip_w] = False
    indexes = np.flatnonzero(np.repeat(usable[:, :, None], 3, axis=2).reshape(-1))
    flat = pixels.reshape(-1)
    mask = (1 << bits) - 1
    flat[indexes[:groups]] = (flat[indexes[:groups]] & (0xFF ^ mask)) | values
    Image.fromarray(flat.reshape(pixels.shape)).save(path)
    return path
