# Windows Duck Decoder Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a single-file, offline Windows x64 GUI that batch-decodes image, video, and text payloads compatible with `copyangle/SS_tools` duck PNG files.

**Architecture:** Keep the binary-format decoder independent from Qt, then layer safe output writing, file discovery, a sequential background task runner, and a PySide6 task-list interface on top. Generate deterministic compatible fixtures inside the test suite so 2/6/8-bit LSB extraction, password handling, corruption handling, and `.binpng` video recovery can be verified without bundling upstream executables.

**Tech Stack:** Python 3.11, NumPy 1.26.4, Pillow, PySide6, pytest, pytest-qt, PyInstaller, PowerShell.

---

## Planned file structure

```text
pyproject.toml                         Project metadata and test configuration
src/duck_decoder/__init__.py          Public package version
src/duck_decoder/models.py            Result, task, and error data types
src/duck_decoder/core.py              PNG LSB extraction and payload parsing
src/duck_decoder/output.py            Collision-safe result writing
src/duck_decoder/discovery.py         PNG/file-folder discovery and deduplication
src/duck_decoder/worker.py            Sequential Qt background worker
src/duck_decoder/window.py            Main task-list window and interactions
src/duck_decoder/main.py              Application entry point
tests/fixture_factory.py              Independent compatible test-image generator
tests/test_core.py                    Format and password compatibility tests
tests/test_output.py                  Output path and atomic-write tests
tests/test_discovery.py               Batch input discovery tests
tests/test_worker.py                  Queue continuation and retry tests
tests/test_window.py                  Critical GUI behavior tests
packaging/duck_decoder.spec           PyInstaller one-file configuration
scripts/build-windows.ps1             Reproducible Windows build and checksum
scripts/smoke-test-windows.ps1        Clean-machine launch and offline checks
README.md                             User and developer instructions
```

### Task 1: Create the Python project and shared data types

**Files:**
- Create: `pyproject.toml`
- Create: `src/duck_decoder/__init__.py`
- Create: `src/duck_decoder/models.py`
- Create: `tests/test_models.py`

- [ ] **Step 1: Write the failing model tests**

```python
# tests/test_models.py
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
```

- [ ] **Step 2: Run the tests and verify they fail**

Run:

```bash
python -m pytest tests/test_models.py -v
```

Expected: collection fails because `duck_decoder` does not exist.

- [ ] **Step 3: Add project metadata and minimal model implementation**

```toml
# pyproject.toml
[build-system]
requires = ["setuptools>=75", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "duck-decoder"
version = "0.1.0"
description = "Offline Windows GUI decoder for SS_tools-compatible duck PNG files"
requires-python = ">=3.11,<3.12"
dependencies = [
  "numpy==1.26.4",
  "Pillow>=10.4,<12",
  "PySide6>=6.8,<6.10",
]

[project.optional-dependencies]
dev = [
  "pytest>=8.3,<9",
  "pytest-qt>=4.4,<5",
  "pyinstaller>=6.11,<7",
]

[project.scripts]
duck-decoder = "duck_decoder.main:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
pythonpath = ["src", "."]
testpaths = ["tests"]
addopts = "-ra"
```

```python
# src/duck_decoder/__init__.py
__version__ = "0.1.0"
```

```python
# src/duck_decoder/models.py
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
```

- [ ] **Step 4: Install the editable package and run the tests**

Run:

```bash
python -m pip install -e '.[dev]'
python -m pytest tests/test_models.py -v
```

Expected: 2 tests pass.

- [ ] **Step 5: Commit the scaffold**

```bash
git add pyproject.toml src/duck_decoder tests/test_models.py
git commit -m "build: scaffold duck decoder package"
```

### Task 2: Implement compatible LSB extraction

**Files:**
- Create: `tests/__init__.py`
- Create: `tests/fixture_factory.py`
- Create: `tests/test_core.py`
- Create: `src/duck_decoder/core.py`

- [ ] **Step 1: Add an independent fixture encoder and failing extraction tests**

