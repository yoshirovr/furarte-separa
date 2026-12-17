"""Ponto de entrada (também usado pelo PyInstaller): python rodar.py

python rodar.py --teste-ia <musica> <pasta>   separa sem abrir a janela (código 0 = gravou as 3 faixas)
python rodar.py --teste-janela <foto.png>     abre a janela e tira uma foto dela (código 0 = abriu)
python rodar.py --teste-gpu                   a IA tem como usar a placa de vídeo? (código 0 = sim)
"""
import os
import sys

# O Python do AppImage veio do Ubuntu e procura os certificados de HTTPS em /usr/lib/ssl, que o Fedora,
# o Arch e outros não têm (aí o download dos modelos falhava com CERTIFICATE_VERIFY_FAILED).
# Aponta pro arquivo de certificados do próprio sistema.
if sys.platform.startswith("linux") and not os.environ.get("SSL_CERT_FILE"):
    for _ca in ("/etc/ssl/certs/ca-certificates.crt",   # Debian, Ubuntu, Arch, Gentoo
                "/etc/pki/tls/certs/ca-bundle.crt",     # Fedora, RHEL
                "/etc/ssl/ca-bundle.pem",               # openSUSE
                "/etc/pki/tls/cacert.pem",
                "/etc/ssl/cert.pem"):                   # Alpine, Void
        if os.path.isfile(_ca):
            os.environ["SSL_CERT_FILE"] = _ca
            break


def _teste_ia(musica: str, pasta: str) -> int:
    from furarte_separa import app as _app
    from furarte_separa import config, dependencias, ia, trabalho
    _app._log()
    dependencias.garantir_ffmpeg(lambda e, f: None)
    if not ia.disponivel():
        print("teste-ia: onnxruntime não carregou", flush=True)
        return 2
    config.set("pasta_saida", pasta)
    tr = trabalho.Trabalho(origem=musica, faixas=["lead", "backing", "instrumental"], formato="mp3")
    trabalho.executar(tr, lambda etapa, f: print(f"teste-ia: {f * 100:5.1f}% {etapa}", flush=True))
    print("teste-ia: arquivos", sorted(p.name for p in tr.arquivos.values()), flush=True)
    return 0 if len(tr.arquivos) == 3 and all(p.is_file() for p in tr.arquivos.values()) else 1


def _teste_janela(foto: str) -> int:
    from furarte_separa import app as _app
    from furarte_separa import config
    _app._log()
    config.set("verificar_updates", False)
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from furarte_separa import estilo
    qa = QApplication(sys.argv)
    qa.setStyleSheet(estilo.folha())
    from furarte_separa.gui import JanelaPrincipal
    j = JanelaPrincipal()
    j.show()
    res = {"cod": 1}

    def foto_e_sai() -> None:
        j.grab().save(foto)
        res["cod"] = 0 if j.isVisible() else 1
        qa.quit()
    QTimer.singleShot(2500, foto_e_sai)
    qa.exec()
    print("teste-janela: código", res["cod"], flush=True)
    return res["cod"]


if __name__ == "__main__":
    if sys.argv[1:] == ["--teste-gpu"]:
        from furarte_separa import ia
        sys.exit(0 if ia.gpu_disponivel() else 1)
    if len(sys.argv) == 3 and sys.argv[1] == "--teste-janela":
        sys.exit(_teste_janela(sys.argv[2]))
    if len(sys.argv) == 4 and sys.argv[1] == "--teste-ia":
        sys.exit(_teste_ia(sys.argv[2], sys.argv[3]))
    from furarte_separa.app import main
    sys.exit(main())
