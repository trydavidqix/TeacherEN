"""Trajetórias inteiramente fictícias. Os relógios e diretórios são locais a cada teste."""

from contextlib import closing
from datetime import datetime, UTC, timedelta
from pathlib import Path
import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import curso
import dashboard
import dominio
import fonetica
import memoria as m
import pedagogia
import servidor
import voz


class Aluno(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(m, "PASTA", self.pasta))
        self.tempo = self.enterContext(patch.object(m, "agora"))
        self.abrir(0)

    def abrir(self, dia, **op):
        self.tempo.return_value = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=dia)
        self.n = m.iniciar(**op)["aula"]

    def fechar(self, **op):
        return m.encerrar(self.n, "Resumo", "Outra tarefa", "A1", **op)["relatorio"]

    def observar(
        self, indice=0, nivel="B1", resultado="independente", faceta="gramática", **op
    ):
        argumentos = dict(
            evento=f"turno {indice}",
            faceta=faceta,
            nivel=nivel,
            tarefa=f"situação {indice}",
            item="since vs for",
            evidencia="Explicou o prazo",
            resultado=resultado,
            modalidade="voz",
            transferencia=True,
        )
        return m.avaliar(self.n, **(argumentos | op))

    def serie(self, nivel="B1", inicio=0, **op):
        for i in range(3):
            if i or inicio:
                self.abrir(inicio + 5 * i)
            for k in range(2):
                self.observar(i * 2 + k, nivel, **op)
            self.fechar()

    def estado(self, h="gramática"):
        return m.evolucao(h)["habilidades"][h]

    def test_iniciante_30_dias(self):
        self.serie("Pré-A1")
        self.assertEqual(self.estado()["consolidado"], "Pré-A1")
        self.serie("A1", 20)
        self.assertEqual(self.estado()["consolidado"], "A1")
        self.assertEqual(len(m.evolucao()["historico"]), 6)

    def test_intermediario_60_dias(self):
        self.serie()
        self.abrir(42)
        self.assertEqual(m.iniciar()["modo"], "reavaliacao")
        self.observar(9, "B2", "ajuda")
        self.fechar()
        self.serie("B2", 50)
        self.assertEqual(self.estado()["nivel"], "B2")
        self.assertEqual(self.estado()["objetivo"], "C1")

    def test_avancado_90_dias_revisao_basica(self):
        self.serie("C1")
        self.serie("A1", 80)
        r = self.estado()
        self.assertEqual(r["nivel"], "C1")
        self.assertTrue(r["reavaliar"])
        self.assertLess(r["confianca"], 0.3)
        self.assertEqual(
            len(m.evolucao()["periodos"]["90"]["anterior"]["evidencias"]), 2
        )

    def test_perfil_misto(self):
        for dia in range(0, 11, 5):
            if dia:
                self.abrir(dia)
            for i in (0, 1):
                self.observar(i + dia, "A2", faceta="leitura", modalidade="texto")
                self.observar(i + dia, "C2", faceta="argumentação")
            self.fechar()
        self.assertEqual(self.estado("leitura")["nivel"], "A2")
        self.assertEqual(m.evolucao()["facetas"]["argumentação"]["nivel"], "C2")
        self.assertIsNone(self.estado("escrita")["nivel"])

    def test_poucas_evidencias(self):
        self.observar()
        self.assertEqual(self.estado()["provisorio"], "B1")
        self.fechar()
        self.abrir(8)
        self.observar(1)
        self.assertIsNone(self.estado()["nivel"])
        self.assertEqual(self.estado()["em_desenvolvimento"], "B1")

    def test_ajuda(self):
        self.serie(resultado="ajuda", pistas=2)
        r = self.estado()
        self.assertIsNone(r["nivel"])
        self.assertLess(r["pontos"], 35)
        self.assertEqual(r["sondagem"][0]["autonomas"], 0)
        self.assertEqual(m.evolucao()["periodos"]["30"]["atual"]["assistidas"], 1)

    def test_autocorrecao_e_duplicatas(self):
        for _ in range(2):
            self.observar(resultado="autocorreção")
        self.assertEqual(self.estado()["evidencias"], 1)
        self.assertEqual(self.estado()["pontos"], 80)
        self.assertEqual(self.fechar()["autocorrecoes"], 1)
        self.assertEqual(m.evolucao()["periodos"]["7"]["atual"]["autocorrecoes"], 1)

    def test_retencao_ausente(self):
        self.serie(transferencia=False)
        self.assertIsNone(self.estado()["nivel"])
        self.assertIn("transferência inédita", self.estado()["faltam"])

    def test_nenhum_dominio_por_repetir(self):
        self.serie(tarefa="a mesma frase")
        self.assertIsNone(self.estado()["nivel"])
        self.assertEqual(self.estado()["sondagem"][0]["tarefas"], 1)

    def test_confiabilidade_baixa(self):
        self.serie(confiabilidade="parcial")
        self.assertIsNone(self.estado()["nivel"])
        self.assertFalse(m.evolucao()["dificuldades"])

    def test_recusa_voz_para_texto(self):
        for f in ("leitura", "escrita"):
            with self.assertRaises(ValueError):
                self.observar(faceta=f)
        with self.assertRaises(ValueError):
            self.observar(pistas=1)
        self.assertEqual(self.estado("leitura")["situacao"], "CINZA")

    def test_transcricao_e_falta_de_audio(self):
        self.observar(resultado="transcrição")
        self.observar(2, resultado="insuficiente", faceta="pronúncia")
        with self.assertRaises(ValueError):
            self.observar(3, faceta="fluência")
        self.assertEqual(self.estado()["evidencias"], 0)
        self.assertEqual(self.estado()["total"], 0)
        self.assertFalse(m.evolucao()["dificuldades"])
        self.assertFalse(self.fechar()["erros"])

    def test_dificuldade_e_reincidencia(self):
        self.observar(99, resultado="erro", pistas=1, item="since/for")
        self.assertEqual(m.evolucao()["dificuldades"][0]["estado"], "identificada")
        r = self.observar(98, resultado="parcial", pistas=2, gravidade=3)
        self.assertEqual(r["adaptacao"]["reservar"], "dificuldade")
        self.assertEqual(m.evolucao()["dificuldades"][0]["frequencia"], 2)
        self.assertTrue(m.planejar(self.n, "dificuldade")["delegar"])
        self.assertFalse(m.planejar(self.n, "dificuldade")["delegar"])
        self.serie()
        self.assertEqual(m.evolucao()["dificuldades"][0]["estado"], "dominada")
        self.abrir(20)
        self.observar(9, resultado="erro")
        self.assertEqual(m.evolucao()["dificuldades"][0]["estado"], "reincidente")

    def test_regressao_temporaria(self):
        self.serie("B2")
        self.abrir(12, modo="reavaliacao")
        for i in range(12):
            self.observar(i, "B2", "erro")
        self.fechar()
        self.assertEqual(self.estado()["nivel"], "B2")

    def test_regressao_confirmada(self):
        self.serie("B2")
        self.serie("B1", 45)
        for i, c in enumerate(("gta", "review", "academia")):
            self.abrir(56 + i, modo="reavaliacao", cenario=c)
            self.observar(1, "B2", "erro")
            self.observar(2, "B2", "parcial")
            self.fechar()
            self.assertEqual(self.estado()["nivel"], "B1" if i == 2 else "B2")

    def test_retorno_apos_ausencia(self):
        self.serie("C1")
        self.abrir(156)
        self.assertTrue(self.estado()["reavaliar"])
        self.assertIsNone(self.estado()["pontos"])
        self.assertIn("trimestral", m.iniciar()["planos"]["avaliacoes"])
        self.assertEqual(m.iniciar()["modo"], "reavaliacao")

    def test_planos_e_preferencias(self):
        m.preferencias(cenario_alvo="entrevista")
        self.observar(resultado="erro")
        self.fechar(interesse=1)
        self.abrir(2, minutos=45)
        p = m.iniciar()
        self.assertEqual(p["cenario"], "entrevista")
        self.assertEqual(p["foco"], "gramática")
        self.assertEqual(p["planos"]["temas"]["cotidiano"], 1)
        self.assertTrue(p["planos"]["recuperacao"])
        self.assertEqual(len(p["planos"]["proximas"]), 3)
        for r in [
            p["planos"]["atual"],
            *p["planos"]["proximas"],
            p["planos"]["semana"],
            *p["planos"]["mes"],
        ]:
            for k in (
                "objetivo",
                "justificativa",
                "competencias",
                "exercicios",
                "vocabulario",
                "cenario",
                "duracao",
                "criterios",
                "se_dificil",
                "se_facil",
            ):
                self.assertTrue(r[k])
            self.assertEqual(r["duracao"], 45)

    def test_revisao_fsrs(self):
        cartao = m.vocabulario(self.n, "since", "desde")["cartao"]
        self.observar(cartao=cartao)
        data = m.revisar(self.n, cartao, 3, "x")["proxima_utc"]
        self.assertEqual(m.evolucao()["dificuldades"][0]["revisao"], data)
        self.fechar()
        self.abrir(30)
        self.observar(cartao=cartao, estrategia="retomar")
        m.revisar(self.n, cartao, 1, "x")
        self.assertEqual(m.evolucao()["fsrs"]["retencao"], 0)
        self.assertEqual(m.evolucao()["estrategias"][0]["testes"], 1)

    def test_adaptacao_no_turno(self):
        self.assertEqual(m.diagnostico_linguistico(self.n, "gramática")["nivel"], "A1")
        self.observar(nivel="A1", resultado="erro")
        self.assertEqual(
            m.diagnostico_linguistico(self.n, "gramática")["nivel"], "Pré-A1"
        )
        r = self.observar(1, nivel="A1")
        self.assertEqual(r["adaptacao"]["velocidade_delta"], 5)
        self.assertEqual(m.diagnostico_linguistico(self.n, "gramática")["nivel"], "A2")

    def test_modos_avaliacoes_tempo(self):
        for i, estilo in enumerate(curso.pedagogia()["modes"]):
            self.fechar()
            modo = pedagogia.AVALIACOES[i % 8]
            self.abrir(i + 2, modo=modo, estilo=estilo, minutos=curso.DURACOES[i % 5])
            self.assertEqual(m.iniciar()["estilo"], estilo)
            for f in dominio.FACETAS:
                t = m.diagnostico_linguistico(self.n, f)
                self.assertEqual(t["tempo_alvo_min"], curso.DURACOES[i % 5])
                self.assertTrue(t["criterio"] and t["pergunta"])

    def test_relatorio_persistente(self):
        self.observar(1, espontaneo=True, faceta="vocabulário ativo", item="deadline")
        m.marcar_etapa(self.n, 1, "oi", evento="tic", segundos_ativos=43)
        rel = self.fechar()
        self.assertEqual(rel, m.relatorio(self.n)["relatorio"])
        self.assertEqual(rel["segundos_ativos"], 43)
        self.assertEqual(rel["pontos_fortes"], ["deadline"])
        self.assertEqual(m.evolucao()["vocabulario"]["ativo"], ["deadline"])
        self.assertIsNone(rel["proxima_revisao"])
        self.assertEqual(rel["perfil"]["escrita"]["situacao"], "CINZA")

    def test_atomicidade(self):
        with (
            patch.object(m, "_planos", side_effect=ValueError()),
            self.assertRaises(ValueError),
        ):
            self.fechar()
        self.assertEqual(m.iniciar()["aula"], self.n)
        self.assertIn("aviso", m.relatorio())

    def test_migracao_v2_backup(self):
        pasta = self.pasta / "anterior"
        pasta.mkdir()
        with patch.object(m, "PASTA", pasta):
            base = pasta / "teacheren.sqlite3"
            with closing(sqlite3.connect(base)) as db:
                db.executescript(
                    Path(__file__).with_name("v2.sql").read_text(encoding="utf-8")
                )
                db.execute(
                    "INSERT INTO aulas(id,cenario,inicio,ponto) VALUES(5,'gta','2026-01-01','aguardando')"
                )
                db.execute(
                    "INSERT INTO desempenho VALUES(5,'leitura','a',1,1,'leu','2026-01-01')"
                )
                db.execute("INSERT INTO competencias VALUES(5,'leitura','a','B2',1)")
                db.execute(
                    "INSERT INTO sessoes VALUES(5,?,?)",
                    (
                        json.dumps(dict(curso.roteiro("gta", 1), modo="aula")),
                        json.dumps({"turno": 9}),
                    ),
                )
                db.commit()
            self.assertEqual(m.iniciar()["estado"]["turno"], 9)
            self.n = m.iniciar()["aula"]
            self.assertEqual(m.progresso()["habilidades"]["leitura"]["total"], 1)
            self.fechar()
            backup = next(
                x for x in (pasta / "backups").glob("*") if sqlite_version(x) == 2
            )
            destino = m.restaurar(backup, pasta / "restaurado.db")
            self.assertEqual(sqlite_version(destino), 2)
            self.assertEqual(sqlite_version(base), 3)

    def test_acustica_separa_dispositivo_dificuldade_e_tipo(self):
        for i, (mic, nivel, tipo) in enumerate(
            [
                ("m1", "B1", "conversa"),
                ("m2", "B1", "conversa"),
                ("m1", "A1", "conversa"),
                ("m1", "B1", "repeticao"),
                ("m1", "B1", "conversa"),
            ]
        ):
            if i:
                self.abrir(i)
            dados = dict(
                microfone=mic,
                qualidade="utilizável",
                falas=1,
                palavras=20 + i,
                duracao_s=12,
                fala_s=10,
            )
            with patch.dict(voz.CAPTURAS, {str(i): (tipo, dados)}):
                servidor.guardar_analise(self.n, str(i), nivel)
            r = self.fechar()["acustica"][0]
            self.assertEqual(r["anterior"], 1 if i == 4 else None)
            if i == 4:
                self.assertEqual(r["diferenca"]["palavras_por_minuto_estimadas"], 20)
            if i == 3:
                self.assertNotIn("palavras_por_minuto_estimadas", r["metricas"])

    def test_fonetica(self):
        self.assertGreaterEqual(len(fonetica.biblioteca()["referencias"]), 120)
        dados = dict(
            microfone="A",
            qualidade="utilizável",
            fonemas=[dict(esperado="θ", hipotese="s")],
        )
        with patch.dict(voz.CAPTURAS, {"x": ("repeticao:123", dados)}):
            servidor.guardar_analise(self.n, "x", "A1")
        self.observar(
            1,
            "A1",
            "erro",
            "pronúncia",
            item="th surdo",
            captura="x",
            inteligivel=False,
        )
        r = self.fechar()["acustica"][0]
        self.assertEqual(r["sons"], {"θ": {"s": 1}})
        self.assertEqual(r["inteligiveis"], 0)
        self.assertNotIn("nota", r)

    def test_painel(self):
        self.observar(item="<script>", evidencia="<script>teste</script>")
        html = dashboard.render(dashboard.dados())
        self.assertEqual(html.count("<circle"), 1)
        for x in (
            "O que já sei",
            "O que estou aprendendo",
            "O que preciso melhorar",
            "O que vou estudar depois",
            "<details>",
            "Retenção FSRS",
        ):
            self.assertIn(x, html)
        self.assertNotIn("<script>", html)

    def test_lacuna_de_interacao(self):
        self.serie(faceta="argumentação")
        self.assertIsNone(self.estado("expressão oral")["nivel"])
        self.assertEqual(m.evolucao()["facetas"]["argumentação"]["nivel"], "B1")

    def test_mudanca_de_estrategia(self):
        self.observar(1, estrategia="ditado")
        self.fechar()
        self.abrir(12)
        self.observar(2, estrategia="roleplay")
        self.observar(3, estrategia="roleplay")
        r = m.evolucao()["estrategias"]
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["estrategia"], r[0]["testes"]), ("ditado", 1))

    def test_som_persistente(self):
        for i in range(2):
            with patch.dict(
                voz.CAPTURAS,
                {
                    str(i): (
                        "repeticao:321",
                        dict(fonemas=[dict(esperado="θ", hipotese="s")]),
                    )
                },
            ):
                servidor.guardar_analise(self.n, str(i), "A1")
            self.observar(
                i,
                "A1",
                "erro",
                "pronúncia",
                item="th surdo",
                captura=str(i),
                inteligivel=False,
            )
        self.assertIn("think/sink", str(self.fechar()["proxima_aula"]["exercicios"]))

    def test_repetir_parecer_e_fechamento(self):
        token = m.planejar(self.n)["token"]
        for _ in range(2):
            self.assertTrue(m.parecer(self.n, token, "teste", "local")["salvo"])
        self.assertEqual(self.fechar(), self.fechar())
        self.assertEqual(len(list((self.pasta / "backups").glob("*.sqlite3"))), 1)

    def test_escuta_incerta(self):
        self.fechar()
        self.abrir(2, modo="nivelamento")
        inicial = m.diagnostico_linguistico(self.n)
        self.observar(nivel="A1", faceta=inicial["faceta"], resultado="transcrição")
        r = m.diagnostico_linguistico(self.n)
        self.assertEqual(r["pergunta"], inicial["pergunta"])
        self.assertEqual(r["respondidas"], 0)
        self.assertIn(inicial["faceta"], r["sem_evidencia"])

    def test_consistencia_sem_nota(self):
        for i, som in enumerate(("s", "θ", "s")):
            dados = dict(
                microfone="A",
                qualidade="utilizável",
                fonemas=[dict(esperado="θ", hipotese=som)],
            )
            with patch.dict(voz.CAPTURAS, {str(i): ("repeticao:abc", dados)}):
                servidor.guardar_analise(self.n, str(i), "A1")
        with self.assertRaises(ValueError):
            self.observar(0, "A1", "independente", "pronúncia", captura="0")
        r = m.evolucao()["acustica"][0]
        self.assertEqual(
            list(r["consistencia"].values()), [dict(amostras=3, repeticoes=2)]
        )
        self.assertEqual(self.estado("pronúncia")["situacao"], "CINZA")

    def test_comandos(self):
        for pt, en in [
            ("Qual é meu nível?", "What's my level?"),
            ("Faz meu diagnóstico completo.", "Give me a full assessment"),
            ("O que falta para chegar ao B1?", "What do I need to reach B1?"),
            ("Já estou preparado para o B2?", "Am I ready for B2?"),
            ("Quanto evoluí este mês?", "How much have I improved this month?"),
            ("Quero fazer uma prova", "I want to take a test"),
            ("Vamos continuar de onde paramos.", "Let's pick up where we left off"),
        ]:
            self.assertIsNotNone(voz.comando(pt))
            self.assertEqual(voz.comando(pt), voz.comando(en))
        self.assertNotEqual(
            voz.comando("Am I ready for B2?"), voz.comando("Am I ready for B1?")
        )


def sqlite_version(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("PRAGMA user_version").fetchone()[0]
