from pathlib import Path

from duck_decoder.models import DecodeResult, PayloadKind
from duck_decoder.output import write_result


def result_for(source: Path, payload: bytes = b"data") -> DecodeResult:
    return DecodeResult(source, payload, "png", PayloadKind.IMAGE, None, 2)


def test_write_result_creates_chinese_result_folder(tmp_path):
    source = tmp_path / "duck.png"
    source.touch()
    output = write_result(result_for(source))
    assert output == tmp_path / "解码结果" / "duck_recovered.png"
    assert output.read_bytes() == b"data"


def test_write_result_never_overwrites_existing_file(tmp_path):
    source = tmp_path / "duck.png"
    source.touch()
    first = write_result(result_for(source, b"one"))
    second = write_result(result_for(source, b"two"))
    assert first.name == "duck_recovered.png"
    assert second.name == "duck_recovered (2).png"
    assert first.read_bytes() == b"one"
    assert second.read_bytes() == b"two"
