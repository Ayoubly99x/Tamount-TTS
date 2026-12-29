"""Zero-Tunnel Native Interactive Studio for Tamount-TTS inside Google Colab.

Replaces fragile Gradio external tunnels (`*.gradio.live`) with an official
Colab-native HTML5/CSS/JS Studio backed by `google.colab.output.register_callback`.
Runs 100% inside the notebook cell output with zero external tunnels, zero
port forwarding, built-in Male & Female Tarifit voices, custom voice cloning
upload/recording, live `tamount_lang` normalization preview, custom waveform
playback, and automatic `ipywidgets` fallback when opened outside Colab.
"""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time
import traceback

import soundfile as sf


PRESETS = [
    {
        "id": "latin",
        "label_en": "Amazigh Latin",
        "label_ar": "لاتينية ريفية",
        "text": (
            "Azul xawem maṛṛa! Nekk d Tamount, ṣṣut amezwaru n tmaziɣt n Arrif. "
            "Ass-a nezmer ad nessel i tmeslayt nneɣ s ṣṣut aḥeqqani."
        ),
    },
    {
        "id": "arabic",
        "label_en": "Arabic Script",
        "label_ar": "حروف عربية ← ريفي",
        "text": "أزول، ثاريفيت ذ ثوثلايث ن إيمازيغن ن شمال ن لمغريب، تامونت يزمر أذ ثت يغر س ثيذت.",
    },
    {
        "id": "tifinagh",
        "label_en": "Tifinagh (ⵜⵉⴼⵉⵏⴰⵖ)",
        "label_ar": "تيفيناغ (ⵜⵉⴼⵉⵏⴰⵖ)",
        "text": "ⴰⵣⵓⵍ, ⵜⴰⵔⵉⴼⵉⵜ ⴷ ⵜⵓⵜⵍⴰⵢⵜ ⵏ ⵉⵎⴰⵣⵉⵖⴻⵏ ⵏ ⵛⴰⵎⴰⵍ ⵏ ⵍⵎⴻⵖⵔⵉⴱ, ⵎⴰⵕⵕⴰ ⵏⴻⵜⵜⵎⵓⵏ ⴷ ⵉⵊⵊⴻⵏ.",
    },
    {
        "id": "numbers",
        "label_en": "Numbers & Time",
        "label_ar": "أرقام وساعات",
        "text": "Ɣer-i 5 n yidlisen d 536 n tesniwin di PDF, u ad d-yas ɣer 3:30 di 2026.",
    },
    {
        "id": "story",
        "label_en": "Mini Story (Multi-Chunk)",
        "label_ar": "قصة ريفية قصيرة",
        "text": (
            "Ṣṣbeḥ zic, qber ad d-tali tfuct, ṛuḥeɣ ɣa ssuq ameqqṛan ad sɣeɣ iserman, "
            "aɣṛum d tẓuṛin. Di tɣmeṛt n webrid, ẓṛiɣ ijjen wemɣaṛ ibedd zzat i weɣyur-nnes; "
            "uciɣ-as uṭeṛf n weɣṛum, yuzzer iffeɣ zeg webrid am wejḍiḍ!"
        ),
    },
]


def _encode_audio_data_uri(path: Path, mime: str = "audio/wav") -> str:
    raw = path.read_bytes()
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _prep_custom_audio(data_uri_or_b64: str, filename: str, cache_dir: Path) -> Path:
    """Decode uploaded audio (base64/data-URI) and normalize cleanly to 24kHz mono WAV."""
    if "," in data_uri_or_b64 and data_uri_or_b64.strip().startswith("data:"):
        _, b64_body = data_uri_or_b64.split(",", 1)
    else:
        b64_body = data_uri_or_b64
    raw = base64.b64decode(b64_body)
    if len(raw) > 15 * 1024 * 1024:
        raise ValueError("Reference audio exceeds 15 MB. Please upload a clean 3–10 second clip.")

    digest = hashlib.sha256(raw).hexdigest()[:14]
    out_wav = cache_dir / f"custom_ref_{digest}.wav"
    if out_wav.is_file():
        return out_wav

    suffix = Path(filename or "clip.wav").suffix.lower()
    if suffix not in {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".webm", ".aac"}:
        suffix = ".bin"
    raw_path = cache_dir / f"raw_{digest}{suffix}"
    raw_path.write_bytes(raw)

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(raw_path),
            "-t",
            "9.50",
            "-af",
            "loudnorm=I=-18:TP=-1.5:LRA=11",
            "-ac",
            "1",
            "-ar",
            "24000",
            "-sample_fmt",
            "s16",
            str(out_wav),
        ],
        check=True,
    )
    return out_wav


def _load_demo_voices(voices_dir: Path, *, include_preview_uri: bool = False) -> list[dict]:
    meta_path = voices_dir / "voices.json"
    if not meta_path.is_file():
        return []
    voices = json.loads(meta_path.read_text(encoding="utf-8"))
    ready = []
    for v in voices:
        wav_path = voices_dir / v["file"]
        if wav_path.is_file():
            item = dict(v)
            item["wav_path"] = str(wav_path.resolve())
            if include_preview_uri:
                item["preview_uri"] = _encode_audio_data_uri(wav_path, "audio/wav")
            ready.append(item)
    return ready


