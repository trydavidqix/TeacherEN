import io
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

import praticar
import pronuncia as p
import voz
from fontes.pronunciation import forced_align


class Pronuncia(unittest.TestCase):
    def test_sons(self):
        palavras = p.sons("ship sheep")["pronuncias"]
        self.assertIn("SH IH1 P", palavras["ship"])
        self.assertIn("SH IY1 P", palavras["sheep"])

    def test_comparacao(self):
        resultado = p.analisar(None, [], "I need a sheep", "I need a ship")
        self.assertEqual(
            resultado["divergencias_de_texto"],
            [{"esperado": "ship", "transcrito": "sheep"}],
        )
        self.assertNotIn("wav2vec2", resultado)
        self.assertEqual(
            p.analisar(None, [], "I’m here!", "I'm here")["divergencias_de_texto"], []
        )

    def test_acustica_indisponivel(self):
        with patch.object(forced_align, "align", return_value=None):
            self.assertIn("aviso_acustica", p.analisar(None, [], "one", "one", True))
        with self.assertRaises(ValueError):
            voz.ouvir(acustica=True)
        with self.assertRaises(ValueError):
            voz.ouvir("pt", referencia="Coffee")

    def test_tom(self):
        t = np.arange(16000) / 16000
        subida = np.sin(2 * np.pi * (110 * t + 60 * t * t))
        self.assertGreater(p.final(subida), 0.5)
        self.assertLess(p.final(subida[::-1]), -0.5)
        self.assertIsNone(p.final(np.zeros(16000)))

    def test_ctc(self):
        # Letras repetidas precisam de um intervalo em branco.
        frames = np.log(
            np.array(
                [[0.99, 0.01], [0.01, 0.99], [0.99, 0.01], [0.01, 0.99], [0.99, 0.01]]
            )
        )
        self.assertEqual(forced_align._viterbi(frames, [1, 1], 0), [-1, 0, -1, 1, -1])
        self.assertEqual(forced_align._viterbi(frames[:2], [1, 1], 0), [])

    def test_pausas(self):
        a = np.zeros(192000, dtype=np.float32)
        palavras = [SimpleNamespace(start=0, end=3), SimpleNamespace(start=4, end=11)]
        trechos = [{"start": 0, "end": 48000}, {"start": 64000, "end": 176000}]
        with patch("faster_whisper.vad.get_speech_timestamps", return_value=trechos):
            self.assertNotIn(
                "palavras_por_minuto_estimadas",
                p.analisar(a, palavras * 6, "Hello there " * 6),
            )
            a[:] = 0.1 * np.sin(np.arange(a.size) * 0.1)
            a[48000:64000] = 0
            dados = p.analisar(a, palavras * 6, "Hello there " * 6)
            self.assertEqual(
                dados["pausas_estimadas"], [{"inicio_s": 3, "segundos": 1}]
            )
            self.assertIn("palavras_por_minuto_estimadas", dados)
            self.assertNotIn(
                "palavras_por_minuto_estimadas", p.analisar(a, palavras[:1], "Hi")
            )

    def test_pratica(self):
        saida = io.StringIO()
        with (
            patch("builtins.input", side_effect=["1", "d", "s", "", ""]),
            patch.object(voz, "falar", return_value={"motor": "Windows"}) as falar,
            patch.object(
                voz,
                "ouvir",
                return_value={
                    "texto": "coffee",
                    "pistas": {
                        "divergencias_de_texto": [
                            {"esperado": "cup", "transcrito": "coffee"}
                        ]
                    },
                },
            ) as ouvir,
            redirect_stdout(saida),
        ):
            praticar.main()
        falar.assert_called_once_with(
            "Could I get a small coffee to go?", devagar=True, online=False
        )
        ouvir.assert_called_once_with(referencia="Could I get a small coffee to go?")
        self.assertIn("Modelo: cup", saida.getvalue())
