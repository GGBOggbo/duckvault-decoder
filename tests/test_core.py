import io

import numpy as np
import pytest
from PIL import Image

from duck_decoder.core import decode_file, extract_header
from duck_decoder.models import DecodeError, DecodeErrorCode, PayloadKind
from tests.fixture_factory import make_duck_png, make_header


@pytest.mark.parametrize("bits", [2, 6, 8])
def test_extract_header_for_all_supported_lsb_widths(tmp_path, bits):
    image_path = make_duck_png(tmp_path / f"duck-{bits}.png", b"payload", "txt", bits)
    assert extract_header(image_path, bits) == make_header(b"payload", "txt")


def test_decode_unprotected_text(tmp_path):
    path = make_duck_png(tmp_path / "text.png", "你好".encode(), "txt", 2)
    result = decode_file(path)
    assert result.payload == "你好".encode()
    assert result.text_preview == "你好"
    assert result.kind is PayloadKind.TEXT


def test_decode_password_protected_payload(tmp_path):
    path = make_duck_png(tmp_path / "secret.png", b"secret", "png", 6, "correct")
    assert decode_file(path, "correct").payload == b"secret"


@pytest.mark.parametrize(
    ("password", "code"),
    [("", DecodeErrorCode.PASSWORD_REQUIRED), ("wrong", DecodeErrorCode.WRONG_PASSWORD)],
)
def test_decode_reports_password_errors(tmp_path, password, code):
    path = make_duck_png(tmp_path / "secret.png", b"secret", "png", 8, "correct")
    with pytest.raises(DecodeError) as caught:
        decode_file(path, password)
    assert caught.value.code is code


def test_decode_binpng_restores_mp4_bytes(tmp_path):
    mp4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 11 + b"end"
    width = 8
    padding = (width * 3 - len(mp4) % (width * 3)) % (width * 3)
    binary_png = Image.fromarray(
        np.frombuffer(mp4 + b"\x00" * padding, np.uint8).reshape(-1, width, 3)
    )
    buffer = io.BytesIO()
    binary_png.save(buffer, "PNG")
    path = make_duck_png(tmp_path / "video.png", buffer.getvalue(), "mp4.binpng", 2)
    result = decode_file(path)
    assert result.payload == mp4
    assert result.extension == "mp4"
    assert result.kind is PayloadKind.VIDEO


def test_random_png_is_not_compatible(tmp_path):
    path = tmp_path / "random.png"
    Image.new("RGB", (64, 64), "white").save(path)
    with pytest.raises(DecodeError) as caught:
        decode_file(path)
    assert caught.value.code is DecodeErrorCode.NOT_COMPATIBLE
