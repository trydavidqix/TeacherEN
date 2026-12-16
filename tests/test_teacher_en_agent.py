import json
import tomllib
import unittest
from pathlib import Path

from curso import CENARIOS

ROOT = Path(__file__).resolve().parents[1]


class TeacherENAgentTest(unittest.TestCase):
    def test_role(self):
        path = ROOT / ".codex" / "agents" / "teacher_en.toml"
        role = tomllib.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(role["name"], "teacher_en")
        self.assertEqual(role["model"], "gpt-6.3-astra")
        self.assertEqual(role["model_reasoning_effort"], "high")
        self.assertTrue(role["description"].strip())
        self.assertIn("teacher_en.json", role["developer_instructions"])

    def test_lesson_variants(self):
        profile = json.loads((ROOT / "teacher_en.json").read_text(encoding="utf-8"))
        self.assertEqual(profile["agent"], "teacher_en")
        self.assertEqual(profile["memory"], "teacheren")
        self.assertEqual((profile["native"], profile["target"]), ("pt-BR", "en-US"))
        self.assertCountEqual([s["id"] for s in profile["scenarios"]], list(CENARIOS))
        for scene in profile["scenarios"]:
            for key in ("opening", "twist", "goal"):
                self.assertTrue(scene[key].strip())

    def test_incompatibilidades(self):
        import curso, copy

        data = json.loads((ROOT / "teacher_en.json").read_text(encoding="utf-8"))
        self.assertEqual(len(curso.validar(data)), 20)
        for campo, valor in (
            ("id", None),
            ("id", "viagem"),
            ("transfer", []),
            ("name", ""),
            ("listening", [{}, {}]),
            ("vocabulary", {}),
            ("levels", {}),
            ("twists", ["x", "y"]),
        ):
            ruim = copy.deepcopy(data)
            ruim["scenarios"][0][campo] = valor
            with self.assertRaises(ValueError):
                curso.validar(ruim)
        for k in CENARIOS:
            for minutos in curso.DURACOES:
                self.assertEqual(
                    sum(curso.roteiro(k, 1, minutos)["segundos_por_etapa"]),
                    60 * minutos,
                )
                self.assertEqual(
                    len(
                        {
                            curso.roteiro(k, 1, minutos, 1, n)["desafio"]
                            for n in curso.NIVEIS
                        }
                    ),
                    6,
                )
