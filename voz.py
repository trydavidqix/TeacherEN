"""Entrada e saída de áudio sob demanda. Nenhuma gravação é salva."""

import asyncio
import os
import re
import subprocess
import tempfile
import threading
import time
import unicodedata
import uuid
from collections import OrderedDict
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from filelock import FileLock
from pydantic import Field

import pronuncia

import captura
from importlib.util import find_spec

VOZES = {
    "Jenny": "en-US-JennyNeural",
    "Guy": "en-US-GuyNeural",
    "Aria": "en-US-AriaNeural",
    "Andrew": "en-US-AndrewNeural",
    "Ava": "en-US-AvaNeural",
    "Francisca": "pt-BR-FranciscaNeural",
}
Voz = Literal["Jenny", "Guy", "Aria", "Andrew", "Ava", "Francisca"]
Idioma = Literal["en", "pt", "auto"]
AUDIO = threading.Lock()
MODELO = "base"


PARAR = threading.Event()
REPETIR_EDGE_APOS = {}
EM_USO = FileLock(str(Path(tempfile.gettempdir()) / "teacheren-voz.lock"), timeout=0)
CAPTURAS = OrderedDict()
ULTIMOS = OrderedDict()

ULTIMA_SAIDA = 0
ULTIMA_FRASE = ""
SINAL = Path(__file__).parent / ".bootstrap" / "parar"


def versao_parada():
    try:
        return SINAL.stat().st_mtime_ns
    except FileNotFoundError:
        return None


def observar(fim, anterior):
    while not fim.wait(0.08):
        if versao_parada() != anterior:
            interromper()
            return


def possivel_eco(texto):
    normal = lambda t: re.findall(r"\w+", t.casefold())
    return (
        time.monotonic() - ULTIMA_SAIDA < 90
        and len(normal(texto)) >= 3
        and normal(texto) == normal(ULTIMA_FRASE)
    )


COMANDOS = {
    palavra: chave
    for chave, lista in {
        "repetir": "repete|repita|repeat|say that again",
        "devagar": "mais devagar|slower|more slowly|slow down",
        "rapido": "mais rapido|faster|speed up",
        "traduzir": "traduz|traduza|translate|translate it",
        "portugues": "explica em portugues|explain in portuguese",
        "ingles": "fala apenas em ingles|english only|speak only english",
        "pronuncia": "corrige minha pronuncia|correct my pronunciation",
        "sem_legenda": "sem legenda|no captions|no subtitles",
        "dica": "me da uma dica|give me a hint",
        "tentar": "quero tentar novamente|let me try again|i want to try again",
        "reformular": "nao entendi|i didnt understand|i dont understand",
        "pausar": "pausar|pausa|pare|parar|stop|pause|so texto|text only",
        "continuar": "continuar|continue|resume|vamos continuar de onde paramos|lets pick up where we left off|continue where we left off",
        "nivel": "qual e meu nivel|qual o meu nivel|what is my level|whats my level",
        "nivelamento": "faz meu diagnostico completo|faca meu diagnostico completo|give me a full assessment|start my placement test",
        "evolucao_pronuncia": "como esta minha pronuncia|how is my pronunciation|hows my pronunciation",
        "acertos": "o que ja aprendi|what have i learned",
        "erros": "onde estou errando mais|where do i make the most mistakes",
        "mes": "quanto evolui este mes|how much have i improved this month",
        "revisao": "quero revisar meus erros|i want to review my mistakes",
        "simulado": "quero fazer uma prova|i want to take a test",
        "livre": "quero conversar livremente|i want to chat freely|lets just talk",
        "semana": "qual e meu plano desta semana|whats my plan for this week|what is my plan for this week",
        "entrevista": "me prepara para uma entrevista internacional|prepare me for an international interview",
        "evolucao": "me mostra minha evolucao|show me my progress",
        "iniciar": "comecar aula|start lesson|start the lesson|lets practice",
        "encerrar": "encerrar aula|end lesson|end the lesson|finish the lesson",
    }.items()
    for palavra in lista.split("|")
}


