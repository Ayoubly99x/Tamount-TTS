"""Run Tamount-TTS (Tarifit) inference locally from Hugging Face or local weights."""

import argparse
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description="Generate Tarifit speech with Tamount-TTS.")
    parser.add_argument("--model-dir", type=str, default="noname19x/Tamount-TTS-rif",
                        help="Hugging Face repo ID or local model directory")
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--lang", choices=("rif", "shi", "tzm"), default="rif")
    parser.add_argument("--lexicon", type=Path, default=None)
    parser.add_argument("--no-lang-engine", action="store_true")
    parser.add_argument("--ref", type=Path, required=True, help="Reference WAV (3-10s) with matching .txt")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--text")
    target.add_argument("--text-file", type=Path)
    parser.add_argument("--max-chars", type=int, default=160)
    parser.add_argument("--speed", type=float, default=1.0)
    parser.add_argument("--num-step", type=int, default=32)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    here = Path(os.path.abspath(__file__)).parent
    for p in (str(here), str(here / "tools")):
        if p not in sys.path:
            sys.path.insert(0, p)

    transcript = args.ref.with_suffix(".txt")
    if not args.ref.is_file() or not transcript.is_file():
        parser.error("Both --ref <file.wav> and matching <file.txt> transcript must exist.")

    ref_text = transcript.read_text(encoding="utf-8-sig").strip()
    raw_text = args.text if args.text_file is None else args.text_file.read_text(encoding="utf-8-sig")
    if not raw_text.strip() or not ref_text:
        parser.error("Target text and reference transcript must be non-empty.")

    from tamount_tts import TamountTTS

    tts = TamountTTS.from_pretrained(
        args.model_dir,
        device=args.device,
        default_lang=args.lang,
        lexicon_path=args.lexicon,
    )
    wav = tts.synthesize_long(
        raw_text,
        output=args.output,
        ref_audio=args.ref,
        ref_text=ref_text,
        use_lang_engine=not args.no_lang_engine,
        max_chars=args.max_chars,
        speed=args.speed,
        num_step=args.num_step,
        seed=args.seed,
    )
    print(f"Saved: {args.output} ({len(wav) / tts.sampling_rate:.2f}s)")


if __name__ == "__main__":
    main()
