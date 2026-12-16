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
    if audio is None:
        audio = np.empty(0, dtype=np.float32)
    saturacao = float(np.mean(abs(audio) >= 0.99)) if len(audio) else 0
    pistas = dict(
        qualidade="saturada"
        if saturacao > 0.03
        else "fraca"
        if not len(audio) or np.std(audio) < 0.002
        else "utilizável"
    )
    if len(palavras) >= 6:
        intervalos = np.diff([p.start for p in palavras]) * 1000
        intervalos = intervalos[intervalos > 0]
        if len(intervalos) >= 5:
            centro = np.median(intervalos)
            pistas.update(
                intervalo_mediano_ms=round(float(centro)),
                variacao_intervalo_ms=round(float(np.median(abs(intervalos - centro)))),
            )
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
        and x.get("qualidade") not in ("fraca", "saturada")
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


def longitudinal(db):
    """Um resumo por sessão e condição, com vínculo às capturas e à última sessão comparável."""
    from collections import defaultdict, Counter
    import json
    from statistics import median

    grupos = defaultdict(list)
    for aula, ref, id, dados in db.execute(
        "SELECT aula,referencia,captura,metricas FROM amostras ORDER BY aula,instante"
    ):
        grupos[aula, ref].append(dict(json.loads(dados), captura=id))
    julgamentos = {
        r["captura"]: r["inteligivel"]
        for (dados,) in db.execute("SELECT dados FROM observacoes")
        if (r := json.loads(dados)).get("inteligivel") is not None
    }
    anteriores = {}
    saida = []
    for (aula, ref), amostras in grupos.items():
        meta = amostras[0]
        boas = [
            r
            for r in amostras
            if r.get("qualidade") not in ("saturada", "fraca")
            and r.get("cobertura", True)
        ]
        compat = bool(meta.get("nivel") and boas and meta.get("microfone"))

        def centro(k):
            valores = [r[k] for r in boas if r.get(k) is not None]
            return round(median(valores), 2) if valores else None

        sons = defaultdict(Counter)
        por_posicao = defaultdict(Counter)
        for r in boas:
            for indice, som in enumerate(r.get("fonemas", [])):
                if som.get("hipotese"):
                    sons[som["esperado"]][som["hipotese"]] += 1
                    por_posicao[f"{som['esperado']} · posição {indice + 1}"][
                        som["hipotese"]
                    ] += 1
        falas = [julgamentos[r["captura"]] for r in boas if r["captura"] in julgamentos]
        metricas = {
            k: centro(k)
            for k in (
                "tom_final_semitons",
                "f0_mediana_hz",
                "intervalo_mediano_ms",
                "variacao_intervalo_ms",
            )
        }
        if ":" not in ref and not ref.startswith("repeticao"):
            medidas = ritmo(boas)
            if "palavras_por_minuto_estimadas" in medidas:
                metricas.update(medidas)
                segundos = sum(r["duracao_s"] for r in boas if r.get("duracao_s"))
                if segundos and all(
                    "pausas_estimadas" in r and "hesitacoes_transcritas" in r
                    for r in boas
                ):
                    metricas.update(
                        pausas_min=round(
                            60
                            * sum(len(r["pausas_estimadas"]) for r in boas)
                            / segundos,
                            1,
                        ),
                        hesitacoes_min=round(
                            60
                            * sum(r["hesitacoes_transcritas"] for r in boas)
                            / segundos,
                            1,
                        ),
                    )
        anterior = anteriores.get(ref) if compat else None
        delta = {
            k: round(v - anterior["metricas"][k], 2)
            for k, v in metricas.items()
            if anterior
            and v is not None
            and anterior["metricas"].get(k) is not None
            and k != "turnos_validos"
        }
        atual = dict(
            aula=aula,
            tipo=ref.split("|")[0].split(":")[0],
            referencia=meta.get("ipa_referencia"),
            nivel=meta.get("nivel"),
            microfone=meta.get("microfone"),
            qualidade=meta.get("qualidade"),
            capturas=[r["captura"] for r in amostras],
            metricas=metricas,
            sons={k: dict(v) for k, v in sons.items()},
            consistencia={
                k: dict(repeticoes=max(v.values()), amostras=v.total())
                for k, v in por_posicao.items()
                if v.total() >= 3 and ":" in ref and compat
            },
            inteligiveis=sum(falas) if falas else None,
            escutas=len(falas),
            diferenca=delta,
            anterior=anterior["aula"] if anterior else None,
            sons_anteriores=anterior["sons"] if anterior else None,
        )
        saida.append(atual)
        if compat:
            anteriores[ref] = atual
    return saida
