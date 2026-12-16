"""Painel local em memória. Sem telemetria, arquivos HTML ou recursos externos."""

import json
import secrets
import webbrowser
from collections import defaultdict
from datetime import datetime, timedelta
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import memoria as m
import pronuncia


def dados():
    agora = m.agora()
    hoje = agora.date()
    with m.banco() as db:
        aulas = m.linhas(
            db,
            "SELECT id,cenario,nivel,fim,plano FROM aulas WHERE fim IS NOT NULL ORDER BY id DESC",
        )
        aberta = db.execute(
            "SELECT cenario,ponto FROM aulas WHERE fim IS NULL"
        ).fetchone()
        dias = {datetime.fromisoformat(x["fim"]).date() for x in aulas}
        segundos = 0
        semana = 0
        for quando, tempo in db.execute("SELECT instante,segundos FROM atividade"):
            dia = datetime.fromisoformat(quando).date()
            dias.add(dia)
            segundos += tempo
            if hoje - timedelta(days=6) <= dia <= hoje:
                semana += tempo
        streak = 0
        dia = hoje if hoje in dias else hoje - timedelta(days=1)
        while dia in dias:
            streak += 1
            dia -= timedelta(days=1)
        grupos = defaultdict(list)
        sons = []
        for aula, ref, metricas in db.execute(
            "SELECT aula,referencia,metricas FROM amostras ORDER BY instante"
        ):
            x = json.loads(metricas)
            if ":" not in ref and not ref.startswith("repeticao"):
                grupos[(aula, ref)].append(x)
            if x.get("fonemas"):
                sons.append(
                    (aula, x.get("ipa_referencia", "—"), x.get("ipa_estimado", "—"))
                )
        tempo = db.execute(
            "SELECT s.plano FROM sessoes s JOIN aulas a ON a.id=s.aula ORDER BY a.id DESC LIMIT 1"
        ).fetchone()
        planos = m._planos(
            db,
            json.loads(tempo[0])["duracao"] if tempo else 30,
            aberta["cenario"] if aberta else None,
        )
        return dict(
            detalhes=m.panorama(db),
            planos=planos,
            total=len(aulas),
            segundos=segundos,
            semana=semana,
            meta=planos["semana"]["meta_minutos"],
            nivel=aulas[0]["nivel"] if aulas else "A sondar",
            sequencia=streak,
            dias=dias,
            hoje=hoje,
            habilidades=m._habilidades(db),
            aprendidos=db.execute(
                "SELECT count(*) FROM cartoes WHERE ultima_nota>=3"
            ).fetchone()[0],
            revisar=[
                x[0]
                for x in db.execute(
                    "SELECT ingles FROM cartoes WHERE vencimento<=? ORDER BY vencimento",
                    (m.iso(agora),),
                )
            ],
            erros=list(
                db.execute(
                    "SELECT padrao,count(*) FROM erros GROUP BY padrao HAVING count(*)>1 ORDER BY 2 DESC LIMIT 8"
                )
            ),
            fonetica=sons[-8:],
            fluencia=[
                (a, r, q)
                for (a, r), amostras in grupos.items()
                if "palavras_por_minuto_estimadas" in (q := pronuncia.ritmo(amostras))
            ][-8:],
            proxima=(aberta["ponto"] or aberta["cenario"])
            if aberta
            else aulas[0]["plano"]
            if aulas
            else "Nivelamento na cafeteria",
            foco=planos["semana"]["pratica"],
        )


