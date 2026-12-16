"""Vozes de reserva offline. Apenas o instalador pode baixar pesos."""

import io
import wave
from functools import lru_cache

from huggingface_hub import hf_hub_download

REVISAO = "58a8b9408e89ae616f72cdef2df05ebce43aa58d"
VOZES = {
    "en": "en/en_US/ljspeech/medium/en_US-ljspeech-medium",
    "pt": "pt/pt_BR/faber/medium/pt_BR-faber-medium",
}


def arquivos(id, baixar):
    return [
        hf_hub_download(
            "rhasspy/piper-voices",
            VOZES[id] + ext,
            revision=REVISAO,
            local_files_only=not baixar,
        )
        for ext in (".onnx", ".onnx.json")
    ]


@lru_cache(maxsize=2)
def modelo(idioma):
    import json
    from pathlib import Path
    from piper_tts import PiperVoice, PiperConfig
    import onnxruntime as rt

    rede, descricao = arquivos(idioma, False)
    op = rt.SessionOptions()
    op.intra_op_num_threads = 2
    op.inter_op_num_threads = 1
    op.enable_cpu_mem_arena = False
    return PiperVoice(
        config=PiperConfig.from_dict(
            json.loads(Path(descricao).read_text(encoding="utf-8"))
        ),
        session=rt.InferenceSession(rede, op, providers=["CPUExecutionProvider"]),
    )


def sintetizar(texto, idioma, devagar=False):
    from piper_tts import SynthesisConfig

    dados = io.BytesIO()
    with wave.open(dados, "wb") as w:
        modelo(idioma).synthesize_wav(
            texto,
            w,
            SynthesisConfig(
                length_scale=1 / (1 + (-20 if devagar is True else int(devagar)) / 100),
                noise_scale=0.1,
                noise_w_scale=0.1,
            ),
        )
    return dados.getvalue()