```python
# tests/fixture_factory.py
import hashlib
import os
import struct

import numpy as np
from PIL import Image


def _keystream(password: str, salt: bytes, length: int) -> bytes:
    material = (password + salt.hex()).encode()
    output = bytearray()
    counter = 0
    while len(output) < length:
        output.extend(hashlib.sha256(material + str(counter).encode()).digest())
        counter += 1
    return bytes(output[:length])


def make_header(payload: bytes, extension: str, password: str = "", salt: bytes | None = None) -> bytes:
    encoded_ext = extension.encode()
    if password:
        salt = salt or bytes(range(16))
        password_hash = hashlib.sha256((password + salt.hex()).encode()).digest()
        payload = bytes(a ^ b for a, b in zip(payload, _keystream(password, salt, len(payload))))
        prefix = b"\x01" + password_hash + salt
    else:
        prefix = b"\x00"
    return prefix + bytes([len(encoded_ext)]) + encoded_ext + struct.pack(">I", len(payload)) + payload


def make_duck_png(path, payload: bytes, extension: str, bits: int, password: str = ""):
    header = make_header(payload, extension, password)
    packed = struct.pack(">I", len(header)) + header
    bit_array = np.unpackbits(np.frombuffer(packed, dtype=np.uint8), bitorder="big")
    groups = (len(bit_array) + bits - 1) // bits
    bit_array = np.pad(bit_array, (0, groups * bits - len(bit_array)))
    values = (bit_array.reshape(groups, bits) * (1 << np.arange(bits - 1, -1, -1))).sum(1).astype(np.uint8)

    side = 640
    pixels = np.full((side, side, 3), 180, dtype=np.uint8)
    skip_w, skip_h = int(side * 0.40), int(side * 0.08)
    usable = np.ones((side, side), dtype=bool)
    usable[:skip_h, :skip_w] = False
    indexes = np.flatnonzero(np.repeat(usable[:, :, None], 3, axis=2).reshape(-1))
    flat = pixels.reshape(-1)
    mask = (1 << bits) - 1
    flat[indexes[:groups]] = (flat[indexes[:groups]] & (0xFF ^ mask)) | values
    Image.fromarray(flat.reshape(pixels.shape), "RGB").save(path)
    return path
```

```python
# tests/test_core.py
import pytest

from duck_decoder.core import extract_header
from tests.fixture_factory import make_duck_png, make_header


@pytest.mark.parametrize("bits", [2, 6, 8])
def test_extract_header_for_all_supported_lsb_widths(tmp_path, bits):
    image_path = make_duck_png(tmp_path / f"duck-{bits}.png", b"payload", "txt", bits)
    assert extract_header(image_path, bits) == make_header(b"payload", "txt")
```

- [ ] **Step 2: Run extraction tests and verify failure**

Run:

```bash
python -m pytest tests/test_core.py -v
```

Expected: fails because `extract_header` is not defined.

- [ ] **Step 3: Implement bounded LSB extraction**

```python
# src/duck_decoder/core.py
from __future__ import annotations

import struct
from pathlib import Path

import numpy as np
from PIL import Image, UnidentifiedImageError

from .models import DecodeError, DecodeErrorCode

MAX_HEADER_BYTES = 512 * 1024 * 1024


def extract_header(source: Path, bits: int) -> bytes:
    if bits not in (2, 6, 8):
        raise ValueError("bits must be 2, 6, or 8")
    try:
        pixels = np.asarray(Image.open(source).convert("RGB"), dtype=np.uint8)
    except (OSError, UnidentifiedImageError) as exc:
        raise DecodeError(DecodeErrorCode.INVALID_IMAGE, "PNG 文件无法读取") from exc

    height, width, channels = pixels.shape
    usable = np.ones((height, width), dtype=bool)
    usable[: int(height * 0.08), : int(width * 0.40)] = False
    indexes = np.flatnonzero(np.repeat(usable[:, :, None], channels, axis=2).reshape(-1))
    values = pixels.reshape(-1)[indexes] & ((1 << bits) - 1)
    unpacked = np.unpackbits(values, bitorder="big").reshape(-1, 8)[:, -bits:].reshape(-1)
    if unpacked.size < 32:
        raise DecodeError(DecodeErrorCode.TRUNCATED_DATA, "图像数据不足")

    header_length = struct.unpack(">I", np.packbits(unpacked[:32], bitorder="big").tobytes())[0]
    capacity = (unpacked.size - 32) // 8
    if header_length <= 0 or header_length > capacity or header_length > MAX_HEADER_BYTES:
        raise DecodeError(DecodeErrorCode.NOT_COMPATIBLE, "不是兼容的鸭鸭图或数据已损坏")
    return np.packbits(unpacked[32 : 32 + header_length * 8], bitorder="big").tobytes()
```

- [ ] **Step 4: Run extraction tests**

Run:

```bash
python -m pytest tests/test_core.py -v
```