def radar(habilidades):
    from math import cos, sin, pi

    def pos(i, r):
        return f"{200 + r * sin(i * pi / 4):.1f},{167 - r * cos(i * pi / 4):.1f}"

    formas = []
    for r in (28, 56, 84, 112):
        pontos = " ".join(pos(i, r) for i in range(8))
        formas.append(f'<polygon points="{pontos}" fill="none" stroke="#d4dfef"/>')
    nomes = [
        "Escuta",
        "Fala",
        "Pronúncia",
        "Gramática",
        "Vocabulário",
        "Fluência",
        "Leitura",
        "Escrita",
    ]
    marcas = []
    for i, valor in enumerate(habilidades.values()):
        formas.append(f'<path d="M200 167 L{pos(i, 112)}" stroke="#bbcbdf"/>')
        x, y = pos(i, 148).split(",")
        formas.append(
            f'<text x="{x}" y="{y}" text-anchor="middle" fill="#163260" font-size="13">{nomes[i]}</text>'
        )
        if valor["pontos"] is not None:
            ponto = pos(i, 1.12 * valor["pontos"])
            marcas.append(ponto)
            x, y = ponto.split(",")
            formas.append(
                f'<circle cx="{x}" cy="{y}" r="5" fill="#007460"><title>{nomes[i]} · {valor["pontos"]}</title></circle>'
            )
    if len(marcas) == 8:
        formas.insert(
            0, f'<polygon points="{" ".join(marcas)}" fill="#c6f7e9" stroke="#007460"/>'
        )
    return (
        '<svg viewBox="0 0 400 336" role="img" aria-label="Pontuação interna por habilidade">'
        + "".join(formas)
        + "</svg>"
    )


