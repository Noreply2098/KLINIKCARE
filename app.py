"""KlinikCare - aplikasi desktop (PySide6). Jalankan:  python app.py"""
import sys

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

import config
from components.theme import QSS
from database.connection import connect
from database.seed import init_database
from modules.login import LoginWindow
from modules.main_window import MainWindow


class Controller:
    """Mengatur alur login -> jendela utama -> logout."""

    def __init__(self, conn):
        self.conn, self.login, self.main = conn, None, None

    def show_login(self):
        self.login = LoginWindow(self.conn, self.on_login)
        self.login.show()

    def on_login(self, actor):
        self.login.close()
        self.main = MainWindow(self.conn, actor, on_logout=self.show_login)
        self.main.show()


def create_app():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(config.APP_NAME)
    app.setStyleSheet(QSS)
    f = QFont("Inter", 10)
    f.setStyleHint(QFont.SansSerif)
    app.setFont(f)
    return app


def main():
    app = create_app()
    init_database(config.get_db_path()).close()   # migrasi + data demo hanya jika database masih kosong
    conn = connect()
    ctl = Controller(conn)
    ctl.show_login()
    code = app.exec()
    conn.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
