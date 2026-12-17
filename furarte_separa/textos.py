"""Textos da interface em português (padrão) e inglês."""
from __future__ import annotations

import locale

PT = {
    "titulo_app": "FurArte Separa",
    "subtitulo": "Separa a voz principal, os backing vocals e o instrumental de qualquer música, com IA.",
    # entrada
    "caixa_musica": "1. Escolha a música",
    "link_dica": "Cole aqui o link do YouTube e aperte Enter",
    "adicionar": "Adicionar",
    "ou": "ou",
    "escolher_arquivo": "📁  Escolher arquivo do PC…",
    "arraste": "(ou arraste arquivos de áudio/vídeo pra esta janela)",
    "filtro_arquivos": "Áudio e vídeo (*.mp3 *.wav *.flac *.m4a *.aac *.ogg *.opus *.wma *.mp4 *.mkv *.webm *.mov "
                       "*.avi);;Todos os arquivos (*)",
    "link_invalido": "Isso não parece um link. Cole o endereço do vídeo (ex.: https://youtu.be/...).",
    # opções
    "caixa_opcoes": "2. O que você quer",
    "faixa_lead": "Voz principal", "faixa_backing": "Backing vocals", "faixa_instrumental": "Instrumental",
    "faixa_voz": "Voz completa", "faixa_karaoke": "Instrumental com backing",
    "dica_lead": "Só a voz de quem canta a música (o lead).",
    "dica_backing": "As vozes de apoio: coro, harmonias, “uh-uh”, segundas vozes.",
    "dica_instrumental": "A música sem nenhuma voz.",
    "dica_voz": "Toda a voz junta (voz principal + backing vocals).",
    "dica_karaoke": "A música sem a voz principal, mas com o coro (bom pra karaokê).",
    "formato": "Formato:",
    "salvar_em": "Salvar em:",
    "mudar": "Mudar…",
    "abrir": "Abrir",
    "usar_gpu": "Usar a placa de vídeo (mais rápido)",
    "usar_gpu_dica": "A IA roda na placa de vídeo pelo DirectML (qualquer placa com DirectX 12). "
                     "Se der problema, desligue e ela roda no processador.",
    "sem_gpu": "A IA roda no processador (a placa de vídeo só é usada no Windows).",
    "idioma": "Idioma:", "idioma_auto": "Automático",
    "idioma_reiniciar": "O idioma muda na próxima vez que abrir o app.",
    "nenhuma_faixa": "Marque pelo menos uma faixa pra separar.",
    # lista
    "caixa_lista": "3. Separações",
    "lista_vazia": "Cole um link ou escolha um arquivo: a separação começa sozinha.",
    "esperando": "Na fila…",
    "etapa_ia": "Baixando a IA ({n} de {total}, só na primeira vez)… {p}%",
    "etapa_info": "Lendo o link…",
    "etapa_baixando": "Baixando o áudio…",
    "etapa_lendo": "Lendo o áudio…",
    "etapa_voz": "Separando a voz do instrumental…",
    "etapa_lead": "Separando a voz principal do backing…",
    "etapa_salvando": "Salvando…",
    "etapa_pronto": "Pronto",
    "pronto_em": "Pronto em {t}",
    "cancelado": "Cancelado",
    "erro_item": "Erro: {e}",
    "erro_longa": "música longa demais (o máximo é {m} minutos)",
    "cancelar": "Cancelar",
    "tirar": "Tirar da lista",
    "abrir_pasta": "📂  Abrir pasta",
    "tentar_de_novo": "Tentar de novo",
    "limpar_prontos": "Limpar os prontos",
    "tocar_dica": "Abre no seu player",
    "status_gpu": "IA na placa de vídeo",
    "status_cpu": "IA no processador",
    "sobre": "Sobre",
    "sobre_texto": "FurArte Separa {v}\n\nSepara as faixas com duas redes neurais MDX-Net do projeto "
                   "Ultimate Vocal Remover (UVR):\n• UVR-MDX-NET-Inst_HQ_3 tira o instrumental;\n"
                   "• UVR_MDXNET_KARA_2 separa a voz principal dos backing vocals.\n\n"
                   "Rodando no ONNX Runtime{gpu}. Áudio pelo ffmpeg, YouTube pelo yt-dlp.\n"
                   "Código aberto (GPL-3.0): github.com/{repo}",
    "sobre_gpu": " (placa de vídeo pelo DirectML)",
    "fechar_rodando": "Ainda tem música sendo separada. Fechar mesmo assim? O que está no meio é perdido.",
    # dependências
    "deps_titulo": "Preparando o FurArte Separa",
    "deps_texto": "Na primeira vez o app baixa os programas que ele usa (ffmpeg, yt-dlp e deno, ~150 MB). "
                  "Só acontece uma vez.",
    "deps_baixando": "Baixando {x}…",
    "deps_erro": "Não deu pra baixar o {x}: {e}\n\nConfira a internet e abra o app de novo.",
    "erro": "Erro",
    "ia_indisponivel": "A IA não carregou neste computador (onnxruntime). Veja o arquivo furarte.log na pasta "
                       "de dados do app.",
    # atualização
    "update_titulo": "Versão nova",
    "update_texto": "Saiu a versão {v} do FurArte Separa (você tem a {atual}). Atualizar agora?",
    "update_fonte": "Saiu a versão {v}. Como você roda pelo código-fonte, baixe pela página da release.",
    "update_sim": "Atualizar", "update_depois": "Depois", "update_pular": "Pular esta versão",
    "update_baixando": "Baixando a versão nova… {p}%",
    "update_erro": "Não deu pra atualizar: {e}",
}

