"""Entrada adaptativa em blocos. Sem listener residente nem alteração de dispositivos."""

import numpy as np
from collections import deque

LIMITES = {"repeticao": 10, "conversa": 22, "fluencia": 45, "entrevista": 60}


def detectar(blocos, parar, tipo, pressionado=None):
    """Silero sobre janela curta. Preserva o ataque e encerra após silêncio."""
    from faster_whisper.vad import get_vad_model

    modelo = get_vad_model()
    janela = deque(maxlen=6)
    dados = []
    falados = silencio = 0
    espera = {"repeticao": 8, "conversa": 11, "fluencia": 18, "entrevista": 20}[tipo]
    for i, bloco in enumerate(blocos):
        if parar.is_set():
            return np.empty(0, dtype=np.float32)
        if pressionado and pressionado():
            break
        janela.append(bloco)
        if not i % 2:
            prob = modelo(np.concatenate(janela).copy())
            ativo = float(np.max(prob[-6:])) > 0.55 and np.max(np.abs(bloco)) > 0.002
        if dados:
            dados.append(bloco)
            silencio = 0 if ativo else silencio + 1
            if silencio >= espera and not pressionado:
                break
        else:
            falados = falados + 1 if ativo else 0
            if falados >= 2:
                dados.extend(janela)
            elif i >= 80 and not pressionado:
                break
    return np.concatenate(dados) if dados else np.empty(0, dtype=np.float32)


def gravar(sd, taxa, segundos, parar, tipo, pressionado=None):
    import miniaudio

    # 96 ms a 16 kHz = 3 frames de 512 amostras.
    n = round(taxa * 0.096)

    def blocos(stream):
        for _ in range(int(segundos / 0.096)):
            if parar.is_set():
                break
            bloco, perda = stream.read(n)
            if perda:
                raise RuntimeError("Entrada sobrecarregada. Repita o turno.")
            fmt = miniaudio.SampleFormat.FLOAT32
            pcm = miniaudio.convert_frames(fmt, 1, taxa, bloco.tobytes(), fmt, 1, 16000)
            a = np.frombuffer(pcm, dtype=np.float32)[:1536]
            yield np.pad(a, (0, 1536 - len(a)))

    with sd.InputStream(samplerate=taxa, channels=1, dtype="float32") as stream:
        return detectar(blocos(stream), parar, tipo, pressionado)
