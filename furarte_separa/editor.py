"""Editor do karaokê: prévia ao vivo, linha do tempo com a onda da voz, modo toque, letra, visual e exportação."""
from __future__ import annotations

import json
import logging
import subprocess
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QIcon, QKeySequence, QPainter, QPainterPath, QPen,
                           QShortcut)
from PySide6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFontComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit,
                               QProgressBar, QPushButton, QRadioButton, QScrollArea, QSizePolicy, QSlider,
                               QSpinBox, QSplitter, QTabWidget, QVBoxLayout, QWidget)

from . import caminhos, edicao, karaoke, render, youtube
from .ia import Cancelado
from .projeto import Linha, Projeto, linhas_de_dados, linhas_para_dados
from .textos import t
from .tocador import Tocador

log = logging.getLogger(__name__)

COR_LINHA = (QColor("#E9D9FF"), QColor("#D9E8FF"))
COR_SIL = QColor("#8E5AD8")
COR_SIL_SEL = QColor("#FF9F1C")
COR_BACK = QColor("#3FA7D6")
COR_INATIVA = QColor("#B9B9B9")


def _mmss(s: float, dec: bool = True) -> str:
    s = max(0.0, s)
    m = int(s // 60)
    return f"{m}:{s - m * 60:05.2f}" if dec else f"{m}:{int(s - m * 60):02d}"


class _Sinais(QObject):
    carregou = Signal(object, object)       # faixas, envelopes
    prog = Signal(str, float)
    fim = Signal(str, str)                  # tarefa, erro


# =====================================================================================================
class Previa(QWidget):
    """O vídeo como vai ficar, desenhado na hora."""

    def __init__(self, editor: "Editor") -> None:
        super().__init__()
        self.ed = editor
        self.setMinimumSize(480, 270)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._des: render.Desenhista | None = None
        self._tam = (0, 0)
        self.sujo = True

    def _area(self) -> QRectF:
        w, h = self.width(), self.height()
        if w / h > 16 / 9:
            vw = h * 16 / 9
            return QRectF((w - vw) / 2, 0, vw, h)
        vh = w * 9 / 16
        return QRectF(0, (h - vh) / 2, w, vh)

    def paintEvent(self, ev) -> None:
        q = QPainter(self)
        q.fillRect(self.rect(), QColor("#000000"))
        r = self._area()
        tam = (int(r.width()), int(r.height()))
        if self._des is None or tam != self._tam:
            self._des = render.Desenhista(self.ed.p, *tam)
            self._tam = tam
            self.sujo = False
        elif self.sujo:
            self._des.atualizar()
            self.sujo = False
        q.translate(r.topLeft())
        q.setClipRect(QRectF(0, 0, r.width(), r.height()))
        self._des.desenhar(q, self.ed.posicao())
        q.end()

    def fundo_mudou(self) -> None:
        self._des = None
        self.update()


# =====================================================================================================
class LinhaDoTempo(QWidget):
    """Onda da voz + blocos das sílabas. Arrasta o meio = move; arrasta a borda = muda começo/fim.
    Shift + arrastar = move a linha inteira. Clique no vazio = vai pra esse ponto da música."""

    ALT_ONDA = 70
    Y_LEAD = 78
    ALT_BLOCO = 40
    Y_BACK = 126
    ALT_BACK = 30

    def __init__(self, editor: "Editor") -> None:
        super().__init__()
        self.ed = editor
        self.pps = 120.0                       # pixels por segundo
        self.setMinimumHeight(self.Y_BACK + self.ALT_BACK + 22)
        self.setMouseTracking(True)
        self.env_lead = None
        self.env_back = None
        self._arrasto = None
        self.setFocusPolicy(Qt.ClickFocus)

    def ajustar_largura(self) -> None:
        self.setFixedWidth(max(600, int(self.ed.duracao() * self.pps) + 40))

    def x(self, seg: float) -> float:
        return 20 + seg * self.pps

    def seg(self, x: float) -> float:
        return max(0.0, (x - 20) / self.pps)

    # ------------------------------------------------------------------ desenho
    def paintEvent(self, ev) -> None:
        q = QPainter(self)
        r = ev.rect()
        q.fillRect(r, QColor("#FCFCFE"))
        t0, t1 = self.seg(r.left() - 5), self.seg(r.right() + 5)
        # régua
        q.setPen(QColor("#9AA3B8"))
        f = QFont(self.font())
        f.setPointSizeF(7.5)
        q.setFont(f)
        passo = 1 if self.pps >= 60 else 5 if self.pps >= 15 else 15
        s = int(t0) - int(t0) % passo
        while s <= t1:
            x = self.x(s)
            q.drawLine(int(x), self.height() - 14, int(x), self.height() - 8)
            if s % (passo * (5 if passo == 1 else 2)) == 0:
                q.drawText(int(x) + 2, self.height() - 2, _mmss(s, False))
            s += passo
        # onda
        self._onda(q, self.env_back, QColor(63, 167, 214, 90), t0, t1)
        self._onda(q, self.env_lead, QColor(142, 90, 216, 150), t0, t1)
        # sílabas
        fs = QFont(self.font())
        fs.setPointSizeF(8.5)
        fs.setBold(True)
        q.setFont(fs)
        alterna = 0
        sel_l, sel_s = self.ed.sel
        for li, l in enumerate(self.ed.p.linhas):
            if not l.palavras:
                continue
            if l.voz == "lead":
                alterna += 1
            if l.fim < t0 - 1 or l.ini > t1 + 1:
                continue
            lead = l.voz == "lead"
            y = self.Y_LEAD if lead else self.Y_BACK
            h = self.ALT_BLOCO if lead else self.ALT_BACK
            fundo = QColor(COR_LINHA[alterna % 2]) if lead else QColor("#DDF1FA")
            if not l.ativa:
                fundo = QColor("#EEEEEE")
            q.setPen(Qt.NoPen)
            q.setBrush(fundo)
            q.drawRoundedRect(QRectF(self.x(l.ini) - 3, y - 3, (l.fim - l.ini) * self.pps + 6, h + 6), 5, 5)
            if li == sel_l:
                q.setPen(QPen(COR_SIL_SEL, 2))
                q.setBrush(Qt.NoBrush)
                q.drawRoundedRect(QRectF(self.x(l.ini) - 3, y - 3, (l.fim - l.ini) * self.pps + 6, h + 6), 5, 5)
            for si, sl in enumerate(l.silabas()):
                rr = QRectF(self.x(sl.ini), y, max(2.0, (sl.fim - sl.ini) * self.pps), h)
                cor = COR_SIL if lead else COR_BACK
                if not l.ativa:
                    cor = COR_INATIVA
                if li == sel_l and si == sel_s:
                    cor = COR_SIL_SEL
                q.setPen(QPen(cor.darker(140), 1))
                q.setBrush(cor)
                q.drawRoundedRect(rr, 3, 3)
                q.setPen(QColor("white"))
                q.drawText(rr.adjusted(2, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, sl.texto)
            # começo de palavra
            q.setPen(QPen(QColor(0, 0, 0, 70), 1))
            for p in l.palavras:
                x = self.x(p.ini)
                q.drawLine(QPointF(x, y - 2), QPointF(x, y + h + 2))
        # cursor
        x = self.x(self.ed.posicao())
        q.setPen(QPen(QColor("#E0262B"), 2))
        q.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        q.end()

    def _onda(self, q: QPainter, env, cor: QColor, t0: float, t1: float) -> None:
        if env is None:
            return
        passo = 0.01
        i0, i1 = max(0, int(t0 / passo)), min(len(env), int(t1 / passo) + 1)
        if i1 <= i0:
            return
        meio = self.ALT_ONDA / 2 + 2
        cam = QPainterPath()
        cam.moveTo(self.x(i0 * passo), meio)
        pular = max(1, int(1 / (self.pps * passo)))
        idx = range(i0, i1, pular)
        for i in idx:
            cam.lineTo(self.x(i * passo), meio - env[i] * self.ALT_ONDA / 2)
        for i in reversed(idx):
            cam.lineTo(self.x(i * passo), meio + env[i] * self.ALT_ONDA / 2)
        cam.closeSubpath()
        q.setPen(Qt.NoPen)
        q.setBrush(cor)
        q.drawPath(cam)

    # ------------------------------------------------------------------ mouse
    def _achar(self, pos) -> tuple[int, int, str] | None:
        """(linha, sílaba, 'ini'|'fim'|'meio') debaixo do mouse."""
        x, y = pos.x(), pos.y()
        for li, l in enumerate(self.ed.p.linhas):
            lead = l.voz == "lead"
            yy = self.Y_LEAD if lead else self.Y_BACK
            h = self.ALT_BLOCO if lead else self.ALT_BACK
            if not (yy - 3 <= y <= yy + h + 3) or not l.palavras:
                continue
            if not (self.x(l.ini) - 6 <= x <= self.x(l.fim) + 6):
                continue
            for si, s in enumerate(l.silabas()):
                x0, x1 = self.x(s.ini), self.x(s.fim)
                if x0 - 4 <= x <= x1 + 4:
                    if abs(x - x0) <= 4 and x1 - x0 > 10:
                        return li, si, "ini"
                    if abs(x - x1) <= 4:
                        return li, si, "fim"
                    if x0 <= x <= x1:
                        return li, si, "meio"
        return None

    def mouseMoveEvent(self, ev) -> None:
        if self._arrasto:
            self._mexer(ev)
            return
        a = self._achar(ev.position())
        self.setCursor(Qt.SizeHorCursor if a and a[2] != "meio" else Qt.OpenHandCursor if a else Qt.ArrowCursor)

    def mousePressEvent(self, ev) -> None:
        if ev.button() != Qt.LeftButton:
            return
        a = self._achar(ev.position())
        if not a:
            self.ed.ir(self.seg(ev.position().x()))
            return
        li, si, onde = a
        self.ed.selecionar(li, si)
        l = self.ed.p.linhas[li]
        s = l.silabas()[si]
        linha_toda = bool(ev.modifiers() & Qt.ShiftModifier)
        self._arrasto = {"li": li, "si": si, "onde": onde, "x": ev.position().x(), "ini": s.ini, "fim": s.fim,
                         "linha": linha_toda, "orig": [(x.ini, x.fim) for x in l.silabas()], "mexeu": False}

    def _mexer(self, ev) -> None:
        a = self._arrasto
        dt = (ev.position().x() - a["x"]) / self.pps
        if abs(ev.position().x() - a["x"]) > 2:
            a["mexeu"] = True
        l = self.ed.p.linhas[a["li"]]
        sil = l.silabas()
        if a["linha"]:
            dt = max(dt, -a["orig"][0][0])
            for s, (i0, f0) in zip(sil, a["orig"]):
                s.ini, s.fim = i0 + dt, f0 + dt
        else:
            s = sil[a["si"]]
            ant = sil[a["si"] - 1] if a["si"] > 0 else None
            prox = sil[a["si"] + 1] if a["si"] + 1 < len(sil) else None
            lo = ant.ini + 0.02 if ant else 0.0
            hi = prox.fim - 0.02 if prox else self.ed.duracao()
            if a["onde"] == "meio":
                d = a["fim"] - a["ini"]
                ni = min(max(a["ini"] + dt, lo), hi - d)
                s.ini, s.fim = ni, ni + d
            elif a["onde"] == "ini":
                s.ini = min(max(a["ini"] + dt, lo), s.fim - edicao.MIN_SIL)
            else:
                s.fim = max(min(a["fim"] + dt, hi), s.ini + edicao.MIN_SIL)
            # a vizinha encolhe pra não ficar por baixo
            if ant and ant.fim > s.ini:
                ant.fim = max(ant.ini + edicao.MIN_SIL, s.ini)
            if prox and prox.ini < s.fim:
                prox.ini = min(prox.fim - edicao.MIN_SIL, s.fim)
        self.ed.mudou(desfazer=False)

    def mouseReleaseEvent(self, ev) -> None:
        if self._arrasto:
            mexeu = self._arrasto["mexeu"]
            self._arrasto = None
            if mexeu:
                self.ed.mudou()

    def wheelEvent(self, ev) -> None:
        if ev.modifiers() & Qt.ControlModifier:
            c = self.seg(ev.position().x())
            fator = 1.25 if ev.angleDelta().y() > 0 else 0.8
            self.pps = min(600.0, max(8.0, self.pps * fator))
            self.ajustar_largura()
            barra = self.ed.rolagem.horizontalScrollBar()
            barra.setValue(int(self.x(c) - ev.position().x() + barra.value()))
            self.update()
            ev.accept()
        else:
            barra = self.ed.rolagem.horizontalScrollBar()
            barra.setValue(barra.value() - ev.angleDelta().y())
            ev.accept()


# =====================================================================================================
class BotaoCor(QPushButton):
    trocou = Signal(str)

    def __init__(self, cor: str) -> None:
        super().__init__()
        self.setFixedWidth(46)
        self.definir(cor)
        self.clicked.connect(self._escolher)

    def definir(self, cor: str) -> None:
        self.cor = cor
        self.setStyleSheet(f"QPushButton {{ background: {cor}; border: 1px solid #003C74; border-radius: 4px; }}")

    def _escolher(self) -> None:
        c = QColorDialog.getColor(QColor(self.cor), self)
        if c.isValid():
            self.definir(c.name())
            self.trocou.emit(c.name())


# =====================================================================================================
class Editor(QMainWindow):
    def __init__(self, projeto: Projeto, janela=None) -> None:
        super().__init__()
        self.p = projeto
        self.janela = janela
        self.setWindowTitle(f"{t('ed_titulo')} – {projeto.titulo}")
        self.setWindowIcon(QIcon(caminhos.recurso("icone.png")))
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.sel = (-1, -1)
        self.toc = Tocador(self)
        self.toc.mudou.connect(self._atualizar_play)
        self.s = _Sinais()
        self.s.carregou.connect(self._carregou)
        self.s.prog.connect(self._prog)
        self.s.fim.connect(self._fim_tarefa)
        self._desfazer: list[str] = []
        self._refazer: list[str] = []
        self._estado = self._foto()
        self._toque = None
        self._cancelar = False
        self._tarefa = ""
        self._salvar_timer = QTimer(self)
        self._salvar_timer.setSingleShot(True)
        self._salvar_timer.setInterval(1200)
        self._salvar_timer.timeout.connect(self.salvar)
        self._montar()
        self._quadro = QTimer(self)
        self._quadro.setInterval(33)
        self._quadro.timeout.connect(self._tique)
        self._quadro.start()
        self.resize(1320, 860)
        self._carregar_audio()

    # ------------------------------------------------------------------ montagem
    def _montar(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        raiz = QVBoxLayout(central)
        raiz.setContentsMargins(8, 8, 8, 8)
        div = QSplitter(Qt.Horizontal)
        esq = QWidget()
        ev = QVBoxLayout(esq)
        ev.setContentsMargins(0, 0, 0, 0)
        self.previa = Previa(self)
        ev.addWidget(self.previa, 1)
        ev.addLayout(self._transporte())
        self.lb_toque = QLabel(t("ed_toque_dica"))
        self.lb_toque.setObjectName("aviso")
        self.lb_toque.setWordWrap(True)
        self.lb_toque.hide()
        ev.addWidget(self.lb_toque)
        div.addWidget(esq)
        self.abas = QTabWidget()
        self.abas.addTab(self._aba_letra(), t("ed_aba_letra"))
        self.abas.addTab(self._aba_visual(), t("ed_aba_visual"))
        self.abas.addTab(self._aba_video(), t("ed_aba_video"))
        self.abas.setMinimumWidth(380)
        div.addWidget(self.abas)
        div.setStretchFactor(0, 3)
        div.setStretchFactor(1, 1)
        vert = QSplitter(Qt.Vertical)
        vert.addWidget(div)
        self.tempo = LinhaDoTempo(self)
        self.rolagem = QScrollArea()
        self.rolagem.setWidget(self.tempo)
        self.rolagem.setWidgetResizable(False)
        self.rolagem.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.rolagem.setMinimumHeight(self.tempo.minimumHeight() + 22)
        self.tempo.setFixedHeight(self.tempo.minimumHeight())
        self.tempo.ajustar_largura()
        baixo = QWidget()
        bv = QVBoxLayout(baixo)
        bv.setContentsMargins(0, 0, 0, 0)
        dica = QLabel(t("ed_tempo_dica"))
        dica.setStyleSheet("color: #555;")
        dica.setWordWrap(True)
        bv.addWidget(dica)
        bv.addWidget(self.rolagem)
        vert.addWidget(baixo)
        vert.setStretchFactor(0, 1)
        vert.setStretchFactor(1, 0)
        raiz.addWidget(vert)
        self.lb_status = QLabel()
        self.statusBar().addWidget(self.lb_status, 1)
        for tecla, fn in (("Ctrl+Z", self.desfazer), ("Ctrl+Y", self.refazer), ("Ctrl+Shift+Z", self.refazer),
                          ("Ctrl+S", self.salvar)):
            QShortcut(QKeySequence(tecla), self, fn)

    def _transporte(self) -> QHBoxLayout:
        h = QHBoxLayout()
        self.b_play = QPushButton("▶")
        self.b_play.setProperty("tipo", "verde")
        self.b_play.setFixedWidth(64)
        self.b_play.setToolTip(t("ed_play_dica"))
        self.b_play.clicked.connect(self.tocar_pausar)
        self.b_play.setEnabled(False)
        h.addWidget(self.b_play)
        b = QPushButton("⏮")
        b.setToolTip(t("ed_volta_dica"))
        b.clicked.connect(lambda: self.ir(self.posicao() - 3))
        h.addWidget(b)
        self.lb_tempo = QLabel("0:00.00")
        self.lb_tempo.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace; font-size: 12pt;")
        h.addWidget(self.lb_tempo)
        self.b_toque = QPushButton(t("ed_modo_toque"))
        self.b_toque.setCheckable(True)
        self.b_toque.setProperty("tipo", "voz")
        self.b_toque.setToolTip(t("ed_toque_dica"))
        self.b_toque.toggled.connect(self._modo_toque)
        self.b_toque.setEnabled(False)
        h.addWidget(self.b_toque)
        h.addStretch(1)
        self.sl_vol = {}
        for nome in ("lead", "backing", "instrumental"):
            lb = QLabel(t("ed_vol_" + nome))
            h.addWidget(lb)
            sl = QSlider(Qt.Horizontal)
            sl.setRange(0, 100)
            sl.setValue(100)
            sl.setFixedWidth(70)
            sl.valueChanged.connect(lambda v, n=nome: self.toc.volumes.__setitem__(n, v / 100))
            h.addWidget(sl)
            self.sl_vol[nome] = sl
        return h

    def _aba_letra(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        dica = QLabel(t("ed_letra_dica"))
        dica.setWordWrap(True)
        dica.setStyleSheet("color: #444;")
        v.addWidget(dica)
        self.lista = QListWidget()
        self.lista.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.lista.itemClicked.connect(self._clicou_linha)
        self.lista.itemDoubleClicked.connect(lambda it: self.editar_linha())
        self.lista.itemChanged.connect(self._marcou_linha)
        v.addWidget(self.lista, 1)
        g1 = QHBoxLayout()
        for txt, fn, dica in ((t("ed_editar"), self.editar_linha, t("ed_editar_dica")),
                              (t("ed_nova"), self.nova_linha, t("ed_nova_dica")),
                              (t("ed_apagar"), self.apagar_linha, "")):
            b = QPushButton(txt)
            b.setToolTip(dica)
            b.clicked.connect(fn)
            g1.addWidget(b)
        v.addLayout(g1)
        g2 = QHBoxLayout()
        for txt, fn, dica in ((t("ed_trocar_voz"), self.trocar_voz, t("ed_trocar_voz_dica")),
                              (t("ed_juntar"), self.juntar_linha, t("ed_juntar_dica"))):
            b = QPushButton(txt)
            b.setToolTip(dica)
            b.clicked.connect(fn)
            g2.addWidget(b)
        v.addLayout(g2)
        g3 = QHBoxLayout()
        for txt, fn, dica in (("◀ 0,1 s", lambda: self.empurrar(-0.1), t("ed_empurrar_dica")),
                              ("0,1 s ▶", lambda: self.empurrar(0.1), t("ed_empurrar_dica")),
                              (t("ed_comecar_aqui"), self.comecar_aqui, t("ed_comecar_aqui_dica"))):
            b = QPushButton(txt)
            b.setToolTip(dica)
            b.clicked.connect(fn)
            g3.addWidget(b)
        v.addLayout(g3)
        self._encher_lista()
        return w

    def _aba_visual(self) -> QWidget:
        e, f = self.p.estilo, self.p.fundo
        w = QWidget()
        form = QFormLayout(w)
        self.ed_titulo = QLineEdit(self.p.titulo)
        self.ed_titulo.textChanged.connect(lambda s: self._mudar_info("titulo", s))
        form.addRow(t("ed_musica"), self.ed_titulo)
        self.ed_artista = QLineEdit(self.p.artista)
        self.ed_artista.textChanged.connect(lambda s: self._mudar_info("artista", s))
        form.addRow(t("ed_artista"), self.ed_artista)
        self.cb_fonte = QFontComboBox()
        self.cb_fonte.setCurrentFont(QFont(e.get("fonte", "Russo One")))
        self.cb_fonte.currentFontChanged.connect(lambda fo: self._estilo("fonte", fo.family()))
        form.addRow(t("ed_fonte"), self.cb_fonte)
        self.sp_tam = QSpinBox()
        self.sp_tam.setRange(30, 130)
        self.sp_tam.setValue(int(e.get("tamanho", 64)))
        self.sp_tam.valueChanged.connect(lambda v: self._estilo("tamanho", v))
        form.addRow(t("ed_tamanho"), self.sp_tam)
        cores = QHBoxLayout()
        for chave in ("cor_texto", "cor_pintada", "cor_contorno", "cor_backing", "cor_backing_pintada"):
            b = BotaoCor(e.get(chave, "#FFFFFF"))
            b.setToolTip(t("ed_" + chave))
            b.trocou.connect(lambda c, k=chave: self._estilo(k, c))
            cores.addWidget(b)
        cores.addStretch(1)
        form.addRow(t("ed_cores"), cores)
        self.sl_altura = QSlider(Qt.Horizontal)
        self.sl_altura.setRange(15, 85)
        self.sl_altura.setValue(int(float(e.get("altura", 0.7)) * 100))
        self.sl_altura.valueChanged.connect(lambda v: self._estilo("altura", v / 100))
        form.addRow(t("ed_altura"), self.sl_altura)
        self.cb_trans = QComboBox()
        for cod in ("deslizar", "desbotar", "zoom"):
            self.cb_trans.addItem(t("ed_trans_" + cod), cod)
        self.cb_trans.setCurrentIndex(max(0, self.cb_trans.findData(e.get("transicao"))))
        self.cb_trans.currentIndexChanged.connect(lambda: self._estilo("transicao", self.cb_trans.currentData()))
        form.addRow(t("ed_transicao"), self.cb_trans)
        self.cb_back = QComboBox()
        for cod in ("parenteses", "menor"):
            self.cb_back.addItem(t("ed_back_" + cod), cod)
        self.cb_back.setCurrentIndex(max(0, self.cb_back.findData(e.get("backing_estilo"))))
        self.cb_back.currentIndexChanged.connect(lambda: self._estilo("backing_estilo", self.cb_back.currentData()))
        form.addRow(t("ed_backing"), self.cb_back)
        for chave in ("contagem", "abertura", "logo"):
            cb = QCheckBox(t("ed_" + chave))
            cb.setChecked(bool(e.get(chave, True)))
            cb.toggled.connect(lambda on, k=chave: self._estilo(k, on))
            form.addRow("", cb)
        # fundo
        self.cb_fundo = QComboBox()
        for cod in ("tema", "cor", "imagem", "video"):
            self.cb_fundo.addItem(t("ed_fundo_" + cod), cod)
        self.cb_fundo.setCurrentIndex(max(0, self.cb_fundo.findData(f.get("tipo", "tema"))))
        self.cb_fundo.currentIndexChanged.connect(self._mudar_fundo)
        form.addRow(t("ed_fundo"), self.cb_fundo)
        h = QHBoxLayout()
        self.b_cor1, self.b_cor2 = BotaoCor(f.get("cor1", "#1B1446")), BotaoCor(f.get("cor2", "#6A2C91"))
        self.b_cor1.trocou.connect(lambda c: self._fundo("cor1", c))
        self.b_cor2.trocou.connect(lambda c: self._fundo("cor2", c))
        h.addWidget(self.b_cor1)
        h.addWidget(self.b_cor2)
        self.b_imagem = QPushButton(t("ed_escolher_imagem"))
        self.b_imagem.clicked.connect(self._escolher_imagem)
        h.addWidget(self.b_imagem)
        h.addStretch(1)
        form.addRow("", h)
        self.sl_escuro = QSlider(Qt.Horizontal)
        self.sl_escuro.setRange(0, 90)
        self.sl_escuro.setValue(int(float(f.get("escurecer", 0.55)) * 100))
        self.sl_escuro.valueChanged.connect(lambda v: self._fundo("escurecer", v / 100))
        form.addRow(t("ed_escurecer"), self.sl_escuro)
        self.lb_fundo = QLabel()
        self.lb_fundo.setWordWrap(True)
        self.lb_fundo.setStyleSheet("color: #555;")
        form.addRow("", self.lb_fundo)
        self._fundo_widgets()
        return w

    def _aba_video(self) -> QWidget:
        s = self.p.saida
        w = QWidget()
        v = QVBoxLayout(w)
        form = QFormLayout()
        self.cb_res = QComboBox()
        for alt in (1080, 720):
            self.cb_res.addItem(f"{alt}p", alt)
        self.cb_res.setCurrentIndex(max(0, self.cb_res.findData(int(s.get("altura", 1080)))))
        self.cb_res.currentIndexChanged.connect(lambda: self._saida("altura", self.cb_res.currentData()))
        form.addRow(t("ed_resolucao"), self.cb_res)
        self.cb_fps = QComboBox()
        for fps in (30, 60):
            self.cb_fps.addItem(f"{fps} fps", fps)
        self.cb_fps.setCurrentIndex(max(0, self.cb_fps.findData(int(s.get("fps", 30)))))
        self.cb_fps.currentIndexChanged.connect(lambda: self._saida("fps", self.cb_fps.currentData()))
        form.addRow(t("ed_fps"), self.cb_fps)
        self.cb_audio = QComboBox()
        self.cb_audio.addItem(t("ed_audio_backing"), "backing")
        self.cb_audio.addItem(t("ed_audio_inst"), "instrumental")
        self.cb_audio.setCurrentIndex(max(0, self.cb_audio.findData(s.get("audio", "backing"))))
        self.cb_audio.currentIndexChanged.connect(lambda: self._saida("audio", self.cb_audio.currentData()))
        form.addRow(t("ed_audio"), self.cb_audio)
        self.cb_guia = QCheckBox(t("ed_voz_guia"))
        self.cb_guia.setToolTip(t("ed_voz_guia_dica"))
        self.cb_guia.setChecked(bool(s.get("voz_guia", True)))
        self.cb_guia.toggled.connect(lambda on: self._saida("voz_guia", on))
        form.addRow("", self.cb_guia)
        v.addLayout(form)
        self.b_gerar = QPushButton(t("ed_gerar"))
        self.b_gerar.setProperty("tipo", "verde")
        self.b_gerar.clicked.connect(self.gerar_video)
        v.addWidget(self.b_gerar)
        self.barra = QProgressBar()
        self.barra.setRange(0, 1000)
        self.barra.hide()
        v.addWidget(self.barra)
        self.lb_video = QLabel()
        self.lb_video.setWordWrap(True)
        v.addWidget(self.lb_video)
        self.b_cancelar = QPushButton(t("cancelar"))
        self.b_cancelar.clicked.connect(lambda: setattr(self, "_cancelar", True))
        self.b_cancelar.hide()
        v.addWidget(self.b_cancelar)
        h = QHBoxLayout()
        self.b_assistir = QPushButton(t("ed_assistir"))
        self.b_assistir.clicked.connect(lambda: self._abrir(self.arquivo_video()))
        self.b_pasta = QPushButton(t("abrir_pasta"))
        self.b_pasta.clicked.connect(lambda: self._abrir(self.arquivo_video().parent))
        h.addWidget(self.b_assistir)
        h.addWidget(self.b_pasta)
        v.addLayout(h)
        self.b_karaoke = QPushButton(t("ed_mandar_karaoke"))
        self.b_karaoke.setToolTip(t("ed_mandar_karaoke_dica"))
        self.b_karaoke.clicked.connect(self.mandar_karaoke)
        v.addWidget(self.b_karaoke)
        v.addStretch(1)
        self._atualizar_video()
        return w

    # ------------------------------------------------------------------ áudio
    def _carregar_audio(self) -> None:
        self.lb_status.setText(t("ed_carregando"))
        arqs = {k: self.p.audio(k) for k in ("lead", "backing", "instrumental")}

        def rodar() -> None:
            try:
                import numpy as np
                faixas = Tocador.ler(arqs)
                env = {}
                for k in ("lead", "backing"):
                    if k in faixas:
                        m = np.abs(faixas[k].astype(np.float32)).max(axis=1)
                        n = len(m) // 441
                        e = m[: n * 441].reshape(n, 441).max(axis=1)
                        ref = np.percentile(e, 99) or 1
                        env[k] = np.clip(e / ref, 0, 1) ** 0.7
                self.s.carregou.emit(faixas, env)
            except Exception as e:  # noqa: BLE001
                log.exception("áudio do editor")
                self.s.fim.emit("audio", str(e))
        threading.Thread(target=rodar, daemon=True).start()

    def _carregou(self, faixas, env) -> None:
        self.toc.carregar(faixas)
        if not self.p.duracao:
            self.p.duracao = self.toc.duracao
        self.tempo.env_lead = env.get("lead")
        self.tempo.env_back = env.get("backing")
        self.tempo.ajustar_largura()
        self.tempo.update()
        self.b_play.setEnabled(True)
        self.b_toque.setEnabled(True)
        self.lb_status.setText(t("ed_pronto_dica"))

    def duracao(self) -> float:
        return self.toc.duracao or self.p.duracao or 60.0

    def posicao(self) -> float:
        return self.toc.posicao()

    def ir(self, seg: float) -> None:
        self.toc.ir(max(0.0, min(seg, self.duracao())))
        self._tique(forcar=True)

    def tocar_pausar(self) -> None:
        if self.toc.tocando:
            self.toc.pausar()
        elif not self.toc.tocar():
            QMessageBox.warning(self, t("erro"), t("ed_sem_audio", e=self.toc.erro))

    def _atualizar_play(self) -> None:
        self.b_play.setText("⏸" if self.toc.tocando else "▶")

    def _tique(self, forcar: bool = False) -> None:
        if not (self.toc.tocando or forcar or self.previa.sujo):
            return
        pos = self.posicao()
        self.lb_tempo.setText(f"{_mmss(pos)} / {_mmss(self.duracao(), False)}")
        self.previa.update()
        self.tempo.update()
        if (self.toc.tocando or forcar) and not self.tempo._arrasto:     # segue o cursor (tocando ou ao pular)
            barra = self.rolagem.horizontalScrollBar()
            x = self.tempo.x(pos)
            larg = self.rolagem.viewport().width()
            if x < barra.value() or x > barra.value() + larg * 0.85:
                barra.setValue(int(x - larg * 0.15))

    # ------------------------------------------------------------------ teclado / modo toque
    def keyPressEvent(self, ev) -> None:
        if self._toque is not None and not ev.isAutoRepeat() and ev.key() in (Qt.Key_Z, Qt.Key_X):
            self._toque_bate(ev.key())
            return
        if ev.key() == Qt.Key_Escape and self._toque is not None:
            self.b_toque.setChecked(False)
            return
        if ev.key() == Qt.Key_Space and not isinstance(QApplication.focusWidget(), (QLineEdit, QPlainTextEdit)):
            self.tocar_pausar()
            return
        super().keyPressEvent(ev)

    def keyReleaseEvent(self, ev) -> None:
        if self._toque is not None and not ev.isAutoRepeat() and ev.key() in (Qt.Key_Z, Qt.Key_X):
            self._toque_solta(ev.key())
            return
        super().keyReleaseEvent(ev)

    def _modo_toque(self, on: bool) -> None:
        if on:
            li, si = self.sel
            if li < 0:
                li, si = next(((i, 0) for i, l in enumerate(self.p.linhas) if l.voz == "lead"), (-1, -1))
            if li < 0:
                self.b_toque.setChecked(False)
                return
            si = max(0, si)
            voz = self.p.linhas[li].voz
            fila = [(i, k) for i, l in enumerate(self.p.linhas) if l.voz == voz and (i > li or i == li)
                    for k in range(len(l.silabas())) if i > li or k >= si]
            self._toque = {"fila": fila, "i": 0, "segurando": {}, "mexidas": set()}
            self.lb_toque.show()
            self.setFocus()
            self.toc.tocar(max(0.0, self.p.linhas[li].silabas()[si].ini - 2.5))
        else:
            if self._toque:
                for li in self._toque["mexidas"]:
                    edicao.consertar(self.p.linhas[li])
                if self._toque["mexidas"]:
                    self.mudou()
            self._toque = None
            self.lb_toque.hide()
            self.toc.pausar()

    def _toque_bate(self, tecla) -> None:
        tq = self._toque
        agora = self.posicao()
        for outra, (li, si) in list(tq["segurando"].items()):     # a outra tecla ainda apertada: termina ela
            s = self.p.linhas[li].silabas()[si]
            s.fim = max(s.ini + edicao.MIN_SIL, agora - 0.01)
            del tq["segurando"][outra]
        if tq["i"] >= len(tq["fila"]):
            self.b_toque.setChecked(False)
            return
        li, si = tq["fila"][tq["i"]]
        tq["i"] += 1
        sil = self.p.linhas[li].silabas()
        s = sil[si]
        dur = max(edicao.MIN_SIL, s.fim - s.ini)
        s.ini, s.fim = agora, agora + dur
        if si > 0 and sil[si - 1].fim > agora:
            sil[si - 1].fim = max(sil[si - 1].ini + edicao.MIN_SIL, agora - 0.01)
        tq["segurando"][tecla] = (li, si)
        tq["mexidas"].add(li)
        self.selecionar(li, si, rolar_lista=True)
        self.previa.sujo = True

    def _toque_solta(self, tecla) -> None:
        tq = self._toque
        par = tq["segurando"].pop(tecla, None)
        if par:
            s = self.p.linhas[par[0]].silabas()[par[1]]
            s.fim = max(s.ini + edicao.MIN_SIL, self.posicao())
            self.previa.sujo = True

    # ------------------------------------------------------------------ seleção / lista
    def _encher_lista(self) -> None:
        self.lista.blockSignals(True)
        self.lista.clear()
        for i, l in enumerate(self.p.linhas):
            it = QListWidgetItem(self._texto_item(l))
            it.setData(Qt.UserRole, i)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if l.ativa else Qt.Unchecked)
            if l.voz == "backing":
                it.setForeground(QColor("#1F6E96") if l.ativa else QColor("#8A8A8A"))
            elif not l.ativa:
                it.setForeground(QColor("#8A8A8A"))
            self.lista.addItem(it)
        self.lista.blockSignals(False)
        li = self.sel[0]
        if 0 <= li < self.lista.count():
            self.lista.setCurrentRow(li)

    def _texto_item(self, l: Linha) -> str:
        marca = "" if l.voz == "lead" else ("  " + t("ed_marca_backing") if l.ativa else "  " + t("ed_marca_sugestao"))
        return f"{_mmss(l.ini, False)}  {l.texto}{marca}"

    def _clicou_linha(self, it: QListWidgetItem) -> None:
        li = it.data(Qt.UserRole)
        self.selecionar(li, 0)
        l = self.p.linhas[li]
        self.ir(max(0.0, l.ini - 1.0))
        barra = self.rolagem.horizontalScrollBar()
        barra.setValue(int(self.tempo.x(l.ini) - 80))

    def _marcou_linha(self, it: QListWidgetItem) -> None:
        li = it.data(Qt.UserRole)
        if 0 <= li < len(self.p.linhas):
            self.p.linhas[li].ativa = it.checkState() == Qt.Checked
            self.mudou(lista=False)
            it.setText(self._texto_item(self.p.linhas[li]))

    def selecionar(self, li: int, si: int, rolar_lista: bool = False) -> None:
        self.sel = (li, si)
        if 0 <= li < self.lista.count() and self.lista.currentRow() != li:
            self.lista.blockSignals(True)
            self.lista.setCurrentRow(li)
            self.lista.blockSignals(False)
            if rolar_lista:
                self.lista.scrollToItem(self.lista.item(li))
        self.tempo.update()

    def _linha_sel(self) -> int:
        li = self.lista.currentRow()
        return li if 0 <= li < len(self.p.linhas) else -1

    # ------------------------------------------------------------------ edições
    def editar_linha(self) -> None:
        li = self._linha_sel()
        if li < 0:
            return
        l = self.p.linhas[li]
        dlg = QDialog(self)
        dlg.setWindowTitle(t("ed_editar_titulo"))
        v = QVBoxLayout(dlg)
        dica = QLabel(t("ed_editar_explica"))
        dica.setWordWrap(True)
        v.addWidget(dica)
        ed = QLineEdit(edicao.texto_com_silabas(l))
        ed.setMinimumWidth(520)
        v.addWidget(ed)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        novas = edicao.refazer(l, ed.text(), self.p.idioma)
        if not novas:
            return
        self.p.linhas[li:li + 1] = novas
        self.sel = (li, 0)
        self.mudou()

    def nova_linha(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle(t("ed_nova_titulo"))
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel(t("ed_nova_explica", t=_mmss(self.posicao()))))
        ed = QLineEdit()
        ed.setMinimumWidth(480)
        v.addWidget(ed)
        rb_lead = QRadioButton(t("ed_vol_lead"))
        rb_back = QRadioButton(t("ed_vol_backing"))
        rb_lead.setChecked(True)
        h = QHBoxLayout()
        h.addWidget(rb_lead)
        h.addWidget(rb_back)
        h.addStretch(1)
        v.addLayout(h)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        if dlg.exec() != QDialog.Accepted or not ed.text().strip():
            return
        novas = edicao.nova(ed.text(), self.posicao(), self.p.idioma, "backing" if rb_back.isChecked() else "lead")
        self.p.linhas += novas
        self.p.ordenar()
        self.sel = (self.p.linhas.index(novas[0]), 0) if novas else self.sel
        self.mudou()

    def apagar_linha(self) -> None:
        li = self._linha_sel()
        if li < 0:
            return
        del self.p.linhas[li]
        self.sel = (min(li, len(self.p.linhas) - 1), 0)
        self.mudou()

    def trocar_voz(self) -> None:
        li = self._linha_sel()
        if li < 0:
            return
        l = self.p.linhas[li]
        l.voz = "backing" if l.voz == "lead" else "lead"
        l.ativa = True
        self.mudou()

    def juntar_linha(self) -> None:
        li = self._linha_sel()
        if li < 0:
            return
        l = self.p.linhas[li]
        prox = next((j for j in range(li + 1, len(self.p.linhas)) if self.p.linhas[j].voz == l.voz), None)
        if prox is None:
            return
        self.p.linhas[li] = edicao.juntar(l, self.p.linhas[prox])
        del self.p.linhas[prox]
        self.mudou()

    def empurrar(self, dt: float) -> None:
        li = self._linha_sel()
        if li < 0:
            return
        edicao.deslocar(self.p.linhas[li], dt)
        self.mudou()

    def comecar_aqui(self) -> None:
        li = self._linha_sel()
        if li < 0:
            return
        l = self.p.linhas[li]
        edicao.deslocar(l, self.posicao() - l.ini)
        self.mudou()

    # ------------------------------------------------------------------ visual / saída
    def _mudar_info(self, campo: str, valor: str) -> None:
        setattr(self.p, campo, valor.strip())
        self.setWindowTitle(f"{t('ed_titulo')} – {self.p.titulo}")
        self.mudou(desfazer=False, lista=False)

    def _estilo(self, chave: str, valor) -> None:
        self.p.estilo[chave] = valor
        self.mudou(desfazer=False, lista=False)

    def _fundo(self, chave: str, valor) -> None:
        self.p.fundo[chave] = valor
        self.previa.fundo_mudou()
        self.mudou(desfazer=False, lista=False)

    def _fundo_widgets(self) -> None:
        tipo = self.p.fundo.get("tipo", "tema")
        self.b_cor1.setVisible(tipo == "cor")
        self.b_cor2.setVisible(tipo == "cor")
        self.b_imagem.setVisible(tipo == "imagem")
        self.sl_escuro.setEnabled(tipo in ("imagem", "video"))
        txt = ""
        if tipo == "imagem" and self.p.fundo.get("imagem"):
            txt = Path(self.p.fundo["imagem"]).name
        elif tipo == "video":
            txt = Path(self.p.fundo["video"]).name if self.p.fundo.get("video") else t("ed_fundo_video_falta")
        self.lb_fundo.setText(txt)

    def _mudar_fundo(self) -> None:
        tipo = self.cb_fundo.currentData()
        self.p.fundo["tipo"] = tipo
        if tipo == "cor":
            self.p.fundo.setdefault("cor1", "#1B1446")
        if tipo == "imagem" and not self.p.fundo.get("imagem"):
            self._escolher_imagem()
        if tipo == "video" and not (self.p.fundo.get("video") and Path(self.p.fundo["video"]).is_file()):
            self._preparar_video_fundo()
        self._fundo_widgets()
        self.previa.fundo_mudou()
        self.mudou(desfazer=False, lista=False)

    def _escolher_imagem(self) -> None:
        arq, _ = QFileDialog.getOpenFileName(self, t("ed_escolher_imagem"), "",
                                             "Imagens (*.png *.jpg *.jpeg *.webp *.bmp)")
        if arq:
            self.p.fundo["imagem"] = arq
            self._fundo_widgets()
            self.previa.fundo_mudou()
            self.mudou(desfazer=False, lista=False)

    def _preparar_video_fundo(self) -> None:
        origem = self.p.origem
        if origem and Path(origem).is_file() and Path(origem).suffix.lower() in (".mp4", ".mkv", ".webm", ".mov",
                                                                                   ".avi"):
            self.p.fundo["video"] = origem
            self._quadro_do_video()
            return
        if not (origem and youtube.parece_link(origem)):
            QMessageBox.information(self, t("ed_fundo_video"), t("ed_fundo_video_sem"))
            self.cb_fundo.setCurrentIndex(0)
            return
        destino_pasta = self._pasta()
        self._rodar_tarefa("video_fundo", lambda prog, canc: youtube.baixar_video(
            origem, destino_pasta, prog, canc))

    def _quadro_do_video(self) -> None:
        """Um quadro do vídeo pra prévia (o vídeo de verdade só entra no MP4)."""
        from .ia import _SEM_JANELA, _ffmpeg
        vid = Path(self.p.fundo["video"])
        quadro = self._pasta() / (vid.stem + " - quadro.jpg")
        if not quadro.is_file():
            subprocess.run([_ffmpeg(), "-v", "error", "-y", "-ss", str(min(30.0, self.duracao() / 3)), "-i", str(vid),
                            "-frames:v", "1", "-q:v", "3", str(quadro)], capture_output=True, creationflags=_SEM_JANELA)
        self.p.fundo["quadro"] = str(quadro) if quadro.is_file() else ""
        self._fundo_widgets()
        self.previa.fundo_mudou()
        self.mudou(desfazer=False, lista=False)

    def _saida(self, chave: str, valor) -> None:
        self.p.saida[chave] = valor
        self._agendar_salvar()

    def _pasta(self) -> Path:
        return self.p.arquivo.parent if self.p.arquivo else caminhos.pasta_saida()

    def arquivo_video(self) -> Path:
        from .trabalho import nome_arquivo
        return self._pasta() / f"{nome_arquivo(self.p.titulo or 'karaoke')} - Karaokê.mp4"

    def _atualizar_video(self) -> None:
        existe = self.arquivo_video().is_file()
        self.b_assistir.setEnabled(existe)
        self.b_karaoke.setEnabled(existe)
        self.b_pasta.setEnabled(self._pasta().is_dir())

    def gerar_video(self) -> None:
        self.salvar()
        if not self.p.lead():
            QMessageBox.information(self, t("ed_gerar"), t("ed_sem_letra"))
            return
        destino = self.arquivo_video()
        p = Projeto.abrir(self.p.arquivo) if self.p.arquivo else self.p
        self._rodar_tarefa("exportar", lambda prog, canc: render.exportar(p, destino, prog, canc))

    def mandar_karaoke(self) -> None:
        from . import ponte_karaoke
        try:
            onde = ponte_karaoke.mandar(self.arquivo_video(), self.p)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, t("erro"), t("ed_karaoke_erro", e=e))
            return
        QMessageBox.information(self, t("ed_mandar_karaoke"), t("ed_karaoke_ok", p=onde))

    # ------------------------------------------------------------------ tarefas em segundo plano
    def _rodar_tarefa(self, nome: str, fn) -> None:
        if self._tarefa:
            return
        self._tarefa = nome
        self._cancelar = False
        self.b_gerar.setEnabled(False)
        self.barra.setValue(0)
        self.barra.show()
        self.b_cancelar.show()
        self.abas.setCurrentIndex(2 if nome == "exportar" else self.abas.currentIndex())
        self.lb_video.setText(t("ed_tarefa_" + nome))

        def rodar() -> None:
            erro = ""
            try:
                r = fn(lambda f: self.s.prog.emit(nome, f), lambda: self._cancelar)
                if nome == "video_fundo":
                    self.p.fundo["video"] = str(r)
            except (Cancelado, youtube.Cancelado):
                erro = "cancelado"
            except Exception as e:  # noqa: BLE001
                log.exception("tarefa %s", nome)
                erro = str(e) or e.__class__.__name__
            self.s.fim.emit(nome, erro)
        threading.Thread(target=rodar, daemon=True).start()

    def _prog(self, nome: str, f: float) -> None:
        self.barra.setValue(int(f * 1000))
        self.lb_video.setText(t("ed_tarefa_" + nome) + f" {int(f * 100)}%")

    def _fim_tarefa(self, nome: str, erro: str) -> None:
        if nome == "audio":
            QMessageBox.warning(self, t("erro"), t("ed_audio_erro", e=erro))
            return
        self._tarefa = ""
        self.b_gerar.setEnabled(True)
        self.barra.hide()
        self.b_cancelar.hide()
        if erro == "cancelado":
            self.lb_video.setText(t("cancelado"))
        elif erro:
            self.lb_video.setText("⚠ " + t("erro_item", e=erro))
            if nome == "video_fundo":
                self.cb_fundo.setCurrentIndex(0)
        elif nome == "exportar":
            self.lb_video.setText("✔ " + t("ed_video_pronto", a=self.arquivo_video().name))
        elif nome == "video_fundo":
            self.lb_video.setText("")
            self._quadro_do_video()
        self._atualizar_video()

    # ------------------------------------------------------------------ desfazer / salvar
    def _foto(self) -> str:
        return json.dumps(linhas_para_dados(self.p.linhas))

    def mudou(self, desfazer: bool = True, lista: bool = True) -> None:
        if desfazer:
            foto = self._foto()
            if foto != self._estado:
                self._desfazer.append(self._estado)
                del self._desfazer[:-100]
                self._refazer.clear()
                self._estado = foto
            if lista:
                self._encher_lista()
        self.previa.sujo = True
        self.previa.update()
        self.tempo.update()
        self._agendar_salvar()

    def desfazer(self) -> None:
        if not self._desfazer:
            return
        self._refazer.append(self._estado)
        self._estado = self._desfazer.pop()
        self.p.linhas = linhas_de_dados(json.loads(self._estado))
        self._encher_lista()
        self.mudou(desfazer=False)

    def refazer(self) -> None:
        if not self._refazer:
            return
        self._desfazer.append(self._estado)
        self._estado = self._refazer.pop()
        self.p.linhas = linhas_de_dados(json.loads(self._estado))
        self._encher_lista()
        self.mudou(desfazer=False)

    def _agendar_salvar(self) -> None:
        self._salvar_timer.start()

    def salvar(self) -> None:
        if not self.p.arquivo:
            return
        try:
            self.p.salvar()
            self.lb_status.setText(t("ed_salvo", a=self.p.arquivo.name))
        except OSError as e:
            self.lb_status.setText("⚠ " + str(e))

    def _abrir(self, p: Path) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))

    def closeEvent(self, ev) -> None:
        if self._tarefa == "exportar":
            if QMessageBox.question(self, t("ed_titulo"), t("ed_fechar_gerando")) != QMessageBox.Yes:
                ev.ignore()
                return
            self._cancelar = True
        self._salvar_timer.stop()
        self.salvar()
        self.toc.parar()
        self._quadro.stop()
        super().closeEvent(ev)