def avancado(d):
    p = d["detalhes"]

    def h(s):
        return escape(str(s))

    def taxa(n):
        return "—" if n is None else f"{100 * n:.1f}%".replace(".", ",")

    def lista(textos):
        li = "".join(f"<li>{h(t)}</li>" for t in textos)
        return "<ul>" + li + "</ul>" if li else "<p>Sem evidência suficiente</p>"

    def detalhes(titulo, corpo):
        return f"<details><summary>{h(titulo)}</summary>{corpo}</details>"

    def bloco(titulo, corpo):
        return f"<section><h2>{titulo}</h2>{corpo}</section>"

    def provas(rows):
        return lista(
            f"{r['instante'][:10]} · #{r['aula']} · {r['cenario']} · {r['faceta']} · {r['nivel'] or '—'} · {r['tarefa']} · {r['resultado']} · {r['evidencia']}"
            + (
                f" · {r['pistas']} pistas · confiabilidade {r['confiabilidade']}"
                if r["resultado"] != "legado"
                else " · sem rubrica detalhada"
            )
            for r in reversed(rows)
        )

    html = bloco(
        "Oito competências",
        radar(p["habilidades"])
        + "<p>Do centro à borda, 0 a 100 pontos internos na dificuldade indicada ao lado. Eixo sem ponto significa falta de medida. Não há nota geral.</p>",
    )
    html2 = "<p>Consolidado · em desenvolvimento. Abra cada linha para consultar a confiança e os resultados observados.</p>"
    for nome, r in p["habilidades"].items():
        titulo = f"{nome.capitalize()}　{r['consolidado'] or '—'} · {r['em_desenvolvimento'] or '—'}"
        nota = r["pontos"] if r["pontos"] is not None else "—"
        conf = r["confianca"] if r["confianca"] is not None else "—"
        info = f"<p>{h(r['situacao'])} · Provisório {h(r['provisorio'] or '—')} · {nota} pts em {h(r['nivel_medido'] or '—')} · Confiança {conf} de 1 · {r['evidencias']} observações válidas</p>"
        if r["reavaliar"]:
            info += "<p>Reavaliar a faixa consolidada antes de fazer previsões.</p>"
        info += lista(
            f"{s['nivel']} · {s['observacoes']} tarefas · {s['autonomas']} autônomas · {s['contextos']} contextos · {s['sessoes']} aulas · {', '.join(s['faltam']) or 'critérios atingidos'}"
            for s in r["sondagem"]
        )
        info += "<p>Confiança combina volume ponderado pela idade e qualidade com aulas e cenários distintos. O cálculo considera a primeira resposta de cada tarefa em até 90 dias.</p>"
        info += lista(
            f"{x['data'][:10]} · {x['habilidades'][nome]['consolidado'] or '—'} · {x['habilidades'][nome]['pontos']} pts"
            for x in p["historico"]
            if x["habilidades"][nome]["pontos"] is not None
        )
        html2 += detalhes(
            titulo,
            info + provas([x for x in p["observacoes"] if x["habilidade"] == nome]),
        )
    html += bloco("Níveis e evidências", html2)
    ciclos = p["dificuldades"]

    def itens(estados):
        return lista(
            f"{g['habilidade']} · {g['item']} · {g['estado']} · {g['frequencia']} erros · {g['recuperacoes_independentes']} recuperações · aulas {', '.join(dict.fromkeys(str(a) for a, _ in g['evidencias']))}"
            for g in ciclos
            if g["estado"] in estados
        )

    vocab = p["vocabulario"]
    html += bloco(
        "O que já sei",
        itens(("dominada", "consolidada"))
        + detalhes(
            "Produção espontânea",
            lista(f"#{x['aula']} · {x['evidencia']}" for x in p["pontos_fortes"]),
        ),
    )
    html += bloco(
        "O que estou aprendendo",
        itens(("em aprendizagem", "em recuperação"))
        + detalhes(
            "Vocabulário ativo e passivo",
            "<p>Palavras produzidas e reconhecidas sem pistas. Uma mesma palavra pode aparecer nos dois grupos.</p>"
            + lista(
                f"{k.capitalize()} · {', '.join(v) or '—'}" for k, v in vocab.items()
            ),
        ),
    )
    html += bloco(
        "O que preciso melhorar",
        itens(("identificada", "reincidente"))
        + detalhes(
            "Dificuldades recorrentes",
            lista(
                f"{x['item']} · {x['frequencia']} erros em {', '.join(x['contextos'])}"
                for x in ciclos
                if x["frequencia"] >= 2 and x["prioridade"]
            ),
        ),
    )
    planos = d["planos"]
    futura = ""
    for r in planos["proximas"]:
        futura += detalhes(
            f"{r['etapa']} · {r['cenario']} · {r['duracao']} min",
            lista(
                [
                    r["objetivo"],
                    r["justificativa"],
                    *r["exercicios"],
                    ", ".join(r["vocabulario"]),
                    *r["criterios"],
                    r["se_dificil"],
                    r["se_facil"],
                ]
            ),
        )
    futura += detalhes(
        "Objetivos por habilidade",
        lista(
            f"{nome} · {x['nivel']} · {', '.join(x['pendente']) or 'manutenção'}"
            for nome, x in planos["objetivos"].items()
        ),
    )
    html += bloco("O que vou estudar depois", futura)

    def taxas(s):
        return f"{s['total']} respostas · {taxa(s['independentes'])} independentes · {taxa(s['assistidas'])} com apoio · {taxa(s['autocorrecoes'])} autocorreções"

    corpo = "<p>As taxas usam tentativas válidas de cada janela. Expanda para comparar a mesma faceta, dificuldade, modalidade e estratégia.</p>"
    for dias, x in p["periodos"].items():
        detalhe = "<p>Janela anterior · " + taxas(x["anterior"]) + "</p>"
        detalhe += lista(
            f"{' · '.join(y['grupo'])} — antes {taxas(y['anterior'])} → agora {taxas(y['atual'])}"
            for y in x["comparaveis"]
        )
        detalhe += provas([r for r in p["observacoes"] if r["dias"] < 2 * int(dias)])
        corpo += detalhes(f"{dias} dias · {taxas(x['atual'])}", detalhe)
    fs = p["fsrs"]
    corpo += detalhes(
        f"Retenção FSRS · {taxa(fs['retencao'])}",
        "<p>Revisões com nota 2, 3 ou 4 entre todas as revisões após a primeira de cada cartão.</p>"
        + lista(
            f"#{r['aula']} · {r['ingles']} · nota {r['nota']}" for r in fs["evidencias"]
        ),
    )
    html += bloco("Últimos 7, 30 e 90 dias", corpo)
    sinais = "<p>Comparação com a última aula de mesmo tipo, frase, nível, microfone e qualidade. As hipóteses por som não medem acerto. O ritmo usa intervalos entre inícios de palavras.</p>"
    for r in reversed(p["acustica"]):
        sinais += detalhes(
            f"#{r['aula']} · {r['tipo']} · {r['nivel'] or '—'} · {r['qualidade'] or 'qualidade desconhecida'}",
            lista(
                f"{k.replace('_', ' ')} · {v}"
                + (
                    f" · variação {r['diferenca'][k]:+} desde #{r['anterior']}"
                    if k in r["diferenca"]
                    else ""
                )
                for k, v in r["metricas"].items()
                if v is not None
            )
            + lista(
                f"/{k}/ → " + ", ".join(f"[{s}] × {n}" for s, n in v.items())
                for k, v in r["sons"].items()
            )
            + (
                lista(
                    f"/{k}/ · hipótese mais frequente em {v['repeticoes']} de {v['amostras']} capturas"
                    for k, v in r["consistencia"].items()
                )
                if r["consistencia"]
                else ""
            )
            + f"<p>Escutas inteligíveis · {h(r['inteligiveis'] if r['escutas'] else '—')} de {r['escutas']} confirmadas. Entrada {h(r['microfone'] or 'desconhecida')}. Amostras {h(', '.join(r['capturas']))}</p>",
        )
    return html + bloco(
        "Histórico acústico",
        sinais if p["acustica"] else "<p>Sem amostras registradas</p>",
    )


