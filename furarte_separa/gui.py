"""Janela principal: escolhe a música (link ou arquivo), o que separar, e acompanha a fila de separações."""
from __future__ import annotations

import itertools
import logging
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFontDatabase, QIcon, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QProgressBar,
                               QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from . import REPO, VERSAO, atualizacao, caminhos, config, ia, trabalho, youtube
from .textos import t

log = logging.getLogger("furarte")


def _tempo(seg: float) -> str:
    seg = int(round(seg))
    return f"{seg // 60}min{seg % 60:02d}s" if seg >= 60 else f"{seg}s"


class _Sinais(QObject):
    prog = Signal(int, str, float)
    fim = Signal(int)
    novidade = Signal(object)
    upd_prog = Signal(int)
    upd_fim = Signal(object, str)


class LinhaTrabalho(QFrame):
    """Uma música da lista: título, etapa, barra e os botões que fazem sentido no estado dela."""

    def __init__(self, janela: "JanelaPrincipal", tid: int, tr: trabalho.Trabalho) -> None:
        super().__init__()
        self.janela, self.tid, self.tr = janela, tid, tr
        self.setObjectName("linha")
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 6, 8, 6)
        v.setSpacing(3)
        topo = QHBoxLayout()
        self.lb_titulo = QLabel()
        self.lb_titulo.setObjectName("linha_titulo")
        self.lb_titulo.setTextInteractionFlags(Qt.TextSelectableByMouse)
        topo.addWidget(self.lb_titulo, 1)
        self.b_cancelar = QPushButton(t("cancelar"))
        self.b_cancelar.clicked.connect(lambda: janela.cancelar(tid))
        self.b_tirar = QPushButton("✕")
        self.b_tirar.setToolTip(t("tirar"))
        self.b_tirar.setFixedWidth(34)
        self.b_tirar.clicked.connect(lambda: janela.tirar(tid))
        topo.addWidget(self.b_cancelar)
        topo.addWidget(self.b_tirar)
        v.addLayout(topo)
        self.lb_etapa = QLabel()
        self.lb_etapa.setObjectName("linha_etapa")
        self.lb_etapa.setWordWrap(True)
        v.addWidget(self.lb_etapa)
        self.barra = QProgressBar()
        self.barra.setRange(0, 1000)
        self.barra.setTextVisible(False)
        self.barra.setFixedHeight(14)
        v.addWidget(self.barra)
        self.botoes = QHBoxLayout()
        self.botoes.setSpacing(6)
        v.addLayout(self.botoes)
        self.atualizar()

    def _limpar_botoes(self) -> None:
        while self.botoes.count():
            w = self.botoes.takeAt(0).widget()
            if w:
                w.deleteLater()

    def atualizar(self) -> None:
        tr = self.tr
        self.lb_titulo.setText(tr.titulo or tr.origem)
        e = tr.estado
        self.b_cancelar.setVisible(e in ("esperando", "rodando"))
        self.b_tirar.setVisible(e not in ("rodando", "esperando"))
        self.barra.setVisible(e in ("esperando", "rodando"))
        self.barra.setValue(int(tr.progresso * 1000))
        self._limpar_botoes()
        if e == "esperando":
            self.lb_etapa.setText(t("esperando"))
        elif e == "rodando":
            self.lb_etapa.setText(tr.etapa)
        elif e == "pronto":
            self.lb_etapa.setText("✔ " + t("pronto_em", t=_tempo(tr.segundos)))
            b = QPushButton(t("abrir_pasta"))
            b.clicked.connect(lambda: self.janela.abrir(tr.pasta))
            self.botoes.addWidget(b)
            for f in trabalho.FAIXAS:
                if f in tr.arquivos:
                    b = QPushButton("▶ " + t("faixa_" + f))
                    b.setProperty("faixa", f)
                    b.setToolTip(t("tocar_dica"))
                    b.clicked.connect(lambda _=False, p=tr.arquivos[f]: self.janela.abrir(p))
                    self.botoes.addWidget(b)
            b = QPushButton(t("criar_karaoke"))
            b.setProperty("tipo", "verde")
            b.setToolTip(t("criar_karaoke_dica"))
            b.clicked.connect(lambda: self.janela.criar_karaoke(self.tid))
            self.botoes.addWidget(b)
            self.botoes.addStretch(1)
        elif e in ("erro", "cancelado"):
            self.lb_etapa.setText(t("cancelado") if e == "cancelado" else "⚠ " + t("erro_item", e=tr.erro))
            b = QPushButton(t("tentar_de_novo"))
            b.clicked.connect(lambda: self.janela.tentar_de_novo(self.tid))
            self.botoes.addWidget(b)
            self.botoes.addStretch(1)
        self.lb_etapa.setProperty("estado", e)
        self.lb_etapa.style().unpolish(self.lb_etapa)
        self.lb_etapa.style().polish(self.lb_etapa)


