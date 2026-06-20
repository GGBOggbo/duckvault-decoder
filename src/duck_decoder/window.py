from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QDesktopServices, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .discovery import discover_inputs
from .models import DecodeTask, TaskStatus
from .worker import DecodeWorker


STATUS_COLORS = {
    TaskStatus.WAITING: QColor("#718096"),
    TaskStatus.RUNNING: QColor("#2563a6"),
    TaskStatus.SUCCESS: QColor("#16814a"),
    TaskStatus.PASSWORD_REQUIRED: QColor("#ad6500"),
    TaskStatus.WRONG_PASSWORD: QColor("#ad6500"),
    TaskStatus.FAILED: QColor("#b43c3c"),
}


class DropLabel(QLabel):
    paths_dropped = Signal(list)
    clicked = Signal()

    def __init__(self):
        super().__init__("＋\n拖入鸭鸭 PNG 或整个文件夹\n也可以使用下面的按钮添加")
        self.setAcceptDrops(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(130)
        self.setObjectName("dropArea")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.paths_dropped.emit(
            [Path(url.toLocalFile()) for url in event.mimeData().urls()]
        )
        event.acceptProposedAction()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("鸭鸭图批量解码器")
        self.resize(940, 650)
        self.setMinimumSize(760, 520)
        self.tasks: list[DecodeTask] = []
        self.thread: QThread | None = None
        self.worker: DecodeWorker | None = None

        title = QLabel("鸭鸭图批量解码器")
        title.setObjectName("title")
        subtitle = QLabel("离线恢复图片、视频和文本 · 不上传文件")
        subtitle.setObjectName("subtitle")

        self.drop_area = DropLabel()
        self.drop_area.paths_dropped.connect(self.add_paths)
        self.drop_area.clicked.connect(self.show_drop_menu)
        self.drop_menu = QMenu(self)
        self.drop_menu.setObjectName("dropMenu")
        self.drop_menu.addAction("选择图片", self.choose_files)
        self.drop_menu.addAction("选择文件夹", self.choose_folder)
        self.password = QLineEdit()
        self.password.setPlaceholderText("统一密码（没有密码可留空）")
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.show_password = QPushButton("显示")
        self.show_password.clicked.connect(self.toggle_password)
        self.start_button = QPushButton("开始解码")
        self.start_button.setObjectName("primaryButton")
        self.start_button.setEnabled(False)
        self.start_button.clicked.connect(self.start_decode)
        self.ignored_label = QLabel("")
        self.ignored_label.setObjectName("muted")
        self.open_all_button = QPushButton("打开全部结果")
        self.open_all_button.setEnabled(False)
        self.open_all_button.clicked.connect(self.open_all_results)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(True)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["状态", "文件", "原始位置", "恢复结果", "操作"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(42)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)

        add_files = QPushButton("选择图片")
        add_files.clicked.connect(self.choose_files)
        add_folder = QPushButton("选择文件夹")
        add_folder.clicked.connect(self.choose_folder)
        clear_tasks = QPushButton("清空列表")
        clear_tasks.clicked.connect(self.clear_tasks)

        file_buttons = QHBoxLayout()
        file_buttons.addWidget(add_files)
        file_buttons.addWidget(add_folder)
        file_buttons.addWidget(clear_tasks)
        file_buttons.addStretch()

        password_row = QHBoxLayout()
        password_row.addWidget(self.password, 1)
        password_row.addWidget(self.show_password)
        password_row.addWidget(self.start_button)

        footer = QHBoxLayout()
        footer.addWidget(self.ignored_label)
        footer.addStretch()
        footer.addWidget(self.open_all_button)

        layout = QVBoxLayout()
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(self.drop_area)
        layout.addLayout(file_buttons)
        layout.addLayout(password_row)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.progress)
        layout.addLayout(footer)
        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)
        self._apply_style()

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow, QWidget { background: #f2f5f9; color: #26364d; }
            QLabel#title { font-size: 22px; font-weight: 700; color: #203451; }
            QLabel#subtitle, QLabel#muted { color: #718096; }
            QLabel#dropArea {
                border: 2px dashed #8ea2c1;
                border-radius: 10px;
                background: #f9fbff;
                color: #405a80;
                font-size: 15px;
                padding: 12px;
            }
            QLineEdit {
                background: white; border: 1px solid #c9d3e1; border-radius: 6px;
                padding: 8px 10px;
            }
            QPushButton {
                background: white; border: 1px solid #b8c5d8; border-radius: 6px;
                padding: 8px 14px; color: #304b70;
            }
            QPushButton:hover { background: #edf3fb; }
            QPushButton:disabled { color: #9ba8b8; background: #eef1f5; }
            QPushButton#primaryButton {
                background: #316db4; color: white; border-color: #316db4;
                font-weight: 600; padding-left: 24px; padding-right: 24px;
            }
            QPushButton#primaryButton:hover { background: #285e9d; }
            QTableWidget {
                background: white; alternate-background-color: #f8fafc;
                border: 1px solid #d7dfeb; border-radius: 7px;
                gridline-color: #e8edf4;
            }
            QHeaderView::section {
                background: #e8eef6; color: #41536d; padding: 8px;
                border: 0; border-right: 1px solid #d7dfeb; font-weight: 600;
            }
            QProgressBar {
                border: 0; border-radius: 5px; background: #dfe6ef;
                height: 10px; text-align: center;
            }
            QProgressBar::chunk { background: #3671be; border-radius: 5px; }
            """
        )

    def toggle_password(self) -> None:
        hidden = self.password.echoMode() == QLineEdit.EchoMode.Password
        self.password.setEchoMode(
            QLineEdit.EchoMode.Normal if hidden else QLineEdit.EchoMode.Password
        )
        self.show_password.setText("隐藏" if hidden else "显示")

    def choose_files(self) -> None:
        names, _ = QFileDialog.getOpenFileNames(
            self,
            "选择鸭鸭 PNG",
            "",
            "PNG 图片 (*.png)",
        )
        self.add_paths([Path(name) for name in names])

    def choose_folder(self) -> None:
        name = QFileDialog.getExistingDirectory(self, "选择包含鸭鸭图的文件夹")
        if name:
            self.add_paths([Path(name)])

    @Slot()
    def show_drop_menu(self) -> None:
        position = self.drop_area.mapToGlobal(self.drop_area.rect().bottomLeft())
        self.drop_menu.popup(position)

    def add_paths(self, paths) -> None:
        discovery = discover_inputs(paths)
        existing = {str(task.source).casefold() for task in self.tasks}
        for source in discovery.paths:
            if str(source).casefold() not in existing:
                self.tasks.append(DecodeTask(source))
                existing.add(str(source).casefold())
        self.ignored_label.setText(
            f"已忽略 {discovery.ignored} 个非 PNG 文件" if discovery.ignored else ""
        )
        self.refresh_table()
        self.start_button.setEnabled(bool(self.tasks) and self.thread is None)

    def clear_tasks(self) -> None:
        if self.thread is not None:
            return
        self.tasks.clear()
        self.progress.setValue(0)
        self.ignored_label.clear()
        self.refresh_table()
        self.start_button.setEnabled(False)

    def refresh_table(self) -> None:
        self.table.setRowCount(len(self.tasks))
        for row, task in enumerate(self.tasks):
            status_item = QTableWidgetItem(task.message)
            status_item.setForeground(STATUS_COLORS[task.status])
            status_font = QFont()
            status_font.setBold(True)
            status_item.setFont(status_font)
            self.table.setItem(row, 0, status_item)
            self.table.setItem(row, 1, QTableWidgetItem(task.source.name))
            self.table.setItem(row, 2, QTableWidgetItem(str(task.source.parent)))
            self.table.setItem(row, 3, QTableWidgetItem(str(task.output or "")))
            if task.output:
                button = QPushButton("打开位置")
                button.clicked.connect(
                    lambda checked=False, folder=task.output.parent: self.open_folder(
                        folder
                    )
                )
                self.table.setCellWidget(row, 4, button)
            elif task.status in {
                TaskStatus.PASSWORD_REQUIRED,
                TaskStatus.WRONG_PASSWORD,
            }:
                button = QPushButton("输入密码重试")
                button.clicked.connect(
                    lambda checked=False, index=row: self.retry_task(index)
                )
                self.table.setCellWidget(row, 4, button)
        self.open_all_button.setEnabled(any(task.output for task in self.tasks))

    def start_decode(self) -> None:
        pending = [task for task in self.tasks if task.status is not TaskStatus.SUCCESS]
        self._launch_worker(pending, self.password.text())

    def retry_task(self, index: int) -> None:
        password, accepted = QInputDialog.getText(
            self,
            "重试解码",
            "请输入此文件的密码",
            QLineEdit.EchoMode.Password,
        )
        if accepted:
            self._launch_worker([self.tasks[index]], password)

    def _launch_worker(self, tasks: list[DecodeTask], password: str) -> None:
        if not tasks or self.thread is not None:
            return
        self.start_button.setEnabled(False)
        self.progress.setValue(0)
        self.thread = QThread(self)
        self.worker = DecodeWorker(tasks, password)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.task_updated.connect(self._on_task_updated)
        self.worker.progress.connect(self._update_progress)
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self._worker_finished)
        self.thread.start()

    @Slot(int, object)
    def _on_task_updated(self, _index: int, _task: DecodeTask) -> None:
        self.refresh_table()

    @Slot(int, int)
    def _update_progress(self, current: int, total: int) -> None:
        self.progress.setValue(round(current * 100 / max(1, total)))

    @Slot()
    def _worker_finished(self) -> None:
        if self.thread is not None:
            self.thread.deleteLater()
        self.thread = None
        self.worker = None
        self.start_button.setEnabled(bool(self.tasks))
        self.refresh_table()

    def open_folder(self, folder: Path) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def open_all_results(self) -> None:
        folders = sorted({task.output.parent for task in self.tasks if task.output})
        for folder in folders:
            self.open_folder(folder)

    def closeEvent(self, event) -> None:
        if self.worker is not None:
            self.worker.cancel()
        if self.thread is not None:
            self.thread.quit()
            self.thread.wait(3000)
        event.accept()
