"""Configure somente este projeto. Não altere a configuração global do Codex."""

import argparse
import json
import sys
import tomllib
from pathlib import Path

import voz

RAIZ = Path(__file__).resolve().parent
MARCA = "# TeacherEN MCP"
FIM = "# Fim TeacherEN MCP"


def configurar(raiz, python):
    config = raiz / ".codex" / "config.toml"
    config.parent.mkdir(exist_ok=True)
    anterior = config.read_text(encoding="utf-8") if config.exists() else ""
    secao = f"""{MARCA}
[mcp_servers.teacheren]
command = {json.dumps(str(python), ensure_ascii=False)}
args = [{json.dumps(str(raiz / "servidor.py"), ensure_ascii=False)}]
startup_timeout_sec = 45
tool_timeout_sec = 150
{FIM}
"""
    if MARCA in anterior and FIM in anterior:
        inicio, resto = anterior.split(MARCA, 1)
        novo = inicio + secao.rstrip() + resto.split(FIM, 1)[1]
    elif "teacheren" in tomllib.loads(anterior).get("mcp_servers", {}):
        raise ValueError(f"Já existe uma configuração manual de teacheren em {config}.")
    else:
        novo = anterior + ("\n" if anterior else "") + secao
    if "agents" not in tomllib.loads(novo):
        novo += "\n[agents]\nenabled = true\n"
    tomllib.loads(novo)
    if novo != anterior:
        config.write_text(novo, encoding="utf-8")
    return config


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--sem-modelo", action="store_true", help="Pular o download do Whisper"
    )
    parser.add_argument("--acustica", action="store_true", help="Preparar wav2vec2")
    parser.add_argument("--voz-local", action="store_true")
    args = parser.parse_args()
    import os

    os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "180")
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    print("MCP configurado em", configurar(RAIZ, sys.executable))
    if not args.sem_modelo:
        print(
            "Preparando Whisper base multilíngue. O primeiro download tem cerca de 145 MB."
        )
        try:
            voz.preparar_modelo()
            print("Whisper pronto. Use Testar-voz.cmd para conferir o áudio.")
        except Exception as erro:
            print("Aviso: o ditado está pendente.", erro)
            sys.exit(
                "Texto disponível. Repita a instalação com acesso ao Hugging Face."
            )
    if args.voz_local and not args.sem_modelo:
        import voz_local

        for idioma in voz_local.VOZES:
            voz_local.arquivos(idioma, True)
            voz_local.modelo(idioma)
        print("Piper local pronto em en-US e pt-BR.")
    if args.acustica and not args.sem_modelo:
        import fonetica

        fonetica.arquivos(True)
        fonetica.modelo()
        from fontes.pronunciation import forced_align

        print("Preparando wav2vec2 para CPU. Download adicional de cerca de 360 MiB.")
        if not forced_align._ensure_model(baixar=True):
            sys.exit(
                "Falha ao carregar wav2vec2. A instalação padrão continua disponível."
            )
        print("Alinhamento acústico pronto.")
    print(
        "Para estudar por texto, abra ou reabra esta pasta no Codex local e digite 'Começar aula'."
    )
