"""Daily orchestrator: plan -> script -> voice -> images -> captions -> render -> stage -> log.

Usage:
  python -m reelgen.main                       # the real daily run
  python -m reelgen.main --dry-run --no-upload # canned script + gradient frames, no API calls
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import shutil
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

from . import captions, config, images, publish, render, state, tts
from .validate import word_count

log = logging.getLogger("reelgen")

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sample_script.json"
NPT = ZoneInfo("Asia/Kathmandu")
MAX_LENGTH_REWRITES = 1


def _parse(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--date", type=dt.date.fromisoformat, default=None, help="episode date (default: today in NPT)")
    p.add_argument("--dry-run", action="store_true", help="canned script + gradient frames; no Claude/Cloudflare calls")
    p.add_argument("--no-upload", action="store_true", help="skip Google Drive staging")
    p.add_argument("--no-log", action="store_true", help="do not append to topics_log.json")
    p.add_argument("--force", action="store_true", help="render even if this date is already logged")
    p.add_argument("--tts", choices=["kokoro", "espeak"], default="kokoro")
    p.add_argument("--no-whisper", action="store_true", help="proportional caption timing instead of Whisper")
    return p.parse_args(argv)


def _caption_text(script: dict) -> str:
    return f"{script['post_caption']}\n\n{' '.join(script['hashtags'])}\n"


def run(argv=None) -> int:
    args = _parse(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    date = args.date or dt.datetime.now(NPT).date()
    data = state.load_log()
    if state.already_ran(data, date) and not args.force:
        log.info("%s is already in topics_log.json; nothing to do (use --force to re-render)", date)
        return 0

    pillar = state.pillar_for(date)
    recent = state.recent_episodes(data)
    feedback = state.weekly_feedback(data, date)
    log.info("date %s | pillar %s | %d recent episodes | sunday feedback: %s",
             date, pillar, len(recent), bool(feedback))

    workdir = config.OUTPUT_DIR / date.isoformat()
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True)

    # 1. Script, then voice, with one rewrite if the spoken length misses the window.
    note = None
    for attempt in range(MAX_LENGTH_REWRITES + 1):
        if args.dry_run:
            script = json.loads(FIXTURE.read_text())
            script["pillar"] = pillar
        else:
            from .script_writer import write_script
            script = write_script(date, pillar, recent, feedback, data.get("winning_patterns"), note)
        log.info("script: '%s' | hook: %s | %d words", script["title"], script["loop_hook"],
                 sum(word_count(s["narration"]) for s in script["scenes"]))
        clips = tts.narrate_scenes(script["scenes"], workdir, args.tts)
        total = sum(c.duration for c in clips)
        lo, hi = config.TARGET_DURATION
        log.info("narration length %.2fs (target %.0f-%.0fs)", total, lo, hi)
        if lo <= total <= hi or args.dry_run or attempt == MAX_LENGTH_REWRITES:
            break
        words = sum(word_count(s["narration"]) for s in script["scenes"])
        wps = words / total
        goal = 32.5
        note = (f"The last draft ran {total:.1f}s when spoken ({words} words). Aim for {goal:.0f}s: "
                f"about {round(goal * wps)} words total, still within 75-95 words.")
    (workdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False))

    # 2. Images (same seed for every scene; Scene 1 is the style reference).
    frames = images.scene_images(script["scenes"], script["seed"], workdir, offline=args.dry_run)

    # 3. Captions + on-screen text.
    ass = captions.write_captions(script["scenes"], clips, workdir / "captions.ass",
                                  use_whisper=not args.no_whisper)
    render.add_on_screen_text(ass, script["scenes"], [c.duration for c in clips])

    # 4. Render + QA.
    final = config.OUTPUT_DIR / f"reel_{date.isoformat()}.mp4"
    render.assemble(frames, clips, ass, final, workdir)
    problems = render.qa_check(final)
    if problems:
        log.error("render QA failed: %s", "; ".join(problems))
        return 2
    caption_file = config.OUTPUT_DIR / f"reel_{date.isoformat()}_caption.txt"
    caption_file.write_text(_caption_text(script), encoding="utf-8")
    log.info("rendered %s (%.2fs)", final, sum(c.duration for c in clips))

    # 5. Stage (Phase 1) / publish (Phase 2, off by default).
    if not args.no_upload:
        from . import stage
        stage.upload([final, caption_file])
    publish.publish(final, script["post_caption"], script["hashtags"])

    # 6. Memory.
    if not (args.dry_run or args.no_log):
        state.append_episode(data, date, script)
        state.save_log(data)
        log.info("appended %s to topics_log.json", date)
    if script.get("qa_warnings"):
        log.info("script QA warnings: %s", "; ".join(script["qa_warnings"]))
    return 0


if __name__ == "__main__":
    sys.exit(run())
