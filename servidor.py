"""Servidor MCP local de uso individual. Transporte stdio."""

import asyncio
import time
import secrets
from typing import Literal
from pydantic import validate_call
from functools import wraps

from mcp.server.fastmcp import FastMCP

import memoria
import voz
import pronuncia

mcp = FastMCP("TeacherEN", log_level="WARNING")

for funcao in (
    memoria.progresso,
    memoria.avaliar,
    memoria.diagnostico_linguistico,
    memoria.relatorio,
    memoria.evolucao,
    memoria.planejar,
    memoria.cronometro,
    pronuncia.sons,
    memoria.parecer,
    memoria.preferencias,
    memoria.retorno,
    memoria.iniciar,
    memoria.marcar_etapa,
    memoria.vocabulario,
    memoria.revisar,
    memoria.registrar_erro,
    memoria.encerrar,
    memoria.backup,
):
    mcp.add_tool(funcao)


def em_thread(funcao):
    # Tanto a síntese como o PortAudio são bloqueantes para o servidor.
    @wraps(funcao)
    async def executar(*args, **kwargs):
        try:
            return await asyncio.to_thread(funcao, *args, **kwargs)
        except asyncio.CancelledError:
            interromper()
            raise

    return executar


_sessao = None
_limite = 0
_parada = None


def autorizar_voz(autorizada: bool) -> dict[str, object]:
    """Somente após pedido explícito nesta conversa. A permissão não sobrevive ao processo ou a 15 min de inatividade."""
    global _sessao, _limite, _parada
    if not autorizada:
        return interromper()
    _parada = voz.versao_parada()
    _sessao = secrets.token_urlsafe(24)
    _limite = time.monotonic() + 900
    return {"sessao": _sessao}


def interromper() -> dict[str, object]:
    """Revogue o acesso ao microfone e cancele a captura ou reprodução atual."""
    global _sessao
    _sessao = None
    return voz.interromper()


def checar(sessao):
    global _limite
    if (
        not _sessao
        or _parada != voz.versao_parada()
        or time.monotonic() >= _limite
        or not secrets.compare_digest(_sessao, sessao or "")
    ):
        raise ValueError(
            "É necessário um pedido de voz nesta conversa e uma sessão válida."
        )
    _limite = time.monotonic() + 900


def ouvir(
    sessao: str | None = None,
    idioma: voz.Idioma = "auto",
    segundos: int | None = None,
    referencia: str | None = None,
    acustica: bool | None = None,
    tipo: Literal["repeticao", "conversa", "fluencia", "entrevista"] = "conversa",
    evento: str | None = None,
) -> dict[str, object]:
    """Uma captura VAD por pedido autorizado. Use auto para comandos bilíngues."""
    checar(sessao)
    if referencia and idioma == "auto":
        idioma = "en"
    resultado = validate_call(voz.ouvir)(
        idioma, segundos, referencia, acustica, tipo, evento
    )
    if resultado.get("comando") in ("pausar", "encerrar"):
        interromper()
    return resultado


def falar(
    texto: str,
    devagar: bool = False,
    online: bool = True,
    evento: str | None = None,
    velocidade: int | None = None,
    voz: str | None = None,
) -> dict[str, object]:
    """Fale com preferências locais. voz=Francisca para português. online=false bloqueia o Edge."""
    import voz as audio

    prefs = memoria.preferencias()
    return validate_call(audio.falar)(
        texto,
        voz or prefs.get("voz", "Jenny"),
        devagar,
        online,
        evento,
        velocidade if velocidade is not None else prefs.get("velocidade", 0),
        prefs.get("motor", "auto"),
    )


def conversar(
    texto: str,
    evento: str,
    sessao: str,
    online: bool = True,
    idioma: voz.Idioma = "auto",
) -> dict[str, object]:
    """Modo contínuo autorizado. Uma pergunta e uma resposta, sem abrir o microfone em segundo plano."""
    checar(sessao)
    saida = falar(texto, online=online, evento=evento)
    if saida["motor"] in ("interrompido", "texto"):
        return saida
    return ouvir(sessao=sessao, idioma=idioma, evento=evento)


mcp.add_tool(em_thread(ouvir))
mcp.add_tool(em_thread(conversar))
mcp.add_tool(em_thread(falar))


def guardar_analise(
    aula: int, captura: str, nivel: memoria.NIVEL | None = None
) -> dict[str, object]:
    """Guarde só métricas desta captura autorizada. Compare com a mesma frase, sem inferir melhora."""
    import json

    with memoria.banco() as db:
        memoria.aberta(db, aula)
        anterior = memoria._anterior(db, aula, "analise", captura)
        if anterior:
            return anterior
        if captura not in voz.CAPTURAS:
            raise ValueError("Captura inexistente ou expirada.")
        referencia, dados = voz.CAPTURAS[captura]
        if not nivel:
            nivel = memoria._plano(db, aula).get("nivel")
        dados = dict(dados, nivel=nivel)
        referencia += (
            "|"
            + str(nivel)
            + "|"
            + dados.get("microfone", "?")
            + "|"
            + dados.get("qualidade", "?")
        )
        ultima = db.execute(
            "SELECT metricas FROM amostras WHERE referencia=? ORDER BY instante DESC LIMIT 1",
            (referencia,),
        ).fetchone()
        db.execute(
            "INSERT INTO amostras VALUES(?,?,?,?,?)",
            (
                aula,
                captura,
                referencia,
                json.dumps(dados),
                memoria.iso(memoria.agora()),
            ),
        )
        antes = json.loads(ultima[0]) if ultima else {}

        def grupo(id):
            return pronuncia.ritmo(
                [
                    json.loads(m[0])
                    for m in db.execute(
                        "SELECT metricas FROM amostras WHERE aula=? AND referencia=?",
                        (id, referencia),
                    )
                ]
            )

        anterior_aula = db.execute(
            "SELECT max(aula) FROM amostras WHERE referencia=? AND aula<?",
            (referencia, aula),
        ).fetchone()[0]
        atual = (
            grupo(aula)
            if ":" not in referencia and not referencia.startswith("repeticao")
            else None
        )
        anterior_grupo = grupo(anterior_aula) if atual and anterior_aula else None
        diferenca = {
            k: round(dados[k] - antes[k], 3)
            for k in (
                "duracao_s",
                "fala_s",
                "f0_mediana_hz",
                "tom_final_semitons",
                "palavras_por_minuto_estimadas",
            )
            if dados.get("qualidade") not in ("fraca", "saturada")
            and isinstance(dados.get(k), (float, int))
            and isinstance(antes.get(k), (float, int))
        }
        return memoria._salvar(
            db,
            aula,
            "analise",
            captura,
            {
                "captura": captura,
                "diferenca": diferenca,
                "fluencia_sessao": atual,
                "sessao_anterior": anterior_grupo,
                "anterior": antes.get("ipa_estimado"),
            },
        )


mcp.add_tool(guardar_analise)
mcp.add_tool(memoria.desempenho)
mcp.add_tool(autorizar_voz)
mcp.add_tool(interromper)

if __name__ == "__main__":
    mcp.run(transport="stdio")