def build_studio_html(
    *,
    voices: list[dict],
    device_label: str,
    sample_rate: int = 24000,
    demo_mode: bool = False,
) -> str:
    """Build self-contained modern HTML5/CSS/JS Studio UI for Colab output cells."""
    public_voices = [
        {
            "id": v["id"],
            "gender": v["gender"],
            "name_en": v["name_en"],
            "name_ar": v["name_ar"],
            "dialect_en": v["dialect_en"],
            "dialect_ar": v["dialect_ar"],
            "duration_sec": v["duration_sec"],
            "ref_text": v["ref_text"],
            "preview_uri": v.get("preview_uri", ""),
        }
        for v in voices
    ]

    bootstrap = json.dumps(
        {
            "voices": public_voices,
            "presets": PRESETS,
            "deviceLabel": device_label,
            "sampleRate": sample_rate,
            "demoMode": bool(demo_mode),
        },
        ensure_ascii=False,
    )

    return f"""<style>
  @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans+Arabic:wght@400;500;600;700&family=Noto+Sans+Tifinagh&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
  #tamount-studio-root {{
    --paper: #FAF9F6;
    --surface: #FFFFFF;
    --soft: #F3F2EE;
    --ink: #111318;
    --ink-2: #475060;
    --muted: #767F90;
    --border: #E5E4DF;
    --border-strong: #D2D0C8;
    --cobalt: #1D4ED8;
    --cobalt-soft: #EFF6FF;
    --cobalt-line: #BFDBFE;
    --ochre: #B45309;
    --ochre-soft: #FEF3C7;
    --ochre-line: #FDE68A;
    --emerald: #047857;
    --emerald-soft: #ECFDF5;
    --emerald-line: #A7F3D0;
    --danger: #B91C1C;
    --danger-soft: #FEF2F2;
    --highlight: #FEF08A;
    --font-sans: 'Plus Jakarta Sans', 'IBM Plex Sans Arabic', system-ui, -apple-system, sans-serif;
    --font-ar: 'IBM Plex Sans Arabic', 'Plus Jakarta Sans', system-ui, sans-serif;
    --font-mono: 'IBM Plex Mono', ui-monospace, SFMono-Regular, Consolas, monospace;
    --font-tif: 'Noto Sans Tifinagh', 'Ebrima', sans-serif;
    min-height: 620px;
    padding: 8px 4px 16px;
    font-family: var(--font-sans);
    color: var(--ink);
    -webkit-font-smoothing: antialiased;
    box-sizing: border-box;
  }}
  #tamount-studio-root * {{ box-sizing: border-box; }}

  .studio-shell {{
    max-width: 1080px;
    margin: 0 auto;
    background-color: var(--paper);
    background-image: radial-gradient(rgba(17, 19, 24, 0.04) 1px, transparent 1px);
    background-size: 22px 22px;
    border: 1px solid var(--border-strong);
    border-radius: 22px;
    overflow: hidden;
    box-shadow: 0 18px 44px -18px rgba(17, 19, 24, 0.16);
  }}
  .studio-shell.is-rtl {{
    direction: rtl;
    font-family: var(--font-ar);
  }}

  /* Header */
  .st-header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
    padding: 16px 22px;
    background: var(--surface);
    border-bottom: 1px solid var(--border);
  }}
  .st-brand {{
    display: flex;
    align-items: center;
    gap: 11px;
  }}
  .st-mark {{
    width: 36px;
    height: 36px;
    border-radius: 11px;
    background: var(--ink);
    color: #FAF9F6;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-family: var(--font-tif);
    font-size: 1.25rem;
    line-height: 1;
    flex-shrink: 0;
  }}
  .st-title-wrap h1 {{
    margin: 0;
    font-size: 1.06rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    line-height: 1.2;
  }}
  .st-title-wrap p {{
    margin: 2px 0 0;
    font-size: 0.78rem;
    color: var(--muted);
  }}
  .st-header-right {{
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }}
  .hw-pill {{
    display: inline-flex;
    align-items: center;
    gap: 7px;
    font-family: var(--font-mono);
    font-size: 0.73rem;
    font-weight: 600;
    color: var(--emerald);
    background: var(--emerald-soft);
    border: 1px solid var(--emerald-line);
    padding: 5px 11px;
    border-radius: 999px;
    direction: ltr;
  }}
  .hw-dot {{
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--emerald);
  }}
  .lang-seg {{
    display: inline-flex;
    background: var(--soft);
    border: 1px solid var(--border);
    border-radius: 9px;
    padding: 2px;
    direction: ltr;
  }}
  .lang-seg button {{
    border: none;
    background: transparent;
    color: var(--muted);
    font-size: 0.76rem;
    font-weight: 700;
    padding: 4px 10px;
    border-radius: 7px;
    cursor: pointer;
    font-family: inherit;
  }}
  .lang-seg button.active {{
    background: var(--surface);
    color: var(--ink);
    box-shadow: 0 1px 2px rgba(17, 19, 24, 0.08);
  }}

  /* Main 2-Column Studio Body */
  .st-body {{
    display: grid;
    grid-template-columns: minmax(0, 1.15fr) minmax(0, 0.85fr);
    gap: 20px;
    padding: 22px;
  }}
  .col {{
    display: flex;
    flex-direction: column;
    gap: 16px;
    min-width: 0;
  }}

  .panel {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 16px 18px;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }}
  .panel-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
  }}
  .step-label {{
    font-family: var(--font-mono);
    font-size: 0.72rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--muted);
  }}
  .panel-title {{
    font-size: 0.94rem;
    font-weight: 700;
    color: var(--ink);
  }}

  /* Voice Cards Grid */
  .voices-grid {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
  }}
  .voice-card {{
    position: relative;
    border: 1.5px solid var(--border);
    background: var(--paper);
    border-radius: 13px;
    padding: 12px;
    cursor: pointer;
    display: flex;
    flex-direction: column;
    gap: 6px;
    transition: all 0.16s ease;
    text-align: start;
  }}
  .voice-card:hover {{
    border-color: var(--border-strong);
    background: var(--surface);
  }}
  .voice-card.selected {{
    background: var(--surface);
    border-color: var(--cobalt);
    box-shadow: 0 0 0 3px rgba(29, 78, 216, 0.12);
  }}
  .voice-card.selected[data-gender="female"] {{
    border-color: var(--ochre);
    box-shadow: 0 0 0 3px rgba(180, 83, 9, 0.13);
  }}
  .voice-card.selected[data-gender="custom"] {{
    border-color: var(--ink);
    box-shadow: 0 0 0 3px rgba(17, 19, 24, 0.10);
  }}
  .v-top {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
  }}
  .v-badge {{
    font-size: 0.69rem;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
  }}
  .v-badge.male {{
    background: var(--cobalt-soft);
    color: var(--cobalt);
    border: 1px solid var(--cobalt-line);
  }}
  .v-badge.female {{
    background: var(--ochre-soft);
    color: var(--ochre);
    border: 1px solid var(--ochre-line);
  }}
  .v-badge.custom {{
    background: var(--soft);
    color: var(--ink);
    border: 1px solid var(--border-strong);
  }}
  .v-name {{
    font-size: 0.86rem;
    font-weight: 700;
    color: var(--ink);
    line-height: 1.25;
  }}
  .v-sub {{
    font-size: 0.74rem;
    color: var(--muted);
    line-height: 1.3;
  }}
  .v-preview-btn {{
    margin-top: auto;
    align-self: flex-start;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    border: 1px solid var(--border-strong);
    background: var(--surface);
    color: var(--ink-2);
    font-size: 0.72rem;
    font-weight: 600;
    padding: 4px 9px;
    border-radius: 8px;
    cursor: pointer;
    font-family: inherit;
  }}
  .v-preview-btn:hover,
  .v-preview-btn.playing {{
    border-color: var(--cobalt);
    color: var(--cobalt);
    background: var(--cobalt-soft);
  }}

  /* Custom Upload Drawer */
  .custom-drawer {{
    display: none;
    flex-direction: column;
    gap: 10px;
    padding: 13px;
    border-radius: 12px;
    background: var(--paper);
    border: 1px dashed var(--border-strong);
  }}
  .custom-drawer.open {{ display: flex; }}
  .drop-zone {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
    padding: 12px 14px;
    border-radius: 10px;
    background: var(--surface);
    border: 1px solid var(--border);
  }}
  .drop-zone-info {{
    font-size: 0.8rem;
    color: var(--ink-2);
  }}
  .drop-zone-info strong {{
    display: block;
    color: var(--ink);
    font-size: 0.84rem;
  }}
  .upload-actions {{
    display: flex;
    align-items: center;
    gap: 8px;
  }}
  .mini-btn {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    border: 1px solid var(--border-strong);
    background: var(--surface);
    color: var(--ink);
    font-size: 0.78rem;
    font-weight: 600;
    padding: 7px 12px;
    border-radius: 9px;
    cursor: pointer;
    font-family: inherit;
  }}
  .mini-btn:hover {{ border-color: var(--ink); }}
  .mini-btn.recording {{
    background: var(--danger);
    border-color: var(--danger);
    color: #FFFFFF;
  }}
  .ref-input {{
    width: 100%;
    border: 1px solid var(--border-strong);
    border-radius: 10px;
    padding: 9px 12px;
    font-family: var(--font-sans);
    font-size: 0.86rem;
    color: var(--ink);
    background: var(--surface);
    outline: none;
  }}
  .ref-input:focus {{ border-color: var(--cobalt); }}

  /* Presets & Textarea */
  .presets-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }}
  .preset-btn {{
    border: 1px solid var(--border);
    background: var(--paper);
    color: var(--ink-2);
    font-size: 0.75rem;
    font-weight: 600;
    padding: 5px 10px;
    border-radius: 999px;
    cursor: pointer;
    font-family: inherit;
    transition: all 0.14s ease;
  }}
  .preset-btn:hover {{
    border-color: var(--cobalt);
    color: var(--cobalt);
  }}
  .preset-btn.active {{
    background: var(--ink);
    color: #FFFFFF;
    border-color: var(--ink);
  }}
  .text-input {{
    width: 100%;
    min-height: 118px;
    border: 1px solid var(--border-strong);
    border-radius: 12px;
    padding: 13px 14px;
    font-family: var(--font-ar), var(--font-tif), var(--font-sans);
    font-size: 1rem;
    line-height: 1.7;
    color: var(--ink);
    background: var(--paper);
    resize: vertical;
    outline: none;
    transition: border-color 0.15s ease, background 0.15s ease;
  }}
  .text-input:focus {{
    border-color: var(--cobalt);
    background: var(--surface);
  }}
  .char-bar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 0.74rem;
    color: var(--muted);
  }}
  .script-pills {{
    display: flex;
    gap: 5px;
    direction: ltr;
  }}
  .sp-chip {{
    font-family: var(--font-mono);
    font-size: 0.66rem;
    font-weight: 600;
    padding: 2px 6px;
    border-radius: 5px;
    background: var(--cobalt-soft);
    color: var(--cobalt);
    border: 1px solid var(--cobalt-line);
  }}

  /* Settings Bar */
  .settings-grid {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
  }}
  .ctrl-box {{
    background: var(--paper);
    border: 1px solid var(--border);
    border-radius: 11px;
    padding: 9px 11px;
    display: flex;
    flex-direction: column;
    gap: 5px;
  }}
  .ctrl-head {{
    display: flex;
    justify-content: space-between;
    font-size: 0.74rem;
    font-weight: 600;
    color: var(--ink-2);
  }}
  .ctrl-val {{
    font-family: var(--font-mono);
    color: var(--ink);
  }}
  .ctrl-box input[type="range"] {{
    width: 100%;
    accent-color: var(--cobalt);
    cursor: pointer;
  }}
  .seed-row {{
    display: flex;
    gap: 6px;
    align-items: center;
  }}
  .seed-input {{
    width: 100%;
    border: 1px solid var(--border-strong);
    border-radius: 7px;
    padding: 4px 7px;
    font-family: var(--font-mono);
    font-size: 0.8rem;
    color: var(--ink);
    background: var(--surface);
  }}
  .toggles-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 14px;
    padding-top: 2px;
  }}
  .chk-lbl {{
    display: inline-flex;
    align-items: center;
    gap: 7px;
    font-size: 0.78rem;
    font-weight: 600;
    color: var(--ink-2);
    cursor: pointer;
    user-select: none;
  }}
  .chk-lbl input {{
    accent-color: var(--cobalt);
    width: 15px;
    height: 15px;
  }}

  /* Generate CTA */
  .gen-btn {{
    width: 100%;
    border: none;
    border-radius: 13px;
    padding: 14px 20px;
    background: var(--ink);
    color: #FFFFFF;
    font-size: 0.96rem;
    font-weight: 700;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
    font-family: inherit;
    transition: all 0.16s ease;
  }}
  .gen-btn:hover:not(:disabled) {{
    background: var(--cobalt);
    transform: translateY(-1px);
    box-shadow: 0 12px 24px -10px rgba(29, 78, 216, 0.52);
  }}
  .gen-btn:disabled {{
    opacity: 0.72;
    cursor: wait;
  }}
  .spinner {{
    width: 16px;
    height: 16px;
    border: 2.2px solid rgba(255, 255, 255, 0.3);
    border-top-color: #FFFFFF;
    border-radius: 50%;
    animation: spin 0.75s linear infinite;
    display: none;
  }}
  .gen-btn.loading .spinner {{ display: inline-block; }}
  @keyframes spin {{ to {{ transform: rotate(360deg); }} }}

  /* Output Deck (Right Column) */
  .error-banner {{
    display: none;
    padding: 10px 13px;
    border-radius: 10px;
    background: var(--danger-soft);
    border: 1px solid #FECACA;
    color: var(--danger);
    font-size: 0.82rem;
    font-weight: 600;
  }}
  .error-banner.show {{ display: block; }}

  .out-empty {{
    border: 1px dashed var(--border-strong);
    border-radius: 14px;
    padding: 28px 18px;
    text-align: center;
    background: var(--paper);
    color: var(--muted);
    font-size: 0.86rem;
  }}
  .out-empty strong {{
    display: block;
    color: var(--ink);
    font-size: 0.94rem;
    margin-bottom: 4px;
  }}

  .out-ready {{
    display: none;
    flex-direction: column;
    gap: 12px;
  }}
  .out-ready.show {{ display: flex; }}

  .wave-deck {{
    display: flex;
    align-items: center;
    gap: 12px;
    background: var(--paper);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 11px 13px;
    direction: ltr;
  }}
  .play-big {{
    width: 44px;
    height: 44px;
    border-radius: 50%;
    border: none;
    background: var(--cobalt);
    color: #FFFFFF;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    flex-shrink: 0;
  }}
  .play-big:hover {{ filter: brightness(1.08); }}
  .wave-box {{
    flex: 1;
    height: 48px;
    cursor: pointer;
    min-width: 0;
  }}
  .wave-box canvas {{
    display: block;
    width: 100%;
    height: 100%;
  }}
  .out-time {{
    font-family: var(--font-mono);
    font-size: 0.76rem;
    color: var(--ink-2);
    min-width: 74px;
    text-align: right;
    font-variant-numeric: tabular-nums;
  }}

  .out-meta-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
  }}
  .metrics-pills {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    direction: ltr;
  }}
  .m-pill {{
    font-family: var(--font-mono);
    font-size: 0.71rem;
    font-weight: 600;
    color: var(--ink-2);
    background: var(--soft);
    border: 1px solid var(--border);
    padding: 3px 8px;
    border-radius: 6px;
  }}
  .out-actions {{
    display: flex;
    align-items: center;
    gap: 6px;
  }}
  .dl-wav-btn {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: var(--ink);
    color: #FFFFFF;
    border: none;
    border-radius: 9px;
    padding: 7px 12px;
    font-size: 0.78rem;
    font-weight: 700;
    cursor: pointer;
    font-family: inherit;
  }}
  .dl-wav-btn:hover {{ background: var(--cobalt); }}

  /* Normalized Preview Box */
  .norm-box {{
    background: var(--cobalt-soft);
    border: 1px solid var(--cobalt-line);
    border-radius: 11px;
    padding: 11px 13px;
    font-family: var(--font-mono);
    font-size: 0.83rem;
    line-height: 1.65;
    color: var(--cobalt);
    direction: ltr;
    text-align: left;
    min-height: 54px;
    word-break: break-word;
  }}

  /* History List */
  .history-list {{
    display: flex;
    flex-direction: column;
    gap: 7px;
    max-height: 220px;
    overflow-y: auto;
  }}
  .hist-item {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 8px 11px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: var(--paper);
    cursor: pointer;
    transition: border-color 0.14s ease;
  }}
  .hist-item:hover,
  .hist-item.active {{
    border-color: var(--cobalt);
    background: var(--surface);
  }}
  .hist-txt {{
    font-size: 0.78rem;
    color: var(--ink);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    min-width: 0;
    flex: 1;
  }}
  .hist-meta {{
    font-family: var(--font-mono);
    font-size: 0.7rem;
    color: var(--muted);
    flex-shrink: 0;
  }}

  @media (max-width: 860px) {{
    .st-body {{ grid-template-columns: minmax(0, 1fr); }}
    .voices-grid {{ grid-template-columns: minmax(0, 1fr); }}
    .settings-grid {{ grid-template-columns: minmax(0, 1fr); }}
  }}
</style>
<div id="tamount-studio-root">
  <div class="studio-shell" id="studio-shell">
    <div class="st-header">
      <div class="st-brand">
        <span class="st-mark" aria-hidden="true">ⵣ</span>
        <div class="st-title-wrap">
          <h1>Tamount-TTS Studio</h1>
          <p data-i18n="subtitle">Interactive Colab Studio · Tarifit (rif) Voice Cloning &amp; 3-Script Engine</p>
        </div>
      </div>
      <div class="st-header-right">
        <span class="hw-pill"><span class="hw-dot"></span><span id="hw-label">GPU Ready</span></span>
        <div class="lang-seg" role="group" aria-label="Language">
          <button id="lang-en" class="active" type="button" onclick="setUiLang('en')">EN</button>
          <button id="lang-ar" type="button" onclick="setUiLang('ar')">العربية</button>
        </div>
      </div>
    </div>

    <div class="st-body">
      <!-- LEFT COLUMN: Voice + Text + Controls -->
      <div class="col">
        <div class="panel">
          <div class="panel-head">
            <span class="panel-title" data-i18n="step1_t">1. Choose a Voice</span>
            <span class="step-label" data-i18n="step1_k">BUILT-IN OR ZERO-SHOT CLONE</span>
          </div>
          <div class="voices-grid" id="voices-grid"></div>

          <div class="custom-drawer" id="custom-drawer">
            <div class="drop-zone">
              <div class="drop-zone-info">
                <strong id="custom-file-name" data-i18n="custom_pick_t">Upload or record a clean 3–10s reference voice</strong>
                <span data-i18n="custom_pick_s">WAV, MP3, M4A, OGG, FLAC — trimmed &amp; normalized automatically to 24 kHz</span>
              </div>
              <div class="upload-actions">
                <input id="custom-file-input" type="file" accept="audio/*" style="display:none" onchange="onCustomFile(event)" />
                <button class="mini-btn" type="button" onclick="document.getElementById('custom-file-input').click()" data-i18n="btn_upload">Choose Audio</button>
                <button class="mini-btn" id="mic-btn" type="button" onclick="toggleMicRecord()" data-i18n="btn_record">Record Mic</button>
              </div>
            </div>
            <audio id="custom-audio-preview" controls style="display:none;width:100%;height:34px;"></audio>
            <input class="ref-input" id="custom-ref-text" type="text"
                   placeholder="Reference transcript (what is spoken in your clip) / تفريغ العينة المرجعية..." />
          </div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <span class="panel-title" data-i18n="step2_t">2. Text to Speak</span>
            <span class="step-label">LATIN · ⵜⵉⴼⵉⵏⴰⵖ · عربي</span>
          </div>
          <div class="presets-row" id="presets-row"></div>
          <textarea class="text-input" id="target-text" spellcheck="false" oninput="onTextInput()"></textarea>
          <div class="char-bar">
            <div class="script-pills" id="script-pills"></div>
            <span id="char-count" dir="ltr">0 chars · Ctrl+Enter</span>
          </div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <span class="panel-title" data-i18n="step3_t">3. Synthesis Controls</span>
            <span class="step-label">OMNIVOICE · RIF</span>
          </div>
          <div class="settings-grid">
            <div class="ctrl-box">
              <div class="ctrl-head"><span data-i18n="lbl_speed">Speed</span><span class="ctrl-val" id="val-speed" dir="ltr">1.00×</span></div>
              <input id="rng-speed" type="range" min="0.80" max="1.25" step="0.05" value="1.00"
                     oninput="document.getElementById('val-speed').textContent = Number(this.value).toFixed(2) + '×'" />
            </div>
            <div class="ctrl-box">
              <div class="ctrl-head"><span data-i18n="lbl_steps">Diffusion Steps</span><span class="ctrl-val" id="val-steps" dir="ltr">32</span></div>
              <input id="rng-steps" type="range" min="16" max="48" step="4" value="32"
                     oninput="document.getElementById('val-steps').textContent = this.value" />
            </div>
            <div class="ctrl-box">
              <div class="ctrl-head"><span data-i18n="lbl_seed">Seed</span></div>
              <div class="seed-row" dir="ltr">
                <input class="seed-input" id="inp-seed" type="number" value="42" />
                <button class="mini-btn" type="button" style="padding:4px 8px;font-size:0.74rem;" onclick="randomSeed()" title="Random seed">↻</button>
              </div>
            </div>
          </div>
          <div class="toggles-row">
            <label class="chk-lbl">
              <input type="checkbox" id="chk-engine" checked onchange="scheduleNormPreview()" />
              <span data-i18n="opt_engine">Enable tamount_lang (3-Script + Numbers)</span>
            </label>
            <label class="chk-lbl">
              <input type="checkbox" id="chk-spirants" checked onchange="scheduleNormPreview()" />
              <span data-i18n="opt_spirants">Preserve Rifian spirants (ṯ / ḏ)</span>
            </label>
          </div>
          <button class="gen-btn" id="gen-btn" type="button" onclick="runGenerate()">
            <span class="spinner"></span>
            <span id="gen-btn-label" data-i18n="btn_generate">Generate Tarifit Speech</span>
          </button>
        </div>
      </div>

      <!-- RIGHT COLUMN: Audio Output + Normalization + Session History -->
      <div class="col">
        <div class="panel">
          <div class="panel-head">
            <span class="panel-title" data-i18n="out_t">Generated Audio</span>
            <span class="step-label" dir="ltr">24 kHz MONO WAV</span>
          </div>

          <div class="error-banner" id="error-banner"></div>

          <div class="out-empty" id="out-empty">
            <strong data-i18n="empty_t">Ready to synthesize</strong>
            <span data-i18n="empty_s">Built-in Male &amp; Female voices are pre-loaded. Pick a preset or type Tarifit in any script and press Generate.</span>
          </div>

          <div class="out-ready" id="out-ready">
            <div class="wave-deck">
              <button class="play-big" id="out-play-btn" type="button" onclick="toggleOutPlay()" aria-label="Play or pause">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><polygon points="6 4 20 12 6 20 6 4"/></svg>
              </button>
              <div class="wave-box" id="out-wave-box" onclick="seekOutput(event)">
                <canvas id="out-wave-canvas"></canvas>
              </div>
              <div class="out-time" id="out-time">0:00 / 0:00</div>
            </div>

            <div class="out-meta-row">
              <div class="metrics-pills" id="metrics-pills"></div>
              <div class="out-actions">
                <button class="mini-btn" id="out-spd-btn" type="button" onclick="cycleOutSpeed()" dir="ltr">1.0×</button>
                <button class="dl-wav-btn" type="button" onclick="downloadCurrentWav()">
                  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
                  <span data-i18n="btn_download">Download WAV</span>
                </button>
              </div>
            </div>
          </div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <span class="panel-title" data-i18n="norm_t">tamount_lang Phonetic Output</span>
            <span class="step-label">AUTO-NORMALIZED</span>
          </div>
          <div class="norm-box" id="norm-box">—</div>
        </div>

        <div class="panel" id="history-panel" style="display:none;">
          <div class="panel-head">
            <span class="panel-title" data-i18n="hist_t">Session Takes</span>
            <span class="step-label" id="hist-count">0</span>
          </div>
          <div class="history-list" id="history-list"></div>
        </div>
      </div>
    </div>
  </div>

<script>
const BOOT = {bootstrap};

const I18N = {{
  en: {{
    subtitle: 'Interactive Colab Studio · Tarifit (rif) Voice Cloning & 3-Script Engine',
    step1_t: '1. Choose a Voice',
    step1_k: 'BUILT-IN OR ZERO-SHOT CLONE',
    step2_t: '2. Text to Speak',
    step3_t: '3. Synthesis Controls',
    custom_name: 'Custom Voice Clone',
    custom_sub: 'Upload 3–10s clip + transcript',
    custom_badge: 'Zero-Shot',
    custom_pick_t: 'Upload or record a clean 3–10s reference voice',
    custom_pick_s: 'WAV, MP3, M4A, OGG, FLAC — trimmed & normalized automatically to 24 kHz',
    btn_upload: 'Choose Audio',
    btn_record: 'Record Mic',
    btn_stop_rec: 'Stop Recording',
    lbl_speed: 'Speed',
    lbl_steps: 'Diffusion Steps',
    lbl_seed: 'Seed',
    opt_engine: 'Enable tamount_lang (3-Script + Numbers)',
    opt_spirants: 'Preserve Rifian spirants (ṯ / ḏ)',
    btn_generate: 'Generate Tarifit Speech',
    btn_generating: 'Synthesizing on GPU',
    out_t: 'Generated Audio',
    empty_t: 'Ready to synthesize',
    empty_s: 'Built-in Male & Female voices are pre-loaded. Pick a preset or type Tarifit in any script and press Generate.',
    btn_download: 'Download WAV',
    norm_t: 'tamount_lang Phonetic Output',
    hist_t: 'Session Takes',
    preview: 'Preview',
    stop: 'Stop',
    male_tag: 'Male',
    female_tag: 'Female',
  }},
  ar: {{
    subtitle: 'استوديو تامونت التفاعلي · استنساخ الصوت ومحرك الأبجديات الثلاث للريفية',
    step1_t: '1. اختر الصوت',
    step1_k: 'أصوات جاهزة أو استنساخ صوتك',
    step2_t: '2. النص المراد نطقه',
    step3_t: '3. إعدادات التوليد',
    custom_name: 'استنساخ صوت مخصص',
    custom_sub: 'ارفع مقطع 3–10ث مع تفريغه',
    custom_badge: 'صوتك',
    custom_pick_t: 'ارفع أو سجّل عينة صوتية نظيفة (3–10 ثوانٍ)',
    custom_pick_s: 'WAV / MP3 / M4A — تُضبط وتُنظَّم تلقائياً إلى 24 kHz',
    btn_upload: 'اختيار ملف صوتي',
    btn_record: 'تسجيل بالمايك',
    btn_stop_rec: 'إيقاف التسجيل',
    lbl_speed: 'السرعة',
    lbl_steps: 'خطوات الجودة',
    lbl_seed: 'البذرة (Seed)',
    opt_engine: 'تفعيل محرّك tamount_lang (الأبجديات الثلاث والأرقام)',
    opt_spirants: 'الاحتفاظ بالحروف الريفية الرخوة (ṯ / ḏ)',
    btn_generate: 'توليد الصوت الريفي',
    btn_generating: 'جارٍ التوليد',
    out_t: 'الصوت المُولَّد',
    empty_t: 'جاهز للتوليد الفوري',
    empty_s: 'صوت الرجل والمرأة جاهزان مسبقاً. اختر نصاً تجريبياً أو اكتب بالريفية بأي أبجدية واضغط توليد.',
    btn_download: 'تحميل WAV',
    norm_t: 'المخرج الصوتي بعد tamount_lang',
    hist_t: 'التوليدات السابقة في الجلسة',
    preview: 'استماع',
    stop: 'إيقاف',
    male_tag: 'رجل',
    female_tag: 'امرأة',
  }}
}};

let uiLang = 'en';
let selectedVoiceId = (BOOT.voices[0] && BOOT.voices[0].id) || 'custom';
let customAudioB64 = null;
let customFileName = '';
let mediaRec = null;
let recChunks = [];

const previewAudio = new Audio();
let previewVoiceId = null;

const outAudio = new Audio();
let outSpeeds = [1.0, 1.15, 0.85];
let outSpeedIdx = 0;
let outPeaks = new Float32Array(72);
let outRaf = null;
let actx = null;
let sessionHistory = [];
let activeHistIdx = -1;
let normTimer = null;
let genTimer = null;

function resizeColabIframe() {{
  // Intentionally left as a no-op: Colab auto-sizes the output iframe natively,
  // whereas calling google.colab.output.setIframeHeight(0, true, ...) collapses
  // the iframe to 0px right after initial paint.
}}

async function invokeColab(fnName, payload) {{
  if (window.google && google.colab && google.colab.kernel && google.colab.kernel.invokeFunction) {{
    const res = await google.colab.kernel.invokeFunction(fnName, [payload], {{}});
    if (res && res.data) {{
      if (res.data['application/json'] !== undefined) return res.data['application/json'];
      if (typeof res.data['text/plain'] === 'string') return JSON.parse(res.data['text/plain']);
    }}
    return res;
  }}
  throw new Error('Colab kernel bridge is unavailable outside Google Colab.');
}}

function iconPlay(sz = 14) {{
  return `<svg width="${{sz}}" height="${{sz}}" viewBox="0 0 24 24" fill="currentColor"><polygon points="6 4 20 12 6 20 6 4"/></svg>`;
}}
function iconPause(sz = 14) {{
  return `<svg width="${{sz}}" height="${{sz}}" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="4" width="4" height="16" rx="1"/><rect x="14" y="4" width="4" height="16" rx="1"/></svg>`;
}}
function fmtTime(s) {{
  if (!isFinite(s) || s < 0) s = 0;
  const m = Math.floor(s / 60), sec = Math.floor(s % 60);
  return `${{m}}:${{sec < 10 ? '0' : ''}}${{sec}}`;
}}

function setUiLang(lang) {{
  uiLang = lang;
  const shell = document.getElementById('studio-shell');
  shell.classList.toggle('is-rtl', lang === 'ar');
  document.getElementById('lang-en').classList.toggle('active', lang === 'en');
  document.getElementById('lang-ar').classList.toggle('active', lang === 'ar');
  const d = I18N[lang];
  document.querySelectorAll('[data-i18n]').forEach((el) => {{
    const k = el.getAttribute('data-i18n');
    if (d[k] !== undefined) el.textContent = d[k];
  }});
  renderVoices();
  renderPresets();
  renderHistory();
  resizeColabIframe();
}}

function renderVoices() {{
  const grid = document.getElementById('voices-grid');
  const d = I18N[uiLang];
  let html = '';
  BOOT.voices.forEach((v) => {{
    const sel = selectedVoiceId === v.id ? 'selected' : '';
    const isPrev = previewVoiceId === v.id && !previewAudio.paused;
    const tag = v.gender === 'female' ? d.female_tag : d.male_tag;
    const nm = uiLang === 'ar' ? v.name_ar : v.name_en;
    const sub = uiLang === 'ar' ? v.dialect_ar : v.dialect_en;
    html += `
      <div class="voice-card ${{sel}}" data-gender="${{v.gender}}" onclick="selectVoice('${{v.id}}')">
        <div class="v-top">
          <span class="v-badge ${{v.gender}}">${{tag}}</span>
          <span dir="ltr" style="font-family:var(--font-mono);font-size:0.7rem;color:var(--muted);">${{v.duration_sec}}s</span>
        </div>
        <div class="v-name">${{nm}}</div>
        <div class="v-sub">${{sub}}</div>
        <button class="v-preview-btn ${{isPrev ? 'playing' : ''}}" type="button" onclick="event.stopPropagation(); toggleVoicePreview('${{v.id}}')">
          ${{isPrev ? iconPause(11) : iconPlay(11)}} <span>${{isPrev ? d.stop : d.preview}}</span>
        </button>
      </div>
    `;
  }});

  const cSel = selectedVoiceId === 'custom' ? 'selected' : '';
  html += `
    <div class="voice-card ${{cSel}}" data-gender="custom" onclick="selectVoice('custom')">
      <div class="v-top">
        <span class="v-badge custom">${{d.custom_badge}}</span>
        <span dir="ltr" style="font-family:var(--font-mono);font-size:0.7rem;color:var(--muted);">3–10s</span>
      </div>
      <div class="v-name">${{d.custom_name}}</div>
      <div class="v-sub">${{d.custom_sub}}</div>
    </div>
  `;
  grid.innerHTML = html;
  document.getElementById('custom-drawer').classList.toggle('open', selectedVoiceId === 'custom');
}}

function selectVoice(id) {{
  selectedVoiceId = id;
  renderVoices();
  resizeColabIframe();
}}

async function toggleVoicePreview(id) {{
  const v = BOOT.voices.find((x) => x.id === id);
  if (!v) return;
  if (previewVoiceId === id && !previewAudio.paused) {{
    previewAudio.pause();
    previewAudio.currentTime = 0;
    previewVoiceId = null;
    renderVoices();
    return;
  }}
  if (!v.preview_uri && !BOOT.demoMode) {{
    try {{
      const res = await invokeColab('tamount.preview_voice', {{ voice_id: id }});
      if (res && res.ok && res.preview_uri) {{
        v.preview_uri = res.preview_uri;
      }}
    }} catch (_) {{}}
  }}
  if (!v.preview_uri) return;
  outAudio.pause();
  previewVoiceId = id;
  previewAudio.src = v.preview_uri;
  previewAudio.play().catch(() => {{}});
  renderVoices();
}}
previewAudio.addEventListener('ended', () => {{ previewVoiceId = null; renderVoices(); }});

function onCustomFile(ev) {{
  const file = ev.target.files && ev.target.files[0];
  if (!file) return;
  customFileName = file.name;
  const reader = new FileReader();
  reader.onload = () => {{
    customAudioB64 = reader.result;
    document.getElementById('custom-file-name').textContent = `✓ ${{file.name}} (${{(file.size / 1024).toFixed(0)}} KB)`;
    const prev = document.getElementById('custom-audio-preview');
    prev.src = customAudioB64;
    prev.style.display = 'block';
    resizeColabIframe();
  }};
  reader.readAsDataURL(file);
}}

async function toggleMicRecord() {{
  const btn = document.getElementById('mic-btn');
  const d = I18N[uiLang];
  if (mediaRec && mediaRec.state === 'recording') {{
    mediaRec.stop();
    btn.classList.remove('recording');
    btn.textContent = d.btn_record;
    return;
  }}
  try {{
    const stream = await navigator.mediaDevices.getUserMedia({{ audio: true }});
    recChunks = [];
    mediaRec = new MediaRecorder(stream);
    mediaRec.ondataavailable = (e) => {{ if (e.data.size > 0) recChunks.push(e.data); }};
    mediaRec.onstop = () => {{
      stream.getTracks().forEach((t) => t.stop());
      const blob = new Blob(recChunks, {{ type: mediaRec.mimeType || 'audio/webm' }});
      customFileName = 'mic_recording.webm';
      const reader = new FileReader();
      reader.onload = () => {{
        customAudioB64 = reader.result;
        document.getElementById('custom-file-name').textContent = `✓ Recorded voice clip (${{(blob.size / 1024).toFixed(0)}} KB)`;
        const prev = document.getElementById('custom-audio-preview');
        prev.src = customAudioB64;
        prev.style.display = 'block';
        resizeColabIframe();
      }};
      reader.readAsDataURL(blob);
    }};
    mediaRec.start();
    btn.classList.add('recording');
    btn.textContent = d.btn_stop_rec;
  }} catch (err) {{
    showError('Microphone access is unavailable in this iframe — please upload an audio file instead.');
  }}
}}

let activePresetIdx = 0;
function renderPresets() {{
  const row = document.getElementById('presets-row');
  row.innerHTML = BOOT.presets.map((p, idx) => `
    <button class="preset-btn ${{idx === activePresetIdx ? 'active' : ''}}" type="button" onclick="applyPreset(${{idx}})">
      ${{uiLang === 'ar' ? p.label_ar : p.label_en}}
    </button>
  `).join('');
}}

function applyPreset(idx) {{
  activePresetIdx = idx;
  const ta = document.getElementById('target-text');
  ta.value = BOOT.presets[idx].text;
  renderPresets();
  onTextInput();
}}

function onTextInput() {{
  const ta = document.getElementById('target-text');
  const txt = ta.value || '';
  const hasAr = /[\\u0600-\\u06FF]/.test(txt);
  const hasTif = /[\\u2D30-\\u2D7F]/.test(txt);
  const hasLat = /[A-Za-z]/.test(txt);
  const hasNum = /\\d/.test(txt);

  ta.dir = hasAr && !hasLat ? 'rtl' : 'ltr';
  const pills = [];
  if (hasLat) pills.push('LATIN');
  if (hasAr) pills.push('ARABIC');
  if (hasTif) pills.push('TIFINAGH');
  if (hasNum) pills.push('NUMBERS');
  document.getElementById('script-pills').innerHTML = pills.map((p) => `<span class="sp-chip">${{p}}</span>`).join('');
  document.getElementById('char-count').textContent = `${{txt.length}} chars · Ctrl+Enter`;
  scheduleNormPreview();
}}

function scheduleNormPreview() {{
  clearTimeout(normTimer);
  const txt = (document.getElementById('target-text').value || '').trim();
  if (!txt) {{
    document.getElementById('norm-box').textContent = '—';
    return;
  }}
  if (BOOT.demoMode) {{
    document.getElementById('norm-box').textContent = txt;
    return;
  }}
  normTimer = setTimeout(async () => {{
    try {{
      const res = await invokeColab('tamount.preview_norm', {{
        text: txt,
        use_engine: document.getElementById('chk-engine').checked,
        preserve_spirants: document.getElementById('chk-spirants').checked,
      }});
      if (res && res.ok) {{
        document.getElementById('norm-box').textContent = res.normalized || '—';
      }}
    }} catch (_) {{}}
  }}, 280);
}}

function randomSeed() {{
  document.getElementById('inp-seed').value = Math.floor(Math.random() * 99999) + 1;
}}

function showError(msg) {{
  const el = document.getElementById('error-banner');
  if (!msg) {{
    el.classList.remove('show');
    el.textContent = '';
  }} else {{
    el.textContent = msg;
    el.classList.add('show');
  }}
  resizeColabIframe();
}}

async function runGenerate() {{
  showError('');
  const txt = (document.getElementById('target-text').value || '').trim();
  if (!txt) {{
    showError(uiLang === 'ar' ? 'يرجى كتابة النص المراد نطقه أولاً.' : 'Please enter some Tarifit text to synthesize.');
    return;
  }}
  if (selectedVoiceId === 'custom') {{
    if (!customAudioB64) {{
      showError(uiLang === 'ar' ? 'يرجى رفع أو تسجيل عينة صوتية مرجعية أولاً.' : 'Please upload or record a 3–10s reference voice clip.');
      return;
    }}
    const refTxt = (document.getElementById('custom-ref-text').value || '').trim();
    if (!refTxt) {{
      showError(uiLang === 'ar' ? 'يرجى كتابة تفريغ العينة المرجعية.' : 'Please enter the transcript of your reference audio.');
      return;
    }}
  }}

  const btn = document.getElementById('gen-btn');
  const lbl = document.getElementById('gen-btn-label');
  btn.disabled = true;
  btn.classList.add('loading');
  const tStart = performance.now();
  const baseTxt = I18N[uiLang].btn_generating;
  lbl.textContent = `${{baseTxt}} (0.0s)…`;
  genTimer = setInterval(() => {{
    const sec = ((performance.now() - tStart) / 1000).toFixed(1);
    lbl.textContent = `${{baseTxt}} (${{sec}}s)…`;
  }}, 150);

  try {{
    const payload = {{
      voice_mode: selectedVoiceId,
      custom_audio_b64: selectedVoiceId === 'custom' ? customAudioB64 : null,
      custom_filename: selectedVoiceId === 'custom' ? customFileName : '',
      custom_ref_text: selectedVoiceId === 'custom' ? document.getElementById('custom-ref-text').value.trim() : '',
      text: txt,
      use_engine: document.getElementById('chk-engine').checked,
      preserve_spirants: document.getElementById('chk-spirants').checked,
      speed: parseFloat(document.getElementById('rng-speed').value),
      num_step: parseInt(document.getElementById('rng-steps').value, 10),
      seed: parseInt(document.getElementById('inp-seed').value || '42', 10),
    }};
    const res = await invokeColab('tamount.synthesize', payload);
    if (!res || !res.ok) {{
      const errMsg = (uiLang === 'ar' ? res?.error_ar : res?.error_en) || res?.error_en || 'Synthesis failed.';
      showError(errMsg);
      return;
    }}
    sessionHistory.unshift(res);
    if (sessionHistory.length > 8) sessionHistory.pop();
    loadOutputTake(0, true);
    renderHistory();
  }} catch (err) {{
    showError(String(err.message || err));
  }} finally {{
    clearInterval(genTimer);
    btn.disabled = false;
    btn.classList.remove('loading');
    lbl.textContent = I18N[uiLang].btn_generate;
    resizeColabIframe();
  }}
}}

async function decodeOutputPeaks(dataUri) {{
  try {{
    const resp = await fetch(dataUri);
    const buf = await resp.arrayBuffer();
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!actx) actx = new Ctx();
    const dec = await actx.decodeAudioData(buf.slice(0));
    const ch = dec.getChannelData(0);
    const n = outPeaks.length;
    const block = Math.max(1, Math.floor(ch.length / n));
    let mx = 0.001;
    for (let i = 0; i < n; i++) {{
      let s = 0, c = 0;
      const step = Math.max(1, Math.floor(block / 80));
      for (let j = 0; j < block; j += step) {{
        const v = ch[i * block + j] || 0;
        s += v * v;
        c++;
      }}
      outPeaks[i] = Math.sqrt(s / Math.max(1, c));
      if (outPeaks[i] > mx) mx = outPeaks[i];
    }}
    for (let i = 0; i < n; i++) outPeaks[i] = Math.max(0.12, Math.pow(outPeaks[i] / mx, 0.78));
  }} catch (_) {{
    for (let i = 0; i < outPeaks.length; i++) outPeaks[i] = 0.25 + 0.55 * Math.abs(Math.sin(i * 0.45));
  }}
  drawOutWave();
}}

function drawOutWave() {{
  const canvas = document.getElementById('out-wave-canvas');
  if (!canvas) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const rect = canvas.getBoundingClientRect();
  if (rect.width < 10) return;
  canvas.width = Math.round(rect.width * dpr);
  canvas.height = Math.round(rect.height * dpr);
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  const prog = outAudio.duration > 0 ? Math.max(0, Math.min(1, outAudio.currentTime / outAudio.duration)) : 0;
  const n = outPeaks.length;
  const slot = canvas.width / n;
  const bw = Math.max(2 * dpr, slot * 0.58);
  const cy = canvas.height / 2;
  const mh = canvas.height * 0.84;

  for (let i = 0; i < n; i++) {{
    const frac = (i + 0.5) / n;
    const bh = Math.max(4 * dpr, outPeaks[i] * mh);
    const x = i * slot + (slot - bw) / 2;
    const y = cy - bh / 2;
    ctx.fillStyle = frac <= prog ? '#1D4ED8' : '#D5D8E0';
    ctx.beginPath();
    ctx.roundRect(x, y, bw, bh, bw / 2);
    ctx.fill();
  }}
}}

function loadOutputTake(idx, autoplay = false) {{
  const item = sessionHistory[idx];
  if (!item) return;
  activeHistIdx = idx;
  document.getElementById('out-empty').style.display = 'none';
  document.getElementById('out-ready').classList.add('show');
  document.getElementById('norm-box').textContent = item.normalized || '—';

  const vLbl = uiLang === 'ar' ? item.voice_label_ar : item.voice_label_en;
  document.getElementById('metrics-pills').innerHTML = `
    <span class="m-pill">${{vLbl}}</span>
    <span class="m-pill">${{item.duration_sec.toFixed(2)}}s</span>
    <span class="m-pill">Gen ${{item.elapsed_sec.toFixed(1)}}s · RTF ${{item.rtf.toFixed(2)}}×</span>
  `;

  previewAudio.pause();
  outAudio.src = item.audio_url;
  outAudio.playbackRate = outSpeeds[outSpeedIdx];
  document.getElementById('out-time').textContent = `0:00 / ${{fmtTime(item.duration_sec)}}`;
  decodeOutputPeaks(item.audio_url);
  renderHistory();
  if (autoplay) outAudio.play().catch(() => {{}});
  resizeColabIframe();
}}

function toggleOutPlay() {{
  if (!outAudio.src) return;
  previewAudio.pause();
  if (outAudio.paused) outAudio.play().catch(() => {{}});
  else outAudio.pause();
}}

function seekOutput(e) {{
  if (!outAudio.duration) return;
  const r = e.currentTarget.getBoundingClientRect();
  const frac = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
  outAudio.currentTime = frac * outAudio.duration;
  drawOutWave();
}}

function cycleOutSpeed() {{
  outSpeedIdx = (outSpeedIdx + 1) % outSpeeds.length;
  outAudio.playbackRate = outSpeeds[outSpeedIdx];
  document.getElementById('out-spd-btn').textContent = `${{outSpeeds[outSpeedIdx]}}×`;
}}

function tickOutPlay() {{
  if (outAudio.duration) {{
    document.getElementById('out-time').textContent = `${{fmtTime(outAudio.currentTime)}} / ${{fmtTime(outAudio.duration)}}`;
    drawOutWave();
  }}
  if (!outAudio.paused) outRaf = requestAnimationFrame(tickOutPlay);
}}
outAudio.addEventListener('play', () => {{
  document.getElementById('out-play-btn').innerHTML = iconPause(16);
  cancelAnimationFrame(outRaf);
  outRaf = requestAnimationFrame(tickOutPlay);
}});
outAudio.addEventListener('pause', () => {{
  document.getElementById('out-play-btn').innerHTML = iconPlay(16);
  cancelAnimationFrame(outRaf);
  drawOutWave();
}});
outAudio.addEventListener('ended', () => {{
  document.getElementById('out-play-btn').innerHTML = iconPlay(16);
  cancelAnimationFrame(outRaf);
  drawOutWave();
}});

async function downloadCurrentWav() {{
  const item = sessionHistory[activeHistIdx];
  if (!item) return;
  try {{
    await invokeColab('tamount.download_wav', {{ wav_path: item.wav_path }});
  }} catch (_) {{
    const a = document.createElement('a');
    a.href = item.audio_url;
    a.download = item.filename || 'tamount_output.wav';
    a.click();
  }}
}}

function renderHistory() {{
  const panel = document.getElementById('history-panel');
  const list = document.getElementById('history-list');
  if (!sessionHistory.length) {{
    panel.style.display = 'none';
    return;
  }}
  panel.style.display = 'flex';
  document.getElementById('hist-count').textContent = String(sessionHistory.length);
  list.innerHTML = sessionHistory.map((h, i) => `
    <div class="hist-item ${{i === activeHistIdx ? 'active' : ''}}" onclick="loadOutputTake(${{i}}, true)">
      <span class="hist-txt">${{(h.text || '').replace(/</g, '&lt;')}}</span>
      <span class="hist-meta">${{h.duration_sec.toFixed(1)}}s · ${{uiLang === 'ar' ? h.voice_label_ar : h.voice_label_en}}</span>
    </div>
  `).join('');
}}

document.addEventListener('keydown', (e) => {{
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {{
    e.preventDefault();
    runGenerate();
  }}
}});

window.addEventListener('resize', () => {{ drawOutWave(); resizeColabIframe(); }});

// Bootstrap
try {{
  document.getElementById('hw-label').textContent = BOOT.deviceLabel;
  renderVoices();
  renderPresets();
  applyPreset(0);
  if (new URLSearchParams(window.location.search).get('lang') === 'ar') {{
    setUiLang('ar');
  }}
}} catch (err) {{
  showError('Studio init error: ' + (err && err.message ? err.message : String(err)));
}}
</script>
</div>"""


