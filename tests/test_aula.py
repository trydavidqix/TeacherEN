import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import memoria as m
from curso import CENARIOS, ETAPAS


class Aula(unittest.TestCase):
    def setUp(self):
        pasta = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(m, "PASTA", Path(pasta) / "memória"))
        self.aula = m.iniciar()["aula"]

    def test_cenarios_e_duracao(self):
        self.assertEqual(sum(m for _, m in ETAPAS), 30)
        vistos = []
        for esperado in CENARIOS:
            plano = m.iniciar()
            vistos.append(plano["cenario"])
            self.assertEqual(plano["cenario"], esperado)
            self.assertEqual(len(plano["termos"]), 3)
            m.encerrar(plano["aula"], "Teste", "Repetir", "A1")
        self.assertEqual(len(set(vistos)), 20)
        self.assertEqual(m.iniciar()["cenario"], "cotidiano")

    def test_retomada_e_protecao_do_historico(self):
        m.marcar_etapa(self.aula, 4, "Pedir café")
        with self.assertRaises(ValueError):
            m.iniciar("software")
        self.assertEqual(m.iniciar()["etapa_atual"], 4)
        self.assertEqual(m.iniciar()["ponto"], "Pedir café")
        m.encerrar(self.aula, "Terminou", "Ouvir de novo", "A2", 1, 2)
        with self.assertRaises(ValueError):
            m.encerrar(self.aula, "duplicado", "outro", "B2")
        with self.assertRaises(ValueError):
            m.vocabulario(self.aula, "the station", "a estação")
        perfil = m.progresso()
        self.assertEqual(perfil["nivel"], "A2")
        self.assertEqual(perfil["ultimas_aulas"][0]["acertos"], 1)
        self.assertIsNone(perfil["aula_atual"])

    def test_fsrs_persiste_e_nao_duplica(self):
        cartao = m.vocabulario(self.aula, "It’s on me", "por minha conta")["cartao"]
        self.assertEqual(m.progresso()["fila"][0]["id"], cartao)
        data = m.revisar(self.aula, cartao, 1)["proxima_utc"]
        repetido = m.vocabulario(self.aula, "  it's on me ", "sem alteração")
        self.assertFalse(repetido["novo"])
        self.assertEqual(repetido["portugues"], "por minha conta")
        self.assertEqual(m.progresso()["esquecidos"][0]["id"], cartao)
        self.assertEqual(m.progresso()["fila"], [])
        with self.assertRaises(ValueError):
            m.revisar(self.aula, cartao, 3)
        m.encerrar(self.aula, "Vimos contas", "Repetir", "A1")
        proxima = m.iniciar()["aula"]
        with patch.object(m, "agora", return_value=datetime.fromisoformat(data)):
            self.assertEqual(len(m.progresso()["fila"]), 1)
            m.revisar(proxima, cartao, 3)
        self.assertEqual(m.progresso()["esquecidos"], [])
        with m.banco() as db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM revisoes").fetchone()[0], 2
            )

    def test_erros_e_backup(self):
        for padrao in ["Artigo", "artigo"]:
            m.registrar_erro(
                self.aula, "gramática", padrao, "I am developer", "I am a developer"
            )
        self.assertEqual(m.progresso()["dificuldades"][0]["ocorrencias"], 2)
        saida = m.encerrar(self.aula, "Boa", "Teste", "A1")
        with closing(sqlite3.connect(saida["arquivo"])) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(
                db.execute("SELECT resumo FROM aulas").fetchone()[0], "Boa"
            )
            self.assertEqual(db.execute("SELECT COUNT(*) FROM erros").fetchone()[0], 2)

    def test_escuta_sem_inventar_pontos(self):
        for acertos, total in [(1, None), (1, 0), (3, 2), (-1, 3)]:
            with self.assertRaises(ValueError):
                m.encerrar(self.aula, "teste", "próximo", "A1", acertos, total)
        m.encerrar(self.aula, "Sem áudio", "Amanhã", "A1")
        self.assertIsNone(m.progresso()["ultimas_aulas"][0]["perguntas"])

    def test_aviso_se_backup_falhar(self):
        with patch.object(m, "backup", side_effect=OSError("disco cheio")):
            resposta = m.encerrar(self.aula, "Boa", "Teste", "A1")
        self.assertIn("aviso", resposta)
        self.assertIsNone(m.progresso()["aula_atual"])
