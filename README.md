<p align="center"><img src="furarte_separa/recursos/icone.png" width="128" alt="FurArte Separa"></p>

# FurArte Separa — App by yoshirovr

**[Português](#português) · [English](#english)**

<p align="center"><img src="docs/janela.png" width="720" alt="Janela do FurArte Separa"></p>

---

## Português

Separa qualquer música em **voz principal (lead)**, **backing vocals** e **instrumental**, com IA, no seu próprio computador. Funciona no **Windows** e no **Linux**.

### O que ele faz
- **Cole um link do YouTube** (e aperte Enter) ou **escolha um arquivo do PC**. Também dá pra **arrastar** arquivos pra janela. Serve vídeo ou áudio: mp3, m4a, wav, flac, ogg, opus, mp4, mkv, webm, mov…
- Escolha o que quer receber:
  - **Voz principal**: só quem canta a melodia;
  - **Backing vocals**: o coro e as vozes de apoio;
  - **Instrumental**: sem nenhuma voz;
  - **Voz completa**: lead + backing juntos;
  - **Instrumental com backing**: pra cantar por cima, com o coro (bom pra karaokê).
- Salva em **MP3** (320 kbps), **WAV** ou **FLAC**, numa pasta com o nome da música dentro de `Música/FurArte Separa` (dá pra mudar).
- Pode colocar várias músicas de uma vez: elas ficam numa **fila** e são separadas uma por vez, com a etapa e a barra de progresso. Quando termina, os botões **▶** abrem cada faixa e **Abrir pasta** mostra os arquivos.
- No **Windows** a IA usa a **placa de vídeo** (qualquer uma com DirectX 12), bem mais rápido. Sem placa, ou no Linux, roda no processador: uma música de 4 min leva uns 3 a 4 min.
- Em português ou inglês. Atualiza sozinho (avisa quando sai versão nova).

### Criar karaokê (novo na 0.2)
Depois de separar, o botão **🎤 Criar karaokê** monta um vídeo de karaokê da música:
- **Letra**: busca no [LRCLIB](https://lrclib.net); se não achar, a IA escreve ouvindo a voz. Também dá pra colar a sua.
- **Sincronia sílaba por sílaba**: a IA marca quando cada sílaba é cantada e a letra vai **pintando de amarelo**. Duas linhas que se alternam, fonte grande.
- **Backing vocals**: o app sugere as falas do coro (desligadas no começo); ligue as que quiser, elas aparecem em outra cor, entre parênteses ou menores.
- **Editor**: prévia ao vivo, linha do tempo com a onda da voz e blocos que você arrasta (borda = estica, Shift = a linha inteira), **modo toque** (segure Z ou X enquanto a música toca pra marcar as sílabas), desfazer/refazer, salva sozinho.
- **Visual por música**: fonte, tamanho, cores, altura das linhas, contagem e barra nos instrumentais, abertura com título e artista, logo discreto, e fundo de tema, cor, imagem ou o **vídeo original escurecido**.
- **Vídeo**: MP4 1080p 30 fps (ou 720p / 60 fps), usando a placa de vídeo quando dá. Áudio 1 = instrumental (com ou sem backing), áudio 2 = música original pra guiar.
- **Mandar pro Karaokê**: joga o vídeo na biblioteca do [FurArte Karaokê](https://github.com/yoshirovr/furarte-karaoke) (1.5 ou mais nova), já marcado como karaokê.
- O projeto (`.karaoke.json`) fica na pasta da música; **🎤 Abrir projeto de karaokê…** abre de novo pra editar.

### Qual IA ele usa
Duas redes neurais **MDX-Net** do projeto [Ultimate Vocal Remover (UVR)](https://github.com/Anjok07/ultimatevocalremovergui), rodando no [ONNX Runtime](https://onnxruntime.ai) (DirectML no Windows):
1. **UVR-MDX-NET-Inst_HQ_3** tira o instrumental da música. O que sobra é a voz completa.
2. **UVR_MDXNET_KARA_2** pega essa voz e separa a **voz principal** dos **backing vocals**.

É o mesmo caminho do "Vocal Splitter" do UVR. Na primeira vez o app baixa os dois modelos (~120 MB), conferindo cada arquivo.

Pro karaokê, o **[Whisper](https://github.com/openai/whisper)** (modelo "small", via [faster-whisper](https://github.com/SYSTRAN/faster-whisper)) ouve a voz principal e diz quando cada palavra é cantada (~480 MB, baixado no primeiro karaokê). A divisão em sílabas é feita pelo próprio app.

### Baixar
Pegue a versão mais nova em **[Releases](https://github.com/yoshirovr/furarte-separa/releases/latest)**:
- **Windows 10/11**: `FurArteSepara.exe`. É só abrir. Na primeira vez ele baixa o ffmpeg, o yt-dlp e o deno (~150 MB) e os modelos da IA.
- **Linux**: `FurArteSepara-x86_64.AppImage`. Rode `chmod +x FurArteSepara-x86_64.AppImage` e abra. Precisa de uma distro de 2024 pra frente (Ubuntu 24.04, Fedora 40…). Se der problema, mande o `furarte.log` de `~/.local/share/FurArteSepara/` junto.

> O Windows pode mostrar "O Windows protegeu o computador" porque o .exe não é assinado: clique em **Mais informações → Executar assim mesmo**.

### Rodar pelo código
```
pip install -r requirements.txt
pip install --no-deps faster-whisper==1.2.1
python rodar.py
```

### Gerar os executáveis
- Windows: `tools\empacotar\compilar_exe.bat`
- Linux: `bash tools/empacotar/compilar_appimage.sh`
- Publicar uma tag `vX.Y.Z` faz o GitHub Actions gerar e testar os dois e criar a release (que o app usa pra se atualizar).

> Use só com músicas que você tem direito de usar.

---

## English

Splits any song into **lead vocal**, **backing vocals** and **instrumental** with AI, on your own computer. Runs on **Windows** and **Linux**.

### Features
- **Paste a YouTube link** (and press Enter) or **pick a file from your PC**. You can also **drag** files onto the window. Video or audio: mp3, m4a, wav, flac, ogg, opus, mp4, mkv, webm, mov…
- Pick what you want back:
  - **Lead vocal**: only the singer carrying the melody;
  - **Backing vocals**: choir and supporting voices;
  - **Instrumental**: no voices at all;
  - **Full vocals**: lead + backing together;
  - **Instrumental with backing**: to sing over, with the choir (good for karaoke).
- Saves as **MP3** (320 kbps), **WAV** or **FLAC**, in a folder named after the song inside `Music/FurArte Separa` (can be changed).
- Add several songs at once: they go into a **queue** and are split one at a time, with stage and progress bar. When done, the **▶** buttons open each track and **Open folder** shows the files.
- On **Windows** the AI runs on the **graphics card** (any DirectX 12 GPU), much faster. Without one, or on Linux, it runs on the CPU: a 4-minute song takes about 3 to 4 minutes.
- Portuguese or English. Updates itself (tells you when a new version is out).

### Make a karaoke (new in 0.2)
After splitting, the **🎤 Criar karaokê** button builds a karaoke video of the song:
- **Lyrics**: looked up on [LRCLIB](https://lrclib.net); if not found, the AI writes them by listening to the vocal. You can also paste your own.
- **Syllable-by-syllable sync**: the AI marks when each syllable is sung and the lyrics **fill in yellow**. Two alternating lines, big font.
- **Backing vocals**: the app suggests the choir lines (off at first); turn on the ones you want, they show in another colour, in parentheses or smaller.
- **Editor**: live preview, timeline with the vocal waveform and draggable blocks (edge = stretch, Shift = whole line), **tap mode** (hold Z or X while the song plays to mark syllables), undo/redo, autosave.
- **Look per song**: font, size, colours, line height, countdown and bar on instrumentals, title/artist intro, discreet logo, and a theme, colour, image or **darkened original video** background.
- **Video**: MP4 1080p 30 fps (or 720p / 60 fps), on the graphics card when possible. Audio 1 = instrumental (with or without backing), audio 2 = original song as a guide.
- **Send to Karaokê**: drops the video into the [FurArte Karaokê](https://github.com/yoshirovr/furarte-karaoke) (1.5 or newer) library, already flagged as karaoke.
- The project (`.karaoke.json`) stays in the song folder; **🎤 Abrir projeto de karaokê…** reopens it for editing.

### Which AI it uses
Two **MDX-Net** neural networks from the [Ultimate Vocal Remover (UVR)](https://github.com/Anjok07/ultimatevocalremovergui) project, running on [ONNX Runtime](https://onnxruntime.ai) (DirectML on Windows):
1. **UVR-MDX-NET-Inst_HQ_3** takes the instrumental out of the song. What is left is the full vocal.
2. **UVR_MDXNET_KARA_2** takes that vocal and splits the **lead** from the **backing vocals**.

Same route as UVR's "Vocal Splitter". The first time, the app downloads both models (~120 MB) and checks each file.

For karaoke, **[Whisper](https://github.com/openai/whisper)** ("small" model, via [faster-whisper](https://github.com/SYSTRAN/faster-whisper)) listens to the lead vocal and tells when each word is sung (~480 MB, downloaded on the first karaoke). Syllable splitting is done by the app itself.

### Download
Get the latest version from **[Releases](https://github.com/yoshirovr/furarte-separa/releases/latest)**:
- **Windows 10/11**: `FurArteSepara.exe`. Just open it. The first time it downloads ffmpeg, yt-dlp and deno (~150 MB) and the AI models.
- **Linux**: `FurArteSepara-x86_64.AppImage`. Run `chmod +x FurArteSepara-x86_64.AppImage` and open it. Needs a 2024+ distro (Ubuntu 24.04, Fedora 40…). If something goes wrong, send `furarte.log` from `~/.local/share/FurArteSepara/`.

### Run from source
```
pip install -r requirements.txt
pip install --no-deps faster-whisper==1.2.1
python rodar.py
```

> Only use it with music you have the right to use.

---

GPL-3.0 · Made by [yoshirovr](https://yoshirovr.com) for FurArte. Uses the UVR-MDX-NET-Inst_HQ_3 and UVR_MDXNET_KARA_2 models from [Ultimate Vocal Remover](https://github.com/Anjok07/ultimatevocalremovergui) (hosted at [TRvlvr/model_repo](https://github.com/TRvlvr/model_repo)), [ONNX Runtime](https://onnxruntime.ai), [Whisper](https://github.com/openai/whisper) via [faster-whisper](https://github.com/SYSTRAN/faster-whisper), lyrics from [LRCLIB](https://lrclib.net), [FFmpeg](https://ffmpeg.org), [yt-dlp](https://github.com/yt-dlp/yt-dlp), [deno](https://deno.com), [Qt for Python](https://www.qt.io/qt-for-python) and the [Russo One](https://fonts.google.com/specimen/Russo+One) font (OFL).
