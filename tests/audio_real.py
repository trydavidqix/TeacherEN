"""Verificação integrada CPU com frases sintéticas. Nenhum dispositivo real."""

import socket
import unittest
from unittest.mock import Mock, patch
import threading
import miniaudio
import numpy as np
import captura
import voz
import voz_local

FRASES = {
    "en": "Could I get a small coffee to go?",
    "pt": "Bom dia, eu gostaria de comprar uma passagem de trem para amanhã de manhã.",
}


def gerar(id):
    dados = voz_local.sintetizar(FRASES[id], id)
    pcm = miniaudio.decode(
        dados,
        output_format=miniaudio.SampleFormat.FLOAT32,
        nchannels=1,
        sample_rate=16000,
    )
    return np.asarray(pcm.samples)


class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audio = {k: gerar(k) for k in FRASES}

    def test_whisper(self):
        for k, alvo in (("en", "coffee"), ("pt", "passagem")):
            for idioma in (k, "auto"):
                with self.subTest(idioma=idioma, k=k):
                    r = voz.transcrever(self.audio[k], 16000, idioma)
                    print(k, idioma, r["texto"], flush=True)
                    self.assertEqual(r["idioma"], k)
                    self.assertIn(alvo, r["texto"].lower())

    def test_alinhamentos(self):
        import fonetica

        _, vocab = fonetica.modelo()
        self.assertTrue(
            all(
                set(ipa.split()) <= set(vocab)
                for ipa in fonetica.biblioteca()["referencias"].values()
            )
        )
        r = voz.transcrever(self.audio["en"], 16000, "en", FRASES["en"], True)["pistas"]
        print("IPA", r.get("ipa_estimado"), r.get("evidencia_fonetica"))
        self.assertEqual(len(r["wav2vec2"]), 8)
        self.assertGreater(len(r["fonemas"]), 10)
        self.assertGreater(r["f0_mediana_hz"], 70)
        self.assertIn("tom_final_semitons", r)

    def test_vad(self):
        x = np.r_[np.zeros(16000), self.audio["en"], np.zeros(64000)].astype("float32")
        y = captura.detectar(
            (x[i : i + 1536] for i in range(0, len(x) - 1535, 1536)),
            threading.Event(),
            "conversa",
        )
        self.assertTrue(0 < len(y) < len(x) - 16000)
        self.assertIn("coffee", voz.transcrever(y, 16000, "en")["texto"].lower())

    def test_fluencia(self):
        frases = [
            "Good morning, everyone. I have a quick update about our new mobile application.",
            "Yesterday we finished the first version and shared it with three developers in Boston.",
            "Today I plan to test the login page and record a short tutorial for our customers.",
        ]
        x = np.concatenate(
            [
                np.r_[
                    np.asarray(
                        miniaudio.decode(
                            voz_local.sintetizar(f, "en"),
                            output_format=miniaudio.SampleFormat.FLOAT32,
                            nchannels=1,
                            sample_rate=16000,
                        ).samples
                    ),
                    np.zeros(17000, dtype=np.float32),
                ]
                for f in frases
            ]
        )
        r = voz.transcrever(x, 16000, "en")["pistas"]
        print("Fluência", r)
        self.assertTrue(r["pausas_estimadas"])
        self.assertGreater(
            r["articulacao_palavras_min"], r["palavras_por_minuto_estimadas"]
        )

    def test_saida(self):
        sd = Mock()
        sd.query_devices.return_value = {"default_samplerate": 48000}
        with patch.dict("sys.modules", {"sounddevice": sd}):
            resultado = voz.falar("Welcome to the meeting.", online=False)
        self.assertEqual(resultado["motor"], "Piper")
        sd.play.assert_called_once()
        self.assertGreater(float(np.std(sd.play.call_args.args[0])), 0.001)


if __name__ == "__main__":
    with patch.object(
        socket.socket, "connect", side_effect=AssertionError("Rede inesperada")
    ):
        unittest.main(verbosity=2)