EN = {
    "titulo_app": "FurArte Separa",
    "subtitulo": "Splits the lead vocal, backing vocals and instrumental of any song, with AI.",
    "caixa_musica": "1. Pick the song",
    "link_dica": "Paste a YouTube link here and press Enter",
    "adicionar": "Add",
    "ou": "or",
    "escolher_arquivo": "📁  Choose a file…",
    "arraste": "(or drag audio/video files onto this window)",
    "filtro_arquivos": "Audio and video (*.mp3 *.wav *.flac *.m4a *.aac *.ogg *.opus *.wma *.mp4 *.mkv *.webm *.mov "
                       "*.avi);;All files (*)",
    "link_invalido": "That doesn't look like a link. Paste the video address (e.g. https://youtu.be/...).",
    "caixa_opcoes": "2. What you want",
    "faixa_lead": "Lead vocal", "faixa_backing": "Backing vocals", "faixa_instrumental": "Instrumental",
    "faixa_voz": "Full vocals", "faixa_karaoke": "Instrumental with backing",
    "dica_lead": "Only the main singer's voice (the lead).",
    "dica_backing": "The supporting voices: choir, harmonies, “ooh-ooh”, second voices.",
    "dica_instrumental": "The song with no vocals at all.",
    "dica_voz": "All vocals together (lead + backing).",
    "dica_karaoke": "The song without the lead vocal but with the choir (great for karaoke).",
    "formato": "Format:",
    "salvar_em": "Save to:",
    "mudar": "Change…",
    "abrir": "Open",
    "usar_gpu": "Use the graphics card (faster)",
    "usar_gpu_dica": "The AI runs on the graphics card through DirectML (any DirectX 12 card). "
                     "If something goes wrong, turn it off and it runs on the processor.",
    "sem_gpu": "The AI runs on the processor (the graphics card is only used on Windows).",
    "idioma": "Language:", "idioma_auto": "Automatic",
    "idioma_reiniciar": "The language changes next time you open the app.",
    "nenhuma_faixa": "Tick at least one track to split.",
    "caixa_lista": "3. Splits",
    "lista_vazia": "Paste a link or choose a file: splitting starts by itself.",
    "esperando": "Waiting…",
    "etapa_ia": "Downloading the AI ({n} of {total}, first time only)… {p}%",
    "etapa_info": "Reading the link…",
    "etapa_baixando": "Downloading the audio…",
    "etapa_lendo": "Reading the audio…",
    "etapa_voz": "Splitting vocals from the instrumental…",
    "etapa_lead": "Splitting the lead from the backing…",
    "etapa_salvando": "Saving…",
    "etapa_pronto": "Done",
    "pronto_em": "Done in {t}",
    "cancelado": "Cancelled",
    "erro_item": "Error: {e}",
    "erro_longa": "song too long (the limit is {m} minutes)",
    "cancelar": "Cancel",
    "tirar": "Remove from list",
    "abrir_pasta": "📂  Open folder",
    "tentar_de_novo": "Try again",
    "limpar_prontos": "Clear finished",
    "tocar_dica": "Opens in your player",
    "status_gpu": "AI on the graphics card",
    "status_cpu": "AI on the processor",
    "sobre": "About",
    "sobre_texto": "FurArte Separa {v}\n\nSplits the tracks with two MDX-Net neural networks from the "
                   "Ultimate Vocal Remover (UVR) project:\n• UVR-MDX-NET-Inst_HQ_3 takes out the instrumental;\n"
                   "• UVR_MDXNET_KARA_2 splits the lead vocal from the backing vocals.\n\n"
                   "Running on ONNX Runtime{gpu}. Audio by ffmpeg, YouTube by yt-dlp.\n"
                   "Open source (GPL-3.0): github.com/{repo}",
    "sobre_gpu": " (graphics card through DirectML)",
    "fechar_rodando": "A song is still being split. Close anyway? The one in progress is lost.",
    "deps_titulo": "Getting FurArte Separa ready",
    "deps_texto": "The first time, the app downloads the programs it uses (ffmpeg, yt-dlp and deno, ~150 MB). "
                  "It only happens once.",
    "deps_baixando": "Downloading {x}…",
    "deps_erro": "Couldn't download {x}: {e}\n\nCheck the internet and open the app again.",
    "erro": "Error",
    "ia_indisponivel": "The AI didn't load on this computer (onnxruntime). See furarte.log in the app's data folder.",
    "update_titulo": "New version",
    "update_texto": "FurArte Separa {v} is out (you have {atual}). Update now?",
    "update_fonte": "Version {v} is out. Since you run from source, download it from the release page.",
    "update_sim": "Update", "update_depois": "Later", "update_pular": "Skip this version",
    "update_baixando": "Downloading the new version… {p}%",
    "update_erro": "Couldn't update: {e}",
}

_idioma = "pt"


def definir_idioma(cod: str) -> None:
    global _idioma
    if not cod:
        try:
            loc = (locale.getlocale()[0] or "") or (locale.getdefaultlocale()[0] or "")  # noqa
        except Exception:  # noqa: BLE001
            loc = ""
        cod = "pt" if loc.lower().startswith(("pt", "portuguese")) else "en"
    _idioma = "en" if cod == "en" else "pt"


def idioma() -> str:
    return _idioma


def t(chave: str, **kw) -> str:
    s = (EN if _idioma == "en" else PT).get(chave) or PT.get(chave, chave)
    return s.format(**kw) if kw else s
