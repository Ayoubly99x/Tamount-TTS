"""High-level Python interface for Tamount-TTS (Tarifit / Rifian Amazigh).

Wraps merged OmniVoice weights together with the bundled `tamount_lang`
3-script normalizer (Latin, Tifinagh, Arabic + numbers/abbreviations/code-switching)
and `tools/tts_longform.py` sentence chunker/stitcher.

Example:
    from tamount_tts import TamountTTS

    tts = TamountTTS.from_pretrained("noname19x/Tamount-TTS-rif")
    tts.synthesize(
        "أزول، ثاريفيت ذ ثوثلايث ن إيمازيغن ن شمال ن لمغريب.",
        ref_audio="ref.wav",
        ref_text="Mliḥ tiwecca ɣari lxedmet zic u zemmaɣ ca ɣejdsa",
        output="out.wav",
    )
"""

from __future__ import annotations

from collections.abc import Iterator
import os
from pathlib import Path
import random
import sys
import unicodedata

import numpy as np
import soundfile as sf
import torch


def _ensure_local_imports(repo_dir: Path) -> None:
    here = Path(os.path.abspath(__file__)).parent
    for candidate in (repo_dir, repo_dir / "tools", here, here / "tools"):
        if candidate.is_dir():
            s = str(candidate)
            if s not in sys.path:
                sys.path.insert(0, s)