def _launch_ipywidgets_fallback(tts, voices: list[dict], out_dir: Path) -> None:
    """Clean interactive ipywidgets fallback when run outside Google Colab."""
    import ipywidgets as widgets
    from IPython.display import Audio, clear_output, display

    voice_opts = [(f"{v['name_en']} ({v['duration_sec']}s)", v["id"]) for v in voices]
    voice_dd = widgets.Dropdown(options=voice_opts, description="Voice:")
    text_ta = widgets.Textarea(
        value=PRESETS[0]["text"],
        description="Tarifit:",
        layout=widgets.Layout(width="96%", height="100px"),
    )
    speed_sl = widgets.FloatSlider(value=1.0, min=0.8, max=1.25, step=0.05, description="Speed:")
    steps_sl = widgets.IntSlider(value=32, min=16, max=48, step=4, description="Steps:")
    btn = widgets.Button(description="Generate Tarifit Speech", button_style="primary")
    out = widgets.Output()
    voice_map = {v["id"]: v for v in voices}

    def _on_click(_):
        with out:
            clear_output(wait=True)
            v = voice_map[voice_dd.value]
            print(f"Synthesizing with {v['name_en']}...")
            wav_path = out_dir / f"tamount_{int(time.time())}_{v['id']}.wav"
            audio = tts.synthesize_long(
                text_ta.value.strip(),
                output=wav_path,
                ref_audio=v["wav_path"],
                ref_text=v["ref_text"],
                use_lang_engine=True,
                num_step=int(steps_sl.value),
                speed=float(speed_sl.value),
                seed=42,
            )
            dur = len(audio) / float(tts.sampling_rate)
            print(f"Done ({dur:.2f}s) -> {wav_path}")
            display(Audio(filename=str(wav_path)))

    btn.on_click(_on_click)
    display(widgets.VBox([voice_dd, text_ta, widgets.HBox([speed_sl, steps_sl]), btn, out]))