def comando(texto):
    sem_acentos = unicodedata.normalize("NFD", texto.lower())
    frase = " ".join(re.sub("[^a-z0-9 ]", "", sem_acentos).split())
    alvo = re.fullmatch(
        r"(?:o que falta para chegar ao|ja estou preparado para o|am i ready for|what do i need to reach) ([abc]) ?([12])",
        frase,
    )
    return "alvo_" + alvo[1].upper() + alvo[2] if alvo else COMANDOS.get(frase)


def _guardar(cache, chave, valor):
    cache[chave] = valor
    if len(cache) > 12:
        cache.popitem(last=False)


@contextmanager
def exclusivo():
    if not AUDIO.acquire(blocking=False):
        raise RuntimeError("Áudio em uso. Aguarde o fim do turno.")
    try:
        PARAR.clear()
        with EM_USO:
            fim = threading.Event()
            vigia = threading.Thread(
                target=observar, args=(fim, versao_parada()), daemon=True
            )
            vigia.start()
            try:
                yield
            finally:
                fim.set()
                vigia.join(timeout=0.5)
    finally:
        AUDIO.release()


def interromper() -> dict[str, Any]:
    """Cancele o turno de áudio atual deste servidor. Não abre o microfone."""
    if not AUDIO.locked():
        return {"interrompido": False}
    PARAR.set()
    try:
        import sounddevice as sd

        sd.stop()
    except Exception:
        pass
    return {"interrompido": True}


@lru_cache(maxsize=1)
def modelo():
    from faster_whisper import WhisperModel

    return WhisperModel(
        MODELO, device="cpu", compute_type="int8", cpu_threads=4, local_files_only=True
    )


def preparar_modelo():
    from faster_whisper.utils import download_model

    download_model(MODELO)
    modelo()


def transcrever(amostras, taxa, idioma, referencia=None, acustica=False):
    import miniaudio
    import numpy as np

    if taxa != 16000:
        formato = miniaudio.SampleFormat.FLOAT32
        raw = miniaudio.convert_frames(
            formato, 1, taxa, amostras.tobytes(), formato, 1, 16000
        )
        amostras = np.frombuffer(raw, dtype=np.float32)
    if not amostras.size or np.max(np.abs(amostras)) < 0.001:
        return {"texto": "", "aviso": "Sem sinal. Confira o microfone."}
    segmentos, info = modelo().transcribe(
        amostras.reshape(-1),
        language=None if idioma == "auto" else idioma,
        initial_prompt=None,
        word_timestamps=True,
        vad_filter=True,
        condition_on_previous_text=False,
    )
    trechos = [s for s in segmentos if s.no_speech_prob < 0.6]
    texto = " ".join(s.text.strip() for s in trechos).strip()
    pistas = {}
    if texto and info.language == "en":
        palavras = [p for s in trechos for p in s.words or []]
        pistas = pronuncia.analisar(
            amostras.reshape(-1), palavras, texto, referencia, acustica
        )
    return {
        "texto": texto,
        "pistas": pistas,
        "idioma": info.language,
        "aviso": "Confirme trechos incertos."
        if texto
        else "Fala não detectada. Repita.",
    }


def tem_acustica():
    return find_spec("torchaudio") is not None and find_spec("torch") is not None


