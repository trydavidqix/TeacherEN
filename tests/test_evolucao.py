import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch, AsyncMock, Mock
from urllib.request import urlopen
from urllib.error import HTTPError

import numpy as np
from fsrs import Card
import captura
import curso
import dashboard
import diagnostico
import fonetica
import memoria as m
import pronuncia
import servidor
import voz


class Historico(unittest.TestCase):
    def setUp(self):
        pasta = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(m, "PASTA", pasta))
        self.base = pasta / "teacheren.sqlite3"

    def legado(self):
        with closing(sqlite3.connect(self.base)) as db:
            db.executescript(Path(__file__).with_name("anterior.sql").read_text())
            db.execute(
                "INSERT INTO aulas(id,cenario,inicio,fim,nivel,acertos,perguntas) VALUES(2,'review','2025-01-01','2025-01-02','A2',1,2)"
            )
            db.execute(
                "INSERT INTO aulas(id,cenario,inicio,etapa,ponto) VALUES(5,'vlog','2025-01-02',4,'Nova tomada')"
            )
            c = Card(card_id=1)
            db.execute(
                "INSERT INTO cartoes VALUES(1,'film','film','filmar',?,?,2,3)",
                (c.to_json(), m.iso(c.due)),
            )
            db.execute(
                "INSERT INTO erros VALUES(1,2,'gramática','artigo','a apple','an apple')"
            )
            db.execute("INSERT INTO revisoes VALUES(2,1,2,3,'2025-01-02','{}')")
            db.commit()

    def test_migracao_legado_real(self):
        self.legado()
        for _ in range(2):
            plano = m.iniciar()
            self.assertEqual(
                (plano["aula"], plano["ponto"], plano["etapa_atual"]),
                (5, "Nova tomada", 4),
            )
            self.assertEqual(
                m.progresso()["habilidades"]["compreensão oral"]["total"], 2
            )
        with m.banco() as db:
            self.assertEqual(len(db.execute("SELECT * FROM catalogo").fetchall()), 20)
            for tabela in ("cartoes", "erros", "revisoes"):
                self.assertEqual(
                    db.execute(f"SELECT count(*) FROM {tabela}").fetchone()[0], 1
                )
        backups = list((m.PASTA / "backups").glob("*"))
        self.assertEqual(len(backups), 1)
        destino = m.restaurar(backups[0], m.PASTA / "recuperado.db")
        with closing(sqlite3.connect(destino)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
        with self.assertRaises(FileExistsError):
            m.restaurar(backups[0], self.base)

    def test_recusa_base_estranha(self):
        with closing(sqlite3.connect(self.base)) as db:
            db.execute("CREATE TABLE outra(id)")
        with self.assertRaises(ValueError):
            m.progresso()

    def test_falha_backup_impede_migrar(self):
        self.legado()
        original = self.base.read_bytes()
        with (
            patch.object(m, "backup", side_effect=OSError()),
            self.assertRaises(OSError),
        ):
            m.iniciar()
        self.assertEqual(self.base.read_bytes(), original)

    def test_disputa(self):
        n = m.iniciar()["aula"]
        with ThreadPoolExecutor(4) as pool:
            reservas = list(
                pool.map(
                    lambda motivo: m.planejar(n, motivo),
                    ["abertura", "dificuldade"] * 4,
                )
            )
        self.assertEqual(sum(r["delegar"] for r in reservas), 1)
        r = next(r for r in reservas if r["delegar"])
        m.parecer(n, r["token"], "Treinar em pares", "teacher_en")
        with self.assertRaises(ValueError):
            m.parecer(n, r["token"], "Repetir", "local")
        self.assertFalse(m.planejar(n, r["motivo"])["delegar"])
        self.assertTrue(
            m.planejar(
                n, "abertura" if r["motivo"] == "dificuldade" else "dificuldade"
            )["delegar"]
        )

    def test_expirada(self):
        n = m.iniciar()["aula"]
        m.planejar(n)
        with patch.object(m, "agora", return_value=m.agora() + timedelta(minutes=6)):
            self.assertEqual(m.planejar(n)["origem"], "local")

    def test_retomada(self):
        n = m.iniciar("cs2", 15)["aula"]
        for _ in range(2):
            m.marcar_etapa(
                n,
                4,
                "Sala",
                turno=8,
                pergunta="Which map?",
                exercicio="lobby",
                ultimo_turno="Hi",
                proxima="confirmar",
                segundos_ativos=24,
                evento="8",
                pausada=True,
            )
        a = m.iniciar()
        self.assertEqual(a["duracao"], 15)
        self.assertEqual(a["estado"]["pergunta"], "Which map?")
        self.assertEqual(a["estado"]["ultimo_turno"], "Hi")
        self.assertEqual(m.progresso()["tempo_estudado_s"], 24)
        with self.assertRaises(ValueError):
            m.marcar_etapa(n, 2, "antigo", turno=2)

    def test_niveis(self):
        for i, k in enumerate(["academia", "review"]):
            n = m.iniciar(k)["aula"]
            for _ in range(2):
                m.desempenho(
                    n,
                    "leitura",
                    "texto",
                    2,
                    2,
                    "localizou condições",
                    nivel="B2",
                    independente=True,
                )
            hab = m.progresso()["habilidades"]
            self.assertIsNone(hab["leitura"]["nivel"])
            self.assertIsNone(hab["leitura"]["consolidado"])
            self.assertEqual(hab["leitura"]["provisorio"], "B2")
            self.assertIsNone(hab["escrita"]["nivel"])
            self.assertEqual(hab["leitura"]["total"], (i + 1) * 2)
            m.encerrar(n, "texto", "treinar", "A1")
        self.assertEqual(m.progresso()["nivel"], "A1")
        self.assertIn("balanco", m.iniciar(modo="mensal"))

    def test_correcoes(self):
        n = m.iniciar()["aula"]
        for _ in range(2):
            e = m.registrar_erro(n, "gramática", "artigo", "a apple", "an apple", "t1")[
                "erro"
            ]
            m.retorno(n, e, "t2", "an apple", "an egg", "independente")
        self.assertEqual(len(m.progresso()["retornos"]), 1)
        self.assertEqual(m.progresso()["dificuldades"][0]["ocorrencias"], 1)

    def test_acumular(self):
        n = m.iniciar()["aula"]
        a = {"duracao_s": 6, "fala_s": 5, "palavras": 14}
        with patch.dict(voz.CAPTURAS, {k: ("conversa", a) for k in "abcd"}):
            self.assertNotIn(
                "palavras_por_minuto_estimadas",
                servidor.guardar_analise(n, "a")["fluencia_sessao"],
            )
            for _ in range(2):
                self.assertEqual(
                    servidor.guardar_analise(n, "b")["fluencia_sessao"][
                        "palavras_por_minuto_estimadas"
                    ],
                    140,
                )
            m.encerrar(n, "ok", "vlog", "A1")
            n = m.iniciar()["aula"]
            self.assertEqual(
                servidor.guardar_analise(n, "c")["sessao_anterior"]["turnos_validos"], 2
            )
            with self.assertRaises(ValueError):
                m.desempenho(n, "pronúncia", "abc", 1, 1, "texto", "c")

    def test_cronometro(self):
        n = m.iniciar()["aula"]
        t = m.agora()
        with patch.object(m, "agora", return_value=t):
            m.cronometro(n, "iniciar", "a")
        with patch.object(m, "agora", return_value=t + timedelta(seconds=30)):
            for _ in range(2):
                self.assertEqual(m.cronometro(n, "concluir", "a")["segundos"], 30)
        m.cronometro(n, "iniciar", "b")
        m.marcar_etapa(n, 3, "Pausado", pausada=True)
        self.assertFalse(m.cronometro(n, "concluir", "b")["registrado"])
        m.cronometro(n, "iniciar", "c")
        with patch.object(m, "agora", return_value=t + timedelta(hours=1)):
            self.assertFalse(m.cronometro(n, "concluir", "c")["registrado"])
        self.assertEqual(dashboard.dados()["segundos"], 30)

    def test_adaptacao(self):
        n = m.iniciar()["aula"]
        m.desempenho(n, "escrita", "email", 0, 1, "faltou condição")
        m.encerrar(n, "E-mail", "Checar condição", "A1")
        plano = m.iniciar()
        self.assertEqual(plano["foco"], "escrita")
        self.assertEqual(sum(plano["segundos_por_etapa"]), 1800)
        self.assertGreater(plano["segundos_por_etapa"][5], 180)

    def test_fluencia_nao_inferida(self):
        n = m.iniciar()["aula"]
        with self.assertRaises(ValueError):
            m.desempenho(n, "fluência", "frase", 1, 1, "Whisper sem áudio")
        with patch.dict(
            voz.CAPTURAS,
            {"nova": ("conversa", {"palavras": 20, "duracao_s": 13, "fala_s": 11})},
        ):
            servidor.guardar_analise(n, "nova")
            self.assertTrue(
                m.desempenho(
                    n, "fluência", "frase", 1, 1, "manteve o turno", captura="nova"
                )["registrado"]
            )

    def test_painel(self):
        m.preferencias(voz="Guy", velocidade=10, meta_minutos=120)
        n = m.iniciar()["aula"]
        m.marcar_etapa(
            n, 1, "<script>alert(1)</script>", evento="1", segundos_ativos=60
        )
        d = dashboard.dados()
        self.assertEqual((d["meta"], d["semana"], d["sequencia"]), (120, 60, 1))
        self.assertNotIn("<script>", dashboard.render(d))
        self.assertEqual(m.iniciar()["preferencias"]["voz"], "Guy")

    def test_http_local(self):
        http, rota = dashboard.servidor()
        self.assertEqual(http.server_address[0], "127.0.0.1")
        url = f"http://127.0.0.1:{http.server_port}"
        with http:
            threading.Thread(target=http.serve_forever, daemon=True).start()
            try:
                with urlopen(url + rota, timeout=10) as r:
                    self.assertIn(b"TeacherEN", r.read())
                    self.assertEqual(r.headers["Cache-Control"], "no-store")
                with self.assertRaises(HTTPError):
                    urlopen(url, timeout=10)
            finally:
                http.shutdown()


class Voz(unittest.TestCase):
    def test_comandos(self):
        for texto, ordem in [
            ("Mais rápido!", "rapido"),
            ("I didn't understand.", "reformular"),
            ("End the lesson", "encerrar"),
            ("Pausar", "pausar"),
            ("I like to pause music", None),
        ]:
            self.assertEqual(voz.comando(texto), ordem)

    def test_permissao(self):
        servidor.interromper()
        with patch.object(voz, "ouvir") as iniciar:
            with self.assertRaises(ValueError):
                servidor.ouvir()
            sessao = servidor.autorizar_voz(True)["sessao"]
            servidor.interromper()
            with self.assertRaises(ValueError):
                servidor.ouvir(sessao)
            iniciar.assert_not_called()

    def test_cancelar(self):
        with voz.exclusivo():
            with self.assertRaises(RuntimeError):
                with voz.exclusivo():
                    pass
            self.assertTrue(voz.interromper()["interrompido"])
            self.assertTrue(voz.PARAR.is_set())
        voz.PARAR.clear()

    def test_vad(self):
        bloco = np.ones(1536, dtype=np.float32) * 0.1
        with patch(
            "faster_whisper.vad.get_vad_model",
            return_value=Mock(return_value=np.array([0.99])),
        ):
            self.assertEqual(
                captura.detectar(
                    [bloco] * 30, threading.Event(), "conversa", lambda: True
                ).size,
                0,
            )
            stop = threading.Event()
            stop.set()
            self.assertEqual(captura.detectar([bloco] * 30, stop, "conversa").size, 0)
        self.assertGreater(captura.LIMITES["conversa"], 10)
        self.assertGreater(captura.LIMITES["fluencia"], captura.LIMITES["conversa"])

    def test_sem_evidencia(self):
        self.assertNotIn("fonemas", fonetica.analisar(np.zeros(32000), "ship"))
        self.assertNotIn(
            "palavras_por_minuto_estimadas",
            pronuncia.ritmo(
                [dict(fala_s=10, duracao_s=12, palavras=20, cobertura=False)]
            ),
        )

    def test_edge_cache(self):
        with (
            patch.object(voz, "REPETIR_EDGE_APOS", {}),
            patch.object(
                voz, "sintetizar", AsyncMock(side_effect=TimeoutError)
            ) as online,
            patch("voz_local.sintetizar", return_value=b"wav"),
            patch.object(voz, "reproduzir"),
        ):
            self.assertEqual(voz.falar("hello")["motor"], "Piper")
            self.assertEqual(voz.falar("hi", "Guy")["motor"], "Piper")
            online.assert_awaited_once()

    def test_diagnostico(self):
        with patch.object(voz, "ouvir", side_effect=AssertionError):
            self.assertIn("20", diagnostico.integridade())
            self.assertIn("TOML", diagnostico.especialista())
        self.assertEqual(len(curso.METODOS), 8)

    def test_parar_por_sinal(self):
        with (
            tempfile.TemporaryDirectory() as pasta,
            patch.object(voz, "SINAL", Path(pasta) / "sinal"),
        ):
            sessao = servidor.autorizar_voz(True)["sessao"]
            with voz.exclusivo():
                voz.SINAL.write_text("parar")
                self.assertTrue(voz.PARAR.wait(2))
            with self.assertRaises(ValueError):
                servidor.checar(sessao)
        voz.PARAR.clear()

    def test_continua_sem_eco(self):
        with (
            patch.object(voz, "ULTIMA_SAIDA", voz.time.monotonic()),
            patch.object(voz, "ULTIMA_FRASE", "What time is it?"),
        ):
            self.assertTrue(voz.possivel_eco("what time is it"))
            self.assertFalse(voz.possivel_eco("It is ten."))
        sessao = servidor.autorizar_voz(True)["sessao"]
        with (
            patch.object(servidor, "falar", return_value={"motor": "interrompido"}),
            patch.object(servidor, "ouvir") as ouvir,
        ):
            servidor.conversar("Hello", "1", sessao)
            ouvir.assert_not_called()
        servidor.interromper()

    def test_referencias(self):
        refs = fonetica.biblioteca()["referencias"]
        for c in curso.perfil().values():
            for r in c["pronunciation"]:
                self.assertIn(fonetica.chave(r["text"]), refs)
            for dialogo in c["dialogues"]:
                self.assertGreaterEqual(len(dialogo), 3)

    def test_retomar_dispositivo(self):
        sd = Mock()
        sd.PortAudioError = OSError
        sd.query_devices.return_value = {"default_samplerate": 48000}
        with (
            patch.dict("sys.modules", {"sounddevice": sd, "winsound": Mock()}),
            patch.object(voz, "modelo"),
            patch.object(
                captura, "gravar", side_effect=[OSError(), np.zeros(1)]
            ) as gravar,
        ):
            self.assertFalse(voz.ouvir()["texto"])
            self.assertEqual(gravar.call_count, 2)

    def test_comando_com_voz_local(self):
        with (
            patch.object(
                servidor.memoria,
                "preferencias",
                return_value={"motor": "local", "voz": "Guy", "velocidade": 10},
            ),
            patch("voz_local.sintetizar", return_value=b"wav") as synth,
            patch.object(voz, "reproduzir"),
            patch.object(voz, "sintetizar") as externo,
        ):
            self.assertEqual(servidor.falar("Hi there")["motor"], "Piper")
            synth.assert_called_once_with("Hi there", "en", 10)
            externo.assert_not_called()
