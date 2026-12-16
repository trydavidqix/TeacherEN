"""Pistas para a prática. A transcrição não identifica os fonemas produzidos."""

from functools import lru_cache
from itertools import pairwise
from typing import Annotated, Any

import numpy as np
from pydantic import Field

from fontes.pronunciation import alignment, forced_align


@lru_cache(maxsize=1)
def dicionario():
    import cmudict

    return cmudict.dict()


def sons(ingles: Annotated[str, Field(min_length=1, max_length=180)]) -> dict[str, Any]:
    """Consulte variantes americanas de referência (CMUdict, ARPAbet). Sem microfone."""
    palavras = alignment.tokenize(ingles.replace("’", "'"))
    return {
        "pronuncias": {
            p: [" ".join(v) for v in dicionario().get(p, [])] for p in palavras
        },
        "guia": "1 = tônica principal, 2 = secundária, 0 = átona. Lista vazia = sem entrada.",
    }


def final(audio):
    """Compare medianas do tom nas duas metades dos últimos 400 ms de voz."""
    import parselmouth

    if len(audio) < 6400:
        return None
    som = parselmouth.Sound(audio[-16000:], sampling_frequency=16000)
    pitch = som.to_pitch(time_step=0.01, pitch_floor=75, pitch_ceiling=500)
    f = pitch.selected_array["frequency"]
    validos = np.flatnonzero(f > 0)
    if not validos.size:
        return None
    fim = validos[-1] + 1
    trecho = f[max(0, fim - 40) : fim]
    a, b = np.array_split(trecho, 2)
    if min(np.count_nonzero(a), np.count_nonzero(b)) < 6:
        return None
    delta = 12 * np.log2(np.median(b[b > 0]) / np.median(a[a > 0]))
    return round(float(delta), 1)


def analisar(audio, palavras, texto, referencia=None, acustica=False):
    pistas = {}
    if palavras:
        fim = palavras[-1].end
        duracao = fim - palavras[0].start
        # Os tempos do Whisper podem incluir o silêncio na palavra seguinte.
        from faster_whisper.vad import VadOptions, get_speech_timestamps

        trechos = get_speech_timestamps(
            audio, VadOptions(min_silence_duration_ms=500, speech_pad_ms=0)
        )
        pistas["pausas_estimadas"] = [
            {
                "inicio_s": round(a["end"] / 16000, 2),
                "segundos": round((b["start"] - a["end"]) / 16000, 2),
            }
            for a, b in pairwise(trechos)
            if b["start"] - a["end"] >= 12800
        ]
        if trechos:
            fim = min(fim, trechos[-1]["end"] / 16000)
            duracao = fim - trechos[0]["start"] / 16000
        if duracao >= 10:
            pistas["palavras_por_minuto_estimadas"] = round(
                len(palavras) * 60 / duracao
            )
        try:
            pistas["tom_final_semitons"] = final(audio[: round(fim * 16000)])
        except Exception as erro:
            pistas["aviso_tom"] = type(erro).__name__
    if referencia:
        ref = referencia.replace("’", "'")
        pistas["divergencias_de_texto"] = [
            {"esperado": par.ref, "transcrito": par.hyp}
            for par in alignment.align_texts(ref, texto.replace("’", "'"))
            if par.op != "match"
        ]
        if acustica:
            resultado = forced_align.align(audio, ref)
            if resultado:
                pistas["wav2vec2"] = [
                    {
                        "palavra": p.word,
                        "inicio_s": round(p.start, 2),
                        "fim_s": round(p.end, 2),
                        "confianca_ctc": round(p.confidence, 3),
                    }
                    for p in resultado.words
                ]
            else:
                pistas["aviso_acustica"] = (
                    "Alinhamento indisponível. Confira Instalar.cmd --acustica."
                )
    return pistas
