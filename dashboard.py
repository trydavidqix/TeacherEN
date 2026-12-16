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
            if ":" not in ref:
                grupos[(aula, ref)].append(x)
            if x.get("fonemas"):
                sons.append((aula, x["ipa_referencia"], x["ipa_estimado"]))
        planos = m._planos(db)
        return dict(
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
</style><header>TeacherEN <small>Meu progresso · {d["hoje"]} UTC</small></header>
<section class="hero"><small>PRÓXIMA ATIVIDADE</small><h1>{h(d["proxima"])}</h1>{h(d["foco"])}</section>
<div class="cards">{cards}</div><main>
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
