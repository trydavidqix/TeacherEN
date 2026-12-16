"""Repetição independente. Usa voz Windows e não grava progresso."""

import voz
from curso import CENARIOS, roteiro


def feedback(resposta):
    if not resposta["texto"]:
        print(resposta["aviso"])
        return
    print("O Whisper entendeu:", resposta["texto"])
    pistas = resposta["pistas"]
    diferencas = pistas.get("divergencias_de_texto", [])
    if diferencas:
        print("Confira estes trechos. O reconhecimento pode errar.")
        for item in diferencas[:3]:
            print(
                "  Modelo:",
                item["esperado"] or "—",
                " | Transcrição:",
                item["transcrito"] or "—",
            )
    else:
        print("As palavras coincidiram. Agora tente manter o ritmo da frase.")
    for pausa in pistas.get("pausas_estimadas", []):
        print(f"Pausa de {pausa['segundos']} s a partir de {pausa['inicio_s']} s.")
    tom = pistas.get("tom_final_semitons")
    if tom is not None:
        print(f"Variação estimada do tom final em semitons: {tom:+.1f}")
    if pistas.get("wav2vec2"):
        print("Alinhamento acústico em segundos:")
        print(
            " · ".join(
                f"{p['palavra']} {p['inicio_s']}–{p['fim_s']}"
                for p in pistas["wav2vec2"]
            )
        )
    if "aviso_acustica" in pistas:
        print(pistas["aviso_acustica"])


def main():
    print("TeacherEN  •  Treino local de repetição  •  Sem histórico")
    opcoes = list(CENARIOS)
    while True:
        for i, tema in enumerate(opcoes, 1):
            print(f"{i:2}  {tema:12}  {roteiro(tema, 1)['objetivo']}")
        escolha = input("Número do tema ou Enter para sair: ").strip()
        if not escolha:
            return
        if escolha not in map(str, range(1, len(opcoes) + 1)):
            continue
        plano = roteiro(opcoes[int(escolha) - 1], 5)
        frase = plano["repeticao"]
        print("\n", frase, "\n", plano["articulacao"])
        while True:
            acao = (
                input(
                    "[O]uvir, [D]evagar, [S] para falar após o sinal ou [P] para falar até Espaço ou Enter para voltar: "
                )
                .strip()
                .lower()
            )
            if acao in ("o", "d"):
                saida = voz.falar(frase, devagar=acao == "d", online=False)
                if saida["motor"] == "texto":
                    print(
                        "Confira a voz em inglês do Windows e o dispositivo de saída."
                    )
            elif acao in ("s", "p"):
                try:
                    feedback(
                        voz.ouvir(referencia=frase, apertar=True)
                        if acao == "p"
                        else voz.ouvir(referencia=frase)
                    )
                except Exception as erro:
                    print("Confira a instalação e o microfone em Testar-voz.cmd.", erro)
            elif not acao:
                break


if __name__ == "__main__":
    main()
