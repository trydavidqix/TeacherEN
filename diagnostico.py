"""Inspeção sem captura de áudio, alteração do histórico ou inicialização de aula."""

import argparse
import platform
import json
import asyncio
import importlib
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import tomllib
from contextlib import closing
from pathlib import Path

RAIZ = Path(__file__).resolve().parent


def garantir(condicao, mensagem):
    if not condicao:
        raise ValueError(mensagem)


def uv():
    local = RAIZ / ".bootstrap/uv-0.13.9.data/scripts/uv.exe"
    return str(local) if local.is_file() else shutil.which("uv")


def executar(*args):
    r = subprocess.run(
        args, cwd=RAIZ, timeout=25, capture_output=True, text=True, errors="replace"
    )
    garantir(
        r.returncode == 0, (r.stderr or r.stdout or "Comando falhou").strip()[:250]
    )
    return r.stdout.strip()


def dependencias():
    for nome in (
        "fsrs",
        "mcp",
        "edge_tts",
        "faster_whisper",
        "numpy",
        "miniaudio",
        "filelock",
        "pydantic",
    ):
        importlib.import_module(nome)
    if uv():
        executar(uv(), "pip", "check", "--python", sys.executable)
    return "bibliotecas essenciais carregadas"


def integridade():
    import curso

    for arquivo in (
        "AGENTS.md",
        "teacher_en.json",
        "Instalar.cmd",
        "captura.py",
        "fonetica.json",
        "fonetica.py",
        "dashboard.py",
        "Dashboard.cmd",
        "Parar-voz.cmd",
        "recuperar.py",
        "Atualizar.cmd",
        "Praticar.cmd",
        "Diagnostico.cmd",
        "Testar-voz.cmd",
        "servidor.py",
        "aula.py",
        "pronuncia.py",
        "voz.py",
        "voz_local.py",
        "memoria.py",
        "dominio.py",
        "pedagogia.py",
        "preparar.py",
        "pyproject.toml",
        "uv.lock",
    ):
        garantir((RAIZ / arquivo).stat().st_size > 0, arquivo)
    for arquivo in RAIZ.glob("*.py"):
        compile(arquivo.read_bytes(), str(arquivo), "exec")
    for arquivo in ("pyproject.toml", "uv.lock"):
        tomllib.loads((RAIZ / arquivo).read_text(encoding="utf-8"))
    import fonetica

    b = fonetica.biblioteca()
    garantir(
        all(p in b["referencias"] for par in b["pares"] for p in par),
        "Par IPA incompleto",
    )
    return f"{len(curso.perfil())} cenários e arquivos essenciais"


def especialista():

    a = tomllib.loads(
        (RAIZ / ".codex/agents/teacher_en.toml").read_text(encoding="utf-8")
    )
    perfil = json.loads((RAIZ / "teacher_en.json").read_text(encoding="utf-8"))
    garantir(
        a["name"] == perfil["agent"] == "teacher_en"
        and a["model"] == "gpt-6.3-astra"
        and a["model_reasoning_effort"] == "high"
        and perfil["memory"] == "teacheren"
        and "teacher_en.json" in a["developer_instructions"],
        "perfil divergente",
    )
    return "TOML e JSON coerentes. Disponibilidade do modelo depende da conta"


def config():
    return tomllib.loads((RAIZ / ".codex/config.toml").read_text(encoding="utf-8"))


def codex():
    garantir(
        config().get("agents", {}).get("enabled", True),
        "agentes desativados no projeto",
    )
    return "agentes habilitados no projeto"


def mcp():
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def ferramentas():
        params = StdioServerParameters(command=cfg["command"], args=cfg["args"])
        async with stdio_client(params) as io, ClientSession(*io) as cliente:
            await cliente.initialize()
            return {t.name for t in (await cliente.list_tools()).tools}

    cfg = config()["mcp_servers"]["teacheren"]
    garantir(
        cfg.get("enabled", True)
        and Path(cfg["command"]).absolute() == Path(sys.executable).absolute()
        and cfg["args"] == [str(RAIZ / "servidor.py")],
        "Execute Instalar.cmd nesta pasta",
    )
    nomes = asyncio.run(asyncio.wait_for(ferramentas(), 30))
    garantir(
        {
            "ouvir",
            "falar",
            "planejar",
            "iniciar",
            "guardar_analise",
            "encerrar",
            "desempenho",
            "parecer",
            "interromper",
            "preferencias",
            "conversar",
            "autorizar_voz",
            "cronometro",
            "avaliar",
            "diagnostico_linguistico",
            "relatorio",
            "evolucao",
            "revisar",
            "marcar_etapa",
            "vocabulario",
            "retorno",
            "registrar_erro",
            "progresso",
            "sons",
            "backup",
        }
        <= nomes,
        "ferramentas ausentes",
    )
    return f"configuração e {len(nomes)} ferramentas locais"