def ouvir(
    idioma: Idioma = "en",
    segundos: Annotated[int, Field(ge=2, le=60)] | None = None,
    referencia: Annotated[str, Field(min_length=1, max_length=180, pattern=r"\S")]
    | None = None,
    acustica: bool | None = None,
    tipo: Literal["repeticao", "conversa", "fluencia", "entrevista"] = "conversa",
    evento: str | None = None,
    adaptativa: bool = True,
    apertar: bool = False,
) -> dict[str, Any]:
    """Grave uma resposta autorizada após o sinal. Referência só para repetição em inglês.
    Com referência, use wav2vec2 se instalado. False desativa o alinhamento.
    """
    if referencia and idioma != "en":
        raise ValueError("Para repetição use idioma en.")
    if acustica and not referencia:
        raise ValueError("Informe a frase de referência.")
    if acustica is None:
        acustica = bool(referencia) and tem_acustica()
    import sounddevice as sd

    if apertar and os.name != "nt":
        raise ValueError("Push-to-talk disponível no console Windows")
    if referencia:
        tipo = "repeticao"
    limite = segundos or captura.LIMITES[tipo]
    with exclusivo():
        if evento and ("ouvir", evento) in ULTIMOS:
            return ULTIMOS["ouvir", evento]
        modelo()
        if adaptativa:
            from faster_whisper.vad import get_vad_model

            get_vad_model()
        if PARAR.wait(max(0, 0.35 - (time.monotonic() - ULTIMA_SAIDA))):
            return {"texto": "", "cancelado": True}
        dispositivo = sd.query_devices(kind="input")
        if any(
            m in dispositivo.get("name", "").casefold()
            for m in ("stereo mix", "mixagem estéreo", "loopback", "what u hear")
        ):
            raise ValueError("Entrada de retorno detectada. Use um microfone real.")
        taxa = int(dispositivo["default_samplerate"])
        if os.name == "nt":
            import winsound

            winsound.Beep(880, 100)

        def tecla():
            import msvcrt

            return msvcrt.kbhit() and msvcrt.getwch() == " "

        if adaptativa:
            try:
                dados = captura.gravar(
                    sd, taxa, limite, PARAR, tipo, tecla if apertar else None
                )
            except sd.PortAudioError:
                if PARAR.wait(0.2):
                    return {"texto": "", "cancelado": True}
                dispositivo = sd.query_devices(kind="input")
                taxa = int(dispositivo["default_samplerate"])
                dados = captura.gravar(
                    sd, taxa, limite, PARAR, tipo, tecla if apertar else None
                )
            taxa = 16000
        else:
            dados = sd.rec(
                limite * taxa,
                samplerate=taxa,
                channels=1,
                dtype="float32",
                blocking=True,
            )
        if PARAR.is_set():
            return {"texto": "", "cancelado": True}
        r = transcrever(dados, taxa, idioma, referencia, acustica)
        if PARAR.is_set():
            return {"texto": "", "cancelado": True}
        if r["texto"]:
            if not referencia and possivel_eco(r["texto"]):
                return {
                    "texto": "",
                    "aviso": "Possível eco do professor. Confirme com fones antes de avaliar.",
                }
            ordem = comando(r["texto"])
            if ordem:
                r["comando"] = ordem
            elif r.get("pistas"):
                ident = uuid.uuid4().hex
                r["captura"] = ident
                from hashlib import sha256

                grupo = tipo + (
                    ":" + sha256(referencia.strip().lower().encode()).hexdigest()
                    if referencia
                    else ""
                )
                limpo = {
                    k: v
                    for k, v in r["pistas"].items()
                    if k not in ("divergencias_de_texto", "wav2vec2")
                }
                if dispositivo.get("name"):
                    limpo["microfone"] = sha256(
                        f"{dispositivo['name']}|{dispositivo['default_samplerate']}".encode()
                    ).hexdigest()[:12]
                _guardar(CAPTURAS, ident, (grupo, limpo))
        if evento:
            _guardar(ULTIMOS, ("ouvir", evento), r)
        return r


@lru_cache(maxsize=1)
def motor_edge():
    import edge_tts

    # Some a cadeia de confiança do sistema à do certifi. Mantenha validação TLS.
    from edge_tts.network import SSL_CTX

    SSL_CTX.load_default_certs()
    return edge_tts


async def sintetizar(texto, voz, devagar):
    edge_tts = motor_edge()
    fala = edge_tts.Communicate(
        texto, VOZES[voz], rate=f"{-20 if devagar is True else int(devagar):+d}%"
    )
    audio = bytearray()
    async for bloco in fala.stream():
        if bloco["type"] == "audio":
            audio.extend(bloco["data"])
    if not audio:
        raise RuntimeError("Edge sem áudio")
    return bytes(audio)


def reproduzir(audio):
    import miniaudio
    import numpy as np
    import sounddevice as sd

    taxa = int(sd.query_devices(kind="output")["default_samplerate"])
    pcm = miniaudio.decode(
        audio,
        output_format=miniaudio.SampleFormat.FLOAT32,
        nchannels=1,
        sample_rate=taxa,
    )
    if PARAR.is_set():
        return
    if not pcm.num_frames or not np.any(pcm.samples):
        raise ValueError("Áudio vazio")
    sd.play(np.asarray(pcm.samples), samplerate=taxa, blocking=True)


