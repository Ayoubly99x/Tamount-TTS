"""Safe sentence chunking and click-free audio stitching for long-form OmniVoice TTS."""

from __future__ import annotations

import re
import unicodedata

import numpy as np

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?؟])\s+")
_CLAUSE_SPLIT_RE = re.compile(r"(?<=[;:,؛،])\s+")


def _normalize_nfc(text: str) -> str:
    """Apply strict NFC normalization (never NFKC, which corrupts U+02B7 'ʷ')."""
    return unicodedata.normalize("NFC", str(text or ""))


def _split_long_unit(unit: str, max_chars: int) -> list[tuple[str, float]]:
    """Split a single over-long sentence on clauses first, then word boundaries."""
    unit = " ".join(unit.split()).strip()
    if not unit:
        return []
    if len(unit) <= max_chars:
        return [(unit, 0.28)]

    clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(unit) if c.strip()]
    pieces: list[tuple[str, float]] = []
    buf = ""
    for clause in clauses:
        if len(clause) > max_chars:
            if buf:
                pieces.append((buf, 0.14))
                buf = ""
            words = clause.split()
            wbuf = ""
            for w in words:
                cand = f"{wbuf} {w}".strip() if wbuf else w
                if wbuf and len(cand) > max_chars:
                    pieces.append((wbuf, 0.08))
                    wbuf = w
                else:
                    wbuf = cand
            if wbuf:
                pieces.append((wbuf, 0.14))
        else:
            cand = f"{buf} {clause}".strip() if buf else clause
            if buf and len(cand) > max_chars:
                pieces.append((buf, 0.14))
                buf = clause
            else:
                buf = cand
    if buf:
        pieces.append((buf, 0.28))
    if pieces:
        last_text, _ = pieces[-1]
        pieces[-1] = (last_text, 0.28)
    return pieces


def split_text_chunks(
    text: str,
    *,
    max_chars: int = 160,
    min_chars: int = 24,
    sentence_pause: float = 0.28,
    paragraph_pause: float = 0.45,
) -> list[tuple[str, float]]:
    """Split long text (~30s+) into natural OmniVoice-safe chunks with trailing pause seconds.

    Returns a list of ``(chunk_text, pause_after_seconds)`` pairs. The last chunk's
    pause is set to ``0.0``.
    """
    if max_chars < 30:
        raise ValueError("max_chars must be >= 30")
    cleaned = _normalize_nfc(text).replace("\r\n", "\n").replace("\r", "\n").strip()
    if not cleaned:
        return []

    paragraphs = [p.strip() for p in re.split(r"\n+", cleaned) if p.strip()]
    raw_chunks: list[tuple[str, float]] = []

    for p_idx, para in enumerate(paragraphs):
        sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(para) if s.strip()]
        para_chunks: list[tuple[str, float]] = []
        for sent in sentences:
            sub = _split_long_unit(sent, max_chars)
            for idx, (seg, pause) in enumerate(sub):
                eff_pause = sentence_pause if idx == len(sub) - 1 else pause
                para_chunks.append((seg, eff_pause))

        # Merge short consecutive sentences within the same paragraph up to max_chars
        merged: list[tuple[str, float]] = []
        for seg, pause in para_chunks:
            if merged and (len(merged[-1][0]) < min_chars or len(seg) < min_chars):
                prev_text, _ = merged[-1]
                combined = f"{prev_text} {seg}".strip()
                if len(combined) <= max_chars:
                    merged[-1] = (combined, pause)
                    continue
            merged.append((seg, pause))

        if merged and p_idx < len(paragraphs) - 1:
            last_text, _ = merged[-1]
            merged[-1] = (last_text, paragraph_pause)
        raw_chunks.extend(merged)

    if raw_chunks:
        last_text, _ = raw_chunks[-1]
        raw_chunks[-1] = (last_text, 0.0)
    return raw_chunks


def to_float32_mono(audio) -> np.ndarray:
    """Safely convert a NumPy array, Python list, or PyTorch Tensor to 1D float32 array."""
    if hasattr(audio, "detach"):
        audio = audio.detach().cpu().float().numpy()
    arr = np.asarray(audio, dtype=np.float32)
    if arr.ndim > 1:
        arr = arr.mean(axis=-1) if arr.shape[-1] <= 8 else arr.mean(axis=0)
    arr = np.ascontiguousarray(arr.reshape(-1), dtype=np.float32)
    if arr.size == 0 or not np.isfinite(arr).all():
        raise ValueError("Invalid or non-finite audio chunk.")
    return arr


def stitch_audio_chunks(
    chunks: list[tuple[object, float]],
    *,
    sample_rate: int = 24000,
    fade_ms: float = 8.0,
) -> np.ndarray:
    """Concatenate generated audio chunks with micro-fades and natural inter-chunk pauses."""
    if not chunks:
        raise ValueError("No audio chunks to stitch.")
    if sample_rate <= 0:
        raise ValueError("sample_rate must be positive.")

    fade_samples = max(0, int(round(sample_rate * fade_ms / 1000.0)))
    parts: list[np.ndarray] = []
    total = len(chunks)

    for idx, (raw_audio, pause_sec) in enumerate(chunks):
        wav = to_float32_mono(raw_audio).copy()
        n = wav.size
        f = min(fade_samples, n // 4)
        if f > 1:
            ramp = np.linspace(0.0, 1.0, f, dtype=np.float32)
            wav[:f] *= ramp
            wav[-f:] *= ramp[::-1]
        parts.append(wav)
        if idx < total - 1 and pause_sec > 0:
            gap = int(round(float(pause_sec) * sample_rate))
            if gap > 0:
                parts.append(np.zeros(gap, dtype=np.float32))

    stitched = np.concatenate(parts)
    peak = float(np.max(np.abs(stitched))) if stitched.size else 0.0
    if peak > 0.99:
        stitched = stitched * (0.99 / peak)
    return stitched