def banco():
    import memoria

    db = memoria.PASTA / "teacheren.sqlite3"
    if db.exists():
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as con:
            garantir(
                con.execute("PRAGMA quick_check").fetchone()[0] == "ok",
                "falha de integridade",
            )
            memoria.conferir(con)
            tabelas = {
                x[0]
                for x in con.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            garantir(
                {"aulas", "cartoes", "erros", "revisoes"} <= tabelas,
                "esquema incompleto",
            )
            garantir(
                not con.execute("PRAGMA foreign_key_check").fetchone(),
                "referências inválidas",
            )
        return "histórico íntegro, consulta somente leitura"
    with closing(sqlite3.connect(":memory:")) as con:
        con.executescript(memoria.ESQUEMA)
    return "esquema temporário válido. Ainda sem histórico local"


def escrita():
    for pasta in [RAIZ, RAIZ / "data", RAIZ / "data/backups"]:
        if pasta.exists():
            with tempfile.TemporaryFile(dir=pasta):
                pass
    db = RAIZ / "data/teacheren.sqlite3"
    garantir(
        not db.exists() or os.access(db, os.W_OK), "banco sem permissão de escrita"
    )
    return "diretórios locais graváveis"


def revisao():
    from fsrs import Card, Rating, Scheduler

    c, _ = Scheduler().review_card(Card(), Rating.Good)
    garantir(c.due > c.last_review, "revisão inválida")
    return "reagendamento temporário"


def dispositivo(tipo):
    import sounddevice as sd

    d = sd.query_devices(kind=tipo)
    garantir(d["max_" + tipo + "_channels"] > 0, "nenhum canal")
    return str(d["name"]) + " (enumerado, sem gravar ou reproduzir)"


def permissao():
    if os.name != "nt":
        return "acesse o microfone somente no Nitro"
    import winreg

    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone\NonPackaged",
    ) as chave:
        valor = winreg.QueryValueEx(chave, "Value")[0]
    garantir(valor == "Allow", f"privacidade do Windows = {valor}")
    return "política local permite aplicativos de desktop. Confirme com Testar-voz.cmd"


def vozes_locais():
    if os.name != "nt":
        raise RuntimeError("SAPI disponível no Windows")
    saida = executar(
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-Command",
        "Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices() | Where-Object Enabled | ForEach-Object {$_.VoiceInfo.Culture.Name}",
    )
    garantir(
        "en-" in saida and "pt-" in saida, "idiomas SAPI encontrados: " + repr(saida)
    )
    return ", ".join(saida.splitlines())


def piper():
    import voz_local

    for idioma in voz_local.VOZES:
        import miniaudio

        pcm = miniaudio.decode(
            voz_local.sintetizar("Hi there" if idioma == "en" else "Bom dia", idioma)
        )
        garantir(pcm.num_frames > 1000 and max(pcm.samples) > 10, "Voz vazia")
    return "en-US e pt-BR carregados localmente"


def catalogo():
    import voz

    edge_tts = voz.motor_edge()

    async def listar():
        return await asyncio.wait_for(edge_tts.list_voices(), 12)

    faltam = set(voz.VOZES.values()) - {x["ShortName"] for x in asyncio.run(listar())}
    garantir(not faltam, ", ".join(faltam) + " ausente")
    return "Vozes EN e PT listadas. Reprodução não testada"


def whisper():
    import voz

    garantir(voz.modelo().model.is_multilingual, "modelo sem suporte multilíngue")
    return "base multilíngue carregado localmente"


def acustica():
    import fonetica

    rede, vocab = fonetica.modelo()
    garantir(
        rede.get_inputs()[0].name == "audio" and vocab["<pad>"] == 0,
        "Modelo IPA incompatível",
    )
    return fonetica.MODELO + " carregado"


