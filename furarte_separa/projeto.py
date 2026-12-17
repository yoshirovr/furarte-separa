"""Projeto de karaokê: a letra com o tempo de cada sílaba, o visual e de onde vêm os áudios.

Fica salvo num .json na pasta da música, pra reabrir e corrigir depois.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

EXT = ".karaoke.json"
VERSAO_FORMATO = 1


@dataclass
class Silaba:
    texto: str
    ini: float
    fim: float


@dataclass
class Palavra:
    silabas: list[Silaba]

    @property
    def texto(self) -> str:
        return "".join(s.texto for s in self.silabas)

    @property
    def ini(self) -> float:
        return self.silabas[0].ini

    @property
    def fim(self) -> float:
        return self.silabas[-1].fim


@dataclass
class Linha:
    palavras: list[Palavra]
    voz: str = "lead"          # "lead" ou "backing"
    ativa: bool = True         # False = sugestão que ainda não entrou no vídeo

    @property
    def texto(self) -> str:
        return " ".join(p.texto for p in self.palavras)

    @property
    def ini(self) -> float:
        return self.palavras[0].ini if self.palavras else 0.0

    @property
    def fim(self) -> float:
        return self.palavras[-1].fim if self.palavras else 0.0

    def silabas(self) -> list[Silaba]:
        return [s for p in self.palavras for s in p.silabas]


ESTILO_PADRAO = {
    "fonte": "Russo One",
    "tamanho": 64,               # px num vídeo 1080p (escala junto com a resolução)
    "cor_texto": "#FFFFFF",
    "cor_pintada": "#FFD21F",    # amarelo do karaokê
    "cor_contorno": "#101018",
    "cor_backing": "#7FD8FF",
    "cor_backing_pintada": "#FF8FD1",
    "contorno": 6,
    "altura": 0.70,              # onde fica a 1ª linha (0 = topo, 1 = base)
    "backing_estilo": "parenteses",   # "parenteses" ou "menor"
    "transicao": "deslizar",     # "deslizar", "desbotar", "zoom"
    "contagem": True,
    "abertura": True,
    "logo": True,
}
FUNDO_PADRAO = {"tipo": "tema", "cor1": "#1B1446", "cor2": "#6A2C91", "imagem": "", "video": "",
                "escurecer": 0.55}
SAIDA_PADRAO = {"audio": "backing", "altura": 1080, "fps": 30, "voz_guia": True}


@dataclass
class Projeto:
    titulo: str = ""
    artista: str = ""
    origem: str = ""             # link do YouTube ou arquivo original
    idioma: str = "pt"
    duracao: float = 0.0
    audios: dict = field(default_factory=dict)   # lead / backing / instrumental → caminho
    linhas: list[Linha] = field(default_factory=list)
    estilo: dict = field(default_factory=lambda: dict(ESTILO_PADRAO))
    fundo: dict = field(default_factory=lambda: dict(FUNDO_PADRAO))
    saida: dict = field(default_factory=lambda: dict(SAIDA_PADRAO))
    arquivo: Path | None = None  # onde está salvo (não vai pro json)

    # ---------------------------------------------------------------- tempo
    def lead(self) -> list[Linha]:
        return [l for l in self.linhas if l.voz == "lead" and l.palavras and l.ativa]

    def backing(self) -> list[Linha]:
        return [l for l in self.linhas if l.voz == "backing" and l.palavras and l.ativa]

    def ordenar(self) -> None:
        self.linhas = [l for l in self.linhas if l.palavras]
        self.linhas.sort(key=lambda l: (l.ini, l.voz != "lead"))

    def audio(self, nome: str) -> Path | None:
        p = self.audios.get(nome)
        if not p:
            return None
        p = Path(p)
        if not p.is_absolute() and self.arquivo and (self.arquivo.parent / p).is_file():
            p = self.arquivo.parent / p
        return p.resolve() if p.is_file() else None

    # ---------------------------------------------------------------- arquivo
    def para_dict(self) -> dict:
        base = self.arquivo.parent if self.arquivo else None
        audios = {}
        for k, v in self.audios.items():
            p = Path(v)
            if base:
                try:
                    p = p.relative_to(base)
                except ValueError:
                    pass
            audios[k] = str(p)
        return {
            "formato": VERSAO_FORMATO, "titulo": self.titulo, "artista": self.artista, "origem": self.origem,
            "idioma": self.idioma, "duracao": self.duracao, "audios": audios,
            "linhas": [_linha_dict(l) for l in self.linhas],
            "estilo": self.estilo, "fundo": self.fundo, "saida": self.saida,
        }

    def salvar(self, arquivo: Path | None = None) -> Path:
        if arquivo:
            self.arquivo = Path(arquivo)
        assert self.arquivo, "projeto sem arquivo"
        tmp = self.arquivo.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.para_dict(), ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.arquivo)
        return self.arquivo

    @classmethod
    def abrir(cls, arquivo: Path) -> "Projeto":
        d = json.loads(Path(arquivo).read_text(encoding="utf-8"))
        p = cls(titulo=d.get("titulo", ""), artista=d.get("artista", ""), origem=d.get("origem", ""),
                idioma=d.get("idioma", "pt"), duracao=float(d.get("duracao") or 0),
                audios=dict(d.get("audios") or {}),
                linhas=[_linha_de(x) for x in d.get("linhas", [])])
        p.estilo.update(d.get("estilo") or {})
        p.fundo.update(d.get("fundo") or {})
        p.saida.update(d.get("saida") or {})
        p.arquivo = Path(arquivo)
        for k, v in list(p.audios.items()):      # na memória sempre absoluto (no arquivo fica relativo à pasta)
            if v and not Path(v).is_absolute():
                p.audios[k] = str(p.arquivo.parent / v)
        return p


def _linha_dict(l: Linha) -> dict:
    return {"voz": l.voz, "ativa": l.ativa, "palavras": [[[s.texto, round(s.ini, 3), round(s.fim, 3)] for s in p.silabas]
                                       for p in l.palavras]}


def _linha_de(d: dict) -> Linha:
    return Linha(palavras=[Palavra([Silaba(t, float(a), float(b)) for t, a, b in p]) for p in d.get("palavras", [])],
                 voz=d.get("voz", "lead"), ativa=bool(d.get("ativa", True)))


def linhas_para_dados(linhas: list[Linha]) -> list[dict]:
    return [_linha_dict(l) for l in linhas]


def linhas_de_dados(d: list[dict]) -> list[Linha]:
    return [_linha_de(x) for x in d]


def nome_arquivo(pasta: Path, titulo: str) -> Path:
    return Path(pasta) / f"{titulo} - Karaokê{EXT}"