Expected: all 3 parameterized tests pass.

- [ ] **Step 5: Commit extraction support**

```bash
git add src/duck_decoder/core.py tests
git commit -m "feat: extract compatible duck PNG payload headers"
```

### Task 3: Parse payloads, passwords, text, and video containers

**Files:**
- Modify: `src/duck_decoder/core.py`
- Modify: `tests/test_core.py`

- [ ] **Step 1: Add failing end-to-end decoder tests**

```python
# append to tests/test_core.py
from duck_decoder.core import decode_file
from duck_decoder.models import DecodeError, DecodeErrorCode, PayloadKind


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
    padded = mp4 + b"\x00" * ((width * 3 - len(mp4) % (width * 3)) % (width * 3))
    binary_png = Image.fromarray(np.frombuffer(padded, np.uint8).reshape(-1, width, 3), "RGB")
    buffer = io.BytesIO()
    binary_png.save(buffer, "PNG")
    path = make_duck_png(tmp_path / "video.png", buffer.getvalue(), "mp4.binpng", 2)
    result = decode_file(path)
    assert result.payload == mp4
    assert result.extension == "mp4"
    assert result.kind is PayloadKind.VIDEO
```

Also add `import io`, `import numpy as np`, and `from PIL import Image` to the test imports.

- [ ] **Step 2: Run the new tests and verify failure**

Run:

```bash
python -m pytest tests/test_core.py -v
```

Expected: fails because `decode_file` does not exist.

- [ ] **Step 3: Implement header parsing and payload classification**

```python
# append to src/duck_decoder/core.py
import hashlib
import io

from .models import DecodeResult, PayloadKind


def _keystream(password: str, salt: bytes, length: int) -> bytes:
    material = (password + salt.hex()).encode("utf-8")
    output = bytearray()
    counter = 0
    while len(output) < length:
        output.extend(hashlib.sha256(material + str(counter).encode()).digest())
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
    extension = header[cursor : cursor + extension_length].decode("utf-8", "strict").lower()
    cursor += extension_length
    payload_length = struct.unpack(">I", header[cursor : cursor + 4])[0]
    cursor += 4
    payload = header[cursor:]
    if len(payload) != payload_length:
        raise DecodeError(DecodeErrorCode.TRUNCATED_DATA, "载荷长度不匹配")
    if protected:
        if not password:
            raise DecodeError(DecodeErrorCode.PASSWORD_REQUIRED, "此文件需要密码")
        expected = hashlib.sha256((password + salt.hex()).encode()).digest()
        if expected != password_hash:
            raise DecodeError(DecodeErrorCode.WRONG_PASSWORD, "密码错误")
        stream = _keystream(password, salt, len(payload))
        payload = bytes(a ^ b for a, b in zip(payload, stream))
    return payload, extension


def _restore_binpng(payload: bytes) -> bytes:
    try:
        pixels = np.asarray(Image.open(io.BytesIO(payload)).convert("RGB"), dtype=np.uint8)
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
    last_error: DecodeError | None = None
    for bits in (2, 6, 8):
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
                source=Path(source),
                payload=payload,
                extension=safe_extension,
                kind=_classify(safe_extension),
                text_preview=text_preview,
                lsb_bits=bits,
            )
        except DecodeError as exc:
            if exc.code in {DecodeErrorCode.PASSWORD_REQUIRED, DecodeErrorCode.WRONG_PASSWORD}:
                raise
            last_error = exc
    raise last_error or DecodeError(DecodeErrorCode.NOT_COMPATIBLE, "无法解析鸭鸭图")
```

- [ ] **Step 4: Run all core tests**

Run:

```bash
python -m pytest tests/test_core.py -v
```

Expected: all tests pass for text, passwords, 2/6/8-bit extraction, and MP4 recovery.

- [ ] **Step 5: Commit complete decoding**

```bash
git add src/duck_decoder/core.py tests/test_core.py
git commit -m "feat: decode protected image video and text payloads"
```

### Task 4: Write recovered files safely

**Files:**
- Create: `src/duck_decoder/output.py`
- Create: `tests/test_output.py`

- [ ] **Step 1: Write failing output tests**

```python
# tests/test_output.py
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
```

- [ ] **Step 2: Run output tests and verify failure**

Run:

```bash
python -m pytest tests/test_output.py -v
```

Expected: fails because `duck_decoder.output` does not exist.

- [ ] **Step 3: Implement collision-safe atomic output**

