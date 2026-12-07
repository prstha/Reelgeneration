"""Procedural sound design: a 0.0s whoosh + sub-drop hit and a dark ambient bed.

Everything is synthesized with numpy, so there is nothing to license or download.
Drop CC0 files at assets/audio/hit.wav or assets/audio/ambient.wav to override.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import soundfile as sf

from . import config

SR = config.AUDIO_RATE


def _envelope(n: int, attack: float, release: float) -> np.ndarray:
    a = max(1, int(attack * SR))
    r = max(1, int(release * SR))
    env = np.ones(n)
    env[:a] = np.linspace(0, 1, a)
    env[-r:] *= np.exp(-np.linspace(0, 6, r))
    return env


def _bandpass_sweep(noise: np.ndarray, f0: float, f1: float) -> np.ndarray:
    """Cheap time-varying one-pole low-pass minus a slower low-pass = moving band."""
    out = np.zeros_like(noise)
    lp_fast = lp_slow = 0.0
    freqs = np.geomspace(f0, f1, len(noise))
    for i, x in enumerate(noise):
        a_fast = 1 - np.exp(-2 * np.pi * freqs[i] * 1.6 / SR)
        a_slow = 1 - np.exp(-2 * np.pi * freqs[i] * 0.6 / SR)
        lp_fast += a_fast * (x - lp_fast)
        lp_slow += a_slow * (x - lp_slow)
        out[i] = lp_fast - lp_slow
    return out


def make_hit(path: Path, seed: int = 7) -> Path:
    override = config.AUDIO_ASSETS_DIR / "hit.wav"
    if override.exists():
        shutil.copy(override, path)
        return path
    rng = np.random.default_rng(seed)
    # whoosh: 0.55s of noise swept 400 Hz -> 5 kHz, fast attack, smooth tail
    n_w = int(0.55 * SR)
    whoosh = _bandpass_sweep(rng.standard_normal(n_w), 400, 5000)
    whoosh *= _envelope(n_w, 0.02, 0.35)
    whoosh /= np.abs(whoosh).max() + 1e-9
    # sub drop: sine gliding 140 Hz -> 32 Hz over 1.3s
    n_s = int(1.3 * SR)
    t = np.arange(n_s) / SR
    freq = 32 + (140 - 32) * np.exp(-t * 3.2)
    sub = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.exp(-t * 2.2)
    sub *= _envelope(n_s, 0.005, 0.4)
    out = np.zeros(n_s)
    out[:n_w] += 0.55 * whoosh
    out += 0.9 * sub
    out = np.tanh(out * 1.4) * 0.9
    sf.write(path, out.astype(np.float32), SR)
    return path


def make_ambient(path: Path, seconds: float, seed: int = 11) -> Path:
    override = config.AUDIO_ASSETS_DIR / "ambient.wav"
    if override.exists():
        shutil.copy(override, path)
        return path
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    t = np.arange(n) / SR
    bed = np.zeros(n)
    # A-minor-ish drone (A1, E2, A2, C3) with slow detune LFOs
    for f, amp in [(55.0, 0.5), (82.41, 0.3), (110.0, 0.22), (130.81, 0.12)]:
        lfo = 0.25 * np.sin(2 * np.pi * rng.uniform(0.03, 0.09) * t + rng.uniform(0, 6.28))
        bed += amp * np.sin(2 * np.pi * (f + lfo) * t)
        bed += amp * 0.5 * np.sin(2 * np.pi * (f * 1.003 + lfo) * t)  # chorus
    # dark air: heavily low-passed noise with a slow swell
    noise = rng.standard_normal(n)
    k = int(SR * 0.004)
    air = np.convolve(noise, np.ones(k) / k, mode="same")
    air *= 0.35 * (0.6 + 0.4 * np.sin(2 * np.pi * 0.05 * t))
    bed += air
    # slow tremolo + fades
    bed *= 0.8 + 0.2 * np.sin(2 * np.pi * 0.12 * t)
    fade = min(n // 4, int(1.5 * SR))
    bed[:fade] *= np.linspace(0, 1, fade)
    bed[-fade:] *= np.linspace(1, 0, fade)
    bed /= np.abs(bed).max() + 1e-9
    sf.write(path, (0.9 * bed).astype(np.float32), SR)
    return path
