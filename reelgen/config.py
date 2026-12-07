"""Hard-coded constants from CLAUDE.md. Change the spec first, then this file."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONTS_DIR = ASSETS / "fonts"
AUDIO_ASSETS_DIR = ASSETS / "audio"
TOPICS_LOG = ROOT / "topics_log.json"
OUTPUT_DIR = Path(os.environ.get("REEL_OUTPUT_DIR", ROOT / "output"))

CHANNEL_PROMISE = (
    "Hidden systems and untold mechanics behind human behavior, money, history, and modern tech."
)

# day_of_year % 5
PILLARS = [
    "Cognitive Biases & Dark Psychology",
    "Hidden History & Micro-Stories",
    "Money & Asymmetric Systems",
    "Future Tech & AI Mechanics",
    "Practical Mental Models",
]

# --- Section 5: style bible -------------------------------------------------
STYLE_PREFIX = (
    "Editorial neo-noir digital illustration, deep obsidian shadows, electric cyan and "
    "warm amber rim lighting, subtle 35mm film grain,"
)
STYLE_SUFFIX = (
    "9:16 vertical composition, main subject framed in upper-middle third, clean dark "
    "uncluttered negative space in lower third for white typography, sharp focus, no text, "
    "no watermarks, no borders"
)


def build_image_prompt(subject_prompt: str) -> str:
    return f"{STYLE_PREFIX} {subject_prompt}, {STYLE_SUFFIX}"


# --- Section 4: script rules ------------------------------------------------
WORDS_TOTAL = (75, 95)
WORDS_PER_SENTENCE = (7, 11)
HOOK_WORDS = (5, 8)
SCENES = (5, 7)
OST_WORDS = (3, 5)
HOOK_SCORE_MIN = 8
RECENT_WINDOW = 30

# --- Section 6: render ------------------------------------------------------
WIDTH, HEIGHT = 1080, 1920
FPS = 30
ZOOM_SRC_W, ZOOM_SRC_H = 2160, 3840
ZOOM_MAX = 1.10
TTS_SPEED = 1.08
# CLAUDE.md lists `silenceremove=...:stop_periods=-1:stop_threshold=-40dB`, but
# stop_periods=-1 also deletes every pause *inside* the narration: measured on Kokoro,
# 84 words collapse to ~23s and sound rushed, so no 75-95 word script can reach 30s.
# We keep the intent (zero dead air at every cut) by trimming only the leading and
# trailing silence of each scene clip. Set REEL_SILENCE_MODE=spec for the literal filter.
_SPEC_SILENCE = (
    "silenceremove=start_periods=1:start_threshold=-40dB:"
    "stop_periods=-1:stop_threshold=-40dB"
)
_EDGE_SILENCE = (
    "silenceremove=start_periods=1:start_threshold=-40dB,areverse,"
    "silenceremove=start_periods=1:start_threshold=-40dB,areverse"
)
SILENCE_FILTER = _SPEC_SILENCE if os.environ.get("REEL_SILENCE_MODE") == "spec" else _EDGE_SILENCE
MUSIC_DB = -18
LOUDNORM = "loudnorm=I=-14:TP=-1.5:LRA=11"
AUDIO_BITRATE = "192k"
AUDIO_RATE = 48000
TARGET_DURATION = (29.0, 36.0)  # QA bounds for the rendered reel (spec: 30-35s)

# --- Captions (.ass) --------------------------------------------------------
CAPTION_FONT = "Montserrat ExtraBold"
CAPTION_FONTSIZE = 82
CAPTION_PRIMARY = "&H00FFFFFF"
CAPTION_HIGHLIGHT = "&H0038B6FF"
CAPTION_OUTLINE = 6
CAPTION_SHADOW = 3
CAPTION_ALIGNMENT = 2
CAPTION_MARGIN_V = 520
CAPTION_WORDS_PER_GROUP = (2, 3)

# --- Providers --------------------------------------------------------------
CLAUDE_MODEL = os.environ.get("REEL_CLAUDE_MODEL", "claude-opus-5-5")
CLAUDE_EFFORT = os.environ.get("REEL_CLAUDE_EFFORT", "medium")
# FLUX.2 [klein] 4B: portrait sizes, seed and reference images (Scene 1 -> scenes 2+);
# ~320 neurons per 1088x1920 image, so ~7 images/day fits the free 10,000 neurons/day.
CF_IMAGE_MODEL = os.environ.get("REEL_CF_IMAGE_MODEL", "@cf/black-forest-labs/flux-2-klein-4b")
KOKORO_VOICE = os.environ.get("REEL_KOKORO_VOICE", "am_michael")
WHISPER_MODEL = os.environ.get("REEL_WHISPER_MODEL", "base.en")
