"""Desenha o vídeo de karaokê (QPainter) e gera o MP4 (ffmpeg).

O mesmo desenho serve pra prévia do editor e pro arquivo final, então o que se vê é o que sai.

Como a letra anda (jeito PartyTymePT): duas linhas, uma em cima e outra embaixo, alternando. A linha
seguinte aparece no lugar da que acabou de ser cantada; cada sílaba pinta de amarelo da esquerda pra
direita no tempo dela. Nos trechos só instrumentais as linhas saem, aparece uma barra que vai
esvaziando e, perto da volta do canto, a próxima dupla entra com três pontinhos de contagem.
"""
from __future__ import annotations

import logging
import math
import subprocess
from bisect import bisect_right
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QRadialGradient)

from . import caminhos
from .ia import Cancelado, _SEM_JANELA, _ffmpeg
from .projeto import Linha, Projeto

log = logging.getLogger(__name__)

ANTES = 4.0          # a linha aparece até 4 s antes de ser cantada
FICA = 1.2           # e fica 1,2 s depois de cantada quando não tem outra pra entrar no lugar
GAP_INSTRUMENTAL = 7.0
ANIM = 0.35          # duração da entrada/saída
_fontes_ok = False


def carregar_fontes() -> None:
    global _fontes_ok
    if _fontes_ok:
        return
    _fontes_ok = True
    for f in caminhos.pasta_recursos().glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))


