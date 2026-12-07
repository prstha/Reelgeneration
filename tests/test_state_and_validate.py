import copy
import datetime as dt
import json
from pathlib import Path

from reelgen import config, state
from reelgen.validate import validate_script, word_count

FIXTURE = Path(__file__).resolve().parent.parent / "reelgen" / "fixtures" / "sample_script.json"


def sample():
    return json.loads(FIXTURE.read_text())


def test_pillar_rotation_matches_spec_example():
    # CLAUDE.md example: 2026-12-06 -> Cognitive Biases (day 340 % 5 == 0)
    assert state.pillar_for(dt.date(2026, 12, 6)) == config.PILLARS[0]
    assert state.pillar_for(dt.date(2026, 12, 7)) == config.PILLARS[1]
    assert state.pillar_for(dt.date(2026, 12, 10)) == config.PILLARS[4]


def test_style_prompt_assembly():
    p = config.build_image_prompt("a red door")
    assert p.startswith(config.STYLE_PREFIX + " a red door, ")
    assert p.endswith(config.STYLE_SUFFIX)


def test_sample_script_passes_gate():
    s = sample()
    rep = validate_script(s, "Hidden History & Micro-Stories")
    assert rep.ok, rep.as_feedback()
    total = sum(word_count(x["narration"]) for x in s["scenes"])
    assert 75 <= total <= 95


def test_low_hook_score_fails():
    s = sample()
    s["hook_score"] = 6
    assert not validate_script(s, s["pillar"]).ok


def test_lowercase_ost_and_wrong_pillar_fail():
    s = sample()
    s["scenes"][2]["on_screen_text"] = "ancient before birth"
    rep = validate_script(s, "Money & Asymmetric Systems")
    assert any("UPPERCASE" in e for e in rep.errors)
    assert any("pillar" in e for e in rep.errors)


def test_word_total_out_of_range_fails():
    s = sample()
    s["scenes"][3]["narration"] = " ".join(["word"] * 40)
    assert any("total narration" in e for e in validate_script(s, s["pillar"]).errors)


def test_repeat_title_and_hook_fail():
    s = sample()
    recent = [{"date": "2026-11-20", "title": "cleopatra and the iphone",
               "hook": "Cleopatra lived closer to iPhones than the pyramids."}]
    errs = validate_script(s, s["pillar"], recent).errors
    assert any("title" in e for e in errs)
    assert any("hook is too close" in e for e in errs)


def test_weekly_feedback_only_on_sunday(tmp_path):
    data = {"episodes": [
        {"date": "2026-12-08", "title": "A", "hook": "a", "views_48h": 100, "hold_3s_pct": 40},
        {"date": "2026-12-10", "title": "B", "hook": "b", "views_48h": 900, "hold_3s_pct": 70},
        {"date": "2026-12-11", "title": "C", "hook": "c", "views_48h": None, "hold_3s_pct": None},
    ], "winning_patterns": []}
    assert state.weekly_feedback(data, dt.date(2026, 12, 12)) is None  # Saturday
    fb = state.weekly_feedback(data, dt.date(2026, 12, 13))  # Sunday
    assert [e["title"] for e in fb] == ["B", "A"]


def test_append_and_roundtrip(tmp_path):
    p = tmp_path / "log.json"
    data = state.load_log(p)
    s = sample()
    state.append_episode(data, dt.date(2026, 12, 7), s)
    state.save_log(data, p)
    again = state.load_log(p)
    ep = again["episodes"][0]
    assert ep["hook"] == s["loop_hook"] and ep["seed"] == s["seed"]
    assert ep["views_48h"] is None and state.already_ran(again, dt.date(2026, 12, 7))
