"""Abre o FurArte Separa (python rodar.py  ou  python -m furarte_separa)."""
from __future__ import annotations

import faulthandler
import logging
import os
import sys
import threading
import time
import traceback

if sys.platform.startswith("linux") and getattr(sys, "frozen", False):
    # AppImage: plugins de tema do sistema (qt6ct, KDE, GTK) são de outra versão do Qt e derrubam o app
    _meu = getattr(sys, "_MEIPASS", "")
    _pp = [x for x in os.environ.get("QT_PLUGIN_PATH", "").split(os.pathsep) if x and _meu and x.startswith(_meu)]
    if _pp:
        os.environ["QT_PLUGIN_PATH"] = os.pathsep.join(_pp)
    else:
        os.environ.pop("QT_PLUGIN_PATH", None)
    for _k in ("QT_QPA_PLATFORMTHEME", "QT_STYLE_OVERRIDE"):
        os.environ.pop(_k, None)

from PySide6.QtCore import QLibraryInfo, Qt, QtMsgType, QTranslator, Signal, qInstallMessageHandler
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox, QProgressBar, QVBoxLayout

from . import VERSAO, caminhos, config, dependencias, estilo, ia
from .textos import definir_idioma, idioma, t


class DialogoDependencias(QDialog):
    _prog = Signal(str, float)
    _fim = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(t("deps_titulo"))
        self.setWindowIcon(QIcon(caminhos.recurso("icone.png")))
        self.setMinimumWidth(440)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        v = QVBoxLayout(self)
        txt = QLabel(t("deps_texto"))
        txt.setWordWrap(True)
        v.addWidget(txt)
        self.lb = QLabel("")
        v.addWidget(self.lb)
        self.barra = QProgressBar()
        self.barra.setRange(0, 1000)
        v.addWidget(self.barra)
        self.erro = ""
        self._prog.connect(self._mostrar)
        self._fim.connect(self._acabou)
        threading.Thread(target=self._rodar, daemon=True).start()

    def _mostrar(self, etapa: str, f: float) -> None:
        self.lb.setText(t("deps_baixando", x=etapa))
        self.barra.setValue(int(f * 1000))

    def _rodar(self) -> None:
        for nome, fn in dependencias.ETAPAS:
            try:
                self._prog.emit(nome, 0.0)
                fn(lambda e, f: self._prog.emit(e, f))
            except Exception as e:  # noqa: BLE001
                logging.getLogger("furarte").exception("baixando %s", nome)
                self._fim.emit(t("deps_erro", x=nome, e=e))
                return
        self._fim.emit("")

    def _acabou(self, erro: str) -> None:
        self.erro = erro
        if erro:
            self.reject()
        else:
            self.accept()

    def closeEvent(self, ev) -> None:
        ev.ignore()   # não dá pra fechar no meio do download


_crash = None


def _log() -> None:
    """furarte.log na pasta de dados (o .exe não tem console): ajuda a descobrir problema de quem usa."""
    global _crash
    arq = caminhos.pasta_dados() / "furarte.log"
    try:
        if arq.is_file() and arq.stat().st_size > 2_000_000:
            arq.replace(arq.with_suffix(".log.old"))
    except OSError:
        pass
    logging.basicConfig(filename=arq, level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    def erro(tipo, valor, tb):
        logging.getLogger("furarte").error("erro não tratado: %s", "".join(traceback.format_exception(tipo, valor, tb)))
        sys.__excepthook__(tipo, valor, tb)
    sys.excepthook = erro
    try:
        cr = arq.with_name("furarte-crash.log")
        if cr.is_file() and cr.stat().st_size > 1_000_000:
            cr.replace(cr.with_suffix(".log.old"))
        _crash = open(cr, "a", encoding="utf-8", buffering=1)
        _crash.write(f"\n===== v{VERSAO} {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
        if sys.platform != "win32":
            faulthandler.enable(file=_crash, all_threads=True)
    except OSError:
        pass
    log_qt = logging.getLogger("qt")

    def msg_qt(tipo, ctx, texto):
        if tipo in (QtMsgType.QtDebugMsg, QtMsgType.QtInfoMsg):
            return
        (log_qt.error if tipo in (QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg) else log_qt.warning)(texto)
    qInstallMessageHandler(msg_qt)
    logging.getLogger("furarte").info("v%s · %s · python %s · %s", VERSAO, sys.platform, sys.version.split()[0],
                                      "exe" if getattr(sys, "frozen", False) else "fonte")


def main() -> int:
    _log()
    definir_idioma(config.get("idioma") or "")
    app = QApplication(sys.argv)
    app.setApplicationName("FurArteSepara")
    if idioma() == "pt":           # botões padrão do Qt (Sim/Não/Cancelar) em português
        tr = QTranslator(app)
        if tr.load("qtbase_pt_BR", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
            app.installTranslator(tr)
    app.setWindowIcon(QIcon(caminhos.recurso("icone.png")))
    app.setStyleSheet(estilo.folha())

    if dependencias.faltando():
        dlg = DialogoDependencias()
        dlg.exec()
        if dlg.erro or dependencias.faltando():
            QMessageBox.critical(None, t("erro"), dlg.erro or t("deps_erro", x=", ".join(dependencias.faltando()), e="?"))
            return 1
    if not ia.disponivel():
        QMessageBox.critical(None, t("erro"), t("ia_indisponivel"))
        return 1

    try:
        from .gui import JanelaPrincipal
        janela = JanelaPrincipal()
    except Exception:  # noqa: BLE001
        logging.getLogger("furarte").exception("não abriu a janela")
        QMessageBox.critical(None, t("erro"), traceback.format_exc())
        return 1
    janela.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