def _suave(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


class _LinhaPronta:
    """Uma linha já medida: caminho do texto e onde cada sílaba começa e termina na horizontal."""

    def __init__(self, linha: Linha, fonte: QFont, largura_max: float, parenteses: bool) -> None:
        self.linha = linha
        fm = QFontMetricsF(fonte)
        partes: list[tuple[str, float, float]] = []    # (texto, ini, fim) com os espaços grudados
        palavras = linha.palavras
        for i, p in enumerate(palavras):
            for j, s in enumerate(p.silabas):
                partes.append((s.texto + (" " if j == len(p.silabas) - 1 and i < len(palavras) - 1 else ""),
                               s.ini, s.fim))
        abre, fecha = ("(", ")") if parenteses else ("", "")
        texto = abre + "".join(t for t, _, _ in partes) + fecha
        largura = fm.horizontalAdvance(texto)
        escala = min(1.0, largura_max / largura) if largura > 0 else 1.0
        if escala < 1.0:
            fonte = QFont(fonte)
            fonte.setPixelSize(max(8, int(fonte.pixelSize() * escala)))
            fm = QFontMetricsF(fonte)
            largura = fm.horizontalAdvance(texto)
        self.fonte = fonte
        self.largura = largura
        self.altura = fm.height()
        self.subida = fm.ascent()
        self.caminho = QPainterPath()
        self.caminho.addText(0, 0, fonte, texto)
        # x de cada sílaba (sem o espaço no fim, pra pintura não "andar" no vazio)
        self.trechos: list[tuple[float, float, float, float]] = []   # x0, x1, ini, fim
        x = fm.horizontalAdvance(abre)
        for t, a, b in partes:
            x1 = x + fm.horizontalAdvance(t.rstrip())
            self.trechos.append((x, x1, a, b))
            x += fm.horizontalAdvance(t)
        self.x_fim = x + fm.horizontalAdvance(fecha)
        self.inis = [a for _, _, a, _ in self.trechos]

    def pintado_ate(self, t: float) -> float:
        """Até que x a linha já está pintada no tempo t."""
        k = bisect_right(self.inis, t) - 1
        if k < 0:
            return 0.0
        x0, x1, a, b = self.trechos[k]
        if t >= b:
            if k + 1 >= len(self.trechos):
                return self.x_fim
            return x1
        return x0 + (x1 - x0) * (t - a) / max(0.01, b - a)


class Desenhista:
    def __init__(self, projeto: Projeto, largura: int, altura: int) -> None:
        carregar_fontes()
        self.p = projeto
        self.W, self.H = largura, altura
        self.s = altura / 1080.0
        self._fundo_base: QImage | None = None
        self._img_fundo: QImage | None = None
        self._logo: QImage | None = None
        self.atualizar()

    # ------------------------------------------------------------------ preparo
    def atualizar(self) -> None:
        """Chamar depois de mudar letra, tempos ou estilo."""
        e = self.p.estilo
        self.fonte = QFont(e.get("fonte") or "Russo One")
        self.fonte.setPixelSize(max(10, int(e.get("tamanho", 64) * self.s)))
        self.fonte_b = QFont(self.fonte)
        self.fonte_b.setPixelSize(max(8, int(self.fonte.pixelSize() * 0.72)))
        larg = self.W * 0.9
        par = e.get("backing_estilo", "parenteses") == "parenteses"
        self.lead = [_LinhaPronta(l, self.fonte, larg, False) for l in self.p.lead()]
        self.back = [_LinhaPronta(l, self.fonte_b, larg, par) for l in self.p.backing()]
        self._agenda()
        self._fundo_base = None
        self._img_fundo = None

    def _agenda(self) -> None:
        """Quando cada linha principal aparece e some (vale pras duas posições alternadas)."""
        n = len(self.lead)
        ini = [lp.linha.ini for lp in self.lead]
        fim = [lp.linha.fim for lp in self.lead]
        mostra = [0.0] * n
        for i in range(n):
            if i == 0 or ini[i] - fim[i - 1] >= GAP_INSTRUMENTAL:
                m = ini[i] - ANTES                   # 1ª depois de instrumental: entra com antecedência
            else:
                livre = fim[i - 2] + 0.12 if i >= 2 else 0.0   # quando o lugar dela (cima/baixo) vaga
                m = max(livre, mostra[i - 1], ini[i] - 10.0)
            mostra[i] = max(0.0, min(m, ini[i] - 0.25))
        some = [0.0] * n
        for i in range(n):
            if i + 2 < n and mostra[i + 2] - fim[i] < 2.0:
                some[i] = mostra[i + 2]
            else:
                some[i] = fim[i] + FICA
            if i + 1 < n and ini[i + 1] - fim[i] >= GAP_INSTRUMENTAL:
                some[i] = min(some[i], fim[i] + FICA)
        self.mostra, self.some = mostra, some
        # trechos instrumentais (inclusive antes da 1ª linha)
        self.instrumentais: list[tuple[float, float]] = []
        ultimo = 0.0
        for i in range(n):
            if ini[i] - ultimo >= GAP_INSTRUMENTAL:
                self.instrumentais.append((ultimo, ini[i]))
            ultimo = max(ultimo, fim[i])
        self.primeira = ini[0] if n else 0.0

    # ------------------------------------------------------------------ fundo
    def _gerar_fundo_base(self) -> QImage:
        f = self.p.fundo
        img = QImage(self.W, self.H, QImage.Format_RGB32)
        img.fill(QColor("#000000"))
        q = QPainter(img)
        q.setRenderHint(QPainter.Antialiasing)
        tipo = f.get("tipo", "tema")
        foto = f.get("imagem") if tipo == "imagem" else f.get("quadro") if tipo == "video" else ""
        if foto and Path(foto).is_file():   # vídeo: na prévia vai um quadro parado; no MP4, o vídeo de verdade
            src = QImage(foto)
            if not src.isNull():
                esc = max(self.W / src.width(), self.H / src.height())
                w, h = src.width() * esc, src.height() * esc
                q.drawImage(QRectF((self.W - w) / 2, (self.H - h) / 2, w, h), src)
                q.fillRect(0, 0, self.W, self.H, QColor(0, 0, 0, int(255 * float(f.get("escurecer", 0.55)))))
        elif tipo != "video":
            g = QLinearGradient(0, 0, self.W, self.H)
            g.setColorAt(0, QColor(f.get("cor1") or "#1B1446"))
            g.setColorAt(1, QColor(f.get("cor2") or "#6A2C91"))
            q.fillRect(0, 0, self.W, self.H, g)
        q.end()
        return img

    def desenhar_fundo(self, q: QPainter, t: float) -> None:
        if self._fundo_base is None:
            self._fundo_base = self._gerar_fundo_base()
        q.drawImage(0, 0, self._fundo_base)
        if self.p.fundo.get("tipo", "tema") == "tema":   # bolhas de luz andando devagar
            q.setPen(Qt.NoPen)
            for k in range(7):
                fx = 0.5 + 0.42 * math.sin(t * (0.05 + k * 0.011) + k * 1.7)
                fy = 0.5 + 0.38 * math.cos(t * (0.04 + k * 0.009) + k * 2.3)
                r = self.H * (0.18 + 0.06 * (k % 3))
                g = QRadialGradient(QPointF(fx * self.W, fy * self.H), r)
                cor = QColor(["#FF8FD1", "#7FD8FF", "#FFD21F", "#B58CFF"][k % 4])
                cor.setAlpha(34)
                g.setColorAt(0, cor)
                cor.setAlpha(0)
                g.setColorAt(1, cor)
                q.setBrush(g)
                q.drawEllipse(QPointF(fx * self.W, fy * self.H), r, r)

    # ------------------------------------------------------------------ letra
    def _texto(self, q: QPainter, lp: _LinhaPronta, cx: float, base: float, t: float, alfa: float,
               cor: str, cor_pint: str, dx: float = 0.0, esc: float = 1.0) -> None:
        e = self.p.estilo
        q.save()
        q.setOpacity(alfa)
        x0 = cx - lp.largura / 2
        q.translate(x0 + lp.largura / 2 + dx, base)
        if esc != 1.0:
            q.scale(esc, esc)
        q.translate(-lp.largura / 2, 0)
        contorno = max(1.0, float(e.get("contorno", 6)) * self.s * lp.fonte.pixelSize() / max(1, self.fonte.pixelSize()))
        q.setPen(QPen(QColor(e.get("cor_contorno", "#101018")), contorno * 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        q.setBrush(Qt.NoBrush)
        q.drawPath(lp.caminho)
        q.setPen(Qt.NoPen)
        q.setBrush(QColor(cor))
        q.drawPath(lp.caminho)
        x = lp.pintado_ate(t)
        if x > 0:
            q.setClipRect(QRectF(-10, -lp.altura * 2, x + 10, lp.altura * 4))
            q.setBrush(QColor(cor_pint))
            q.drawPath(lp.caminho)
        q.restore()

    def _anim(self, t: float, mostra: float, some: float) -> tuple[float, float, float]:
        """(alfa, deslocamento x, escala) da entrada/saída conforme o estilo de transição."""
        ent = _suave((t - mostra) / ANIM)
        sai = _suave((some - t) / ANIM)
        k = min(ent, sai)
        estilo = self.p.estilo.get("transicao", "deslizar")
        if estilo == "deslizar":
            dx = (1 - ent) * self.W * 0.08 - (1 - sai) * self.W * 0.08
            return k, dx, 1.0
        if estilo == "zoom":
            return k, 0.0, 0.85 + 0.15 * k
        return k, 0.0, 1.0

    def desenhar_letra(self, q: QPainter, t: float) -> None:
        e = self.p.estilo
        q.setRenderHint(QPainter.Antialiasing)
        q.setRenderHint(QPainter.TextAntialiasing)
        cx = self.W / 2
        alt = self.fonte.pixelSize() * 1.45
        y0 = self.H * float(e.get("altura", 0.70))
        bases = (y0, y0 + alt)
        for i, lp in enumerate(self.lead):
            if not (self.mostra[i] <= t <= self.some[i]):
                continue
            alfa, dx, esc = self._anim(t, self.mostra[i], self.some[i])
            self._texto(q, lp, cx, bases[i % 2], t, alfa, e.get("cor_texto", "#FFFFFF"),
                        e.get("cor_pintada", "#FFD21F"), dx, esc)
            # contagem: 3 pontinhos antes da 1ª linha depois de um instrumental
            if e.get("contagem", True) and self._depois_de_instrumental(i) and lp.linha.ini - 3.2 <= t < lp.linha.ini:
                falta = lp.linha.ini - t
                r = self.fonte.pixelSize() * 0.13
                xl = cx - lp.largura / 2 + dx
                for k in range(3):
                    if falta > k + 0.05:
                        q.setPen(QPen(QColor(e.get("cor_contorno", "#101018")), r * 0.6))
                        q.setBrush(QColor(e.get("cor_pintada", "#FFD21F")))
                        q.drawEllipse(QPointF(xl + r * 1.2 + k * r * 3.2, bases[i % 2] - lp.subida - r * 2.4), r, r)
        # backing: em cima da 1ª linha, menor
        yb = y0 - alt * 0.95
        for lp in self.back:
            mostra, some = lp.linha.ini - 1.2, lp.linha.fim + 0.8
            if mostra <= t <= some:
                alfa, dx, esc = self._anim(t, mostra, some)
                self._texto(q, lp, cx, yb, t, alfa, e.get("cor_backing", "#7FD8FF"),
                            e.get("cor_backing_pintada", "#FF8FD1"), dx, esc)
        self._desenhar_instrumental(q, t)

    def _depois_de_instrumental(self, i: int) -> bool:
        ini = self.lead[i].linha.ini
        return any(abs(b - ini) < 0.01 for _, b in self.instrumentais)

    def _desenhar_instrumental(self, q: QPainter, t: float) -> None:
        e = self.p.estilo
        for a, b in self.instrumentais:
            ini_barra = a + (FICA + 0.3 if a > 0 else 0.0)
            if a == 0 and e.get("abertura", True):
                ini_barra = max(ini_barra, self._fim_abertura())
            fim_barra = b - ANTES - 0.2
            if not (ini_barra <= t <= fim_barra) or fim_barra - ini_barra < 2.0:
                continue
            alfa = min(_suave((t - ini_barra) / ANIM), _suave((fim_barra - t) / ANIM))
            frac = 1 - (t - ini_barra) / (fim_barra - ini_barra)
            w, h = self.W * 0.36, max(6.0, 14 * self.s)
            x, y = (self.W - w) / 2, self.H * float(e.get("altura", 0.70)) + self.fonte.pixelSize() * 0.4
            q.save()
            q.setOpacity(alfa)
            q.setPen(QPen(QColor(e.get("cor_contorno", "#101018")), 3 * self.s))
            q.setBrush(QColor(255, 255, 255, 60))
            q.drawRoundedRect(QRectF(x, y, w, h), h / 2, h / 2)
            q.setPen(Qt.NoPen)
            q.setBrush(QColor(e.get("cor_pintada", "#FFD21F")))
            q.drawRoundedRect(QRectF(x, y, max(h, w * frac), h), h / 2, h / 2)
            f = QFont(self.fonte)
            f.setPixelSize(int(self.fonte.pixelSize() * 0.6))
            q.setFont(f)
            q.setPen(QColor(e.get("cor_texto", "#FFFFFF")))
            q.drawText(QRectF(0, y - f.pixelSize() * 1.9, self.W, f.pixelSize() * 1.6), Qt.AlignCenter,
                       str(int(math.ceil(b - t))))
            q.restore()

    def _fim_abertura(self) -> float:
        return max(3.0, min(8.0, self.primeira - 1.0))

    def desenhar_abertura(self, q: QPainter, t: float) -> None:
        if not self.p.estilo.get("abertura", True):
            return
        fim = self._fim_abertura()
        if t > fim:
            return
        alfa = min(_suave(t / 0.6), _suave((fim - t) / 0.6))
        e = self.p.estilo
        q.save()
        q.setOpacity(alfa)
        f = QFont(self.fonte)
        f.setPixelSize(int(self.fonte.pixelSize() * 1.35))
        for texto, fonte, y, cor in ((self.p.titulo, f, self.H * 0.40, e.get("cor_pintada", "#FFD21F")),
                                     (self.p.artista, self.fonte, self.H * 0.40 + f.pixelSize() * 1.25,
                                      e.get("cor_texto", "#FFFFFF"))):
            if not texto:
                continue
            fm = QFontMetricsF(fonte)
            larg = fm.horizontalAdvance(texto)
            if larg > self.W * 0.9:
                fonte = QFont(fonte)
                fonte.setPixelSize(int(fonte.pixelSize() * self.W * 0.9 / larg))
                larg = QFontMetricsF(fonte).horizontalAdvance(texto)
            cam = QPainterPath()
            cam.addText((self.W - larg) / 2, y, fonte, texto)
            q.setPen(QPen(QColor(e.get("cor_contorno", "#101018")), 10 * self.s, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            q.setBrush(Qt.NoBrush)
            q.drawPath(cam)
            q.setPen(Qt.NoPen)
            q.setBrush(QColor(cor))
            q.drawPath(cam)
        q.restore()

    def desenhar_logo(self, q: QPainter) -> None:
        if not self.p.estilo.get("logo", True):
            return
        if self._logo is None:
            src = QImage(str(caminhos.recurso("icone.png")))
            lado = int(self.H * 0.075)
            self._logo = src.scaled(lado, lado, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        q.save()
        q.setOpacity(0.85)
        m = int(self.H * 0.03)
        q.drawImage(self.W - self._logo.width() - m, self.H - self._logo.height() - m, self._logo)
        q.restore()

    # ------------------------------------------------------------------ quadro inteiro
    def quadro(self, t: float, com_fundo: bool = True) -> QImage:
        img = QImage(self.W, self.H, QImage.Format_RGBA8888_Premultiplied if not com_fundo else QImage.Format_RGB32)
        img.fill(Qt.transparent if not com_fundo else Qt.black)
        q = QPainter(img)
        self.desenhar(q, t, com_fundo)
        q.end()
        return img

    def desenhar(self, q: QPainter, t: float, com_fundo: bool = True) -> None:
        if com_fundo:
            self.desenhar_fundo(q, t)
        self.desenhar_abertura(q, t)
        self.desenhar_letra(q, t)
        self.desenhar_logo(q)


# ============================================================ MP4
_ENCODER: str | None = None


def escolher_encoder() -> list[str]:
    """Placa de vídeo quando dá (NVIDIA, AMD, Intel), senão x264 no processador."""
    global _ENCODER
    if _ENCODER is None:
        _ENCODER = "libx264"
        for enc in ("h264_nvenc", "h264_amf", "h264_qsv"):
            r = subprocess.run([_ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=256x144:d=0.2",
                                "-c:v", enc, "-f", "null", "-"], capture_output=True, creationflags=_SEM_JANELA)
            if r.returncode == 0:
                _ENCODER = enc
                break
        log.info("encoder de vídeo: %s", _ENCODER)
    if _ENCODER == "libx264":
        return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"]
    if _ENCODER == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "21", "-b:v", "0"]
    if _ENCODER == "h264_amf":
        return ["-c:v", "h264_amf", "-quality", "quality", "-rc", "cqp", "-qp_i", "20", "-qp_p", "22"]
    return ["-c:v", "h264_qsv", "-global_quality", "21"]


def exportar(projeto: Projeto, destino: Path, progresso: Callable[[float], None] = lambda f: None,
             cancelado: Callable[[], bool] = lambda: False, ate: float | None = None) -> Path:
    """Gera o MP4. Faixa 1 = karaokê (instrumental, com ou sem backing); faixa 2 = voz guia (original)."""
    s = projeto.saida
    altura = int(s.get("altura", 1080))
    largura = int(round(altura * 16 / 9 / 2) * 2)
    fps = int(s.get("fps", 30))
    dur = float(ate or projeto.duracao)
    inst, back, lead = projeto.audio("instrumental"), projeto.audio("backing"), projeto.audio("lead")
    if not inst:
        raise RuntimeError("o projeto não tem o instrumental (o arquivo foi apagado ou movido?)")
    video_fundo = projeto.fundo.get("tipo") == "video" and projeto.fundo.get("video") and \
        Path(projeto.fundo["video"]).is_file()
    des = Desenhista(projeto, largura, altura)
    destino = Path(destino)
    tmp = destino.with_name(destino.stem + ".tmp" + destino.suffix)
    cmd = [_ffmpeg(), "-v", "error", "-y"]
    # entrada 0: os quadros desenhados aqui
    cmd += ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{largura}x{altura}", "-r", str(fps), "-i", "-"]
    entradas = 1
    if video_fundo:
        cmd += ["-stream_loop", "-1", "-i", projeto.fundo["video"]]
        i_video = entradas
        entradas += 1
    cmd += ["-i", str(inst)]
    i_inst = entradas
    entradas += 1
    i_back = i_lead = None
    if back:
        cmd += ["-i", str(back)]
        i_back = entradas
        entradas += 1
    if lead:
        cmd += ["-i", str(lead)]
        i_lead = entradas
        entradas += 1
    filtros = []
    if video_fundo:
        k = 1 - float(projeto.fundo.get("escurecer", 0.55))
        filtros.append(f"[{i_video}:v]scale={largura}:{altura}:force_original_aspect_ratio=increase,"
                       f"crop={largura}:{altura},fps={fps},colorchannelmixer=rr={k:.2f}:gg={k:.2f}:bb={k:.2f}[bg]")
        filtros.append("[bg][0:v]overlay=format=auto,format=yuv420p[v]")
    else:
        filtros.append("[0:v]format=yuv420p[v]")
    com_backing = s.get("audio", "backing") == "backing" and i_back is not None
    if com_backing:
        filtros.append(f"[{i_inst}:a][{i_back}:a]amix=inputs=2:normalize=0:duration=longest[ka]")
    else:
        filtros.append(f"[{i_inst}:a]anull[ka]")
    guia = s.get("voz_guia", True) and i_lead is not None
    if guia:
        partes = [f"[{i_inst}:a]"] + ([f"[{i_back}:a]"] if i_back is not None else []) + [f"[{i_lead}:a]"]
        filtros.append("".join(partes) + f"amix=inputs={len(partes)}:normalize=0:duration=longest[ga]")
    cmd += ["-filter_complex", ";".join(filtros), "-map", "[v]", "-map", "[ka]"]
    if guia:
        cmd += ["-map", "[ga]"]
    cmd += escolher_encoder() + ["-pix_fmt", "yuv420p", "-r", str(fps),
                                 "-c:a", "aac", "-b:a", "256k", "-t", f"{dur:.3f}",
                                 "-metadata", f"title={projeto.titulo}", "-metadata", f"artist={projeto.artista}",
                                 "-metadata:s:a:0", "title=Karaokê", "-metadata:s:a:0", "language=por"]
    if guia:
        cmd += ["-metadata:s:a:1", "title=Voz guia", "-disposition:a:1", "0"]
    cmd += ["-movflags", "+faststart", str(tmp)]
    log.info("exportar: %s", " ".join(cmd))
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_SEM_JANELA)
    total = int(dur * fps)
    img = QImage(largura, altura, QImage.Format_RGBA8888_Premultiplied if video_fundo else QImage.Format_RGBA8888)
    try:
        for n in range(total):
            if cancelado():
                raise Cancelado()
            t = n / fps
            img.fill(Qt.transparent if video_fundo else Qt.black)
            q = QPainter(img)
            des.desenhar(q, t, com_fundo=not video_fundo)
            q.end()
            if video_fundo:   # o overlay do ffmpeg quer alfa "reto"
                quadro = img.convertToFormat(QImage.Format_RGBA8888)
            else:
                quadro = img
            proc.stdin.write(bytes(quadro.constBits()))
            if n % 15 == 0:
                progresso(n / total)
        proc.stdin.close()
        erro = proc.stderr.read().decode("utf-8", "replace")
        if proc.wait() != 0:
            raise RuntimeError("o ffmpeg falhou ao gerar o vídeo: " + (erro.strip().splitlines() or ["?"])[-1])
    except BaseException:
        try:
            proc.kill()
        except OSError:
            pass
        proc.wait()
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(destino)
    progresso(1.0)
    return destino
