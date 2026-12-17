"""Teste da sincronia: python tools/teste_sincronia.py <pasta com as faixas> "<título>" "<artista>" [saida.json]"""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from furarte_separa import karaoke, ia

pasta, titulo, artista = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
faixas = karaoke.projeto_de_faixas(pasta)
print("faixas:", {k: v.name for k, v in faixas.items()})
dur = ia.ler_audio(faixas["instrumental"]).shape[1] / ia.TAXA
t0 = time.time()
ult = {}
def prog(e, f):
    if f - ult.get(e, -1) >= 0.25 or f >= 1:
        ult[e] = f
        print(f"  {e} {f:.0%}  ({time.time()-t0:.0f}s)", flush=True)
p = karaoke.montar(titulo, artista, "", {k: str(v) for k, v in faixas.items()}, dur, progresso=prog)
print(f"pronto em {time.time()-t0:.0f}s, idioma {p.idioma}, {len(p.lead())} linhas, {sum(not l.ativa for l in p.linhas)} sugestões de backing")
for l in p.linhas[:40]:
    print(f"{l.ini:7.2f}-{l.fim:7.2f} " + " ".join("/".join(f"{s.texto}" for s in w.silabas) + f"@{w.ini:.2f}" for w in l.palavras))
print("--- sugestões")
for l in [x for x in p.linhas if not x.ativa][:15]:
    print(f"{l.ini:7.2f}-{l.fim:7.2f} {l.texto}")
if len(sys.argv) > 4:
    p.salvar(Path(sys.argv[4]))