```python
# src/duck_decoder/output.py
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
    try:
        folder.mkdir(exist_ok=True)
        target = _available_path(folder, result.source.stem, result.extension)
        descriptor, temp_name = tempfile.mkstemp(prefix=".duck-", dir=folder)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(result.payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, target)
        except Exception:
            Path(temp_name).unlink(missing_ok=True)
            raise
        return target
    except OSError as exc:
        raise DecodeError(DecodeErrorCode.WRITE_FAILED, "无法写入解码结果文件夹") from exc
```

- [ ] **Step 4: Run output and full tests**

Run:

```bash
python -m pytest tests/test_output.py tests/test_core.py -v
```

Expected: all tests pass.

- [ ] **Step 5: Commit output writing**

```bash
git add src/duck_decoder/output.py tests/test_output.py
git commit -m "feat: write recovered files without overwriting"
```

### Task 5: Discover batch inputs and model task state

**Files:**
- Modify: `src/duck_decoder/models.py`
- Create: `src/duck_decoder/discovery.py`
- Create: `tests/test_discovery.py`

- [ ] **Step 1: Write failing discovery tests**

```python
# tests/test_discovery.py
from duck_decoder.discovery import discover_pngs


def test_discover_pngs_accepts_files_and_recursive_folders(tmp_path):
    direct = tmp_path / "direct.png"
    direct.touch()
    nested = tmp_path / "folder" / "nested"
    nested.mkdir(parents=True)
    inside = nested / "inside.PNG"
    inside.touch()
    (nested / "skip.jpg").touch()
    assert discover_pngs([direct, tmp_path / "folder"]) == [direct.resolve(), inside.resolve()]


def test_discover_pngs_deduplicates_paths(tmp_path):
    source = tmp_path / "duck.png"
    source.touch()
    assert discover_pngs([source, tmp_path]) == [source.resolve()]


def test_discovery_reports_ignored_non_png_files(tmp_path):
    from duck_decoder.discovery import discover_inputs

    (tmp_path / "duck.png").touch()
    (tmp_path / "photo.jpg").touch()
    result = discover_inputs([tmp_path])
    assert result.paths == [tmp_path.joinpath("duck.png").resolve()]
    assert result.ignored == 1
```

- [ ] **Step 2: Run discovery tests and verify failure**

Run:

```bash
python -m pytest tests/test_discovery.py -v
```

Expected: fails because `discover_pngs` does not exist.

- [ ] **Step 3: Implement deterministic discovery and task states**

```python
# src/duck_decoder/discovery.py
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class DiscoveryResult:
    paths: list[Path]
    ignored: int


def discover_inputs(inputs: Iterable[Path]) -> DiscoveryResult:
    found: dict[str, Path] = {}
    ignored = 0
    for raw in inputs:
        path = Path(raw)
        candidates = path.rglob("*") if path.is_dir() else [path]
        for candidate in candidates:
            if not candidate.is_file():
                continue
            if candidate.suffix.lower() != ".png":
                ignored += 1
                continue
            resolved = candidate.resolve()
            found[str(resolved).casefold()] = resolved
    paths = sorted(found.values(), key=lambda item: str(item).casefold())
    return DiscoveryResult(paths, ignored)


def discover_pngs(inputs: Iterable[Path]) -> list[Path]:
    return discover_inputs(inputs).paths
```

```python
# append to src/duck_decoder/models.py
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
```

- [ ] **Step 4: Run discovery and model tests**

Run:

```bash
python -m pytest tests/test_discovery.py tests/test_models.py -v
```

Expected: all tests pass.

- [ ] **Step 5: Commit discovery support**

```bash
git add src/duck_decoder/models.py src/duck_decoder/discovery.py tests
git commit -m "feat: discover and deduplicate batch PNG inputs"
```

### Task 6: Add the sequential Qt worker and retry behavior

**Files:**
- Create: `src/duck_decoder/worker.py`
- Create: `tests/test_worker.py`

- [ ] **Step 1: Write failing worker tests**

