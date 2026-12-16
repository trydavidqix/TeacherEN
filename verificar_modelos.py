"""Teste integrado para Windows com voz sintética. Não acessa o microfone."""

import os
import subprocess
import tempfile
from pathlib import Path

from faster_whisper.audio import decode_audio

import voz


def main():
    frase = "Could I get a small coffee to go?"
    with tempfile.TemporaryDirectory() as pasta:
        arquivo = Path(pasta) / "exemplo.wav"
        script = voz.SAPI.replace(
            "$s.Speak($env:TEN_TEXT)",
            "$s.SetOutputToWaveFile($env:TEN_WAV)\n$s.Speak($env:TEN_TEXT)",
        )
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            env=dict(
                os.environ,
                TEN_TEXT=frase,
                TEN_LANG="en-US",
                TEN_RATE="0",
                TEN_WAV=str(arquivo),
            ),
            check=True,
            timeout=30,
        )
        audio = decode_audio(str(arquivo))
    resultado = voz.transcrever(audio, 16000, "en", referencia=frase, acustica=True)
    print(resultado)
    if "coffee" not in resultado["texto"].lower():
        raise RuntimeError("Whisper não reconheceu a palavra-chave.")
    if len(resultado["pistas"].get("wav2vec2", [])) != len(frase.split()):
        raise RuntimeError("O alinhamento acústico falhou.")


if __name__ == "__main__":
    main()
