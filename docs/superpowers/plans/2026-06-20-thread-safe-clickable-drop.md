# Thread-Safe Completion and Clickable Drop Area Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Keep the Windows GUI alive after background decoding and make the drop area open image/folder selection actions when clicked.

**Architecture:** Replace cross-thread GUI lambdas with typed Qt signals connected to explicit `MainWindow` slots, ensuring all widget work runs on the GUI thread. Give `DropLabel` a click signal and show a two-action `QMenu` from the main window.

**Tech Stack:** Python, PySide6, pytest, pytest-qt, PyInstaller.

---

### Task 1: Add regression tests

**Files:**
- Modify: `tests/test_window.py`

- [ ] Add a test that starts a real background decode, waits for `window.thread is None`, and asserts `window.isVisible()`.
- [ ] Install a temporary Qt message handler and assert no message contains `different thread` or `Timers cannot be started`.
- [ ] Add a test that clicks `window.drop_area`, waits for its menu, and verifies the actions `选择图片` and `选择文件夹`.
- [ ] Run `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_window.py -v` and verify the thread-safety test fails against the current lambda connection.

### Task 2: Make GUI updates main-thread safe

**Files:**
- Modify: `src/duck_decoder/window.py`

- [ ] Import `Slot` and add `@Slot(int, object)` `_on_task_updated`.
- [ ] Connect `worker.task_updated` directly to `_on_task_updated`; the slot calls `refresh_table()`.
- [ ] Decorate `_update_progress` and `_worker_finished` as slots.
- [ ] Remove all signal-to-GUI lambdas from worker wiring.
- [ ] Run the window tests and verify the decode completes without Qt cross-thread warnings and the window remains visible.

### Task 3: Add clickable drop actions

**Files:**
- Modify: `src/duck_decoder/window.py`
- Modify: `tests/test_window.py`

- [ ] Add `clicked = Signal()` to `DropLabel` and emit it for a left-button `mouseReleaseEvent`.
- [ ] Add a `QMenu` owned by `MainWindow`, with `选择图片` and `选择文件夹` actions connected to the existing methods.
- [ ] Connect `drop_area.clicked` to a slot that opens the menu beneath the drop area.
- [ ] Run `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest tests/test_window.py -v`.

### Task 4: Full verification and rebuild handoff

**Files:**
- Modify: `README.md`

- [ ] Document that the drop area supports both drag-and-drop and click selection.
- [ ] Run `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q`.
- [ ] Run `git diff --check`.
- [ ] Commit the fix.
- [ ] Create a clean source ZIP excluding `.git`, `.venv`, build outputs, caches, and egg metadata.
- [ ] Instruct the user to rebuild on Windows with `powershell -ExecutionPolicy Bypass -File scripts\build-windows.ps1`.