```python
# tests/test_worker.py
from duck_decoder.models import DecodeTask, TaskStatus
from duck_decoder.worker import DecodeWorker
from tests.fixture_factory import make_duck_png


def test_worker_continues_after_a_bad_file(qtbot, tmp_path):
    good = make_duck_png(tmp_path / "good.png", b"ok", "txt", 2)
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not a png")
    worker = DecodeWorker([DecodeTask(bad), DecodeTask(good)], "")
    updates = []
    worker.task_updated.connect(lambda index, task: updates.append((index, task.status)))
    worker.run()
    assert (0, TaskStatus.FAILED) in updates
    assert (1, TaskStatus.SUCCESS) in updates


def test_worker_marks_wrong_password_for_individual_retry(qtbot, tmp_path):
    secret = make_duck_png(tmp_path / "secret.png", b"ok", "txt", 6, "right")
    task = DecodeTask(secret)
    worker = DecodeWorker([task], "wrong")
    worker.run()
    assert task.status is TaskStatus.WRONG_PASSWORD
```

- [ ] **Step 2: Run worker tests and verify failure**

Run:

```bash
python -m pytest tests/test_worker.py -v
```

Expected: fails because `DecodeWorker` does not exist.

- [ ] **Step 3: Implement the sequential worker**

```python
# src/duck_decoder/worker.py
from PySide6.QtCore import QObject, Signal, Slot

from .core import decode_file
from .models import DecodeError, DecodeErrorCode, DecodeTask, TaskStatus
from .output import write_result


class DecodeWorker(QObject):
    task_updated = Signal(int, object)
    progress = Signal(int, int)
    finished = Signal()

    def __init__(self, tasks: list[DecodeTask], password: str):
        super().__init__()
        self.tasks = tasks
        self.password = password
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    @Slot()
    def run(self) -> None:
        total = len(self.tasks)
        for index, task in enumerate(self.tasks):
            if self._cancelled:
                break
            task.status = TaskStatus.RUNNING
            task.message = "解码中"
            self.task_updated.emit(index, task)
            try:
                task.output = write_result(decode_file(task.source, self.password))
                task.status = TaskStatus.SUCCESS
                task.message = "解码成功"
            except DecodeError as exc:
                task.message = str(exc)
                task.status = {
                    DecodeErrorCode.PASSWORD_REQUIRED: TaskStatus.PASSWORD_REQUIRED,
                    DecodeErrorCode.WRONG_PASSWORD: TaskStatus.WRONG_PASSWORD,
                }.get(exc.code, TaskStatus.FAILED)
            except Exception:
                task.status = TaskStatus.FAILED
                task.message = "发生未预期错误"
            self.task_updated.emit(index, task)
            self.progress.emit(index + 1, total)
        self.finished.emit()
```

- [ ] **Step 4: Run worker and full non-GUI tests**

Run:

```bash
python -m pytest tests/test_worker.py tests/test_core.py tests/test_output.py tests/test_discovery.py -v
```

Expected: all tests pass and the bad file does not stop the good task.

- [ ] **Step 5: Commit the worker**

```bash
git add src/duck_decoder/worker.py tests/test_worker.py
git commit -m "feat: process decode tasks sequentially in worker"
```

### Task 7: Build the task-list GUI

**Files:**
- Create: `src/duck_decoder/window.py`
- Create: `src/duck_decoder/main.py`
- Create: `tests/test_window.py`

- [ ] **Step 1: Write failing GUI behavior tests**

```python
# tests/test_window.py
from PySide6.QtCore import Qt

from duck_decoder.window import MainWindow
from tests.fixture_factory import make_duck_png


def test_add_paths_populates_task_table(qtbot, tmp_path):
    window = MainWindow()
    qtbot.addWidget(window)
    source = make_duck_png(tmp_path / "duck.png", b"hello", "txt", 2)
    window.add_paths([source])
    assert window.table.rowCount() == 1
    assert window.table.item(0, 1).text() == "duck.png"


def test_password_is_hidden_by_default_and_can_be_shown(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    assert window.password.echoMode() == window.password.EchoMode.Password
    qtbot.mouseClick(window.show_password, Qt.MouseButton.LeftButton)
    assert window.password.echoMode() == window.password.EchoMode.Normal


def test_start_button_is_disabled_without_tasks(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    assert not window.start_button.isEnabled()


def test_open_all_results_is_enabled_after_a_task_has_output(qtbot, tmp_path):
    from duck_decoder.models import DecodeTask, TaskStatus

    source = tmp_path / "duck.png"
    output = tmp_path / "解码结果" / "duck_recovered.png"
    window = MainWindow()
    qtbot.addWidget(window)
    window.tasks = [DecodeTask(source, TaskStatus.SUCCESS, output, "解码成功")]
    window.refresh_table()
    assert window.open_all_button.isEnabled()
```

