"""Tema Modern Healthcare Dashboard (QSS)."""
import config

C = config.COLORS
_UP = (config.ASSETS_DIR / "ui" / "chevron-up.svg").as_posix()
_DOWN = (config.ASSETS_DIR / "ui" / "chevron-down.svg").as_posix()

QSS = f"""
* {{ font-family: "Inter", "Segoe UI", "Roboto", "Helvetica Neue", Arial, sans-serif; font-size: 13px; color: {C['navy']}; }}
QMainWindow, QDialog, QWidget#content, QWidget#page {{ background: {C['background']}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QToolTip {{ background: {C['navy']}; color: white; border: none; padding: 4px 8px; }}

/* Sidebar */
QWidget#sidebar {{ background: {C['navy']}; }}
QWidget#sidebar QLabel {{ color: #CBD5E1; background: transparent; }}
QLabel#brandTitle {{ color: #FFFFFF; font-size: 17px; font-weight: 700; }}
QLabel#brandSub {{ color: #94A3B8; font-size: 11px; }}
QFrame#userCard {{ background: #1E293B; border-radius: 10px; }}
QLabel#userName {{ color: #FFFFFF; font-weight: 600; }}
QLabel#userRole {{ color: #93C5FD; font-size: 11px; }}
QPushButton#navBtn {{ text-align: left; padding: 10px 14px; border: none; border-radius: 8px; color: #CBD5E1;
    background: transparent; font-weight: 500; }}
QPushButton#navBtn:hover {{ background: #1E293B; }}
QPushButton#navBtn:checked {{ background: {C['primary']}; color: #FFFFFF; font-weight: 600; }}
QPushButton#logoutBtn {{ background: transparent; border: 1px solid #334155; color: #CBD5E1; }}
QPushButton#logoutBtn:hover {{ background: #1E293B; color: #FFFFFF; }}

/* Header halaman */
QLabel#pageTitle {{ font-size: 22px; font-weight: 700; color: {C['navy']}; }}
QLabel#pageSub {{ color: #64748B; font-size: 12px; }}
QLabel#sectionTitle {{ font-size: 15px; font-weight: 600; color: {C['navy']}; padding-top: 6px; }}
QLabel#muted {{ color: #64748B; font-size: 12px; }}
QFrame#iconBox {{ background: #DBEAFE; border-radius: 12px; }}

/* Kartu */
QFrame#card {{ background: {C['surface']}; border: 1px solid #E2E8F0; border-radius: 14px; }}
QLabel#statLabel {{ color: #64748B; font-size: 11px; font-weight: 600; }}
QLabel#statValue {{ font-size: 22px; font-weight: 700; }}
QLabel#statHint {{ color: #64748B; font-size: 11px; }}

/* Tombol */
QPushButton {{ background: {C['surface']}; border: 1px solid #CBD5E1; border-radius: 8px; padding: 8px 16px; font-weight: 600; }}
QPushButton:hover {{ background: #F8FAFC; border-color: #94A3B8; }}
QPushButton:disabled {{ color: #94A3B8; background: #F1F5F9; border-color: #E2E8F0; }}
QPushButton[variant="primary"] {{ background: {C['primary']}; color: #FFFFFF; border: 1px solid {C['primary']}; }}
QPushButton[variant="primary"]:hover {{ background: #1D4ED8; }}
QPushButton[variant="primary"]:disabled {{ background: #93C5FD; border-color: #93C5FD; color: #FFFFFF; }}
QPushButton[variant="danger"] {{ background: {C['surface']}; color: {C['danger']}; border: 1px solid #FCA5A5; }}
QPushButton[variant="danger"]:hover {{ background: #FEF2F2; }}
QPushButton[variant="success"] {{ background: {C['success']}; color: #FFFFFF; border: 1px solid {C['success']}; }}

/* Input */
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {{
    background: {C['surface']}; border: 1px solid #CBD5E1; border-radius: 8px; padding: 6px 10px; min-height: 20px;
    selection-background-color: #BFDBFE; selection-color: {C['navy']}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus, QComboBox:focus {{
    border: 1px solid {C['primary']}; }}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{ background: #F1F5F9; color: #94A3B8; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 26px; subcontrol-origin: padding; subcontrol-position: center right; }}
QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url({_DOWN}); width: 12px; height: 12px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right; width: 22px; border: none; background: transparent; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right; width: 22px; border: none; background: transparent; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({_UP}); width: 10px; height: 10px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({_DOWN}); width: 10px; height: 10px; }}
QComboBox QAbstractItemView {{ background: #FFFFFF; border: 1px solid #CBD5E1; selection-background-color: #DBEAFE;
    selection-color: {C['navy']}; outline: none; }}
QCheckBox, QRadioButton {{ spacing: 8px; }}

/* Tabel */
QTableWidget {{ background: {C['surface']}; border: 1px solid #E2E8F0; border-radius: 10px; gridline-color: #F1F5F9;
    alternate-background-color: #F8FAFC; selection-background-color: #DBEAFE; selection-color: {C['navy']}; }}
QTableWidget::item {{ padding: 4px 8px; border: none; }}
QHeaderView::section {{ background: #F1F5F9; color: #475569; font-weight: 600; border: none;
    border-bottom: 1px solid #E2E8F0; padding: 9px 8px; }}
QTableCornerButton::section {{ background: #F1F5F9; border: none; }}

/* Tab */
QTabWidget::pane {{ border: none; top: -1px; }}
QTabBar::tab {{ padding: 9px 18px; font-weight: 600; color: #64748B; border: none; border-bottom: 2px solid transparent;
    background: transparent; margin-right: 4px; }}
QTabBar::tab:selected {{ color: {C['primary']}; border-bottom: 2px solid {C['primary']}; }}
QTabBar::tab:hover {{ color: {C['navy']}; }}

QGroupBox {{ background: {C['surface']}; border: 1px solid #E2E8F0; border-radius: 12px; margin-top: 14px; padding: 14px 12px 12px 12px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 6px; font-weight: 600; background: {C['background']}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #CBD5E1; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: #CBD5E1; border-radius: 5px; min-width: 30px; }}
QMessageBox {{ background: {C['surface']}; }}
QLabel#error {{ color: {C['danger']}; background: #FEE2E2; border-radius: 8px; padding: 8px 12px; }}
QLabel#toast {{ background: {C['navy']}; color: #FFFFFF; border-radius: 10px; padding: 12px 18px; font-weight: 600; }}
QFrame#loginCard {{ background: {C['surface']}; border: 1px solid #E2E8F0; border-radius: 16px; }}
"""

TONES = {  # tone -> (teks, latar)
    "success": ("#15803D", "#DCFCE7"), "warning": ("#B45309", "#FEF3C7"), "danger": ("#B91C1C", "#FEE2E2"),
    "primary": ("#1D4ED8", "#DBEAFE"), "muted": ("#475569", "#E2E8F0"),
}
TONE_BORDER = {"primary": C["primary"], "success": C["success"], "warning": C["warning"], "danger": C["danger"],
               "navy": C["navy"]}
VISIT_TONES = {"waiting": "warning", "in_progress": "primary", "examined": "primary", "completed": "success", "cancelled": "danger"}
INVOICE_TONES = {"unpaid": "danger", "partial": "warning", "paid": "success"}
RX_TONES = {"pending": "warning", "partially_dispensed": "primary", "dispensed": "success"}