# =====================================================================================================
class DialogoCriar(QDialog):
    """Antes de criar: confere nome/artista e de onde vem a letra."""

    def __init__(self, titulo: str, artista: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("ck_titulo"))
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.ed_musica = QLineEdit(titulo)
        self.ed_artista = QLineEdit(artista)
        form.addRow(t("ed_musica"), self.ed_musica)
        form.addRow(t("ed_artista"), self.ed_artista)
        v.addLayout(form)
        v.addWidget(QLabel(t("ck_de_onde")))
        self.rb_net = QRadioButton(t("ck_letra_net"))
        self.rb_colar = QRadioButton(t("ck_letra_colar"))
        self.rb_ia = QRadioButton(t("ck_letra_ia"))
        self.rb_net.setChecked(True)
        for rb in (self.rb_net, self.rb_colar, self.rb_ia):
            v.addWidget(rb)
        self.ed_letra = QPlainTextEdit()
        self.ed_letra.setPlaceholderText(t("ck_letra_dica"))
        self.ed_letra.setEnabled(False)
        self.ed_letra.setMinimumHeight(160)
        self.rb_colar.toggled.connect(self.ed_letra.setEnabled)
        v.addWidget(self.ed_letra)
        aviso = QLabel(t("ck_aviso"))
        aviso.setWordWrap(True)
        aviso.setStyleSheet("color: #555;")
        v.addWidget(aviso)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(t("ck_criar"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.resize(560, 460)

    def letra(self) -> str | None:
        """None = procurar na internet; "" = a IA escreve; texto = o que a pessoa colou."""
        if self.rb_colar.isChecked():
            return self.ed_letra.toPlainText().strip()
        if self.rb_ia.isChecked():
            return ""
        return None


class DialogoProgresso(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("ck_titulo"))
        self.setModal(True)
        v = QVBoxLayout(self)
        self.lb = QLabel(t("ck_comecando"))
        self.lb.setWordWrap(True)
        self.lb.setMinimumWidth(440)
        v.addWidget(self.lb)
        self.barra = QProgressBar()
        self.barra.setRange(0, 1000)
        v.addWidget(self.barra)
        self.cancelado = False
        b = QPushButton(t("cancelar"))
        b.clicked.connect(self._cancelar)
        v.addWidget(b, 0, Qt.AlignRight)

    def _cancelar(self) -> None:
        self.cancelado = True
        self.lb.setText(t("ck_cancelando"))

    def mostrar(self, etapa: str, f: float) -> None:
        self.lb.setText(t("ck_" + etapa, p=int(f * 100)))
        self.barra.setValue(int(f * 1000))

    def reject(self) -> None:
        self._cancelar()


class _SinaisCriar(QObject):
    prog = Signal(str, float)
    fim = Signal(object, str)


def criar(janela, titulo_trabalho: str, origem: str, arquivos: dict, pasta: Path) -> None:
    """Fluxo do botão "Criar karaokê": pergunta o básico, roda a IA e abre o editor."""
    from . import ia
    musica, artista = karaoke.separar_titulo(titulo_trabalho)
    dlg = DialogoCriar(musica, artista, janela)
    if dlg.exec() != QDialog.Accepted:
        return
    musica, artista, texto = dlg.ed_musica.text().strip(), dlg.ed_artista.text().strip(), dlg.letra()
    prog = DialogoProgresso(janela)
    s = _SinaisCriar()
    s.prog.connect(prog.mostrar)

    def rodar() -> None:
        try:
            dur = 0.0
            try:
                import av   # noqa: F401  (só pra ler a duração rápido sem decodificar tudo)
                with av.open(str(arquivos["instrumental"])) as c:
                    dur = float(c.duration or 0) / 1e6
            except Exception:  # noqa: BLE001
                dur = ia.ler_audio(Path(arquivos["instrumental"])).shape[1] / ia.TAXA
            p = karaoke.montar(musica or titulo_trabalho, artista, origem, {k: str(v) for k, v in arquivos.items()},
                               dur, texto, lambda e, f: s.prog.emit(e, f), lambda: prog.cancelado)
            from .projeto import nome_arquivo
            from .trabalho import nome_arquivo as limpo
            p.salvar(nome_arquivo(pasta, limpo(musica or titulo_trabalho)))
            s.fim.emit(p, "")
        except Cancelado:
            s.fim.emit(None, "")
        except Exception as e:  # noqa: BLE001
            log.exception("criar karaokê")
            s.fim.emit(None, str(e) or e.__class__.__name__)

    def acabou(p, erro: str) -> None:
        prog.accept()
        if erro:
            QMessageBox.warning(janela, t("erro"), t("ck_erro", e=erro))
        elif p is not None:
            abrir_editor(p, janela)
    s.fim.connect(acabou)
    prog._sinais = s       # segura a referência enquanto a thread roda
    threading.Thread(target=rodar, daemon=True).start()
    prog.exec()


_abertos: list = []


def abrir_editor(p: Projeto, janela=None) -> Editor:
    ed = Editor(p, janela)
    _abertos.append(ed)
    ed.destroyed.connect(lambda *_: _abertos.remove(ed) if ed in _abertos else None)
    ed.show()
    return ed


def abrir_arquivo(janela) -> None:
    from .projeto import EXT
    arq, _ = QFileDialog.getOpenFileName(janela, t("ck_abrir"), str(caminhos.pasta_saida()),
                                         f"{t('ck_projeto')} (*{EXT})")
    if not arq:
        return
    try:
        p = Projeto.abrir(Path(arq))
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(janela, t("erro"), t("ck_erro", e=e))
        return
    faltam = [k for k in ("instrumental", "lead") if not p.audio(k)]
    if faltam:
        QMessageBox.warning(janela, t("erro"), t("ck_faltam_faixas"))
        return
    abrir_editor(p, janela)

