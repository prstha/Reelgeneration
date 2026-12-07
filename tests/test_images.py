import base64
import subprocess
from types import SimpleNamespace

from reelgen import config, ffmpeg, images


def _jpeg_bytes(tmp_path) -> bytes:
    p = tmp_path / "src.jpg"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=red:s=1088x1920", "-frames:v", "1", str(p)], check=True)
    return p.read_bytes()


def test_seed_style_and_reference_are_sent(tmp_path, monkeypatch):
    monkeypatch.setenv("CF_ACCOUNT_ID", "acct")
    monkeypatch.setenv("CF_API_TOKEN", "tok")
    img = base64.b64encode(_jpeg_bytes(tmp_path)).decode()
    calls = []

    def fake_post(url, headers=None, files=None, json=None, timeout=None):
        calls.append({"url": url, "files": files})
        return SimpleNamespace(status_code=200, headers={"content-type": "application/json"},
                               json=lambda: {"success": True, "result": {"image": img}}, text="")

    monkeypatch.setattr(images.requests, "post", fake_post)
    scenes = [{"scene_id": 1, "subject_prompt": "a red door"},
              {"scene_id": 2, "subject_prompt": "a blue key"}]
    paths = images.scene_images(scenes, 482910, tmp_path)
    assert len(calls) == 2
    assert calls[0]["files"]["seed"][1] == calls[1]["files"]["seed"][1] == "482910"
    assert calls[0]["files"]["prompt"][1] == config.build_image_prompt("a red door")
    assert "input_image_0" not in calls[0]["files"] and "input_image_0" in calls[1]["files"]
    v = ffmpeg.probe(paths[1])["streams"][0]
    assert (v["width"], v["height"]) == (1080, 1920)


def test_failure_retries_simplified_then_falls_back(tmp_path, monkeypatch):
    monkeypatch.setenv("CF_ACCOUNT_ID", "acct")
    monkeypatch.setenv("CF_API_TOKEN", "tok")
    monkeypatch.setattr(images.time, "sleep", lambda s: None)
    prompts = []

    def failing_post(url, headers=None, files=None, json=None, timeout=None):
        prompts.append(files["prompt"][1])
        return SimpleNamespace(status_code=500, text="boom", headers={})

    monkeypatch.setattr(images.requests, "post", failing_post)
    scenes = [{"scene_id": 1, "subject_prompt": "woolly mammoth walking across ice, under a cold moon"}]
    paths = images.scene_images(scenes, 1, tmp_path)
    assert len(prompts) == 2 and "under a cold moon" not in prompts[1]
    assert paths[0].exists()  # gradient fallback frame
