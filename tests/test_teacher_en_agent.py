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