# Só o script fixo vai para -Command. O texto do aluno é dado, nunca código.
SAPI = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voices = $s.GetInstalledVoices() | Where-Object { $_.Enabled } |
    ForEach-Object { $_.VoiceInfo }
$v = $voices | Where-Object { $_.Culture.Name -eq $env:TEN_LANG } | Select-Object -First 1
if (!$v) {
    $v = $voices | Where-Object {
        $_.Culture.TwoLetterISOLanguageName -eq $env:TEN_LANG.Substring(0,2)
    } | Select-Object -First 1
}
if (!$v) { throw 'Idioma ausente no Windows' }
$s.SelectVoice($v.Name)
$s.Rate = [int]$env:TEN_RATE
$s.Speak($env:TEN_TEXT)
Write-Output $v.Culture.Name
$s.Dispose()
"""


def falar_windows(texto, voz, devagar):
    if os.name != "nt":
        raise RuntimeError("SAPI requer Windows")
    ambiente = dict(
        os.environ,
        TEN_TEXT=texto,
        TEN_LANG=VOZES[voz][:5],
        TEN_RATE=str(-2 if devagar is True else round(int(devagar) / 10)),
    )
    with subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", SAPI],
        env=ambiente,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as proc:
        for _ in range(1000):
            if PARAR.is_set():
                proc.kill()
                return ""
            try:
                saida, _ = proc.communicate(timeout=0.1)
                if proc.returncode:
                    raise RuntimeError("Falha na voz SAPI")
                return saida.decode("ascii", "replace").strip()
            except subprocess.TimeoutExpired:
                continue
        proc.kill()
        raise TimeoutError("SAPI")


def falar(
    texto: Annotated[str, Field(min_length=1, max_length=450, pattern=r"\S")],
    voz: Voz = "Jenny",
    devagar: bool = False,
    online: bool = True,
    evento: str | None = None,
    velocidade: Annotated[int, Field(ge=-40, le=40)] = 0,
    motor: Literal["auto", "local", "Windows", "Piper"] = "auto",
) -> dict[str, Any]:
    """Leia uma frase. Só auto + online pode enviar texto ao Edge."""
    global ULTIMA_SAIDA, ULTIMA_FRASE
    with exclusivo():
        if evento and ("falar", evento) in ULTIMOS:
            return ULTIMOS["falar", evento]
        resultado = _falar(texto, voz, True if devagar else velocidade, online, motor)
        ULTIMA_SAIDA = time.monotonic()
        ULTIMA_FRASE = texto if resultado["motor"] != "texto" else ""
        if PARAR.is_set():
            return {"motor": "interrompido"}
        if evento:
            _guardar(ULTIMOS, ("falar", evento), resultado)
        return resultado


def _falar(texto, voz, taxa, online, motor):
    falhas = {}
    if online and motor == "auto":
        if time.monotonic() < max(
            REPETIR_EDGE_APOS.get(voz, 0), REPETIR_EDGE_APOS.get("*", 0)
        ):
            falhas["falha_edge"] = "Aguardando nova tentativa"
        else:
            try:
                audio = asyncio.run(asyncio.wait_for(sintetizar(texto, voz, taxa), 6))
                reproduzir(audio)
                REPETIR_EDGE_APOS[voz] = 0
                return {"motor": "Edge", "voz": VOZES[voz]}
            except Exception as erro:
                falhas["falha_edge"] = type(erro).__name__
                REPETIR_EDGE_APOS[voz] = time.monotonic() + 300
                REPETIR_EDGE_APOS["*"] = time.monotonic() + 45
    idioma = "pt" if voz == "Francisca" else "en"
    for nome in ("Windows", "Piper") if motor == "Windows" else ("Piper", "Windows"):
        if PARAR.is_set():
            return {"motor": "interrompido"}
        try:
            if nome == "Piper":
                import voz_local

                reproduzir(voz_local.sintetizar(texto, idioma, taxa))
                cultura = "pt-BR" if idioma == "pt" else "en-US"
            else:
                cultura = falar_windows(texto, voz, taxa)
            return {"motor": nome, "idioma": cultura, **falhas}
        except Exception as erro:
            falhas["falha_" + nome.lower()] = type(erro).__name__
    return {
        "motor": "texto",
        "aviso": "Sem reprodução. Suspenda a avaliação de escuta.",
        **falhas,
    }
