"""Pistas para a prática. A transcrição não identifica os fonemas produzidos."""

from functools import lru_cache
from itertools import pairwise
from typing import Annotated, Any

import numpy as np
import re
import fonetica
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
        "ipa": fonetica.biblioteca()["referencias"].get(fonetica.chave(ingles)),
        "pares": [p for p in fonetica.biblioteca()["pares"] if set(p) & set(palavras)],
        "exercicios": fonetica.biblioteca()["exercicios"],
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
            cobertura = (
                fim >= trechos[-1]["end"] / 16000 - 1
                and palavras[0].start <= trechos[0]["start"] / 16000 + 1
            )
            fim = trechos[-1]["end"] / 16000
            duracao = fim - trechos[0]["start"] / 16000
        if trechos:
            fala = (
                sum(
                    max(0, min(s["end"], round(fim * 16000)) - s["start"])
                    for s in trechos
                )
                / 16000
            )
            pistas.update(
                palavras=len(palavras),
                cobertura=bool(cobertura),
                duracao_s=round(duracao, 3),
                fala_s=round(fala, 3),
                hesitacoes_transcritas=len(
                    re.findall(r"\b(?:uh+|um+|erm+|hmm+)\b", texto.lower())
                ),
            )
            pistas.update(ritmo([pistas]))
        try:
            import parselmouth

            pitch = parselmouth.Sound(audio, sampling_frequency=16000).to_pitch()
            freq = pitch.selected_array["frequency"]
            if np.count_nonzero(freq) >= 10:
                pistas["f0_mediana_hz"] = round(float(np.median(freq[freq > 0])), 1)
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
            try:
                pistas.update(fonetica.analisar(audio, ref))
            except Exception as erro:
                pistas["evidencia_fonetica"] = "Indisponível: " + type(erro).__name__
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


def ritmo(amostras):
    """Some tempos líquidos de turnos compatíveis, nunca o intervalo entre eles."""
    boas = [
        x
        for x in amostras
        if x.get("cobertura", True)
        and x.get("palavras", 0) >= 2
        and 0 < x.get("fala_s", 0) <= x.get("duracao_s", 0)
    ]
    total = sum(x["duracao_s"] for x in boas)
    fala = sum(x["fala_s"] for x in boas)
    palavras = sum(x["palavras"] for x in boas)
    if total < 10 or fala < 8 or palavras < 12:
        return {
            "fluencia": "Evidência insuficiente. Continue até 10 s de amostra, 8 s de fala e 12 palavras."
        }
    return {
        "palavras_por_minuto_estimadas": round(60 * palavras / total),
        "articulacao_palavras_min": round(60 * palavras / fala),
        "turnos_validos": len(boas),
    }