QSS_EXTRA = """
QLabel#marca { color: #D2642F; font-size: 26pt; font-style: italic; }
QLabel#subtitulo { color: #3B3B3B; }
QFrame#linha { background: white; border: 1px solid #C5CCE0; border-radius: 6px; }
QLabel#linha_titulo { font-weight: bold; color: #10307A; font-size: 10.5pt; }
QLabel#linha_etapa { color: #444; }
QLabel#linha_etapa[estado="pronto"] { color: #1F7A2C; font-weight: bold; }
QLabel#linha_etapa[estado="erro"] { color: #A52A1C; }
QLabel#vazia { color: #666; font-style: italic; padding: 18px; }
QListWidget#lista { background: #F4F6FC; border: 1px solid #7F9DB9; }
QListWidget#lista::item, QListWidget#lista::item:selected, QListWidget#lista::item:hover { background: transparent; }
QPushButton[faixa="lead"] { border-color: #8E3A80; }
QPushButton[faixa="backing"] { border-color: #4B3FA8; }
QPushButton[faixa="instrumental"] { border-color: #1F7A2C; }
"""


class JanelaPrincipal(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{t('titulo_app')} {VERSAO}")
        self.setWindowIcon(QIcon(caminhos.recurso("icone.png")))
        self.setAcceptDrops(True)
        self.setStyleSheet(QSS_EXTRA)
        self._ids = itertools.count(1)
        self.trabalhos: dict[int, trabalho.Trabalho] = {}
        self.linhas: dict[int, tuple[QListWidgetItem, LinhaTrabalho]] = {}
        self._fila: list[int] = []
        self._rodando: int | None = None
        self._cancelar: set[int] = set()
        self._karaoke_depois: set[int] = set()   # separando de novo com as 3 faixas pra abrir o karaokê
        self._novidade: atualizacao.Novidade | None = None
        self.s = _Sinais()
        self.s.prog.connect(self._prog)
        self.s.fim.connect(self._fim)
        self.s.novidade.connect(self._mostrar_novidade)
        self.s.upd_prog.connect(lambda p: self.statusBar().showMessage(t("update_baixando", p=p)))
        self.s.upd_fim.connect(self._upd_fim)

        central = QWidget()
        self.setCentralWidget(central)
        raiz = QVBoxLayout(central)
        raiz.setContentsMargins(14, 10, 14, 8)
        raiz.setSpacing(8)
        raiz.addLayout(self._cabecalho())
        raiz.addWidget(self._caixa_musica())
        raiz.addWidget(self._caixa_opcoes())
        raiz.addWidget(self._caixa_lista(), 1)
        self._barra_status()
        self.resize(820, 760)
        geo = config.get("geometria")
        if geo:
            try:
                self.restoreGeometry(bytes.fromhex(geo))
            except ValueError:
                pass
        self._atualizar_vazia()
        QTimer.singleShot(1500, self._verificar_updates)

    # ------------------------------------------------------------ montagem
    def _cabecalho(self) -> QHBoxLayout:
        h = QHBoxLayout()
        logo = QLabel()
        pm = QPixmap(caminhos.recurso("icone.png"))
        logo.setPixmap(pm.scaled(QSize(58, 58), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        h.addWidget(logo)
        v = QVBoxLayout()
        v.setSpacing(0)
        linha = QHBoxLayout()
        marca = QLabel()
        wm = QPixmap(caminhos.recurso("wordmark.png"))
        marca.setPixmap(wm.scaledToHeight(38, Qt.SmoothTransformation))
        linha.addWidget(marca)
        linha.addSpacing(8)
        nome = QLabel("Separa")
        nome.setObjectName("marca")
        fid = QFontDatabase.addApplicationFont(caminhos.recurso("RussoOne-Regular.ttf"))
        fams = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
        if fams:   # (a folha de estilo do app fixa a fonte de tudo; aqui troca só a deste rótulo)
            nome.setStyleSheet(f'font-family: "{fams[0]}"; font-style: normal;')
        linha.addWidget(nome)
        linha.addStretch(1)
        v.addLayout(linha)
        sub = QLabel(t("subtitulo"))
        sub.setObjectName("subtitulo")
        v.addWidget(sub)
        h.addLayout(v, 1)
        return h

    def _caixa(self, titulo: str) -> tuple[QFrame, QVBoxLayout]:
        fora = QFrame()
        fv = QVBoxLayout(fora)
        fv.setContentsMargins(0, 0, 0, 0)
        fv.setSpacing(0)
        lb = QLabel(titulo)
        lb.setObjectName("titulo_caixa")
        fv.addWidget(lb)
        dentro = QFrame()
        dentro.setObjectName("caixa")
        v = QVBoxLayout(dentro)
        v.setContentsMargins(10, 8, 10, 10)
        fv.addWidget(dentro, 1)
        return fora, v

    def _caixa_musica(self) -> QFrame:
        fora, v = self._caixa(t("caixa_musica"))
        h = QHBoxLayout()
        self.ed_link = QLineEdit()
        self.ed_link.setPlaceholderText(t("link_dica"))
        self.ed_link.setClearButtonEnabled(True)
        self.ed_link.returnPressed.connect(self._adicionar_link)
        h.addWidget(self.ed_link, 1)
        b = QPushButton(t("adicionar"))
        b.setProperty("tipo", "verde")
        b.clicked.connect(self._adicionar_link)
        h.addWidget(b)
        v.addLayout(h)
        h2 = QHBoxLayout()
        h2.addWidget(QLabel(t("ou")))
        b2 = QPushButton(t("escolher_arquivo"))
        b2.clicked.connect(self._escolher_arquivos)
        h2.addWidget(b2)
        dica = QLabel(t("arraste"))
        dica.setStyleSheet("color: #555;")
        h2.addWidget(dica)
        h2.addStretch(1)
        v.addLayout(h2)
        return fora

    def _caixa_opcoes(self) -> QFrame:
        fora, v = self._caixa(t("caixa_opcoes"))
        g = QGridLayout()
        g.setHorizontalSpacing(18)
        self.cb_faixas: dict[str, QCheckBox] = {}
        marcadas = set(config.get("faixas") or [])
        for i, f in enumerate(trabalho.FAIXAS):
            cb = QCheckBox(t("faixa_" + f))
            cb.setToolTip(t("dica_" + f))
            cb.setChecked(f in marcadas)
            cb.toggled.connect(self._salvar_faixas)
            self.cb_faixas[f] = cb
            g.addWidget(cb, i // 3, i % 3)
        v.addLayout(g)
        h = QHBoxLayout()
        h.addWidget(QLabel(t("formato")))
        self.cb_formato = QComboBox()
        for f in ia.FORMATOS:
            self.cb_formato.addItem(f.upper(), f)
        self.cb_formato.setCurrentIndex(max(0, self.cb_formato.findData(config.get("formato"))))
        self.cb_formato.currentIndexChanged.connect(lambda: config.set("formato", self.cb_formato.currentData()))
        h.addWidget(self.cb_formato)
        h.addSpacing(14)
        h.addWidget(QLabel(t("salvar_em")))
        self.lb_pasta = QLabel()
        self.lb_pasta.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lb_pasta.setStyleSheet("color: #10307A;")
        h.addWidget(self.lb_pasta, 1)
        b = QPushButton(t("mudar"))
        b.clicked.connect(self._mudar_pasta)
        h.addWidget(b)
        b2 = QPushButton(t("abrir"))
        b2.clicked.connect(lambda: self.abrir(caminhos.pasta_saida()))
        h.addWidget(b2)
        v.addLayout(h)
        h3 = QHBoxLayout()
        if ia.gpu_disponivel():
            self.cb_gpu = QCheckBox(t("usar_gpu"))
            self.cb_gpu.setToolTip(t("usar_gpu_dica"))
            self.cb_gpu.setChecked(bool(config.get("ia_gpu")))
            self.cb_gpu.toggled.connect(lambda on: config.set("ia_gpu", on))
            h3.addWidget(self.cb_gpu)
        else:
            lb = QLabel(t("sem_gpu"))
            lb.setStyleSheet("color: #555;")
            h3.addWidget(lb)
        h3.addStretch(1)
        h3.addWidget(QLabel(t("idioma")))
        self.cb_idioma = QComboBox()
        for nome, cod in ((t("idioma_auto"), ""), ("Português", "pt"), ("English", "en")):
            self.cb_idioma.addItem(nome, cod)
        self.cb_idioma.setCurrentIndex(max(0, self.cb_idioma.findData(config.get("idioma") or "")))
        self.cb_idioma.currentIndexChanged.connect(self._mudar_idioma)
        h3.addWidget(self.cb_idioma)
        v.addLayout(h3)
        self._mostrar_pasta()
        return fora

    def _caixa_lista(self) -> QFrame:
        fora, v = self._caixa(t("caixa_lista"))
        self.lista = QListWidget()
        self.lista.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.lista.verticalScrollBar().setSingleStep(16)
        self.lista.setObjectName("lista")
        self.lista.setSelectionMode(QListWidget.NoSelection)
        self.lista.setSpacing(3)
        v.addWidget(self.lista, 1)
        self.lb_vazia = QLabel(t("lista_vazia"), self.lista)
        self.lb_vazia.setObjectName("vazia")
        self.lb_vazia.setAlignment(Qt.AlignCenter)
        self.lb_vazia.setWordWrap(True)
        h = QHBoxLayout()
        b = QPushButton(t("abrir_projeto"))
        b.clicked.connect(self._abrir_projeto)
        h.addWidget(b)
        h.addStretch(1)
        self.b_limpar = QPushButton(t("limpar_prontos"))
        self.b_limpar.clicked.connect(self._limpar_prontos)
        h.addWidget(self.b_limpar)
        v.addLayout(h)
        return fora

    def _barra_status(self) -> None:
        sb = self.statusBar()
        self.lb_ia = QLabel()
        sb.addPermanentWidget(self.lb_ia)
        b = QPushButton(t("sobre"))
        b.setFlat(True)
        b.clicked.connect(self._sobre)
        sb.addPermanentWidget(b)
        self._mostrar_ia()

    def _mostrar_ia(self) -> None:
        gpu = ia.usando_gpu() if ia._sessoes else (ia.gpu_disponivel() and bool(config.get("ia_gpu")))
        self.lb_ia.setText(("⚡ " + t("status_gpu")) if gpu else t("status_cpu"))

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        QTimer.singleShot(0, self._atualizar_vazia)

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._atualizar_vazia()

    def _atualizar_vazia(self) -> None:
        self.lb_vazia.setVisible(self.lista.count() == 0)
        self.lb_vazia.setGeometry(self.lista.viewport().geometry())
        self.b_limpar.setEnabled(any(tr.estado in ("pronto", "erro", "cancelado") for tr in self.trabalhos.values()))

    # ------------------------------------------------------------ opções
    def _salvar_faixas(self) -> None:
        config.set("faixas", [f for f, cb in self.cb_faixas.items() if cb.isChecked()])

    def _mostrar_pasta(self) -> None:
        p = str(caminhos.pasta_saida())
        self.lb_pasta.setText(p)
        self.lb_pasta.setToolTip(p)

    def _mudar_pasta(self) -> None:
        p = QFileDialog.getExistingDirectory(self, t("salvar_em"), str(caminhos.pasta_saida()))
        if p:
            config.set("pasta_saida", p)
            self._mostrar_pasta()

    def _mudar_idioma(self) -> None:
        config.set("idioma", self.cb_idioma.currentData())
        self.statusBar().showMessage(t("idioma_reiniciar"), 6000)

    def abrir(self, p: Path | None) -> None:
        if p:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))

    def _sobre(self) -> None:
        QMessageBox.about(self, t("sobre"), t("sobre_texto", v=VERSAO, repo=REPO,
                                             gpu=t("sobre_gpu") if ia.gpu_disponivel() else ""))

    # ------------------------------------------------------------ entrada
    def _faixas_marcadas(self) -> list[str] | None:
        f = [k for k, cb in self.cb_faixas.items() if cb.isChecked()]
        if not f:
            QMessageBox.information(self, t("titulo_app"), t("nenhuma_faixa"))
            return None
        return f

    def _adicionar_link(self) -> None:
        txt = self.ed_link.text().strip()
        if not txt:
            return
        if not youtube.parece_link(txt):
            QMessageBox.information(self, t("titulo_app"), t("link_invalido"))
            return
        if self.adicionar(txt):
            self.ed_link.clear()

    def _escolher_arquivos(self) -> None:
        arqs, _ = QFileDialog.getOpenFileNames(self, t("escolher_arquivo").strip("📁 "), "", t("filtro_arquivos"))
        for a in arqs:
            self.adicionar(a)

    def dragEnterEvent(self, ev) -> None:
        if ev.mimeData().hasUrls() or ev.mimeData().hasText():
            ev.acceptProposedAction()

    def dropEvent(self, ev) -> None:
        md = ev.mimeData()
        if md.hasUrls():
            for u in md.urls():
                if u.isLocalFile():
                    if Path(u.toLocalFile()).is_file():
                        self.adicionar(u.toLocalFile())
                elif u.scheme() in ("http", "https"):
                    self.adicionar(u.toString())
        elif md.hasText() and youtube.parece_link(md.text().strip()):
            self.adicionar(md.text().strip())

    def adicionar(self, origem: str) -> bool:
        faixas = self._faixas_marcadas()
        if not faixas:
            return False
        tr = trabalho.Trabalho(origem=origem, faixas=faixas, formato=self.cb_formato.currentData() or "mp3")
        if not tr.eh_link:
            tr.titulo = Path(origem).stem
        self._enfileirar(tr)
        return True

    def _enfileirar(self, tr: trabalho.Trabalho) -> int:
        tid = next(self._ids)
        self.trabalhos[tid] = tr
        linha = LinhaTrabalho(self, tid, tr)
        item = QListWidgetItem()
        item.setSizeHint(linha.sizeHint())
        QTimer.singleShot(0, lambda: self._ajustar_altura(tid))
        self.lista.addItem(item)
        self.lista.setItemWidget(item, linha)
        self.linhas[tid] = (item, linha)
        self.lista.scrollToItem(item)
        self._fila.append(tid)
        self._atualizar_vazia()
        self._proximo()
        return tid

    # ------------------------------------------------------------ fila
    def _proximo(self) -> None:
        if self._rodando is not None or not self._fila:
            return
        tid = self._fila.pop(0)
        tr = self.trabalhos[tid]
        tr.estado, tr.progresso, tr.etapa = "rodando", 0.0, ""
        self._rodando = tid
        self._redesenhar(tid)
        threading.Thread(target=self._rodar, args=(tid, tr), daemon=True).start()

    def _rodar(self, tid: int, tr: trabalho.Trabalho) -> None:
        try:
            trabalho.executar(tr, lambda etapa, f: self.s.prog.emit(tid, etapa, f),
                              lambda: tid in self._cancelar)
            tr.estado = "pronto"
        except trabalho.Cancelado:
            tr.estado = "cancelado"
        except Exception as e:  # noqa: BLE001
            log.exception("separação falhou: %s", tr.origem)
            tr.estado, tr.erro = "erro", str(e) or e.__class__.__name__
        self.s.fim.emit(tid)

    def _prog(self, tid: int, etapa: str, f: float) -> None:
        tr = self.trabalhos.get(tid)
        if tr is None:
            return
        tr.etapa, tr.progresso = etapa, f
        par = self.linhas.get(tid)
        if par:
            par[1].lb_titulo.setText(tr.titulo or tr.origem)
            par[1].lb_etapa.setText(etapa)
            par[1].barra.setValue(int(tr.progresso * 1000))

    def _fim(self, tid: int) -> None:
        self._cancelar.discard(tid)
        if self._rodando == tid:
            self._rodando = None
        self._redesenhar(tid)
        self._mostrar_ia()
        self._atualizar_vazia()
        self._proximo()
        if tid in self._karaoke_depois:      # separou de novo com as 3 faixas pra fazer o karaokê
            self._karaoke_depois.discard(tid)
            tr = self.trabalhos.get(tid)
            if tr is not None and tr.estado == "pronto":
                QTimer.singleShot(0, lambda: self.criar_karaoke(tid))

    def _redesenhar(self, tid: int) -> None:
        par = self.linhas.get(tid)
        if par:
            par[1].atualizar()
            self._ajustar_altura(tid)
            # os botões novos só entram na conta do layout depois que o Qt processa os eventos
            QTimer.singleShot(0, lambda: self._ajustar_altura(tid))

    def _ajustar_altura(self, tid: int) -> None:
        par = self.linhas.get(tid)
        if par:
            par[1].layout().invalidate()
            par[1].layout().activate()
            par[0].setSizeHint(par[1].minimumSizeHint().expandedTo(par[1].sizeHint()))

    def cancelar(self, tid: int) -> None:
        tr = self.trabalhos.get(tid)
        if tr is None:
            return
        if tid in self._fila:
            self._fila.remove(tid)
            tr.estado = "cancelado"
            self._redesenhar(tid)
            self._atualizar_vazia()
        elif self._rodando == tid:
            self._cancelar.add(tid)

    def tirar(self, tid: int) -> None:
        if self._rodando == tid:
            return
        if tid in self._fila:
            self._fila.remove(tid)
        par = self.linhas.pop(tid, None)
        self.trabalhos.pop(tid, None)
        if par:
            self.lista.takeItem(self.lista.row(par[0]))
            par[1].deleteLater()
        self._atualizar_vazia()

    def tentar_de_novo(self, tid: int) -> None:
        tr = self.trabalhos.get(tid)
        if tr is None or tr.estado not in ("erro", "cancelado"):
            return
        tr.estado, tr.erro, tr.progresso = "esperando", "", 0.0
        self._fila.append(tid)
        self._redesenhar(tid)
        self._proximo()

    # ------------------------------------------------------------ karaokê
    def criar_karaoke(self, tid: int) -> None:
        from . import editor
        tr = self.trabalhos.get(tid)
        if tr is None or tr.estado != "pronto":
            return
        faixas = {k: tr.arquivos[k] for k in ("lead", "backing", "instrumental") if k in tr.arquivos}
        if len(faixas) < 3 and tr.pasta:
            from . import karaoke
            faixas = {**karaoke.projeto_de_faixas(tr.pasta), **faixas}
        if len(faixas) < 3:
            if QMessageBox.question(self, t("ck_titulo"), t("ck_precisa_3")) == QMessageBox.Yes:
                novo = trabalho.Trabalho(origem=tr.origem, faixas=["lead", "backing", "instrumental"],
                                         formato=tr.formato, titulo=tr.titulo)
                self._karaoke_depois.add(self._enfileirar(novo))
            return
        editor.criar(self, tr.titulo or Path(tr.origem).stem, tr.origem, faixas, tr.pasta or faixas["lead"].parent)

    def _abrir_projeto(self) -> None:
        from . import editor
        editor.abrir_arquivo(self)

    def _limpar_prontos(self) -> None:
        for tid, tr in list(self.trabalhos.items()):
            if tr.estado in ("pronto", "erro", "cancelado"):
                self.tirar(tid)

    def rodando(self) -> bool:
        return self._rodando is not None or bool(self._fila)

    def closeEvent(self, ev) -> None:
        if self.rodando():
            r = QMessageBox.question(self, t("titulo_app"), t("fechar_rodando"))
            if r != QMessageBox.Yes:
                ev.ignore()
                return
            if self._rodando is not None:
                self._cancelar.add(self._rodando)
            self._fila.clear()
        config.set("geometria", bytes(self.saveGeometry()).hex())
        super().closeEvent(ev)

    # ------------------------------------------------------------ atualização
    def _verificar_updates(self) -> None:
        def rodar() -> None:
            youtube.atualizar_ytdlp()
            if not config.get("verificar_updates"):
                return
            try:
                nov = atualizacao.verificar()
            except Exception as e:  # noqa: BLE001
                log.info("não deu pra ver se tem versão nova: %s", e)
                return
            if nov and nov.versao != config.get("pular_versao"):
                self.s.novidade.emit(nov)
        threading.Thread(target=rodar, daemon=True).start()

    def _mostrar_novidade(self, nov: atualizacao.Novidade) -> None:
        self._novidade = nov
        caixa = QMessageBox(self)
        caixa.setWindowTitle(t("update_titulo"))
        if atualizacao.modo() == "fonte":
            caixa.setText(t("update_fonte", v=nov.versao))
            caixa.addButton(QMessageBox.Ok)
            caixa.exec()
            QDesktopServices.openUrl(QUrl(nov.pagina))
            return
        caixa.setText(t("update_texto", v=nov.versao, atual=VERSAO))
        b_sim = caixa.addButton(t("update_sim"), QMessageBox.AcceptRole)
        caixa.addButton(t("update_depois"), QMessageBox.RejectRole)
        b_pular = caixa.addButton(t("update_pular"), QMessageBox.DestructiveRole)
        caixa.exec()
        if caixa.clickedButton() is b_pular:
            config.set("pular_versao", nov.versao)
        elif caixa.clickedButton() is b_sim:
            def baixar() -> None:
                try:
                    fn = atualizacao.aplicar(nov, lambda f: self.s.upd_prog.emit(int(f * 100)))
                    self.s.upd_fim.emit(fn, "")
                except Exception as e:  # noqa: BLE001
                    self.s.upd_fim.emit(None, str(e))
            threading.Thread(target=baixar, daemon=True).start()

    def _upd_fim(self, fn, erro: str) -> None:
        if erro or fn is None:
            self.statusBar().clearMessage()
            QMessageBox.warning(self, t("update_titulo"), t("update_erro", e=erro))
            return
        if self.rodando():                   # termina o que está no meio antes de trocar
            QTimer.singleShot(3000, lambda: self._upd_fim(fn, ""))
            return
        config.set("geometria", bytes(self.saveGeometry()).hex())
        fn()
        from PySide6.QtWidgets import QApplication
        QApplication.quit()
