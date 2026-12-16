"""Sonda opcional com frases públicas. Não toca som nem acessa o microfone."""

import asyncio

import miniaudio
from aiohttp import ClientError
from edge_tts.exceptions import EdgeTTSException

import voz


async def testar(nome):
    frase = (
        "Bom dia. Como vai?"
        if nome == "Francisca"
        else "Good morning. How are you today?"
    )
    try:
        bruto = await asyncio.wait_for(voz.sintetizar(frase, nome, False), timeout=15)
        amostras = miniaudio.decode(bruto, sample_rate=16000, nchannels=1)
        if amostras.num_frames < 1600 or max(map(abs, amostras.samples)) < 50:
            raise ValueError("Áudio vazio ou curto demais")
    except (ClientError, EdgeTTSException, TimeoutError, OSError) as erro:
        print(
            f"::warning::AVISO — {nome} sem síntese confirmada ({type(erro).__name__})"
        )
    else:
        print(
            f"OK — {nome} gerou {amostras.num_frames / 16000:.2f} s de áudio decodificável."
        )


async def main():
    await asyncio.gather(*(testar(nome) for nome in voz.VOZES))


if __name__ == "__main__":
    asyncio.run(main())