def render(d):
    def h(s):
        return escape(str(s))

    def lista(itens):
        return (
            "<ul>" + "".join("<li>" + h(i) + "</li>" for i in itens) + "</ul>"
            if itens
            else "<p>Sem registros suficientes</p>"
        )

    cards = "".join(
        f"<article><small>{nome}</small><b>{h(valor)}</b></article>"
        for nome, valor in (
            (
                "Horas registradas",
                f"{d['segundos'] / 3600:.2f}" if d["segundos"] else "—",
            ),
            ("Dias seguidos", d["sequencia"]),
            ("Aulas concluídas", d["total"]),
            ("Nível de trabalho", d["nivel"]),
        )
    )
    habilidades = ""
    for nome, item in d["habilidades"].items():
        tentativas = "".join(
            f"<span title='Aula {r['aula']}'>{r['acertos']}/{r['total']}</span>"
            for r in reversed(item["recentes"])
        )
        habilidades += f"<div class='row'><strong>{h(nome.capitalize())}</strong><em>{item['nivel'] or '—'}</em><div>{tentativas or 'Sem evidência'}</div></div>"
    calendario = ""
    for i in reversed(range(35)):
        dia = d["hoje"] - timedelta(days=i)
        calendario += f"<time title='{dia}' class='{'on' if dia in d['dias'] else ''}'>{dia.day}</time>"
    fluencia = lista(
        [
            f"Aula {a} · {r} · {q['palavras_por_minuto_estimadas']} ppm / {q['articulacao_palavras_min']} em fala ativa"
            for a, r, q in d["fluencia"]
        ]
    )
    sons = lista([f"Aula {a} · /{ref}/ → [{hip}]" for a, ref, hip in d["fonetica"]])
    return f"""<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>TeacherEN · Progresso</title><style>
*{{box-sizing:border-box}}body{{margin:0 auto;background:#f4f6fb;color:#142340;max-width:1120px;padding:32px 4%;font:16px/1.5 system-ui,sans-serif}}header,.row{{display:flex;align-items:center;justify-content:space-between;gap:8px}}header{{font-weight:800;letter-spacing:-.4px;font-size:21px}}small,p,em{{color:#50627a;font-size:14px;font-style:normal}}h1{{font-size:clamp(24px,4vw,36px);line-height:1.15;letter-spacing:-1px;margin:12px 0}}h2{{margin:0;font-size:18px}}section,article{{background:white;border:1px solid #dfe6f3;border-radius:18px;padding:20px;overflow-wrap:anywhere;min-width:0}}.hero{{background:#163260;color:white;margin-top:24px;padding:26px}}.hero small{{color:#73edcd;font-weight:bold;letter-spacing:1.2px}}main,.cards,.cal{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin-top:16px}}.cards{{grid-template-columns:repeat(4,1fr)}}b{{font-size:28px;display:block}}.row{{font-size:14px;padding:10px 0;border-top:1px solid #edf1f8;flex-wrap:wrap}}span,time{{background:#eef3ff;padding:3px 6px;border-radius:6px;margin-left:4px;font-variant-numeric:tabular-nums}}.cal{{grid-template-columns:repeat(7,1fr);gap:5px;text-align:center}}time{{margin:0;padding:7px 0;font-size:14px}}.on{{background:#136954;color:white}}progress{{width:100%;accent-color:#147d67}}ul{{padding-left:19px}}li{{margin:7px 0}}@media(max-width:750px){{main{{grid-template-columns:1fr}}.cards{{grid-template-columns:1fr 1fr}}.row div{{width:100%}}}}
details{{border-top:1px solid #e4e9f2;font-size:14px}}summary{{padding:10px 0;color:#174e77;cursor:pointer;font-weight:600}}details[open] summary{{color:#076b56}}svg{{width:100%;max-height:300px}}h2{{margin-bottom:10px}}.hero{{background:linear-gradient(115deg,#112c58,#165763)}}li::marker{{color:#08785d}}
</style><header>TeacherEN <small>Meu progresso · {d["hoje"]} UTC</small></header>
<section class="hero"><small>PRÓXIMA ATIVIDADE</small><h1>{h(d["proxima"])}</h1>{h(d["foco"])}</section>
<div class="cards">{cards}</div><main>{avancado(d)}
<section><h2>Oito habilidades</h2><p>Acertos por tarefa nas últimas três observações, da mais antiga à mais recente.</p>{habilidades}</section>
<section><h2>Meta dos últimos sete dias</h2><p>{d["semana"] // 60} de {d["meta"]} minutos registrados</p><progress value="{min(d["semana"], d["meta"] * 60)}" max="{d["meta"] * 60}"></progress>
<h2>Calendário de estudo</h2><p>Últimos 35 dias · verde indica atividade registrada</p><div class="cal">{calendario}</div></section>
<section><h2>Vocabulário</h2><p>{d["aprendidos"]} com última revisão boa ou fácil · {len(d["revisar"])} pendentes</p>{lista(d["revisar"])}</section>
<section><h2>Erros recorrentes</h2>{lista([f"{nome} · {n} vezes" for nome, n in d["erros"]])}</section>
<section><h2>Pronúncia</h2><p>Referência → hipótese acústica. Compare a mesma frase, sem nota.</p>{sons}</section>
<section><h2>Fluência</h2><p>Palavras por minuto com pausas e em fala ativa. Compare o mesmo tipo de tarefa.</p>{fluencia}</section>
</main><p>Dados locais · Atualize a página para consultar novas aulas. Tempos sem registro não entram na soma.</p></html>"""


def servidor():
    rota = "/" + secrets.token_urlsafe(24)

    class Painel(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if (
                self.path != rota
                or self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}"
            ):
                self.send_error(404)
                return
            conteudo = render(dados()).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
            )
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(conteudo)

    return ThreadingHTTPServer(("127.0.0.1", 0), Painel), rota


if __name__ == "__main__":
    http, rota = servidor()
    with http:
        url = f"http://127.0.0.1:{http.server_port}{rota}"
        print("Painel local. Feche esta janela para encerrar.", url)
        webbrowser.open(url)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