- [ ] **Step 2: Run GUI tests and verify failure**

Run:

```bash
python -m pytest tests/test_window.py -v
```

Expected: fails because `MainWindow` does not exist.

- [ ] **Step 3: Implement the main window and background-thread wiring**

Create `src/duck_decoder/window.py` with these concrete responsibilities:

```python
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QThread, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QProgressBar, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from .discovery import discover_inputs
from .models import DecodeTask, TaskStatus
from .worker import DecodeWorker


class DropLabel(QLabel):
    paths_dropped = Signal(list)

    def __init__(self):
        super().__init__("拖入鸭鸭 PNG 或整个文件夹\n也可以使用下面的按钮添加")
        self.setAcceptDrops(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(120)
        self.setStyleSheet("border:2px dashed #8ea2c1;border-radius:10px;background:#f8faff;")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.paths_dropped.emit([Path(url.toLocalFile()) for url in event.mimeData().urls()])


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("鸭鸭图批量解码器")
        self.resize(900, 620)
        self.tasks: list[DecodeTask] = []
        self.thread: QThread | None = None
        self.worker: DecodeWorker | None = None

        self.drop_area = DropLabel()
        self.drop_area.paths_dropped.connect(self.add_paths)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.show_password = QPushButton("显示")
        self.show_password.clicked.connect(self.toggle_password)
        self.start_button = QPushButton("开始解码")
        self.start_button.setEnabled(False)
        self.start_button.clicked.connect(self.start_decode)
        self.ignored_label = QLabel("")
        self.open_all_button = QPushButton("打开全部结果")
        self.open_all_button.setEnabled(False)
        self.open_all_button.clicked.connect(self.open_all_results)
        self.progress = QProgressBar()
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["状态", "文件", "位置", "结果", "操作"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)

        add_files = QPushButton("选择图片")
        add_files.clicked.connect(self.choose_files)
        add_folder = QPushButton("选择文件夹")
        add_folder.clicked.connect(self.choose_folder)
        top_buttons = QHBoxLayout()
        top_buttons.addWidget(add_files)
        top_buttons.addWidget(add_folder)
        password_row = QHBoxLayout()
        password_row.addWidget(self.password)
        password_row.addWidget(self.show_password)
        password_row.addWidget(self.start_button)
        layout = QVBoxLayout()
        layout.addWidget(self.drop_area)
        layout.addLayout(top_buttons)
        layout.addWidget(QLabel("统一密码（没有密码可留空）"))
        layout.addLayout(password_row)
        layout.addWidget(self.ignored_label)
        layout.addWidget(self.table)
        layout.addWidget(self.progress)
        layout.addWidget(self.open_all_button)
        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

    def toggle_password(self):
        hidden = self.password.echoMode() == QLineEdit.EchoMode.Password
        self.password.setEchoMode(QLineEdit.EchoMode.Normal if hidden else QLineEdit.EchoMode.Password)
        self.show_password.setText("隐藏" if hidden else "显示")

    def choose_files(self):
        names, _ = QFileDialog.getOpenFileNames(self, "选择鸭鸭 PNG", "", "PNG 图片 (*.png)")
        self.add_paths([Path(name) for name in names])

    def choose_folder(self):
        name = QFileDialog.getExistingDirectory(self, "选择包含鸭鸭图的文件夹")
        if name:
            self.add_paths([Path(name)])

    def add_paths(self, paths):
        existing = {str(task.source).casefold() for task in self.tasks}
        discovery = discover_inputs(paths)
        for source in discovery.paths:
            if str(source).casefold() not in existing:
                self.tasks.append(DecodeTask(source))
                existing.add(str(source).casefold())
        self.ignored_label.setText(
            f"已忽略 {discovery.ignored} 个非 PNG 文件" if discovery.ignored else ""
        )
        self.refresh_table()
        self.start_button.setEnabled(bool(self.tasks) and self.thread is None)

    def refresh_table(self):
        self.table.setRowCount(len(self.tasks))
        for row, task in enumerate(self.tasks):
            self.table.setItem(row, 0, QTableWidgetItem(task.message))
            self.table.setItem(row, 1, QTableWidgetItem(task.source.name))
            self.table.setItem(row, 2, QTableWidgetItem(str(task.source.parent)))
            self.table.setItem(row, 3, QTableWidgetItem(str(task.output or "")))
            if task.output:
                button = QPushButton("打开位置")
                button.clicked.connect(lambda checked=False, p=task.output.parent: QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))))
                self.table.setCellWidget(row, 4, button)
            elif task.status in {TaskStatus.PASSWORD_REQUIRED, TaskStatus.WRONG_PASSWORD}:
                button = QPushButton("输入新密码并重试")
                button.clicked.connect(lambda checked=False, i=row: self.retry_task(i))
                self.table.setCellWidget(row, 4, button)
        self.open_all_button.setEnabled(any(task.output for task in self.tasks))

    def open_all_results(self):
        folders = sorted({task.output.parent for task in self.tasks if task.output})
        for folder in folders:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def start_decode(self):
        pending = [task for task in self.tasks if task.status is not TaskStatus.SUCCESS]
        self._launch_worker(pending, self.password.text())

    def retry_task(self, index):
        password, accepted = QInputDialog.getText(
            self, "重试解码", "请输入此文件的密码", QLineEdit.EchoMode.Password
        )
        if accepted:
            self._launch_worker([self.tasks[index]], password)

    def _launch_worker(self, tasks, password):
        if not tasks or self.thread is not None:
            return
        self.start_button.setEnabled(False)
        self.thread = QThread(self)
        self.worker = DecodeWorker(tasks, password)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.task_updated.connect(lambda _index, _task: self.refresh_table())
        self.worker.progress.connect(lambda current, total: self.progress.setValue(round(current * 100 / total)))
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self._worker_finished)
        self.thread.start()

    def _worker_finished(self):
        self.thread.deleteLater()
        self.thread = None
        self.worker = None
        self.start_button.setEnabled(bool(self.tasks))
        self.refresh_table()
```

