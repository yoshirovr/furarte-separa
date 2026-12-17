@echo off
rem Gera dist\FurArteSepara.exe (rodar da raiz do projeto)
cd /d "%~dp0\..\.."
python -m pip install -r requirements.txt pyinstaller || exit /b 1
python -m pip install --no-deps faster-whisper==1.2.1 || exit /b 1
python -m PyInstaller --noconfirm --clean tools\empacotar\FurArteSepara.spec || exit /b 1
echo Pronto: dist\FurArteSepara.exe