class TamountTTS:
    """Zero-shot voice-cloning TTS wrapper for Tamount-TTS (Tarifit `rif`)."""

    def __init__(
        self,
        model,
        *,
        repo_dir: Path,
        default_lang: str = "rif",
        lexicon_path: Path | str | None = None,
        preserve_spirants: bool = True,
    ) -> None:
        _ensure_local_imports(repo_dir)
        self.model = model
        self.repo_dir = Path(repo_dir)
        self.default_lang = default_lang
        self.lexicon_path = Path(lexicon_path) if lexicon_path else None
        self.preserve_spirants = bool(preserve_spirants)
        self.sampling_rate = int(model.sampling_rate)
        self._prompt_cache: dict[tuple[str, str], object] = {}

    @classmethod
    def from_pretrained(
        cls,
        repo_or_path: str | Path = "noname19x/Tamount-TTS-rif",
        *,
        device: str = "auto",
        dtype: torch.dtype | None = None,
        default_lang: str = "rif",
        lexicon_path: Path | str | None = None,
        preserve_spirants: bool = True,
    ) -> "TamountTTS":
        from huggingface_hub import snapshot_download
        from omnivoice import OmniVoice

        p = Path(str(repo_or_path))
        if p.is_dir():
            local_dir = p
        else:
            local_dir = Path(snapshot_download(repo_id=str(repo_or_path)))

        weights_dir = local_dir / "model" if (local_dir / "model" / "config.json").is_file() and not (local_dir / "config.json").is_file() else local_dir

        use_cuda = (device == "cuda") or (device == "auto" and torch.cuda.is_available())
        device_map = "cuda:0" if use_cuda else "cpu"
        eff_dtype = dtype if dtype is not None else (torch.float16 if use_cuda else torch.float32)

        model = OmniVoice.from_pretrained(str(weights_dir), device_map=device_map, dtype=eff_dtype).eval()
        return cls(
            model,
            repo_dir=local_dir,
            default_lang=default_lang,
            lexicon_path=lexicon_path,
            preserve_spirants=preserve_spirants,
        )

    def normalize(self, text: str, *, use_lang_engine: bool = True, lang: str | None = None) -> str:
        """Convert Tifinagh/Arabic/Latin + numbers/abbreviations into unified Amazigh Latin."""
        s = unicodedata.normalize("NFC", str(text or "").strip())
        if not s:
            return ""
        if use_lang_engine:
            import tamount_lang

            s = tamount_lang.process_text(
                s,
                default_lang=lang or self.default_lang,
                lexicon_path=self.lexicon_path,
                preserve_spirants=self.preserve_spirants,
            )
        return " ".join(unicodedata.normalize("NFC", s).split())

    def _get_prompt(self, ref_audio: str | Path, ref_text: str, *, use_lang_engine: bool = True, lang: str | None = None):
        ref_path = str(Path(ref_audio).resolve())
        ref_norm = self.normalize(ref_text, use_lang_engine=use_lang_engine, lang=lang)
        if not ref_norm:
            raise ValueError("ref_text must be non-empty.")
        key = (ref_path, ref_norm)
        if key not in self._prompt_cache:
            self._prompt_cache[key] = self.model.create_voice_clone_prompt(
                ref_audio=ref_path,
                ref_text=ref_norm,
            )
        return self._prompt_cache[key]

    def synthesize(
        self,
        text: str,
        *,
        ref_audio: str | Path,
        ref_text: str,
        output: str | Path | None = None,
        lang: str | None = None,
        use_lang_engine: bool = True,
        num_step: int = 32,
        speed: float = 1.0,
        seed: int | None = 42,
    ) -> np.ndarray:
        """Synthesize a single utterance (or auto-chunked short text) with zero-shot cloning."""
        from tts_longform import to_float32_mono

        ready = self.normalize(text, use_lang_engine=use_lang_engine, lang=lang)
        if not ready:
            raise ValueError("Input text is empty after normalization.")
        prompt = self._get_prompt(ref_audio, ref_text, use_lang_engine=use_lang_engine, lang=lang)

        if seed is not None:
            torch.manual_seed(int(seed))
            np.random.seed(int(seed))
            random.seed(int(seed))

        with torch.inference_mode():
            wav = self.model.generate(
                text=ready,
                voice_clone_prompt=prompt,
                language=None,  # Preserve authentic Rifian accent
                num_step=int(num_step),
                speed=float(speed),
                denoise=False,
                normalize_text=False,
            )[0]
        audio = to_float32_mono(wav)
        if output is not None:
            out_path = Path(output)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            sf.write(str(out_path), audio, self.sampling_rate, format="WAV")
        return audio

    def stream(
        self,
        text: str,
        *,
        ref_audio: str | Path,
        ref_text: str,
        lang: str | None = None,
        use_lang_engine: bool = True,
        max_chars: int = 160,
        num_step: int = 32,
        speed: float = 1.0,
        seed: int | None = 42,
    ) -> Iterator[tuple[int, np.ndarray]]:
        """Yield `(sampling_rate, chunk_wav)` sentence-by-sentence for long paragraphs."""
        from tts_longform import split_text_chunks, to_float32_mono

        prompt = self._get_prompt(ref_audio, ref_text, use_lang_engine=use_lang_engine, lang=lang)
        chunks = split_text_chunks(text, max_chars=int(max_chars))
        for idx, (raw_ch, _pause) in enumerate(chunks):
            ready = self.normalize(raw_ch, use_lang_engine=use_lang_engine, lang=lang)
            if not ready:
                continue
            if seed is not None:
                s = int(seed) + idx
                torch.manual_seed(s)
                np.random.seed(s)
                random.seed(s)
            with torch.inference_mode():
                wav = self.model.generate(
                    text=ready,
                    voice_clone_prompt=prompt,
                    language=None,
                    num_step=int(num_step),
                    speed=float(speed),
                    denoise=False,
                    normalize_text=False,
                )[0]
            yield self.sampling_rate, to_float32_mono(wav)

    def synthesize_long(
        self,
        text: str,
        output: str | Path | None = None,
        *,
        ref_audio: str | Path,
        ref_text: str,
        lang: str | None = None,
        use_lang_engine: bool = True,
        max_chars: int = 160,
        sentence_pause: float = 0.28,
        num_step: int = 32,
        speed: float = 1.0,
        seed: int | None = 42,
    ) -> np.ndarray:
        """Synthesize long paragraphs cleanly using sentence chunking + click-free stitching."""
        from tts_longform import split_text_chunks, stitch_audio_chunks, to_float32_mono

        prompt = self._get_prompt(ref_audio, ref_text, use_lang_engine=use_lang_engine, lang=lang)
        chunks = split_text_chunks(text, max_chars=int(max_chars), sentence_pause=float(sentence_pause))
        rendered: list[tuple[np.ndarray, float]] = []
        for idx, (raw_ch, pause) in enumerate(chunks):
            ready = self.normalize(raw_ch, use_lang_engine=use_lang_engine, lang=lang)
            if not ready:
                continue
            if seed is not None:
                s = int(seed) + idx
                torch.manual_seed(s)
                np.random.seed(s)
                random.seed(s)
            with torch.inference_mode():
                wav = self.model.generate(
                    text=ready,
                    voice_clone_prompt=prompt,
                    language=None,
                    num_step=int(num_step),
                    speed=float(speed),
                    denoise=False,
                    normalize_text=False,
                )[0]
            rendered.append((to_float32_mono(wav), pause))

        if not rendered:
            raise ValueError("No valid chunks to synthesize.")
        audio = stitch_audio_chunks(rendered, sample_rate=self.sampling_rate)
        if output is not None:
            out_path = Path(output)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            sf.write(str(out_path), audio, self.sampling_rate, format="WAV")
        return audio