Add the missing `Signal` and `QInputDialog` imports shown by the code:

```python
from PySide6.QtCore import QThread, Qt, QUrl, Signal
from PySide6.QtWidgets import QInputDialog
```

```python
# src/duck_decoder/main.py
import sys

from PySide6.QtWidgets import QApplication

from .window import MainWindow


def main() -> int:
    application = QApplication(sys.argv)
    application.setApplicationName("鸭鸭图批量解码器")
    window = MainWindow()
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Run GUI and full tests**

Run:

```bash
QT_QPA_PLATFORM=offscreen python -m pytest tests/test_window.py -v
QT_QPA_PLATFORM=offscreen python -m pytest -v
```

Expected: GUI tests and the complete suite pass.

- [ ] **Step 5: Launch the application manually**

Run:

```bash
python -m duck_decoder.main
```

Expected: the task-list window opens; adding a fixture PNG enables “开始解码”; decoding creates `解码结果`.

- [ ] **Step 6: Commit the GUI**

```bash
git add src/duck_decoder/window.py src/duck_decoder/main.py tests/test_window.py
git commit -m "feat: add Windows batch decoder interface"
```

### Task 8: Add Windows one-file packaging

**Files:**
- Create: `packaging/duck_decoder.spec`
- Create: `scripts/build-windows.ps1`
- Create: `scripts/smoke-test-windows.ps1`
- Create: `README.md`

- [ ] **Step 1: Add a PyInstaller spec with no console and no networking libraries**

```python
# packaging/duck_decoder.spec
from PyInstaller.utils.hooks import collect_data_files

datas = collect_data_files("PySide6", includes=["translations/*"])

analysis = Analysis(
    ["src/duck_decoder/main.py"],
    pathex=["."],
    binaries=[],
    datas=datas,
    hiddenimports=["PIL._tkinter_finder"],
    excludes=[
        "moviepy", "cv2", "soundfile", "requests", "urllib3",
        "PySide6.QtNetwork", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
    ],
    noarchive=False,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name="鸭鸭图批量解码器",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    target_arch="x86_64",
)
```

- [ ] **Step 2: Add the reproducible build script**

```powershell
# scripts/build-windows.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path ".venv")) {
    py -3.11 -m venv .venv
}
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
& .\.venv\Scripts\python.exe -m pytest -v
Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
& .\.venv\Scripts\pyinstaller.exe --clean --noconfirm packaging\duck_decoder.spec

$Exe = Get-ChildItem dist -Filter "*.exe" | Select-Object -First 1
if (-not $Exe) { throw "EXE was not produced" }
$Hash = (Get-FileHash $Exe.FullName -Algorithm SHA256).Hash.ToLower()
"$Hash  $($Exe.Name)" | Set-Content -Encoding ascii "$($Exe.FullName).sha256"
Write-Host "Built $($Exe.FullName)"
Write-Host "SHA-256 $Hash"
```

- [ ] **Step 3: Add a Windows smoke-test script**

```powershell
# scripts/smoke-test-windows.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$Exe = Get-ChildItem dist -Filter "*.exe" | Select-Object -First 1
if (-not $Exe) { throw "Run scripts/build-windows.ps1 first" }

