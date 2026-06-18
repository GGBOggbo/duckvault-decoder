from __future__ import annotations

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
