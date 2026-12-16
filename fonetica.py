"""CTC fonético experimental para exercícios curtos. Sem avaliação de sotaque."""

import json
import re
from itertools import groupby
from functools import lru_cache
from pathlib import Path
import numpy as np
from fontes.pronunciation.forced_align import _viterbi

MODELO = "KXRM/wav2vec2-lv-60-espeak-cv-ft-onnx"
REVISAO = "e778443e0e8b6326c3f3971fabf9105a563b0610"
TAXA = 16000


def arquivos(baixar=False):
    from huggingface_hub import hf_hub_download

    return [
        hf_hub_download(MODELO, n, revision=REVISAO, local_files_only=not baixar)
        for n in ("phonemes_int8.onnx", "vocab.json")
    ]


@lru_cache(maxsize=1)
def modelo():
    import onnxruntime as rt

    rede, vocab = arquivos()
    options = rt.SessionOptions()
    options.intra_op_num_threads = 3
    options.inter_op_num_threads = 1
    options.enable_cpu_mem_arena = False
    sessao = rt.InferenceSession(rede, options, providers=["CPUExecutionProvider"])
    indices = json.loads(Path(vocab).read_text(encoding="utf-8"))
    return sessao, indices


@lru_cache(maxsize=1)
def biblioteca():
    return json.loads(
        Path(__file__).with_name("fonetica.json").read_text(encoding="utf-8")
    )


def chave(texto):
    return " ".join(re.sub("[^a-z' ]", " ", texto.lower().replace("’", "'")).split())


def analisar(audio, texto):
    item = biblioteca()["referencias"].get(chave(texto))
    if not item:
        return {"evidencia_fonetica": "Sem referência IPA curada para este exercício."}
    if (
        not 0.18 <= len(audio) / TAXA <= 12
        or np.std(audio) < 0.002
        or np.mean(abs(audio) >= 0.99) > 0.03
    ):
        return {"evidencia_fonetica": "Sinal insuficiente, saturado ou acima de 12 s."}
    rede, indices = modelo()
    logits = rede.run(
        None, {"audio": np.ascontiguousarray(audio, dtype=np.float32)[None]}
    )[0][0]
    if not np.isfinite(logits).all():
        return {"evidencia_fonetica": "Emissões inválidas."}
    x = logits - logits.max(axis=1, keepdims=True)
    logp = x - np.log(np.exp(x).sum(axis=1, keepdims=True))
    inv = {v: k for k, v in indices.items()}
    produzido = [inv[i] for i, _ in groupby(logp.argmax(axis=1)) if i >= 4]
    esperado = item.split()
    saida = {"ipa_referencia": item, "ipa_estimado": " ".join(produzido)}
    if len(produzido) < max(2, len(esperado) // 2) or len(produzido) > 2 * len(
        esperado
    ):
        return dict(
            saida, evidencia_fonetica="Sequência acústica insuficiente ou incompatível."
        )
    alvo = [indices[p] for p in esperado]
    caminho = np.asarray(_viterbi(logp, alvo, 0))
    itens = []
    for i, simbolo in enumerate(esperado):
        frames = np.flatnonzero(caminho == i)
        if not frames.size:
            return dict(saida, evidencia_fonetica="Alinhamento insuficiente.")
        posterior = logp[frames].mean(axis=0)
        melhor = int(posterior[4:].argmax() + 4)
        itens.append(
            dict(
                esperado=simbolo,
                classe="vogal" if simbolo[0] in "aeiouɑæɪʌəɛɜɚʊɔ" else "consoante",
                hipotese=inv[melhor] if np.exp(posterior[melhor]) >= 0.35 else None,
                inicio_ms=int(frames[0] * 20),
                duracao_ms=int(len(frames) * 20),
            )
        )
    if sum(bool(r["hipotese"]) for r in itens) < len(itens) / 2:
        return dict(saida, evidencia_fonetica="Hipóteses instáveis.")
    return dict(
        saida,
        fonemas=itens,
        evidencia_fonetica="Estimativa condicionada pela referência. Confirme com nova tentativa. Sem nota.",
    )
