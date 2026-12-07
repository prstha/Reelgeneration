"""Write the daily script JSON with Claude, then run it through the QA gate."""
from __future__ import annotations

import datetime as dt
import json
import logging
import random

import anthropic

from . import config
from .validate import validate_script

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3

SCHEMA = {
    "type": "object",
    "properties": {
        "pillar": {"type": "string"},
        "title": {"type": "string"},
        "hook_score": {"type": "number"},
        "seed": {"type": "integer"},
        "loop_hook": {"type": "string"},
        "scenes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "scene_id": {"type": "integer"},
                    "duration_sec": {"type": "number"},
                    "narration": {"type": "string"},
                    "on_screen_text": {"type": "string"},
                    "subject_prompt": {"type": "string"},
                },
                "required": ["scene_id", "duration_sec", "narration", "on_screen_text", "subject_prompt"],
                "additionalProperties": False,
            },
        },
        "post_caption": {"type": "string"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["pillar", "title", "hook_score", "seed", "loop_hook", "scenes",
                 "post_caption", "hashtags"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = f"""You are the executive producer and viral scriptwriter for a daily 30-35 second vertical reel channel for a Global English audience.

Channel promise: "{config.CHANNEL_PROMISE}" Every episode must feel like part of the same binge-worthy show, never random trivia. Facts must be true and checkable; prefer a surprising mechanism over a surprising claim.

Write 75-95 narration words in total (aim for 88-95: the voice reads about 2.9 words per second and the reel must run 30-35 seconds), 7-11 words per sentence, Grade 6-7 reading level, zero filler. Use exactly 7 scenes, one beat each:
1. Pattern-interrupt hook (5-8 words). Start mid-tension with a counter-intuitive claim, a specific number, or an uncomfortable truth. Scene 1 narration is exactly the loop_hook.
2. Stakes and tension (12-16 words): why this costs the viewer time, money, or focus right now.
3-5. Three rapid value beats (35-45 words across the three scenes): tight, concrete insights.
6. The twist or payoff (14-18 words): reframe the hook with a memorable takeaway.
7. Seamless loop ending (7-10 words): end on an unfinished grammatical bridge, with no final punctuation, that flows straight back into the hook when the video auto-replays.

Per scene:
- duration_sec: your estimate of the spoken length at 2.9 words per second.
- on_screen_text: 3-5 UPPERCASE words.
- subject_prompt: a concise visual subject plus action only. No style words, no lighting, no camera terms, no text or lettering in the image. The style is added later.

Before answering, score your hook from 1-10 on specificity (a concrete object, number, or behavior instead of a vague cliche), curiosity gap (it forces the viewer to stay past 3 seconds), and shareability (it makes the viewer look smart for sending it). If the average is below 8, discard the hook and write a better one. Report the final average as hook_score.

post_caption: 1-2 punchy lines plus an engagement question. hashtags: 4-6 tags, each starting with #.
Return only the JSON object."""


def _user_prompt(date: dt.date, pillar: str, recent: list[dict], feedback: list[dict] | None,
                 winning_patterns: list) -> str:
    lines = [f"Date: {date.isoformat()}", f"Today's pillar (use this exact string): {pillar}", ""]
    if recent:
        lines.append("Episodes from the last 30 days. Do not repeat any topic, core metaphor, or hook structure:")
        for ep in recent:
            lines.append(f"- {ep.get('date')} | {ep.get('pillar')} | {ep.get('title')} | hook: {ep.get('hook')}")
        lines.append("")
    if feedback:
        lines.append("Sunday feedback loop. These recent episodes have performance data, best first. "
                     "Lean toward the hook patterns of the top performers:")
        for ep in feedback:
            lines.append(f"- {ep.get('title')} | hook: {ep.get('hook')} | views_48h: {ep.get('views_48h')} "
                         f"| hold_3s_pct: {ep.get('hold_3s_pct')}")
        lines.append("")
    if winning_patterns:
        lines.append("Known winning patterns: " + "; ".join(map(str, winning_patterns)))
        lines.append("")
    lines.append("Write today's episode.")
    return "\n".join(lines)


def _call_claude(client: anthropic.Anthropic, user_content: str) -> dict:
    response = client.beta.messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_content}],
        output_config={
            "effort": config.CLAUDE_EFFORT,
            "format": {"type": "json_schema", "schema": SCHEMA},
        },
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        details = getattr(response, "stop_details", None)
        raise RuntimeError(f"Claude declined the request: {details}")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("Claude hit max_tokens before finishing the script")
    text = next(b.text for b in response.content if b.type == "text")
    return json.loads(text)


def write_script(date: dt.date, pillar: str, recent: list[dict], feedback: list[dict] | None = None,
                 winning_patterns: list | None = None, extra_note: str | None = None,
                 client: anthropic.Anthropic | None = None) -> dict:
    """Return a script that passed the QA gate. Raises if every attempt fails."""
    client = client or anthropic.Anthropic()
    base = _user_prompt(date, pillar, recent, feedback, winning_patterns or [])
    if extra_note:
        base += f"\n\nProducer note: {extra_note}"

    prompt = base
    last_report = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        script = _call_claude(client, prompt)
        report = validate_script(script, pillar, recent)
        log.info("script attempt %d: %d errors, %d warnings", attempt, len(report.errors), len(report.warnings))
        if report.ok:
            script["seed"] = random.SystemRandom().randint(100000, 999999)
            script["qa_warnings"] = report.warnings
            return script
        last_report = report
        prompt = (
            f"{base}\n\nYour previous draft failed the QA gate. Fix every ERROR, and the WARNINGs too "
            f"where you can.\n{report.as_feedback()}\n\nPrevious draft:\n{json.dumps(script, indent=2)}"
        )
    raise RuntimeError(f"script failed QA after {MAX_ATTEMPTS} attempts:\n{last_report.as_feedback()}")
