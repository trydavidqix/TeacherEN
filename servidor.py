"""Servidor MCP local de uso individual. Transporte stdio."""

import asyncio
from functools import wraps

from mcp.server.fastmcp import FastMCP

import memoria
import pronuncia
import voz

mcp = FastMCP("TeacherEN", log_level="WARNING")

for funcao in (
    memoria.progresso,
    memoria.iniciar,
    memoria.marcar_etapa,
    memoria.vocabulario,
    memoria.revisar,
    memoria.registrar_erro,
    memoria.encerrar,
    memoria.backup,
    pronuncia.sons,
):
    mcp.add_tool(funcao)


def em_thread(funcao):
    # Tanto a síntese como o PortAudio são bloqueantes para o servidor.
    @wraps(funcao)
    async def executar(*args, **kwargs):
        return await asyncio.to_thread(funcao, *args, **kwargs)

    return executar


mcp.add_tool(em_thread(voz.ouvir))
mcp.add_tool(em_thread(voz.falar))

if __name__ == "__main__":
    mcp.run(transport="stdio")
