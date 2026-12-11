"""Jendela login."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

import config
from components import icons, widgets as W
from core.errors import AppError
from services import auth_service


class LoginWindow(QWidget):
    def __init__(self, conn, on_success):
        super().__init__()
        self.conn, self.on_success = conn, on_success
        self.setWindowTitle(f"Masuk - {config.APP_NAME}")
        self.setObjectName("content")
        self.resize(900, 640)
        outer = QVBoxLayout(self)
        outer.setAlignment(Qt.AlignCenter)
        card = QFrame()
        card.setObjectName("loginCard")
        card.setFixedWidth(420)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(34, 32, 34, 28)
        lay.setSpacing(10)
        logo = QFrame()
        logo.setFixedSize(60, 60)
        logo.setStyleSheet(f"background:{config.COLORS['primary']}; border-radius:16px;")
        ll = QHBoxLayout(logo)
        ll.setContentsMargins(0, 0, 0, 0)
        ic = QLabel()
        ic.setPixmap(icons.pixmap("heart-pulse", "#FFFFFF", 32))
        ic.setAlignment(Qt.AlignCenter)
        ll.addWidget(ic)
        lay.addWidget(logo, 0, Qt.AlignHCenter)
        title = QLabel(config.APP_NAME)
        title.setObjectName("pageTitle")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 28px;")
        sub = QLabel(config.APP_TAGLINE)
        sub.setObjectName("pageSub")
        sub.setAlignment(Qt.AlignCenter)
        lay.addWidget(title)
        lay.addWidget(sub)
        lay.addSpacing(14)
        lay.addWidget(W.muted("Username"))
        self.username = QLineEdit()
        self.username.setPlaceholderText("mis. admin")
        lay.addWidget(self.username)
        lay.addWidget(W.muted("Password"))
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("Masukkan password")
        lay.addWidget(self.password)
        self.error = QLabel("")
        self.error.setObjectName("error")
        self.error.setWordWrap(True)
        self.error.hide()
        lay.addWidget(self.error)
        self.btn = W.button("Masuk", "primary")
        self.btn.setMinimumHeight(40)
        lay.addWidget(self.btn)
        hint = W.muted("Prototipe akademik. Akun demo tersedia di README.")
        hint.setAlignment(Qt.AlignCenter)
        lay.addWidget(hint)
        outer.addWidget(card)
        self.btn.clicked.connect(self.submit)
        self.username.returnPressed.connect(self.password.setFocus)
        self.password.returnPressed.connect(self.submit)

    def submit(self):
        try:
            actor = auth_service.login(self.conn, self.username.text(), self.password.text())
        except AppError as exc:
            self.error.setText(str(exc))
            self.error.show()
            self.password.clear()
            return
        self.password.clear()
        self.error.hide()
        self.on_success(actor)
