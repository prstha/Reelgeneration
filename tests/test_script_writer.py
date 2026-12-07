import datetime as dt
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from reelgen import script_writer

FIXTURE = Path(__file__).resolve().parent.parent / "reelgen" / "fixtures" / "sample_script.json"


class FakeClient:
    """Mimics client.beta.messages.create and returns queued JSON payloads."""

    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.prompts = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.prompts.append(kwargs["messages"][0]["content"])
        assert kwargs["output_config"]["format"]["type"] == "json_schema"
        text = json.dumps(self.payloads.pop(0))
        return SimpleNamespace(stop_reason="end_turn",
                               content=[SimpleNamespace(type="text", text=text)])


def good():
    return json.loads(FIXTURE.read_text())


def test_retries_until_gate_passes():
    bad = good()
    bad["hook_score"] = 5
    client = FakeClient([bad, good()])
    out = script_writer.write_script(dt.date(2026, 12, 7), good()["pillar"], [], client=client)
    assert out["title"] == good()["title"]
    assert len(client.prompts) == 2
    assert "hook_score 5" in client.prompts[1]
    assert 100000 <= out["seed"] <= 999999


def test_gives_up_after_max_attempts():
    bad = good()
    bad["scenes"] = bad["scenes"][:3]
    client = FakeClient([bad] * script_writer.MAX_ATTEMPTS)
    with pytest.raises(RuntimeError, match="failed QA"):
        script_writer.write_script(dt.date(2026, 12, 7), good()["pillar"], [], client=client)