$Before = Get-NetTCPConnection -State Established -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique
$Process = Start-Process $Exe.FullName -PassThru
Start-Sleep -Seconds 8
if ($Process.HasExited) { throw "Application exited during launch smoke test" }
$Connections = Get-NetTCPConnection -OwningProcess $Process.Id -ErrorAction SilentlyContinue
if ($Connections) {
    Stop-Process -Id $Process.Id -Force
    throw "Application opened an unexpected network connection"
}
Stop-Process -Id $Process.Id
Write-Host "Launch and offline smoke tests passed"
```

- [ ] **Step 4: Add user and build documentation**

```markdown
# 鸭鸭图批量解码器

离线恢复 `copyangle/SS_tools` 鸭鸭 PNG 中的图片、视频或文本。

## Windows 使用方法

1. 双击 `鸭鸭图批量解码器.exe`。
2. 拖入一张、多张 PNG，或整个文件夹。
3. 如果这些文件使用相同密码，在“统一密码”中输入密码。
4. 点击“开始解码”。
5. 结果保存在每张源图旁的 `解码结果` 文件夹。
6. 密码不同的失败项可以点击“输入新密码并重试”。

源 PNG 必须保持无损。截图、缩放、聊天软件压缩或图片编辑软件重新保存都可能破坏隐藏数据。

## 隐私

程序完全离线，不上传文件，不保存密码，也不修改源 PNG。

## Windows 构建

在 Windows 10/11 x64、Python 3.11 环境运行：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-windows.ps1
powershell -ExecutionPolicy Bypass -File scripts\smoke-test-windows.ps1
```

产物和 SHA-256 文件位于 `dist`。
```

- [ ] **Step 5: Build on Windows**

Run in Windows PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-windows.ps1
```

Expected: all tests pass and `dist\鸭鸭图批量解码器.exe` plus `.sha256` are created.

- [ ] **Step 6: Run the packaged smoke test**

Run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\smoke-test-windows.ps1
```

Expected: prints `Launch and offline smoke tests passed`.

- [ ] **Step 7: Commit packaging and documentation**

```bash
git add packaging scripts README.md
git commit -m "build: package portable Windows decoder"
```

### Task 9: Final compatibility and clean-machine verification

**Files:**
- Modify only if verification reveals a defect.

- [ ] **Step 1: Run the complete source suite**

Run:

```bash
python -m pytest -v
```

Expected: all tests pass.

- [ ] **Step 2: Verify valid fixture combinations through the GUI**

Use the fixture factory to create this matrix and drag the containing folder into the application:

```text
2-bit: PNG no password, TXT password
6-bit: MP4 no password, PNG password
8-bit: TXT no password, MP4 password
invalid: random PNG, truncated PNG, non-PNG renamed to .png
```

Expected: six valid files recover byte-for-byte; three invalid files show readable failures; the batch continues.

- [ ] **Step 3: Verify mixed-password retry**

Start the six-file batch with one common password.

Expected: matching and unprotected files succeed; mismatched protected files show password errors; each succeeds after using its row-level retry action.

- [ ] **Step 4: Verify output safety**

Decode the same batch twice.

Expected: first outputs use `_recovered`; second outputs use `_recovered (2)`; no first-run output changes.

- [ ] **Step 5: Verify on clean Windows 10 and Windows 11 x64 environments**

Copy only these files to each clean environment:

```text
鸭鸭图批量解码器.exe
鸭鸭图批量解码器.exe.sha256
```

Expected: the hash verifies, the EXE launches without Python or ComfyUI installed, valid samples decode, and no network connection is opened.

- [ ] **Step 6: Inspect the final repository state**

Run:

```bash
git status --short
git log --oneline --decorate -10
```

Expected: no uncommitted implementation files; commits are separated by scaffold, core extraction, decoding, output, discovery, worker, GUI, and packaging.

- [ ] **Step 7: Create the final verification commit only if verification required fixes**

```bash
git add src/duck_decoder tests packaging scripts README.md pyproject.toml
git commit -m "fix: address Windows release verification findings"
```

If no fixes were required, do not create an empty commit.
