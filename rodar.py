"""Ponto de entrada (também usado pelo PyInstaller): python rodar.py

python rodar.py --teste-ia <musica> <pasta>   separa sem abrir a janela (código 0 = gravou as 3 faixas)
python rodar.py --teste-janela <foto.png>     abre a janela e tira uma foto dela (código 0 = abriu)
python rodar.py --teste-gpu                   a IA tem como usar a placa de vídeo? (código 0 = sim)
python rodar.py --teste-host                  os programas do sistema (ffmpeg, python3, yt-dlp) rodam quando o app chama?
python rodar.py --teste-karaoke <pasta_das_faixas> <foto.png>
                                              Whisper + editor + 6 s de vídeo (código 0 = gerou o MP4)
"""
import os
import sys
from pathlib import Path

# O AppRun põe as bibliotecas do pacote no LD_LIBRARY_PATH. O carregador do Linux só lê essa variável quando
# o processo começa, então dá pra devolver o valor original agora: assim o ffmpeg, o yt-dlp, o xdg-open e
# qualquer outro programa do sistema que o app abrir não pegam as nossas libssl/libav* (de outra versão) e
# não quebram ("sem OpenSSL", "biblioteca do ffmpeg não encontrada").
if sys.platform.startswith("linux") and "FURARTE_LD_ORIGINAL" in os.environ:
    _ld = os.environ.pop("FURARTE_LD_ORIGINAL")
    if _ld == "-":
        os.environ.pop("LD_LIBRARY_PATH", None)
    else:
        os.environ["LD_LIBRARY_PATH"] = _ld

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


def _teste_host() -> int:
    """No AppImage: um programa do sistema aberto pelo app não pode pegar as bibliotecas do pacote."""
    import shutil
    import subprocess
    from furarte_separa import caminhos
    print("teste-host: LD_LIBRARY_PATH =", repr(os.environ.get("LD_LIBRARY_PATH")), flush=True)
    cod, rodou = 0, 0
    for cmd in (["ffmpeg", "-hide_banner", "-version"],
                ["python3", "-c", "import ssl, hashlib, urllib.request; print(ssl.OPENSSL_VERSION)"],
                ["yt-dlp", "--version"]):
        if not shutil.which(cmd[0]):
            print("teste-host:", cmd[0], "não instalado", flush=True)
            continue
        r = subprocess.run(cmd, capture_output=True, text=True)
        rodou += 1
        txt = (r.stdout + r.stderr).strip().splitlines()
        print(f"teste-host: {cmd[0]} -> {r.returncode} {txt[0] if r.returncode == 0 and txt else txt[-3:]}", flush=True)
        cod |= r.returncode != 0
    ff = caminhos.achar_ffmpeg()
    print("teste-host: ffmpeg do app =", ff, flush=True)
    if ff and shutil.which("ffmpeg") and Path(shutil.which("ffmpeg")) == ff:
        cod = 1
    return 3 if rodou == 0 else int(cod)


def _teste_karaoke(pasta: str, foto: str) -> int:
    import time
    from pathlib import Path
    from furarte_separa import app as _app
    from furarte_separa import config, dependencias
    _app._log()
    config.set("verificar_updates", False)
    dependencias.garantir_ffmpeg(lambda e, f: None)
    from PySide6.QtWidgets import QApplication
    from furarte_separa import editor, estilo, ia, karaoke, render
    qa = QApplication(sys.argv)
    qa.setStyleSheet(estilo.folha())
    render.carregar_fontes()
    faixas = karaoke.projeto_de_faixas(Path(pasta))
    print("teste-karaoke: faixas", sorted(faixas), flush=True)
    if len(faixas) < 3:
        return 2
    dur = ia.ler_audio(faixas["instrumental"]).shape[1] / ia.TAXA
    t0 = time.time()
    p = karaoke.montar("Teste", "FurArte", str(faixas["lead"]), {k: str(v) for k, v in faixas.items()}, dur,
                       "Um teste de karaokê\nCada sílaba pintando (devagar)\nE a última linha",
                       lambda e, f: None)
    print(f"teste-karaoke: whisper ok em {time.time() - t0:.0f} s, {len(p.linhas)} linhas", flush=True)
    p.salvar(Path(pasta) / "Teste - Karaokê.karaoke.json")
    ed = editor.Editor(p)
    ed.resize(1280, 800)
    ed.show()
    fim = time.time() + 30
    while ed.toc.n == 0 and time.time() < fim:
        qa.processEvents()
        time.sleep(0.02)
    print("teste-karaoke: áudio no editor", round(ed.toc.duracao, 1), "s", flush=True)
    ed.ir(min(3.0, dur / 2))
    qa.processEvents()
    ed.grab().save(foto)
    print("teste-karaoke: som", "ok" if ed.toc.tocar() else f"não tocou ({ed.toc.erro})", flush=True)
    ed.toc.pausar()
    p.saida["altura"] = 720
    t0 = time.time()
    mp4 = render.exportar(p, Path(pasta) / "Teste - Karaokê.mp4", ate=6.0)
    print(f"teste-karaoke: vídeo {mp4.stat().st_size // 1024} KB em {time.time() - t0:.0f} s "
          f"({' '.join(render.escolher_encoder()[:2])})", flush=True)
    ed.close()
    return 0 if mp4.is_file() and mp4.stat().st_size > 10_000 and ed.toc.duracao > 1 else 1


if __name__ == "__main__":
    if sys.argv[1:] == ["--teste-host"]:
        sys.exit(_teste_host())
    if len(sys.argv) == 4 and sys.argv[1] == "--teste-karaoke":
        sys.exit(_teste_karaoke(sys.argv[2], sys.argv[3]))
    if sys.argv[1:] == ["--teste-gpu"]:
        from furarte_separa import ia
        sys.exit(0 if ia.gpu_disponivel() else 1)
    if len(sys.argv) == 3 and sys.argv[1] == "--teste-janela":
        sys.exit(_teste_janela(sys.argv[2]))
    if len(sys.argv) == 4 and sys.argv[1] == "--teste-ia":
        sys.exit(_teste_ia(sys.argv[2], sys.argv[3]))
    from furarte_separa.app import main
    sys.exit(main())
