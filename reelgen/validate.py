"""Pre-render QA gate for the script JSON (CLAUDE.md section 4).

Hard failures make the script writer re-ask Claude. Soft warnings are passed along in
the re-ask but do not by themselves block a render.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import config

# Beat word ranges when the script uses the canonical 7-scene layout:
# 1 hook | 2 stakes | 3-5 value beats (35-45 combined) | 6 twist | 7 loop ending
BEATS_7 = {
    "hook": ([0], (5, 8)),
    "stakes": ([1], (12, 16)),
    "value": ([2, 3, 4], (35, 45)),
    "twist": ([5], (14, 18)),
    "loop": ([6], (7, 10)),
}
BEAT_TOLERANCE = 2  # LLM word counts drift; beyond this a beat is a hard failure

_WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9'’\-%$.,]*")


def words(text: str) -> list[str]:
    return _WORD_RE.findall(text or "")


def word_count(text: str) -> int:
    return len(words(text))


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    return [p for p in parts if p]


def _norm_tokens(text: str) -> set[str]:
    return {w.lower().strip(".,!?'’\"") for w in words(text)}


def jaccard(a: str, b: str) -> float:
    sa, sb = _norm_tokens(a), _norm_tokens(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def as_feedback(self) -> str:
        lines = [f"- ERROR: {e}" for e in self.errors] + [f"- WARNING: {w}" for w in self.warnings]
        return "\n".join(lines)


REQUIRED_KEYS = ["pillar", "title", "hook_score", "seed", "loop_hook", "scenes",
                 "post_caption", "hashtags"]
SCENE_KEYS = ["scene_id", "duration_sec", "narration", "on_screen_text", "subject_prompt"]


def validate_script(script: dict, pillar: str, recent: list[dict] | None = None) -> Report:
    r = Report()
    recent = recent or []

    for k in REQUIRED_KEYS:
        if k not in script:
            r.errors.append(f"missing key '{k}'")
    if r.errors:
        return r

    if script["pillar"] != pillar:
        r.errors.append(f"pillar must be exactly '{pillar}' (got '{script['pillar']}')")

    try:
        score = float(script["hook_score"])
    except (TypeError, ValueError):
        score = 0
    if score < config.HOOK_SCORE_MIN:
        r.errors.append(f"hook_score {script['hook_score']} is below {config.HOOK_SCORE_MIN}; rewrite the hook")

    scenes = script["scenes"]
    lo, hi = config.SCENES
    structural = []
    if not (lo <= len(scenes) <= hi):
        structural.append(f"need {lo}-{hi} scenes, got {len(scenes)}")
    for i, s in enumerate(scenes):
        missing = [k for k in SCENE_KEYS if k not in s]
        if missing:
            structural.append(f"scene {i + 1} missing {missing}")
    if structural:
        r.errors.extend(structural)
        return r

    # Hook
    hook = script["loop_hook"].strip()
    hw = word_count(hook)
    if not (config.HOOK_WORDS[0] <= hw <= config.HOOK_WORDS[1]):
        r.errors.append(f"loop_hook has {hw} words; needs {config.HOOK_WORDS[0]}-{config.HOOK_WORDS[1]}")
    first = scenes[0]["narration"].strip()
    if _norm_tokens(hook) != _norm_tokens(first):
        r.errors.append("scene 1 narration must be exactly the loop_hook")

    # Totals
    total = sum(word_count(s["narration"]) for s in scenes)
    if not (config.WORDS_TOTAL[0] <= total <= config.WORDS_TOTAL[1]):
        r.errors.append(f"total narration is {total} words; needs {config.WORDS_TOTAL[0]}-{config.WORDS_TOTAL[1]}")

    # Beats (canonical 7-scene layout)
    if len(scenes) == 7:
        for name, (idxs, (blo, bhi)) in BEATS_7.items():
            n = sum(word_count(scenes[i]["narration"]) for i in idxs)
            if n < blo - BEAT_TOLERANCE or n > bhi + BEAT_TOLERANCE:
                r.errors.append(f"{name} beat is {n} words; needs {blo}-{bhi}")
            elif not (blo <= n <= bhi):
                r.warnings.append(f"{name} beat is {n} words; target {blo}-{bhi}")
    else:
        r.warnings.append("use exactly 7 scenes (hook, stakes, 3 value beats, twist, loop ending)")

    # Sentence length (hook and loop ending have their own ranges)
    for i, s in enumerate(scenes[1:-1], start=2):
        for sent in sentences(s["narration"]):
            n = word_count(sent)
            if not (config.WORDS_PER_SENTENCE[0] <= n <= config.WORDS_PER_SENTENCE[1]):
                r.warnings.append(f"scene {i} sentence has {n} words (target 7-11): '{sent}'")

    # Loop ending must bridge back into the hook: no terminal full stop
    last = scenes[-1]["narration"].strip()
    if last.endswith((".", "!", "?")):
        r.warnings.append("loop ending should end mid-thought (no final punctuation) so it flows into the hook")

    # On-screen text
    for i, s in enumerate(scenes, start=1):
        ost = s["on_screen_text"].strip()
        n = word_count(ost)
        if ost != ost.upper():
            r.errors.append(f"scene {i} on_screen_text must be UPPERCASE")
        if not (config.OST_WORDS[0] <= n <= config.OST_WORDS[1]):
            r.errors.append(f"scene {i} on_screen_text has {n} words; needs {config.OST_WORDS[0]}-{config.OST_WORDS[1]}")
        if not s["subject_prompt"].strip():
            r.errors.append(f"scene {i} subject_prompt is empty")

    # Hashtags
    tags = script["hashtags"]
    if not (isinstance(tags, list) and len(tags) >= 4 and all(str(t).startswith("#") for t in tags)):
        r.errors.append("hashtags must be a list of at least 4 strings starting with '#'")

    # Zero repeats against the last 30 episodes
    title = script["title"].strip().lower()
    for ep in recent:
        if ep.get("title", "").strip().lower() == title:
            r.errors.append(f"title '{script['title']}' was used on {ep.get('date')}")
        if ep.get("hook") and jaccard(ep["hook"], hook) >= 0.5:
            r.errors.append(f"hook is too close to the {ep.get('date')} hook: '{ep['hook']}'")

    return r
