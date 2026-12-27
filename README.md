![Tamount-TTS Banner](./assets/banner.jpg)

# ⵣ Tamount-TTS

**An Open-Weights Text-to-Speech Model for Tarifit (Rifian Amazigh), 3-Script Input & Code-Switching**

**Tamount-TTS** is a Tarifit (Rifian Amazigh, ISO 639-3: `rif`) text-to-speech model fine-tuned from [`k2-fsa/OmniVoice`](https://github.com/k2-fsa/OmniVoice). It produces natural Rifian speech with zero-shot voice cloning, handles mixed-language code-switching, and ships with **`tamount_lang`** — a dedicated 3-script Amazigh text normalization engine so you can write Tarifit in **Amazigh Latin**, **Tifinagh (`ⵜⵉⴼⵉⵏⴰⵖ`)**, or **Arabic script (`أزول، ثاريفيت...`)** and hear it spoken naturally, alongside sentence-level streaming and long-form stitching.

**Why "Tamount"?** *Tamount* (`ⵜⴰⵎⵓⵏⵜ`) means **unity** and **togetherness** in Amazigh — uniting the Rifian voice across all three writing systems (Latin, Tifinagh, and Arabic) and bringing Tarifit into open-source speech AI. 🎙️ⵣ

## 🔗 Links

- 🎧 **Audio Demo Website:** https://ayoubly99x.github.io/Tamount-TTS/
- 🤗 **Model Weights (Hugging Face):** https://huggingface.co/noname19x/Tamount-TTS-rif
- 🚀 **Interactive Colab Studio (Zero-Tunnel):** [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Ayoubly99x/Tamount-TTS/blob/main/notebooks/Tamount_TTS_Gradio_Demo.ipynb) *(runs natively inside Colab with built-in Male & Female voices — no Gradio tunnels)*
- 💻 **GitHub Repository:** https://github.com/Ayoubly99x/Tamount-TTS

---

## ملخص بالعربية

**Tamount-TTS** هو نموذج مفتوح الأوزان لتحويل النص إلى كلام واستنساخ الأصوات (**Zero-Shot Voice Cloning**) باللهجة **الأمازيغية الريفية (`rif`)**، مُدرَّب على أساس نموذج **OmniVoice**.

اكتب له الأمازيغية الريفية **باللاتينية** أو **بتيفيناغ (`ⵜⵉⴼⵉⵏⴰⵖ`)** أو حتى **بالحروف العربية** — ومعها الأرقام والساعات والاختصارات والنصوص المختلطة — ليتولّى محرّك **`tamount_lang`** المرفق تحويلها تلقائياً ونطقها بلكنة ريفية طبيعية بأي عينة صوتية مرجعية (3–10 ثوانٍ).

---

## ✨ Features

- 🎯 **Tarifit-first (`rif`)** — fine-tuned specifically on Rifian Amazigh (using `language=None` to preserve the authentic Rifian accent instead of drifting toward `zgh`).
- ✍️ **3-Script Input (`tamount_lang`)** — write Tarifit in **Latin**, **Tifinagh (`ⵜⵉⴼⵉⵏⴰⵖ`)**, or **Arabic script (`أزول، ثاريفيت...`)** with automatic phonetic canonicalization.
- 🔀 **Code-Switching** — handles mixed Rifian + Arabic/Darija + English/French text automatically or with explicit tags (`[rif]...[/rif] [en]...[/en]`).
- 🧬 **Zero-Shot Voice Cloning** — clone any voice from a clean 3–10 second reference clip and its transcript (no personal real-speaker clips are shipped in this repository).
- 🔢 **Robust Normalization** — verbalizes numbers, years, dates, and times into Rifian words, expands technical abbreviations (`PDF`, `USB`, `API`, `AI`), and supports custom `user_lexicon.json` overrides.
- ⚡ **Long-Form Chunking & Streaming** — long text is split cleanly into sentences (`tools/tts_longform.py`) and yielded chunk-by-chunk (`stream()`) or stitched click-free (`synthesize_long()`).

---

## ✍️ 3-Script & Normalization Showcase (`tamount_lang`)

| Input Type | What You Write | Automatic `tamount_lang` Output |
|---|---|---|
| **Amazigh Latin** | `Ṣṣbeḥ zic, qber ad d-tali tfuct, ṛuḥeɣ ɣa ssuq.` | `Ṣṣbeḥ zic, qber ad d-tali tfuct, ṛuḥeɣ ɣa ssuq.` |
| **Arabic Script** | `أزول، ثاريفيت ذ ثوثلايث ن إيمازيغن ن شمال ن لمغريب.` | `azul, ṯarifit ḏ ṯuṯlayṯ n imaziɣn n cmal n lemeɣrib.` |
| **Tifinagh (`ⵜⵉⴼⵉⵏⴰⵖ`)** | `ⴰⵣⵓⵍ, ⵜⴰⵔⵉⴼⵉⵜ ⴷ ⵜⵓⵜⵍⴰⵢⵜ ⵏ ⵉⵎⴰⵣⵉⵖⵏ ⵏ ⵛⴰⵎⴰⵍ ⵏ ⵍⵎⵖⵔⵉⴱ.` | `azul, tarifit d tutlayt n imaziɣn n camal n lmɣrib.` |
| **Numbers & Time** | `Ɣer-i 5 n yidlisen d 536 n tesniwin, u ad d-yas ɣer 3:30.` | `Ɣer-i xemsa n yidlisen d xemsmya u setta u tlatin n tesniwin, u ad d-yas ɣer tlata u neṣṣ.` |
| **Abbreviations** | `Azen-iyi afaylu n PDF di USB bac ad nseqdec API n AI.` | `Azen-iyi afaylu n pi di ef di yu es bi bac ad nseqdec ey pi ay n ay ay.` |
| **Code-Switching** | `[rif]Azul, ad nebdu[/rif] [en]the meeting at 3:30[/en] [rif]s lferḥ.[/rif]` | `Azul, ad nebdu the meeting at three thirty s lferḥ.` |

---

## 📦 Installation

```bash
# 1) PyTorch matching your CUDA (see https://pytorch.org)
pip install torch torchaudio

# 2) Pinned OmniVoice backbone + dependencies
pip install "omnivoice @ git+https://github.com/k2-fsa/OmniVoice.git@e3c7218c3b4ed7271d712a47f88085bda802bada" \
            "transformers==5.24.0" "accelerate==1.13.0" "soundfile" "huggingface_hub"

# 3) Clone this repository
git clone https://github.com/Ayoubly99x/Tamount-TTS.git
cd Tamount-TTS
```

---

## 🚀 Usage

```python
from tamount_tts import TamountTTS

tts = TamountTTS.from_pretrained("noname19x/Tamount-TTS-rif")

ref_audio = "my_reference.wav"  # Clean 3–10s clip
ref_text = "Mliḥ tiwecca ɣari lxedmet zic u zemmaɣ ca ɣejdsa"

# 1) Tarifit Latin
tts.synthesize(
    "Ṣṣbeḥ zic, qber ad d-tali tfuct, ṛuḥeɣ ɣa ssuq ameqqṛan.",
    ref_audio=ref_audio, ref_text=ref_text, output="out_latin.wav",
)

# 2) Arabic-script Tarifit or Tifinagh — auto-converted via tamount_lang!
tts.synthesize("أزول، ثاريفيت ذ ثوثلايث ن إيمازيغن ن شمال ن لمغريب.", ref_audio=ref_audio, ref_text=ref_text, output="out_ar.wav")
tts.synthesize("ⴰⵣⵓⵍ, ⵜⴰⵔⵉⴼⵉⵜ ⴷ ⵜⵓⵜⵍⴰⵢⵜ ⵏ ⵉⵎⴰⵣⵉⵖⵏ ⵏ ⵛⴰⵎⴰⵍ ⵏ ⵍⵎⵖⵔⵉⴱ.", ref_audio=ref_audio, ref_text=ref_text, output="out_tif.wav")

# 3) Long-form synthesis & streaming
for sr, chunk in tts.stream(long_paragraph, ref_audio=ref_audio, ref_text=ref_text):
    ...
tts.synthesize_long(long_paragraph, "story_rif.wav", ref_audio=ref_audio, ref_text=ref_text)
```

### CLI

```bash
python speak_local.py \
  --model-dir noname19x/Tamount-TTS-rif \
  --device auto --lang rif \
  --ref my_reference.wav \
  --text "أزول، ثاريفيت ذ ثوثلايث ن إيمازيغن ن شمال ن لمغريب." \
  --output out_rif.wav
```

---

## 🏗️ Model

- **Base model:** [`k2-fsa/OmniVoice`](https://github.com/k2-fsa/OmniVoice) (Qwen3-0.6B backbone + Higgs audio tokenizer, commit `e3c7218c3b4e`)
- **Model weights:** Hosted on Hugging Face at [noname19x/Tamount-TTS-rif](https://huggingface.co/noname19x/Tamount-TTS-rif) (`pilot01` · step `500`, LoRA merged, 24 kHz mono)
- **Language control:** `language=None` (preserves authentic Rifian accent)
- **Demo voices:** Synthetic (non-real) male and female voices only; no real-person reference audio is distributed.

---

## ⚠️ Responsible Use

Voice cloning is provided for beneficial use cases — Amazigh language preservation, accessibility, education, voice assistants, and creative content. Do **not** use it to impersonate real people, produce deceptive or misleading audio, or harm, harass, or defraud anyone. Always obtain explicit consent before cloning a real person's voice, and disclose synthetic audio where appropriate.

---

## 📜 License & Citation

- **Code & utilities (`tamount_tts.py`, `tamount_lang/`, `tools/`, `speak_local.py`, `docs/`):** Apache-2.0.
- **Pre-trained / merged model weights on Hugging Face:** CC-BY-NC-4.0 (per upstream `k2-fsa/OmniVoice` weights license) + Boson Higgs Audio 2 Community License for `audio_tokenizer/`.

```bibtex
@software{tamount_tts_2026,
  author = {Ayoubly99x},
  title  = {Tamount-TTS: Open-Weights Tarifit (Rifian Amazigh) Text-to-Speech & 3-Script Engine},
  year   = {2026},
  url    = {https://github.com/Ayoubly99x/Tamount-TTS},
  note   = {Fine-tuned from k2-fsa/OmniVoice — Weights on https://huggingface.co/noname19x/Tamount-TTS-rif}
}
```