def launch_studio(tts, voices_dir: str | Path, output_dir: str | Path | None = None) -> None:
    """Launch the Native Zero-Tunnel Tamount-TTS Studio inside Google Colab."""
    import torch
    from IPython.display import HTML, JSON, display

    voices_path = Path(voices_dir)
    voices = _load_demo_voices(voices_path)
    voice_map = {v["id"]: v for v in voices}

    out_dir = Path(output_dir) if output_dir else Path(tempfile.mkdtemp(prefix="tamount_studio_out_"))
    out_dir.mkdir(parents=True, exist_ok=True)
    custom_cache = out_dir / "_custom_refs"
    custom_cache.mkdir(parents=True, exist_ok=True)

    if torch.cuda.is_available():
        gpu_name = torch.cuda.get_device_name(0).replace("NVIDIA ", "").replace("Tesla ", "")
        device_label = f"GPU · {gpu_name}"
    else:
        device_label = "CPU Mode (Slow)"

    try:
        from google.colab import files as colab_files
        from google.colab import output as colab_output

        in_colab = True
    except ImportError:
        in_colab = False

    if not in_colab:
        print("Non-Colab Jupyter environment detected — launching ipywidgets fallback studio.")
        _launch_ipywidgets_fallback(tts, voices, out_dir)
        return

    def _cb_preview_norm(payload: dict):
        try:
            text = str(payload.get("text") or "").strip()
            use_engine = bool(payload.get("use_engine", True))
            tts.preserve_spirants = bool(payload.get("preserve_spirants", True))
            norm = tts.normalize(text, use_lang_engine=use_engine) if text else ""
            return JSON({"ok": True, "normalized": norm})
        except Exception as exc:
            return JSON({"ok": False, "error_en": str(exc)})

    def _cb_synthesize(payload: dict):
        try:
            voice_mode = str(payload.get("voice_mode") or "")
            text = str(payload.get("text") or "").strip()
            if not text:
                return JSON({
                    "ok": False,
                    "error_en": "Please enter text to synthesize.",
                    "error_ar": "يرجى كتابة النص المراد نطقه.",
                })

            use_engine = bool(payload.get("use_engine", True))
            tts.preserve_spirants = bool(payload.get("preserve_spirants", True))
            speed = float(payload.get("speed", 1.0))
            num_step = int(payload.get("num_step", 32))
            seed = int(payload.get("seed", 42))

            if voice_mode == "custom":
                b64 = payload.get("custom_audio_b64")
                ref_text = str(payload.get("custom_ref_text") or "").strip()
                if not b64:
                    return JSON({
                        "ok": False,
                        "error_en": "Upload or record a 3–10s reference voice first.",
                        "error_ar": "يرجى رفع أو تسجيل عينة صوتية مرجعية أولاً.",
                    })
                if not ref_text:
                    return JSON({
                        "ok": False,
                        "error_en": "Please provide the transcript of your custom voice clip.",
                        "error_ar": "يرجى كتابة تفريغ العينة المرجعية.",
                    })
                ref_wav = _prep_custom_audio(b64, str(payload.get("custom_filename") or "clip.wav"), custom_cache)
                v_en, v_ar = "Custom Clone", "صوت مستنسخ"
            elif voice_mode in voice_map:
                v = voice_map[voice_mode]
                ref_wav = Path(v["wav_path"])
                ref_text = v["ref_text"]
                v_en, v_ar = v["name_en"], v["name_ar"]
            else:
                return JSON({
                    "ok": False,
                    "error_en": f"Unknown voice '{voice_mode}'.",
                    "error_ar": f"صوت غير معروف: {voice_mode}",
                })

            norm = tts.normalize(text, use_lang_engine=use_engine)
            ts = int(time.time() * 1000)
            safe_tag = "custom" if voice_mode == "custom" else voice_mode
            wav_path = out_dir / f"tamount_{safe_tag}_{ts}.wav"

            t0 = time.monotonic()
            audio = tts.synthesize_long(
                text,
                output=wav_path,
                ref_audio=ref_wav,
                ref_text=ref_text,
                use_lang_engine=use_engine,
                max_chars=155,
                sentence_pause=0.26,
                num_step=num_step,
                speed=speed,
                seed=seed,
            )
            elapsed = max(0.01, time.monotonic() - t0)
            dur = len(audio) / float(tts.sampling_rate)
            rtf = elapsed / max(0.01, dur)

            # For very long outputs (>85s), stream MP3 to browser while keeping full WAV on disk
            if dur > 85.0:
                mp3_path = wav_path.with_suffix(".mp3")
                subprocess.run(
                    ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav_path), "-codec:a", "libmp3lame", "-b:a", "128k", str(mp3_path)],
                    check=True,
                )
                audio_url = _encode_audio_data_uri(mp3_path, "audio/mpeg")
            else:
                audio_url = _encode_audio_data_uri(wav_path, "audio/wav")

            return JSON({
                "ok": True,
                "audio_url": audio_url,
                "wav_path": str(wav_path),
                "filename": wav_path.name,
                "duration_sec": round(dur, 3),
                "elapsed_sec": round(elapsed, 3),
                "rtf": round(rtf, 3),
                "normalized": norm,
                "sample_rate": int(tts.sampling_rate),
                "voice_label_en": v_en,
                "voice_label_ar": v_ar,
                "text": text,
            })
        except Exception as exc:
            traceback.print_exc()
            return JSON({
                "ok": False,
                "error_en": f"Generation error: {exc}",
                "error_ar": f"حدث خطأ أثناء التوليد: {exc}",
            })

    def _cb_preview_voice(payload: dict):
        try:
            vid = str(payload.get("voice_id") or "")
            v = voice_map.get(vid)
            if not v:
                return JSON({"ok": False, "error_en": f"Unknown voice '{vid}'."})
            if not v.get("preview_uri"):
                v["preview_uri"] = _encode_audio_data_uri(Path(v["wav_path"]), "audio/wav")
            return JSON({"ok": True, "preview_uri": v["preview_uri"]})
        except Exception as exc:
            return JSON({"ok": False, "error_en": str(exc)})

    def _cb_download_wav(payload: dict):
        try:
            target = Path(str(payload.get("wav_path") or "")).resolve()
            if not str(target).startswith(str(out_dir.resolve())) or not target.is_file():
                return JSON({"ok": False, "error_en": "File not found."})
            colab_files.download(str(target))
            return JSON({"ok": True})
        except Exception as exc:
            return JSON({"ok": False, "error_en": str(exc)})

    colab_output.register_callback("tamount.preview_norm", _cb_preview_norm)
    colab_output.register_callback("tamount.preview_voice", _cb_preview_voice)
    colab_output.register_callback("tamount.synthesize", _cb_synthesize)
    colab_output.register_callback("tamount.download_wav", _cb_download_wav)

    html = build_studio_html(
        voices=voices,
        device_label=device_label,
        sample_rate=int(tts.sampling_rate),
        demo_mode=False,
    )
    display(HTML(html))
