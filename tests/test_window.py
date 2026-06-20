from PySide6.QtCore import Qt, qInstallMessageHandler
from PySide6.QtWidgets import QLineEdit, QMenu

from duck_decoder.models import DecodeTask, TaskStatus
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
    assert window.password.echoMode() == QLineEdit.EchoMode.Password
    qtbot.mouseClick(window.show_password, Qt.MouseButton.LeftButton)
    assert window.password.echoMode() == QLineEdit.EchoMode.Normal


def test_start_button_is_disabled_without_tasks(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    assert not window.start_button.isEnabled()


def test_open_all_results_is_enabled_after_a_task_has_output(qtbot, tmp_path):
    source = tmp_path / "duck.png"
    output = tmp_path / "解码结果" / "duck_recovered.png"
    window = MainWindow()
    qtbot.addWidget(window)
    window.tasks = [DecodeTask(source, TaskStatus.SUCCESS, output, "解码成功")]
    window.refresh_table()
    assert window.open_all_button.isEnabled()


def test_non_png_files_are_reported_as_ignored(qtbot, tmp_path):
    window = MainWindow()
    qtbot.addWidget(window)
    (tmp_path / "photo.jpg").touch()
    window.add_paths([tmp_path])
    assert window.ignored_label.text() == "已忽略 1 个非 PNG 文件"


def test_background_decode_keeps_window_visible_without_cross_thread_warnings(
    qtbot, tmp_path
):
    messages = []

    def handler(_message_type, _context, message):
        messages.append(message)

    previous = qInstallMessageHandler(handler)
    try:
        window = MainWindow()
        qtbot.addWidget(window)
        window.show()
        source = make_duck_png(tmp_path / "duck.png", b"hello", "txt", 2)
        window.add_paths([source])
        window.start_decode()
        qtbot.waitUntil(lambda: window.thread is None, timeout=5000)
        assert window.isVisible()
        assert not any(
            "different thread" in message
            or "Timers cannot be started" in message
            or "Cannot filter events" in message
            for message in messages
        )
    finally:
        qInstallMessageHandler(previous)


def test_clicking_drop_area_opens_image_and_folder_actions(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.show()
    qtbot.mouseClick(window.drop_area, Qt.MouseButton.LeftButton)
    menu = window.findChild(QMenu, "dropMenu")
    assert menu is not None
    assert menu.isVisible()
    assert [action.text() for action in menu.actions()] == ["选择图片", "选择文件夹"]
    menu.close()
