"""Gera um .wav curto (acordes + uma "voz" com vibrato) pra testar a separação sem baixar nada.
python tools/audio_teste.py <saida.wav> [segundos]"""
import math
import struct
import sys
import wave

saida = sys.argv[1]
seg = float(sys.argv[2]) if len(sys.argv) > 2 else 12
taxa = 44100
with wave.open(saida, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(taxa)
    quadros = bytearray()
    for i in range(int(seg * taxa)):
        x = i / taxa
        acorde = sum(math.sin(2 * math.pi * f * x) for f in (110, 220, 277.2, 329.6)) * 0.08
        voz = math.sin(2 * math.pi * (440 + 6 * math.sin(2 * math.pi * 5.5 * x)) * x) * 0.2 * (0.5 + 0.5 * math.sin(x))
        quadros += struct.pack("<hh", int((acorde * 1.2 + voz) * 32000), int((acorde * 0.8 + voz) * 32000))
    w.writeframes(bytes(quadros))
print("ok", saida)
