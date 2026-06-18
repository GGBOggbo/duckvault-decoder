from pathlib import Path

from duck_decoder.models import DecodeError, DecodeErrorCode, DecodeResult, PayloadKind


def test_decode_result_exposes_recovered_extension():
    result = DecodeResult(
        source=Path("duck.png"),
        payload=b"hello",
        extension="txt",
        kind=PayloadKind.TEXT,
        text_preview="hello",
        lsb_bits=2,
    )
    assert result.extension == "txt"
    assert result.kind is PayloadKind.TEXT


def test_decode_error_has_stable_code_and_user_message():
    error = DecodeError(DecodeErrorCode.WRONG_PASSWORD, "密码错误")
    assert error.code is DecodeErrorCode.WRONG_PASSWORD
    assert str(error) == "密码错误"
