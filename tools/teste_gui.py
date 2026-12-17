"""Teste da janela de verdade: separa um link do YouTube e um arquivo local, confere a lista e os arquivos.

python tools/teste_gui.py <pasta_saida> <arquivo_de_audio> [link]
Imprime "GUI SAIU COM 0" quando deu tudo certo."""
import os
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("FURARTE_SEPARA_DATA", str(Path(tempfile.gettempdir()) / "furarte_separa_teste_gui"))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from furarte_separa import app as _app, config, estilo  # noqa: E402

saida = Path(sys.argv[1])
saida.mkdir(parents=True, exist_ok=True)
arquivo = sys.argv[2]
link = sys.argv[3] if len(sys.argv) > 3 else ""
_app._log()
config.set("verificar_updates", False)
config.set("pasta_saida", str(saida / "musicas"))
config.set("faixas", ["lead", "backing", "instrumental", "karaoke"])
config.set("formato", "mp3")
qa = QApplication(sys.argv)
qa.setStyleSheet(estilo.folha())
from furarte_separa import dependencias  # noqa: E402
if dependencias.faltando():
    print("baixando", dependencias.faltando(), flush=True)
    for nome, fn in dependencias.ETAPAS:
        fn(lambda e, f: None)
from furarte_separa.gui import JanelaPrincipal  # noqa: E402

falhas = []


def ok(cond, msg):
    print(("ok   " if cond else "FALHA ") + msg, flush=True)
    if not cond:
        falhas.append(msg)


j = JanelaPrincipal()
j.resize(860, 820)
j.show()


def passo1():
    j.ed_link.setText("isso não é link")
    from PySide6.QtWidgets import QMessageBox
    orig = QMessageBox.information
    QMessageBox.information = staticmethod(lambda *a, **k: ok(True, "texto sem link é recusado"))
    j._adicionar_link()
    QMessageBox.information = orig
    ok(j.lista.count() == 0, "nada entrou na lista")
    if link:
        j.ed_link.setText(link)
        j._adicionar_link()
        ok(j.ed_link.text() == "", "campo do link limpou")
    j.adicionar(arquivo)
    # um que vai ser cancelado na fila
    j.adicionar(arquivo)
    ult = max(j.trabalhos)
    j.cancelar(ult)
    ok(j.trabalhos[ult].estado == "cancelado", "cancelar na fila")
    QTimer.singleShot(1500, espera)


espera_n = {"n": 0}


def espera():
    espera_n["n"] += 1
    if j.rodando() and espera_n["n"] < 900:
        if espera_n["n"] % 20 == 0:
            for tid, tr in j.trabalhos.items():
                print(f"  {tid} {tr.estado} {tr.progresso * 100:.0f}% {tr.etapa}", flush=True)
        QTimer.singleShot(1000, espera)
        return
    conferir()


def conferir():
    trs = list(j.trabalhos.values())
    prontos = [tr for tr in trs if tr.estado == "pronto"]
    for tr in trs:
        print(f"  {tr.estado} {tr.titulo!r} erro={tr.erro!r} {tr.segundos:.0f}s", flush=True)
    ok(len(prontos) == (2 if link else 1), f"{len(prontos)} prontos")
    for tr in prontos:
        ok(set(tr.arquivos) == {"lead", "backing", "instrumental", "karaoke"}, f"4 faixas em {tr.titulo}")
        ok(all(p.is_file() and p.stat().st_size > 10_000 for p in tr.arquivos.values()), "arquivos gravados")
        ok(tr.pasta is not None and tr.pasta.parent == saida / "musicas", "pasta certa")
        ok(not list(tr.pasta.glob("*.tmp.*")), "sem sobra .tmp")
    if link:
        ok(not list((Path(os.environ["FURARTE_SEPARA_DATA"]) / "temp").iterdir()), "áudio baixado foi apagado")
    j.grab().save(str(saida / "janela_pronta.png"))
    # tentar de novo o cancelado e tirar da lista
    canc = [tid for tid, tr in j.trabalhos.items() if tr.estado == "cancelado"]
    if canc:
        j.tirar(canc[0])
        ok(canc[0] not in j.trabalhos, "tirar da lista")
    j._limpar_prontos()
    ok(j.lista.count() == 0, "limpar os prontos")
    print("GUI SAIU COM", 1 if falhas else 0, "| FALHAS:", ", ".join(falhas) or "nenhuma", flush=True)
    qa.exit(1 if falhas else 0)


QTimer.singleShot(800, passo1)
sys.exit(qa.exec())
