# PyInstaller: um .exe (Windows) / uma pasta (Linux, vira AppImage)
# rodar da raiz do projeto: pyinstaller tools/empacotar/FurArteSepara.spec
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

RAIZ = Path(SPECPATH).parent.parent
LINUX = sys.platform.startswith("linux")

a = Analysis(
    [str(RAIZ / "rodar.py")],
    pathex=[str(RAIZ)],
    # Whisper (letra do karaokê): ctranslate2 + tokenizers + PyAV, e o VAD (silero, .onnx) que vem no faster_whisper
    binaries=collect_dynamic_libs("onnxruntime") + collect_dynamic_libs("ctranslate2") + collect_dynamic_libs("av"),
    datas=[(str(RAIZ / "furarte_separa" / "recursos"), "furarte_separa/recursos")]
    + collect_data_files("faster_whisper") + collect_data_files("ctranslate2"),
    hiddenimports=["furarte_separa.app", "furarte_separa.gui", "furarte_separa.ia", "furarte_separa.editor",
                   "furarte_separa.tocador", "furarte_separa.render", "furarte_separa.sincronia",
                   "furarte_separa.karaoke", "furarte_separa.ponte_karaoke", "numpy", "onnxruntime",
                   "PySide6.QtMultimedia", "faster_whisper", "ctranslate2", "tokenizers"]
    + collect_submodules("faster_whisper") + collect_submodules("av"),
    excludes=["tkinter", "yt_dlp", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebChannel",
              "PySide6.QtQml", "PySide6.QtQuick", "PySide6.Qt3DCore", "PySide6.QtCharts",
              "PySide6.QtDataVisualization", "PySide6.QtQuick3D", "PySide6.QtPdf",
              "PySide6.QtBluetooth", "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtSql", "PySide6.QtTest",
              "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtLocation", "PySide6.QtPositioning",
              "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtSvg", "PySide6.QtPrintSupport"],
    noarchive=False,
)
pyz = PYZ(a.pure)
if LINUX:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="furarte-separa", console=False,
              icon=str(RAIZ / "furarte_separa" / "recursos" / "icone.png"))
    coll = COLLECT(exe, a.binaries, a.datas, name="furarte-separa")
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="FurArteSepara", console=False, upx=False,
              icon=str(RAIZ / "furarte_separa" / "recursos" / "icone.ico"), version=None)
