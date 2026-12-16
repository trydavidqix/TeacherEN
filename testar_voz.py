"""Diagnóstico interativo exclusivo do computador local."""

import voz


def main():
    try:
        import sounddevice as sd

        for tipo in ("input", "output"):
            print(tipo, sd.query_devices(kind=tipo)["name"])
    except Exception as erro:
        print("Confira os dispositivos padrão do sistema.", erro)

    print("O teste envia três frases de exemplo ao Edge. Se falhar, tenta a voz local.")
    online = (
        input(
            "Enter para testar o Edge ou digite LOCAL para usar só o Windows. "
        ).strip()
        == ""
    )
    for nome in voz.VOZES:
        frase = "Could I get a small coffee to go?"
        if nome == "Francisca":
            frase = "Após o sinal, peça um café para viagem."
        print(nome, voz.falar(frase, voz=nome, online=online))

    print("Após o sinal, diga « Could I get a small coffee to go? »")
    if (
        input("Gravar até 10 segundos em memória? Digite S para iniciar. ")
        .strip()
        .upper()
        == "S"
    ):
        try:
            print(
                voz.ouvir(
                    referencia="Could I get a small coffee to go?",
                    acustica=voz.tem_acustica(),
                )
            )
        except Exception as erro:
            print(
                "Falha na captura. Verifique a permissão de microfone e a instalação.",
                erro,
            )


if __name__ == "__main__":
    main()
