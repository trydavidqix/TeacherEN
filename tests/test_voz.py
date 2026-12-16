import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import numpy as np

import voz


class Audio(unittest.TestCase):
    def test_edge(self):
        voz.REPETIR_EDGE_APOS.clear()
        with (
            patch.object(voz, "sintetizar", AsyncMock(return_value=b"mp3")) as online,
            patch.object(voz, "reproduzir") as som,
        ):
            self.assertEqual(voz.falar("Hi", "Guy")["voz"], "en-US-GuyNeural")
            online.assert_awaited_once_with("Hi", "Guy", False)
            som.assert_called_once_with(b"mp3")

    def test_alternativas(self):
        voz.REPETIR_EDGE_APOS.clear()
        self.enterContext(patch("voz_local.sintetizar", side_effect=ImportError))
        with (
            patch.object(
                voz, "sintetizar", AsyncMock(side_effect=TimeoutError)
            ) as online,
            patch.object(voz, "falar_windows", return_value="en-GB") as local,
        ):
            self.assertEqual(voz.falar("Hello")["motor"], "Windows")
            local.side_effect = OSError()
            self.assertEqual(
                voz.falar("Oi", "Francisca", online=False)["motor"], "texto"
            )
            online.assert_awaited_once()

    def test_sem_sinal(self):
        with patch.object(voz, "modelo") as modelo:
            self.assertFalse(
                voz.transcrever(np.zeros(48000, dtype="float32"), 48000, "en")["texto"]
            )
            modelo.assert_not_called()

    def test_captura_limitada(self):
        sd = Mock()
        sd.query_devices.return_value = {"default_samplerate": 48000}
        sd.rec.return_value = np.ones((96000, 1), dtype="float32") * 0.1
        with (
            patch.dict("sys.modules", {"sounddevice": sd, "winsound": Mock()}),
            patch.object(voz, "modelo") as modelo,
        ):
            stt = modelo.return_value.transcribe
            stt.return_value = (
                [SimpleNamespace(text=" Hello", no_speech_prob=0.1, words=[])],
                SimpleNamespace(language="en"),
            )
            self.assertEqual(voz.ouvir("en", 2, adaptativa=False)["texto"], "Hello")
            sd.rec.assert_called_once_with(
                96000, samplerate=48000, channels=1, dtype="float32", blocking=True
            )
            self.assertAlmostEqual(len(stt.call_args.args[0]), 32000, delta=5)
            self.assertIsNone(stt.call_args.kwargs["initial_prompt"])
