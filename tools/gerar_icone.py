"""Gera recursos/icone.png e icone.ico: a pata da FurArte com um selo de 3 faixas (lead, backing, instrumental).
python tools/gerar_icone.py <icone_da_pata.png>"""
import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen

app = QGuiApplication(sys.argv)
REC = Path(__file__).resolve().parent.parent / "furarte_separa" / "recursos"
pata = QImage(sys.argv[1]).scaled(512, 512, Qt.KeepAspectRatio, Qt.SmoothTransformation)
img = QImage(512, 512, QImage.Format_ARGB32_Premultiplied)
img.fill(Qt.transparent)
p = QPainter(img)
p.setRenderHint(QPainter.Antialiasing)
p.setRenderHint(QPainter.SmoothPixmapTransform)
p.drawImage(QRectF(0, 20, 460, 460 * pata.height() / pata.width()), pata)
# selo: círculo laranja da marca com 3 barras de onda
cx, cy, r = 400, 400, 104
g = QLinearGradient(cx, cy - r, cx, cy + r)
g.setColorAt(0, QColor("#E9824A"))
g.setColorAt(1, QColor("#B24D1E"))
p.setPen(QPen(QColor("#5A2A12"), 14))
p.setBrush(g)
p.drawEllipse(QRectF(cx - r, cy - r, 2 * r, 2 * r))
barras = [("#E58BD6", 0.95), ("#8C8EE8", 0.55), ("#8CCB7C", 0.75)]
largura, vao = 31, 14
x0 = cx - (3 * largura + 2 * vao) / 2
for i, (cor, alt) in enumerate(barras):
    h = 132 * alt
    x = x0 + i * (largura + vao)
    caminho = QPainterPath()
    caminho.addRoundedRect(QRectF(x, cy - h / 2, largura, h), 16, 16)
    p.setPen(QPen(QColor("#3A1A0A"), 6))
    p.setBrush(QColor(cor))
    p.drawPath(caminho)
p.end()
img.scaled(256, 256, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(str(REC / "icone.png"))
img.save(str(REC / "icone_512.png"))
from PIL import Image  # noqa: E402
Image.open(REC / "icone_512.png").save(REC / "icone.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
                                                                  (128, 128), (256, 256)])
(REC / "icone_512.png").unlink()
print("ok")
