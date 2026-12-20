#!/usr/bin/env bash
# Gera dist/FurArteSepara-x86_64.AppImage (rodar da raiz do projeto, num Ubuntu 22.04+)
# Precisa: sudo apt install python3-venv libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-shm0 libxcb-sync1 libxcb-xfixes0 libxcb-xinerama0 libxcb-xkb1 libxcb-render0 file
# (as libxcb-* entram no pacote: o plugin xcb do Qt precisa delas e nem todo Linux tem)
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 -m pip install -r requirements.txt pyinstaller
python3 -m pip install --no-deps faster-whisper==1.2.1
python3 -m PyInstaller --noconfirm --clean tools/empacotar/FurArteSepara.spec

APPDIR=build/AppDir
rm -rf "$APPDIR"; mkdir -p "$APPDIR/usr"
cp -a dist/furarte-separa "$APPDIR/usr/furarte-separa"
# Bibliotecas que TÊM que vir do sistema de quem usa: driver de vídeo (Mesa/gbm e o libstdc++ que ele exige),
# som, fontes, X11 e glib/GTK (o sistema carrega plugins dele que não casam com cópias velhas) e readline
# (os scripts que o app abre, tipo xdg-open, rodam no bash do sistema e herdam estas bibliotecas).
# (libmount/blkid/pcre2/selinux/ffi: a glib do sistema precisa das versões do sistema.)
# Com as cópias do Ubuntu de build o app caía no Fedora/Arch/etc. ao abrir o navegador ou um menu.
# (libxkbcommon: o Arch de dez/2026 abortava ao abrir, "xkb_context_ref: Assertion ctx->refcnt", com a cópia
# do Ubuntu misturada com a libxkbcommon-x11/GTK do sistema.)
INT="$APPDIR/usr/furarte-separa/_internal"
for lib in libstdc++.so.6 libgcc_s.so.1 libgbm.so.1 libdrm.so.2 libGL.so.1 libEGL.so.1 libGLX.so.0 \
           libGLdispatch.so.0 libOpenGL.so.0 libglapi.so.0 libasound.so.2 libpulse.so.0 libpulse-simple.so.0 libfontconfig.so.1 libfreetype.so.6 \
           libexpat.so.1 libX11.so.6 libX11-xcb.so.1 libxcb.so.1 libz.so.1 \
           libglib-2.0.so.0 libgobject-2.0.so.0 libgio-2.0.so.0 libgmodule-2.0.so.0 libgthread-2.0.so.0 \
           libgtk-3.so.0 libgdk-3.so.0 libatk-1.0.so.0 libatk-bridge-2.0.so.0 libatspi.so.0 libreadline.so.8 \
           libmount.so.1 libblkid.so.1 libpcre2-8.so.0 libselinux.so.1 libffi.so.8 \
           libxkbcommon.so.0 libxkbcommon-x11.so.0; do
  rm -f "$INT/$lib" "$INT/bin/$lib"
done
rm -f "$INT"/libpulsecommon-*.so "$INT"/bin/libpulsecommon-*.so   # som: a libpulse do sistema (fala com o PulseAudio/PipeWire de lá)
# tema GTK do Qt: o app tem o visual próprio e esse plugin puxava o GTK inteiro
rm -f "$INT/PySide6/Qt/plugins/platformthemes/libqgtk3.so"
cp furarte_separa/recursos/icone.png "$APPDIR/furarte-separa.png"
cat > "$APPDIR/furarte-separa.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=FurArte Separa
Comment=Separa voz principal, backing vocals e instrumental com IA
Exec=furarte-separa
Icon=furarte-separa
Categories=AudioVideo;Audio;
DESK
cat > "$APPDIR/AppRun" <<'RUN'
#!/bin/sh
AQUI="$(dirname "$(readlink -f "$0")")"
# o app devolve o valor original logo ao abrir, pros programas do sistema (ffmpeg, python, xdg-open...)
# não carregarem as nossas cópias de libssl/libav*
if [ "${LD_LIBRARY_PATH+x}" ]; then export FURARTE_LD_ORIGINAL="$LD_LIBRARY_PATH"; else export FURARTE_LD_ORIGINAL="-"; fi
export LD_LIBRARY_PATH="$AQUI/usr/furarte-separa/_internal/bin:$AQUI/usr/furarte-separa/_internal:${LD_LIBRARY_PATH:-}"
exec "$AQUI/usr/furarte-separa/furarte-separa" "$@"
RUN
chmod +x "$APPDIR/AppRun"
[ -x build/appimagetool ] || { curl -L -o build/appimagetool \
  https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage; chmod +x build/appimagetool; }
APPIMAGE_EXTRACT_AND_RUN=1 ARCH=x86_64 build/appimagetool "$APPDIR" dist/FurArteSepara-x86_64.AppImage
echo "Pronto: dist/FurArteSepara-x86_64.AppImage"
