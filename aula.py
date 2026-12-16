"""Acesso local à memória quando o cliente MCP não está disponível."""

import argparse
import json

from pydantic import ValidationError, validate_call

import memoria

FUNCOES = {
    f.__name__: f
    for f in (
        memoria.progresso,
        memoria.avaliar,
        memoria.diagnostico_linguistico,
        memoria.relatorio,
        memoria.evolucao,
        memoria.planejar,
        memoria.cronometro,
        memoria.parecer,
        memoria.preferencias,
        memoria.retorno,
        memoria.desempenho,
        memoria.iniciar,
        memoria.marcar_etapa,
        memoria.vocabulario,
        memoria.revisar,
        memoria.registrar_erro,
        memoria.encerrar,
        memoria.backup,
    )
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("acao", nargs="?", choices=FUNCOES, default="progresso")
    parser.add_argument("campos", nargs="*", help="nome=valor")
    args = parser.parse_args()
    try:
        campos = dict(c.split("=", 1) for c in args.campos)
        for campo in (
            "aula",
            "cartao",
            "etapa",
            "nota",
            "acertos",
            "perguntas",
            "total",
            "turno",
            "minutos",
            "erro",
            "segundos_ativos",
            "velocidade",
            "meta_minutos",
        ):
            if campo in campos:
                campos[campo] = int(campos[campo])
        resultado = validate_call(FUNCOES[args.acao])(**campos)
    except (ValueError, ValidationError) as erro:
        parser.error(str(erro))
    print(json.dumps(resultado, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
