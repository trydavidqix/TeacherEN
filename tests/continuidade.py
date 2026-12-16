"""Verificação de persistência entre processos da CLI sem acessar a pasta de dados real."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def verificar():
    raiz = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as nome:
        local = Path(nome)
        for arquivo in (
            "aula.py",
            "curso.py",
            "dominio.py",
            "memoria.py",
            "pedagogia.py",
            "pronuncia.py",
            "fonetica.py",
            "fonetica.json",
            "teacher_en.json",
        ):
            shutil.copy(raiz / arquivo, local)
        shutil.copytree(raiz / "fontes", local / "fontes")

        def executar(acao, **campos):
            return json.loads(
                subprocess.check_output(
                    [
                        sys.executable,
                        "-X",
                        "utf8",
                        "aula.py",
                        acao,
                        *[f"{k}={v}" for k, v in campos.items()],
                    ],
                    cwd=local,
                )
            )

        aula = executar("iniciar", modo="nivelamento", minutos=15)["aula"]
        pergunta = executar(
            "diagnostico_linguistico", aula=aula, faceta="expressão oral"
        )["pergunta"]
        executar(
            "marcar_etapa",
            aula=aula,
            evento="t1",
            etapa=1,
            ponto="aguardando",
            turno=1,
            pergunta=pergunta,
        )
        assert executar("iniciar")["estado"]["pergunta"] == pergunta
        for _ in range(2):
            executar(
                "avaliar",
                aula=aula,
                evento="mesmo",
                faceta="expressão oral",
                tarefa="pedir",
                item="to go",
                nivel="A1",
                evidencia="pediu para viagem",
                resultado="independente",
                modalidade="voz",
            )
        executar("encerrar", aula=aula, resumo="fim", plano="viagem", nivel="A1")
        balanco = executar("relatorio", aula=aula)
        assert balanco["relatorio"]["independentes"] == 1
        assert len(balanco["planos"]["proximas"]) == 3
        assert len(list((local / "data" / "backups").glob("*.sqlite3"))) == 1
        print(
            "OK · retomada, idempotência, fechamento, backup e planos em processos separados"
        )


if __name__ == "__main__":
    verificar()
