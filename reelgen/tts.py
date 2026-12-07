"""Narration: Kokoro-82M (open source) per scene, then dead-air removal.

Falls back to espeak-ng if Kokoro cannot load, so a render never dies on TTS.
"""
from __future__ import annotations

import logging
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import config, ffmpeg

log = logging.getLogger(__name__)

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

_pipeline = None


@dataclass
class Clip:
    path: Path
    duration: float
    engine: str


def _kokoro():
    global _pipeline
    if _pipeline is None:
        from kokoro import KPipeline  # heavy import, keep lazy
        _pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
    return _pipeline


def _synth_kokoro(text: str, raw: Path) -> None:
    import numpy as np
    import soundfile as sf

    chunks = [audio for _, _, audio in _kokoro()(text, voice=config.KOKORO_VOICE, speed=config.TTS_SPEED)]
    if not chunks:
        raise RuntimeError("Kokoro returned no audio")
    audio = np.concatenate([c.numpy() if hasattr(c, "numpy") else np.asarray(c) for c in chunks])
    sf.write(raw, audio, 24000)


def _synth_espeak(text: str, raw: Path) -> None:
    wpm = int(165 * config.TTS_SPEED)
    subprocess.run(["espeak-ng", "-v", "en-us", "-s", str(wpm), "-w", str(raw), text], check=True)


def synthesize(text: str, out: Path, engine: str = "kokoro") -> Clip:
    raw = out.with_suffix(".raw.wav")
    used = engine
    if engine == "kokoro":
        try:
            _synth_kokoro(text, raw)
        except Exception as exc:  # noqa: BLE001 - any failure falls back
            log.warning("Kokoro failed (%s); falling back to espeak-ng", exc)
            used = "espeak"
    if used == "espeak":
        _synth_espeak(text, raw)
    ffmpeg.run(["-i", raw, "-af", config.SILENCE_FILTER, "-ar", config.AUDIO_RATE, "-ac", 1, out])
    raw.unlink(missing_ok=True)
    return Clip(out, ffmpeg.duration(out), used)


def narrate_scenes(scenes: list[dict], workdir: Path, engine: str = "kokoro") -> list[Clip]:
    clips = []
    for s in scenes:
        clip = synthesize(s["narration"], workdir / f"vo_{s['scene_id']:02d}.wav", engine)
        log.info("scene %s voice %.2fs (%s)", s["scene_id"], clip.duration, clip.engine)
        clips.append(clip)
    return clips
