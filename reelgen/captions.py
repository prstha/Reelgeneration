"""Safe-zone dynamic captions (.ass), 2-3 words at a time, active word in amber.

Timing comes from faster-whisper word timestamps on each scene's voice clip. The text
shown is always the script's own words (correct spelling); if Whisper hears a different
number of words, timings are spread over the clip by character length instead.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from . import config

log = logging.getLogger(__name__)

_model = None


@dataclass
class Word:
    text: str
    start: float
    end: float
    sentence_end: bool = False


def _whisper():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        _model = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")
    return _model


def script_words(narration: str) -> list[str]:
    return narration.split()


def proportional_timings(tokens: list[str], start: float, end: float) -> list[Word]:
    weights = [max(1, len(re.sub(r"\W", "", t))) + 1 for t in tokens]
    total = sum(weights)
    out, t = [], start
    for tok, w in zip(tokens, weights):
        d = (end - start) * w / total
        out.append(Word(tok, t, t + d))
        t += d
    return out


def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]", "", t.lower())


def _align(tokens: list[str], heard, offset: float, clip_duration: float) -> list[Word] | None:
    """Map Whisper word times onto script tokens with difflib; interpolate the gaps.

    Returns None when too little matches to trust (then proportional timing is used).
    """
    import difflib

    if not heard:
        return None
    a = [_norm(t) for t in tokens]
    b = [_norm(h.word) for h in heard]
    times: list[tuple[float, float] | None] = [None] * len(tokens)
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            h = heard[blk.b + k]
            times[blk.a + k] = (h.start, h.end)
    matched = sum(t is not None for t in times)
    if matched < max(2, int(0.6 * len(tokens))):
        log.info("whisper matched %d/%d words; using proportional timing", matched, len(tokens))
        return None
    # fill unmatched runs by spreading them between their matched neighbours
    i = 0
    while i < len(tokens):
        if times[i] is not None:
            i += 1
            continue
        j = i
        while j < len(tokens) and times[j] is None:
            j += 1
        lo = times[i - 1][1] if i > 0 else 0.0
        hi = times[j][0] if j < len(tokens) else clip_duration
        hi = max(hi, lo + 0.05 * (j - i))
        for k, w in enumerate(proportional_timings(tokens[i:j], lo, hi)):
            times[i + k] = (w.start, w.end)
        i = j
    return [Word(tok, offset + s, offset + e) for tok, (s, e) in zip(tokens, times)]


def align_scene(narration: str, audio: Path, offset: float, clip_duration: float,
                use_whisper: bool = True) -> list[Word]:
    tokens = script_words(narration)
    words: list[Word] | None = None
    if use_whisper:
        try:
            segs, _ = _whisper().transcribe(str(audio), word_timestamps=True, language="en")
            heard = [w for s in segs for w in (s.words or [])]
            words = _align(tokens, heard, offset, clip_duration)
        except Exception as exc:  # noqa: BLE001
            log.warning("whisper failed (%s); using proportional timing", exc)
    if words is None:
        words = proportional_timings(tokens, offset, offset + clip_duration)
    for w in words:
        w.sentence_end = w.text.endswith((".", "!", "?"))
    if words:
        words[-1].sentence_end = True  # never group across a scene cut
    return words


def group_words(words: list[Word], max_gap: float = 0.45) -> list[list[Word]]:
    """Split into runs at sentence ends / long pauses, then chunk runs into 2-3 words."""
    runs, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        if w.sentence_end or nxt is None or nxt.start - w.end > max_gap:
            runs.append(cur)
            cur = []
    groups = []
    lo, hi = config.CAPTION_WORDS_PER_GROUP
    for run in runs:
        n = len(run)
        if n <= hi:
            groups.append(run)
            continue
        sizes = []
        while n > 0:
            if n in (4,):
                sizes += [2, 2]
                n = 0
            elif n <= hi:
                sizes.append(n)
                n = 0
            else:
                sizes.append(hi)
                n -= hi
        i = 0
        for s in sizes:
            groups.append(run[i:i + s])
            i += s
    return groups


def _ts(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _clean(text: str) -> str:
    text = text.replace("{", "(").replace("}", ")")
    return re.sub(r"[.,;:]+$", "", text).upper()


def _ass_color_override(ass_color: str) -> str:
    # &H00BBGGRR (style) -> &HBBGGRR& (override tag)
    return "&H" + ass_color[-6:] + "&"


def build_ass(words: list[Word], total_duration: float) -> str:
    hl = _ass_color_override(config.CAPTION_HIGHLIGHT)
    base = _ass_color_override(config.CAPTION_PRIMARY)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {config.WIDTH}
PlayResY: {config.HEIGHT}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Reel,{config.CAPTION_FONT},{config.CAPTION_FONTSIZE},{config.CAPTION_PRIMARY},{config.CAPTION_HIGHLIGHT},&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,{config.CAPTION_OUTLINE},{config.CAPTION_SHADOW},{config.CAPTION_ALIGNMENT},80,80,{config.CAPTION_MARGIN_V},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    groups = group_words(words)
    for gi, g in enumerate(groups):
        g_end = groups[gi + 1][0].start if gi + 1 < len(groups) else min(total_duration, g[-1].end + 0.4)
        g_end = max(g_end, g[-1].end)
        for wi, w in enumerate(g):
            start = g[0].start if wi == 0 else w.start
            end = g[wi + 1].start if wi + 1 < len(g) else g_end
            if end <= start:
                continue
            parts = []
            for wj, x in enumerate(g):
                color = hl if wj == wi else base
                parts.append(f"{{\\c{color}}}{_clean(x.text)}")
            lines.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Reel,,0,0,0,,{' '.join(parts)}")
    return header + "\n".join(lines) + "\n"


def write_captions(scenes: list[dict], clips, out: Path, use_whisper: bool = True) -> Path:
    words: list[Word] = []
    offset = 0.0
    for s, clip in zip(scenes, clips):
        words += align_scene(s["narration"], clip.path, offset, clip.duration, use_whisper)
        offset += clip.duration
    out.write_text(build_ass(words, offset), encoding="utf-8")
    return out
