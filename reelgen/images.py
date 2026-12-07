"""Scene images from Cloudflare Workers AI (free daily allowance).

Default model: FLUX.2 [klein] 4B. It takes portrait sizes, a seed (reused for every
scene) and reference images, so Scene 1 is passed as the style reference for scenes 2+.
Failure path per CLAUDE.md: retry once with a simplified prompt, then a dark gradient.
"""
from __future__ import annotations

import base64
import io
import logging
import os
import re
import time
from pathlib import Path

import requests

from . import config, ffmpeg

log = logging.getLogger(__name__)

API = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}"
GEN_W, GEN_H = 1088, 1920  # multiples of 16; center-cropped to 1080x1920 afterwards
TIMEOUT = 120
USE_REFERENCE = os.environ.get("REEL_CF_USE_REFERENCE", "1") == "1"


class ImageError(RuntimeError):
    pass


def _credentials() -> tuple[str, str]:
    account = os.environ.get("CF_ACCOUNT_ID")
    token = os.environ.get("CF_API_TOKEN")
    if not account or not token:
        raise ImageError("CF_ACCOUNT_ID and CF_API_TOKEN must be set")
    return account, token


def _decode(resp: requests.Response) -> bytes:
    ctype = resp.headers.get("content-type", "")
    if ctype.startswith("image/"):
        return resp.content
    data = resp.json()
    if not data.get("success", True):
        raise ImageError(f"Workers AI error: {data.get('errors')}")
    result = data.get("result", data)
    image = result.get("image") if isinstance(result, dict) else None
    if not image:
        raise ImageError(f"no image in response: {str(data)[:300]}")
    return base64.b64decode(image)


def _reference_bytes(path: Path) -> bytes:
    """Downscale the reference to 512x912 so it costs few input tiles."""
    small = path.with_name(path.stem + "_ref.jpg")
    if not small.exists():
        ffmpeg.run(["-i", path, "-vf", "scale=512:912:force_original_aspect_ratio=increase,crop=512:912",
                    "-q:v", 3, small])
    return small.read_bytes()


def generate(prompt: str, seed: int, out: Path, reference: Path | None = None) -> Path:
    account, token = _credentials()
    model = config.CF_IMAGE_MODEL
    url = API.format(account=account, model=model)
    headers = {"Authorization": f"Bearer {token}"}
    if "flux-1-schnell" in model:  # legacy JSON model: prompt + steps only, square output
        resp = requests.post(url, headers=headers, json={"prompt": prompt, "steps": 8}, timeout=TIMEOUT)
    else:  # FLUX.2 models take multipart form data
        form = {"prompt": (None, prompt), "width": (None, str(GEN_W)), "height": (None, str(GEN_H)),
                "seed": (None, str(seed))}
        if reference is not None:
            form["input_image_0"] = ("reference.jpg", io.BytesIO(_reference_bytes(reference)), "image/jpeg")
        resp = requests.post(url, headers=headers, files=form, timeout=TIMEOUT)
    if resp.status_code >= 400:
        raise ImageError(f"HTTP {resp.status_code}: {resp.text[:300]}")
    raw = out.with_suffix(".src")
    raw.write_bytes(_decode(resp))
    _to_frame(raw, out)
    raw.unlink(missing_ok=True)
    return out


def _to_frame(src: Path, out: Path) -> None:
    """Cover-scale and center-crop any image to the 1080x1920 master frame."""
    ffmpeg.run(["-i", src, "-vf",
                f"scale={config.WIDTH}:{config.HEIGHT}:force_original_aspect_ratio=increase,"
                f"crop={config.WIDTH}:{config.HEIGHT},setsar=1", "-q:v", 2, out])


def simplify(subject_prompt: str) -> str:
    """First clause, max ~8 words: e.g. 'woolly mammoth walking across a frozen island'."""
    first = re.split(r"[,;:]| with | while | under ", subject_prompt, maxsplit=1)[0]
    return " ".join(first.split()[:8])


def gradient_frame(out: Path, index: int = 0) -> Path:
    """Dark obsidian frame with a soft cyan/amber glow in the upper-middle third."""
    r, g, b = (14, 120, 140) if index % 2 == 0 else (150, 85, 20)  # cyan / amber glow
    glow = "exp(-((X-W/2)*(X-W/2)+(Y-H*0.38)*(Y-H*0.38))/(2*330*330))"
    ffmpeg.run([
        "-f", "lavfi", "-i", f"color=c=black:s={config.WIDTH}x{config.HEIGHT}",
        "-vf", f"format=rgb24,geq=r='5+{r}*{glow}':g='7+{g}*{glow}':b='10+{b}*{glow}',"
               "noise=alls=8:allf=t",
        "-frames:v", 1, "-q:v", 2, out,
    ])
    return out


def scene_images(scenes: list[dict], seed: int, workdir: Path, offline: bool = False) -> list[Path]:
    paths: list[Path] = []
    reference: Path | None = None
    for i, s in enumerate(scenes):
        out = workdir / f"scene_{s['scene_id']:02d}.jpg"
        if offline:
            paths.append(gradient_frame(out, i))
            continue
        ref = reference if (USE_REFERENCE and i > 0) else None
        attempts = [config.build_image_prompt(s["subject_prompt"]),
                    config.build_image_prompt(simplify(s["subject_prompt"]))]
        done = False
        for n, prompt in enumerate(attempts, start=1):
            try:
                generate(prompt, seed, out, ref)
                done = True
                break
            except (ImageError, requests.RequestException, RuntimeError) as exc:
                log.warning("scene %s image attempt %d failed: %s", s["scene_id"], n, exc)
                time.sleep(2)
        if not done:
            log.warning("scene %s: using gradient fallback frame", s["scene_id"])
            gradient_frame(out, i)
        if i == 0 and done:
            reference = out
        paths.append(out)
    return paths
