"""CTC forced alignment of reference text against audio.

This module answers "did the user actually produce each reference word,
regardless of what Whisper transcribed?". It runs a wav2vec2 CTC model over
the audio and Viterbi-aligns the reference text's characters to frames.

Why this matters: Whisper biases decoding toward common n-grams in its
training data. Rare proper nouns and domain-specific terms get rewritten
toward more frequent alternatives, which the reference alignment then
reports as false mispronunciations on words the user actually said
correctly. Forced alignment against the reference side-steps Whisper's
lexical decoder entirely — it checks whether the acoustic evidence matches
the expected characters, so it tells us what was *produced*, not what
was *decoded*.

Dependencies (torch + torchaudio) are optional. When absent, `align(...)`
returns `None` and the assessor falls back to Whisper-only alignment.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import torch  # noqa: F401

logger = logging.getLogger(__name__)


@dataclass
class ForcedWord:
    """One reference word aligned to audio."""

    word: str  # reference token (lowercased, alphanum only)
    ref_index: int  # position in the reference token list
    start: float  # seconds
    end: float  # seconds
    confidence: float  # mean CTC posterior across the span, 0..1
    # Per-character details kept for optional phoneme-span lookup.
    char_spans: list[tuple[str, float, float, float]] = field(default_factory=list)


@dataclass
class ForcedAlignment:
    """Full forced-alignment output for one audio+reference pair."""

    words: list[ForcedWord]
    model_name: str


# ---------------------------------------------------------------------------
# Optional dependency loading
# ---------------------------------------------------------------------------


_BUNDLE = None  # torchaudio.pipelines bundle
_MODEL = None  # wav2vec2 model (quantized)
_LABELS: tuple[str, ...] | None = None
_BLANK_IDX: int | None = None


def is_available() -> bool:
    """Return True if torch+torchaudio are importable."""
    try:
        import torch  # noqa: F401
        import torchaudio  # noqa: F401
    except Exception:
        return False
    return True


def _ensure_model(baixar=False) -> bool:
    """Lazy-load wav2vec2. Returns False if unavailable."""
    global _BUNDLE, _MODEL, _LABELS, _BLANK_IDX
    if _MODEL is not None:
        return True
    if not is_available():
        return False
    try:
        import torch
        import torchaudio

        torch.set_num_threads(min(4,torch.get_num_threads()))
        if not baixar:
            from pathlib import Path
            if not (Path(torch.hub.get_dir()) / "checkpoints" / "wav2vec2_fairseq_base_ls960_asr_ls960.pth").is_file():
                return False
        _BUNDLE = torchaudio.pipelines.WAV2VEC2_ASR_BASE_960H
        model = _BUNDLE.get_model()
        # Dynamic int8 quantization on Linear layers. Runtime memory drops from
        # ~380MB (fp32) to ~95MB on CPU, ~3x faster inference. Accuracy loss is
        # negligible for forced alignment where we care about argmax posteriors.
        try:
            model = torch.quantization.quantize_dynamic(model, {torch.nn.Linear}, dtype=torch.qint8)
        except Exception as e:  # pragma: no cover — best-effort
            logger.warning("wav2vec2 quantization failed, using fp32: %s", e)
        model.eval()
        _MODEL = model
        _LABELS = _BUNDLE.get_labels()
        _BLANK_IDX = 0  # wav2vec2 CTC always uses index 0 for blank
        logger.info("wav2vec2 loaded (quantized int8): %d labels", len(_LABELS))
    except Exception as e:
        logger.warning("failed to load wav2vec2: %s", e)
        _MODEL = None
        return False
    return True


# ---------------------------------------------------------------------------
# Text prep — reference -> label-index sequence
# ---------------------------------------------------------------------------

_TOKEN_RE = re.compile(r"[A-Za-z0-9']+")


def _tokens_with_spans(reference: str) -> list[tuple[str, int, int]]:
    """Return [(token, char_start, char_end)] for reference word positions."""
    return [(m.group(0).upper(), m.start(), m.end()) for m in _TOKEN_RE.finditer(reference)]


def _prepare_reference(
    reference: str,
    labels: tuple[str, ...],
) -> tuple[list[int], list[tuple[str, int, int]]]:
    """Convert the reference to a sequence of CTC label indices.

    wav2vec2-base-960h labels are uppercase English + `|` (word separator)
    + `-` (blank). We build a transcript with words separated by `|` and
    strip anything outside the label inventory. Returns the index sequence
    plus per-word `(token, seq_start, seq_end)` spans into the index list.
    """
    label_to_idx = {c: i for i, c in enumerate(labels)}
    word_sep = label_to_idx.get("|", 1)

    tokens = _tokens_with_spans(reference)
    seq: list[int] = []
    word_spans: list[tuple[str, int, int]] = []
    for idx, (tok, _s, _e) in enumerate(tokens):
        if idx > 0:
            seq.append(word_sep)
        start_in_seq = len(seq)
        for ch in tok:
            if ch in label_to_idx:
                seq.append(label_to_idx[ch])
            elif ch == "'":
                continue  # drop apostrophes — wav2vec2 labels don't include them
        end_in_seq = len(seq)
        if end_in_seq > start_in_seq:
            word_spans.append((tok, start_in_seq, end_in_seq))
    return seq, word_spans


# ---------------------------------------------------------------------------
# CTC posterior computation
# ---------------------------------------------------------------------------


def _get_posteriors(audio):
    """TeacherEN passes a mono 16 kHz waveform in memory."""
    import numpy as np
    import torch

    waveform = torch.from_numpy(audio.astype(np.float32)).unsqueeze(0)
    with torch.inference_mode():
        emissions, _ = _MODEL(waveform)
        log_probs = torch.log_softmax(emissions, dim=-1)
    return log_probs[0].numpy(), waveform.shape[1] / _BUNDLE.sample_rate


# ---------------------------------------------------------------------------
# Viterbi trellis alignment (token-level)
# ---------------------------------------------------------------------------


def _viterbi(log_probs, tokens, blank: int):
    """TeacherEN CTC traceback with explicit blanks and repeated labels."""
    import numpy as np

    if not tokens or len(log_probs) < len(tokens):
        return []
    # States alternate blank, token, blank. Skip a blank only for distinct tokens.
    labels = np.full(2 * len(tokens) + 1, blank)
    labels[1::2] = tokens
    score = np.full(len(labels), -np.inf)
    score[0] = 0
    history = np.zeros((len(log_probs), len(labels)), dtype=np.int8)
    skip = np.zeros(len(labels), dtype=bool)
    skip[2:] = (labels[2:] != blank) & (labels[2:] != labels[:-2])
    for t, frame in enumerate(log_probs):
        one = np.r_[-np.inf, score[:-1]]
        two = np.r_[-np.inf, -np.inf, score[:-2]]
        two[~skip] = -np.inf
        transitions = np.stack((score, one, two))
        history[t] = transitions.argmax(axis=0)
        score = transitions.max(axis=0) + frame[labels]
    state = len(labels) - 2 + int(score[-1] > score[-2])
    if not np.isfinite(score[state]):
        return []
    path = [-1] * len(log_probs)
    for t in reversed(range(len(path))):
        if state % 2:
            path[t] = state // 2
        state -= int(history[t, state])
    return path


def align(audio, reference_text: str) -> ForcedAlignment | None:
    """Forced-align `reference_text` against the audio. Returns None if unavailable.

    On success the result contains one ForcedWord per reference token with
    start/end (seconds) and a confidence score (mean CTC posterior probability
    across the word's frames). These are model signals, not pronunciation grades.
    """
    if not _ensure_model():
        return None

    try:
        import numpy as np

        log_probs, duration = _get_posteriors(audio)
        seq, word_spans = _prepare_reference(reference_text, _LABELS)
        if not seq or not word_spans:
            return None

        path = _viterbi(log_probs, seq, _BLANK_IDX)
        if not path:
            return None

        T = log_probs.shape[0]
        frame_duration = duration / T

        # For each reference word, find which frames were aligned to one of its
        # token positions in `seq`. The word span in `seq` is [start_in_seq,
        # end_in_seq); find frames whose path is in that range.
        out_words: list[ForcedWord] = []
        for ref_idx, (tok, s_in_seq, e_in_seq) in enumerate(word_spans):
            frames = [
                t
                for t in range(T)
                if path[t] is not None and path[t] != -1 and s_in_seq <= path[t] < e_in_seq
            ]
            if not frames:
                # No frames aligned to this word -> very low confidence, zero span.
                out_words.append(
                    ForcedWord(
                        word=tok.lower(),
                        ref_index=ref_idx,
                        start=0.0,
                        end=0.0,
                        confidence=0.0,
                    )
                )
                continue
            fstart, fend = min(frames), max(frames) + 1
            # Confidence: mean posterior (not log-posterior) across frames on
            # the path tokens within this word.
            posteriors = np.exp([log_probs[t, seq[path[t]]] for t in frames])
            conf = float(np.mean(posteriors))
            out_words.append(
                ForcedWord(
                    word=tok.lower(),
                    ref_index=ref_idx,
                    start=fstart * frame_duration,
                    end=fend * frame_duration,
                    confidence=conf,
                )
            )

        return ForcedAlignment(words=out_words, model_name="wav2vec2_base_960h_int8")
    except Exception as e:
        logger.warning("forced alignment failed: %s", e)
        return None
