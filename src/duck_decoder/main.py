import sys

from PySide6.QtWidgets import QApplication

from .window import MainWindow


def main() -> int:
    application = QApplication(sys.argv)
    application.setApplicationName("鸭鸭图批量解码器")
    application.setOrganizationName("Duck Decoder")
    window = MainWindow()
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
