import shutil
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import preparar


class Integracao(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.raiz = (
            Path(self.enterContext(tempfile.TemporaryDirectory())) / "Aula de inglês"
        )
        self.raiz.mkdir()
        for arquivo in (
            "curso.py",
            "memoria.py",
            "servidor.py",
            "voz.py",
            "pronuncia.py",
            "captura.py",
            "fonetica.py",
            "fonetica.json",
            "teacher_en.json",
            "voz_local.py",
        ):
            shutil.copy(preparar.RAIZ / arquivo, self.raiz)
        shutil.copytree(preparar.RAIZ / "fontes", self.raiz / "fontes")

    def test_configuracao_repetida(self):
        cfg = self.raiz / ".codex" / "config.toml"
        cfg.parent.mkdir()
        cfg.write_text('[mcp_servers.outro]\ncommand = "teste"\n', encoding="utf-8")
        for _ in range(2):
            preparar.configurar(self.raiz, sys.executable)
        servidores = tomllib.loads(cfg.read_text(encoding="utf-8"))["mcp_servers"]
        self.assertEqual(servidores["outro"]["command"], "teste")
        self.assertEqual(
            servidores["teacheren"]["args"], [str(self.raiz / "servidor.py")]
        )

    async def test_cliente_real(self):
        cfg = preparar.configurar(self.raiz, sys.executable)
        conf = tomllib.loads(cfg.read_text(encoding="utf-8"))["mcp_servers"][
            "teacheren"
        ]
        params = StdioServerParameters(command=conf["command"], args=conf["args"])
        async with stdio_client(params) as canais, ClientSession(*canais) as cliente:
            await cliente.initialize()
            self.assertEqual(len((await cliente.list_tools()).tools), 21)

            async def chamar(nome, **args):
                resultado = await cliente.call_tool(nome, args)
                self.assertFalse(resultado.isError, resultado.content)
                return resultado.structuredContent

            self.assertIsNone((await chamar("progresso"))["aula_atual"])
            self.assertIn("ship", (await chamar("sons", ingles="ship"))["pronuncias"])
            aula = (await chamar("iniciar", cenario="software"))["aula"]
            reserva = await chamar("planejar", aula=aula)
            self.assertTrue(reserva["delegar"])
            self.assertFalse((await chamar("planejar", aula=aula))["delegar"])
            await chamar(
                "parecer",
                aula=aula,
                token=reserva["token"],
                origem="local",
                orientacao="Exercício de teste",
            )
            self.assertEqual(
                (await chamar("iniciar"))["pareceres"][0]["origem"], "local"
            )
            c = await chamar(
                "vocabulario", aula=aula, ingles="deploy", portugues="implantar"
            )
            await chamar("revisar", aula=aula, cartao=c["cartao"], nota=3)
            await chamar(
                "encerrar",
                aula=aula,
                resumo="Muito bem",
                plano="Entrevista",
                nivel="A2",
            )
            self.assertEqual((await chamar("progresso"))["nivel"], "A2")
            self.assertTrue(
                (await cliente.call_tool("ouvir", {"segundos": 80})).isError
            )