def palavras():
    import torch

    peso = (
        Path(torch.hub.get_dir())
        / "checkpoints"
        / "wav2vec2_fairseq_base_ls960_asr_ls960.pth"
    )
    garantir(peso.is_file(), "Execute Instalar.cmd --acustica")
    from fontes.pronunciation import forced_align

    garantir(forced_align._ensure_model(), "Falha ao carregar o alinhador")
    return "wav2vec2 carregado localmente"


def backups():
    import memoria

    lista = list((memoria.PASTA / "backups").glob("*.sqlite3"))
    garantir(lista, "Sem cópia local ainda")
    for p in sorted(lista)[-3:]:
        with closing(sqlite3.connect(p.as_uri() + "?mode=ro", uri=True)) as db:
            memoria.conferir(db)
    return f"{len(lista)} cópias, últimas {min(len(lista), 3)} verificadas"


def plataforma():
    descricao = platform.platform() + " / " + platform.machine()
    garantir(
        os.name == "nt"
        and platform.machine().lower() in ("amd64", "x86_64")
        and sys.getwindowsversion().major >= 10,
        descricao + " · alvo Windows 10/11 x64",
    )
    return descricao


def sintetizar_edge(nome):
    import voz, miniaudio

    frase = "Hello there" if nome != "Francisca" else "Bom dia"
    audio = asyncio.run(asyncio.wait_for(voz.sintetizar(frase, nome, False), 10))
    pcm = miniaudio.decode(audio)
    garantir(pcm.num_frames > 1600 and max(pcm.samples) > 10, "Áudio inválido")
    return "áudio decodificado sem reproduzir"


def principal(online=False):
    erros = 0

    def verificar(nome, teste, opcional=False):
        nonlocal erros
        try:
            detalhe = teste()
            print(f"OK — {nome} · {detalhe or 'funcionando'}")
        except Exception as erro:
            if not opcional:
                erros += 1
            print(
                f"{'AVISO' if opcional else 'ERRO'} — {nome} · {type(erro).__name__} {str(erro).splitlines()[0][:175] if str(erro) else ''}"
            )

    verificar(
        "Python",
        lambda: (
            garantir(sys.version_info[:2] == (3, 12), "use Python 3.12")
            or sys.version.split()[0]
        ),
    )
    verificar(
        "Ambiente virtual",
        lambda: garantir(
            Path(sys.prefix).resolve() == (RAIZ / ".venv").resolve(),
            "use Diagnostico.cmd",
        ),
    )
    verificar("Windows x64", plataforma, True)
    verificar("uv", lambda: executar(uv() or "uv", "--version"), True)
    verificar("Dependências", dependencias)
    verificar("Arquivos", integridade)
    if (RAIZ / ".git").exists():
        verificar(
            "Integridade Git",
            lambda: (
                executar("git", "diff", "--exit-code", "HEAD", "--", ".")
                or "arquivos rastreados iguais ao commit"
            ),
            True,
        )
    verificar("teacher_en", especialista)
    verificar("Codex", codex, True)
    verificar(
        "Codex CLI",
        lambda: (
            shutil.which("codex")
            or garantir(False, "CLI ausente. O aplicativo também pode abrir o projeto")
        ),
        True,
    )
    verificar("MCP", mcp)
    verificar("Escrita", escrita)
    verificar("SQLite", banco)
    verificar("Backups", backups, True)
    verificar("wav2vec2", palavras, True)
    verificar("FSRS", revisao)
    verificar("Whisper", whisper, True)
    verificar("Acústica opcional", acustica, True)
    if os.name == "nt":
        verificar("Permissão do microfone", permissao, True)
    verificar("Entrada", lambda: dispositivo("input"), True)
    verificar("Saída", lambda: dispositivo("output"), True)
    verificar("Vozes locais", vozes_locais, True)
    verificar("Piper opcional", piper, True)
    if online:
        verificar("Catálogo Edge", catalogo, True)
        for nome in ("Jenny", "Guy", "Francisca"):
            verificar("Edge " + nome, lambda: sintetizar_edge(nome), True)
    else:
        print("AVISO — Catálogo Edge não consultado. Use Diagnostico.cmd --online")
    return int(erros > 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--online", action="store_true")
    sys.exit(principal(parser.parse_args().online))
