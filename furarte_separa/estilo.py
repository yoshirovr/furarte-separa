"""Visual Windows XP (Luna) com as cores da FurArte.

Almofadas da pata viram as cores de destaque: verde = tocar, lilás = fila, amarelo = aviso, rosa = tom.
"""
from __future__ import annotations

from .caminhos import WINDOWS


def fonte_ui() -> str:
    return "Tahoma" if WINDOWS else "DejaVu Sans"

QSS = """
* { font-family: "%(fonte)s"; font-size: 10pt; color: #1b1b1b; }
QMainWindow, QDialog { background: #ECE9D8; }
QToolTip { background: #FFFFE1; color: black; border: 1px solid #767676; padding: 3px; }

/* ---------- botões XP ---------- */
QPushButton, QToolButton {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #FFFFFF, stop:0.85 #ECEBE6, stop:1 #D6D0C5);
    border: 1px solid #003C74; border-radius: 4px; padding: 5px 12px; min-height: 18px;
}
QToolButton { padding: 4px 6px; }
QPushButton:hover, QToolButton:hover { border: 2px solid #F8B33A; padding: 4px 11px; }
QToolButton:hover { padding: 3px 5px; }
QPushButton:pressed, QToolButton:pressed, QToolButton:checked {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #E3E2DA, stop:1 #F2F1EB);
}
QPushButton:disabled, QToolButton:disabled { color: #A0A0A0; border-color: #C9C7BA; background: #F4F3EE; }
QPushButton:default { border: 2px solid #3C7FB1; padding: 4px 11px; }

/* botão "Iniciar" verde do XP: tocar / começar / adicionar */
QPushButton[tipo="verde"] {
    color: white; font-weight: bold; font-style: italic; font-size: 12pt;
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #6FCB62, stop:0.12 #3FA33A, stop:0.85 #2F8A2E, stop:1 #236B22);
    border: 1px solid #1B5B1A; border-radius: 9px; padding: 7px 18px;
}
QPushButton[tipo="verde"]:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #86DA78, stop:0.12 #4DB646, stop:0.85 #36A034, stop:1 #287A26);
    border: 2px solid #F8B33A; padding: 6px 17px; }
QPushButton[tipo="verde"]:disabled { color: #E6E6E6; background: #9DBB9B; border-color: #84A383; }
QPushButton[tipo="panico"] {
    color: white; font-weight: bold; font-size: 11pt;
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #F27C6C, stop:0.15 #D8412F, stop:1 #A52A1C);
    border: 1px solid #6E1A10; border-radius: 6px; padding: 6px 12px;
}
QPushButton[tipo="panico"]:checked { background: #7A1E14; border: 2px solid #FFD54A; }
QPushButton[tipo="tom"] {
    color: white; font-weight: bold; font-size: 12pt; min-width: 26px; padding: 2px 6px;
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #F1A9E6, stop:0.2 #D777C8, stop:1 #A84E9A);
    border: 1px solid #6E2D64; border-radius: 6px;
}
QPushButton[tipo="tom"]:hover { border: 2px solid #F8B33A; padding: 1px 5px; }
QPushButton[tipo="voz"]:checked {
    color: white;
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #F1A9E6, stop:0.2 #D777C8, stop:1 #A84E9A);
    border: 2px solid #6E2D64;
}

/* ---------- abas ---------- */
QTabWidget::pane { border: 1px solid #919B9C; background: #FCFCFE; top: -1px; }
QTabBar::tab {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #FFFFFF, stop:1 #ECEBE6);
    border: 1px solid #919B9C; border-bottom: none; border-top-left-radius: 4px; border-top-right-radius: 4px;
    padding: 6px 16px; margin-right: 1px; font-weight: bold;
}
QTabBar::tab:selected { background: #FCFCFE; border-top: 3px solid #FFC83C; padding-top: 4px; }
QTabBar::tab:hover:!selected { border-top: 3px solid #F8B33A; padding-top: 4px; }

/* ---------- painel de tarefas XP (lado direito) ---------- */
QFrame#painel { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #7BA2E7, stop:1 #6375D6); border: none; }
QFrame#caixa { background: #D6DFF7; border: 1px solid #FFFFFF; border-top: none;
    border-bottom-left-radius: 3px; border-bottom-right-radius: 3px; }
QLabel#titulo_caixa {
    color: #215DC6; font-weight: bold; font-size: 10.5pt; padding: 5px 10px;
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #FFFFFF, stop:1 #C6D3F7);
    border-top-left-radius: 6px; border-top-right-radius: 6px;
}
QLabel#titulo_caixa[tipo="fila"] { color: #4B3FA8;
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #FFFFFF, stop:1 #C9CBF5); }
QLabel#cantor { color: #D2642F; font-size: 17pt; font-weight: bold; font-style: italic; }
QLabel#musica_atual { color: #10307A; font-weight: bold; }
QLabel#previa { background: black; border: 2px solid #0A246A; }
QLabel#tom_valor { color: #8E3A80; font-weight: bold; font-size: 12pt; min-width: 70px; qproperty-alignment: AlignCenter; }

/* ---------- listas ---------- */
QListWidget, QTableWidget, QTreeWidget {
    background: white; border: 1px solid #7F9DB9; selection-background-color: #316AC5; selection-color: white;
    alternate-background-color: #F3F6FD; outline: none;
}
QListWidget::item:selected { background: #316AC5; color: white; }
QListWidget::item:hover:!selected { background: #E8EEFB; }
QListWidget#fila { background: #F7F7FF; }
QListWidget#fila::item { border-bottom: 1px solid #D5D8F0; }
QListWidget#fila::item:selected { background: #C9CBF5; color: black; }
QHeaderView::section {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #FFFFFF, stop:1 #EBEADB);
    border: none; border-right: 1px solid #D0CFC0; border-bottom: 3px solid #E2DECD; padding: 4px; font-weight: bold;
}

/* ---------- campos ---------- */
QPlainTextEdit, QTextEdit { background: white; color: black; border: 1px solid #7F9DB9; selection-background-color: #316AC5; }
QTableView::indicator { border: 1px solid #7F9DB9; background: white; width: 12px; height: 12px; border-radius: 2px; }
QTableView::indicator:checked { image: url("%(marcado)s"); }
QTableView::indicator:disabled { background: #EEE; border-color: #BBB; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: white; border: 1px solid #7F9DB9; padding: 4px 6px; border-radius: 0px; min-height: 18px;
    selection-background-color: #316AC5;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border: 1px solid #F8B33A; }
QComboBox::drop-down { width: 18px; border: none;
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #C1D3FB, stop:1 #91B0F0); }
QComboBox QAbstractItemView { background: white; selection-background-color: #316AC5; }
QCheckBox { spacing: 6px; }

/* ---------- barra de progresso XP (bloquinhos verdes) ---------- */
QProgressBar { border: 1px solid #7F9DB9; background: white; height: 14px; text-align: center; border-radius: 2px; font-size: 8pt; }
QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #8DE58F, stop:0.5 #2DC33B, stop:1 #1F9A2C);
    width: 7px; margin: 1px; }
QSlider::groove:horizontal { height: 4px; background: #B8C8E6; border: 1px solid #7F9DB9; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #316AC5; border-radius: 2px; }
QSlider::handle:horizontal { width: 11px; margin: -7px 0; border-radius: 3px; border: 1px solid #1C5180;
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #FFFFFF, stop:1 #CBDAF0); }

/* ---------- barras de rolagem XP ---------- */
QScrollBar:vertical { background: #F4F3EE; width: 16px; margin: 16px 0; }
QScrollBar::handle:vertical { min-height: 24px; border: 1px solid #8CA6E6; border-radius: 3px;
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #C9D8FC, stop:1 #B0C7F8); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 16px; border: 1px solid #8CA6E6;
    background: #C9D8FC; border-radius: 3px; subcontrol-origin: margin; }
QScrollBar::add-line:vertical { subcontrol-position: bottom; }
QScrollBar::sub-line:vertical { subcontrol-position: top; }
QScrollBar:horizontal { background: #F4F3EE; height: 16px; margin: 0 16px; }
QScrollBar::handle:horizontal { min-width: 24px; border: 1px solid #8CA6E6; border-radius: 3px; background: #C1D3FB; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 16px; border: 1px solid #8CA6E6;
    background: #C9D8FC; border-radius: 3px; subcontrol-origin: margin; }
QScrollBar::add-line:horizontal { subcontrol-position: right; }
QScrollBar::sub-line:horizontal { subcontrol-position: left; }

/* ---------- avisos (balão amarelo do XP) ---------- */
QFrame#balao { background: #FFFFE1; border: 1px solid #A0A0A0; border-radius: 6px; }
QLabel#aviso { background: #FFF6BF; border: 1px solid #E0C34A; border-radius: 4px; padding: 4px 8px; color: #5A4A00; }
QStatusBar { background: #ECE9D8; border-top: 1px solid #C9C7BA; }
QStatusBar QLabel { color: #444; }
QMenu { background: white; border: 1px solid #ACA899; }
QMenu::item { padding: 4px 22px; }
QMenu::item:selected { background: #316AC5; color: white; }
QGroupBox { border: 1px solid #D0D0BF; border-radius: 4px; margin-top: 14px; padding-top: 6px; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 3px; color: #0046D5; font-weight: bold; }
"""


def folha() -> str:
    from .caminhos import recurso
    return QSS % {"fonte": fonte_ui(), "marcado": str(recurso("marcado.png")).replace("\\", "/")}
