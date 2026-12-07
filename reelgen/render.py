"""FFmpeg assembly: Ken Burns shots -> concat -> captions -> mixed, loudness-normalized audio."""
from __future__ import annotations

import logging
import math
from pathlib import Path

from . import config, ffmpeg, sfx

log = logging.getLogger(__name__)

SHOT_MAX = 4.0  # seconds; spec wants a new visual at least every 3.0-4.0s
# Vertical focus for sub-shots of one scene (0 = top, 1 = bottom of the pannable range).
FOCUS = [0.35, 0.6, 0.2]


def plan_shots(durations: list[float]) -> list[dict]:
    """Split scenes into shots of ~3-4s with frame counts that add up exactly to the audio."""
    shots = []
    t = 0.0
    for idx, d in enumerate(durations):
        scene_no = idx + 1
        n = max(1, math.ceil(d / SHOT_MAX - 1e-6))
        for k in range(n):
            start = t + d * k / n
            end = t + d * (k + 1) / n
            frames = round(end * config.FPS) - round(start * config.FPS)
            zoom_in = (scene_no % 2 == 1) ^ (k % 2 == 1)  # odd scenes zoom in; sub-shots alternate
            shots.append({"scene": scene_no, "index": k, "frames": max(1, frames),
                          "zoom_in": zoom_in, "focus": FOCUS[k % len(FOCUS)]})
        t += d
    return shots


def _zoompan_filter(frames: int, zoom_in: bool, focus: float) -> str:
    last = max(1, frames - 1)
    zmax = config.ZOOM_MAX
    z = f"1+{zmax - 1:.4f}*on/{last}" if zoom_in else f"{zmax:.4f}-{zmax - 1:.4f}*on/{last}"
    sw, sh = config.ZOOM_SRC_W, config.ZOOM_SRC_H
    return (
        f"scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},setsar=1,"
        f"zoompan=z='{z}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)*{focus}':"
        f"d={frames}:s={config.WIDTH}x{config.HEIGHT}:fps={config.FPS},"
        f"trim=end_frame={frames},format=yuv420p"
    )


def render_shot(image: Path, shot: dict, out: Path) -> Path:
    ffmpeg.run([
        "-i", image,
        "-vf", _zoompan_filter(shot["frames"], shot["zoom_in"], shot["focus"]),
        "-frames:v", shot["frames"], "-r", config.FPS,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", 16, "-pix_fmt", "yuv420p", "-an", out,
    ])
    return out


def concat_audio(clips: list[Path], out: Path) -> Path:
    listing = out.with_suffix(".txt")
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in clips))
    ffmpeg.run(["-f", "concat", "-safe", 0, "-i", listing, "-c", "copy", out])
    return out


def mix_audio(voice: Path, total: float, workdir: Path) -> Path:
    """Voice + 0.0s hit + ducked ambient bed, then two-pass loudnorm to -14 LUFS."""
    hit = sfx.make_hit(workdir / "hit.wav")
    bed = sfx.make_ambient(workdir / "ambient.wav", total + 1.0)
    premix = workdir / "premix.wav"
    graph = (
        # light voice compression lowers the crest factor so -14 LUFS fits under -1.5 dBTP
        "[0:a]aformat=sample_rates=48000:channel_layouts=mono,"
        "acompressor=threshold=-20dB:ratio=3:attack=5:release=120:makeup=4dB,asplit=2[vo][key];"
        f"[2:a]aformat=sample_rates=48000:channel_layouts=mono,volume={config.MUSIC_DB}dB[bed];"
        "[bed][key]sidechaincompress=threshold=0.03:ratio=8:attack=15:release=350:makeup=1[ducked];"
        "[1:a]aformat=sample_rates=48000:channel_layouts=mono,volume=-4dB[hit];"
        "[vo][ducked][hit]amix=inputs=3:duration=first:normalize=0[out]"
    )
    ffmpeg.run(["-i", voice, "-i", hit, "-i", bed, "-filter_complex", graph, "-map", "[out]",
                "-ar", config.AUDIO_RATE, "-t", f"{total:.3f}", premix])
    normed = workdir / "normed.wav"
    ffmpeg.run(["-i", premix, "-af", _loudnorm_second_pass(premix), "-ar", config.AUDIO_RATE, normed])
    # loudnorm lands within ~1 LU on short clips; trim the rest with plain gain, never
    # pushing true peak above the -1.5 dBTP ceiling.
    out = workdir / "mix.wav"
    gain = 0.0
    for _ in range(3):
        # 4x-oversampled limiter at -2.5 dBFS keeps true peak under -1.5 dBTP after the trim
        ffmpeg.run(["-i", normed, "-af",
                    f"volume={gain:.2f}dB,aresample=192000,"
                    "alimiter=limit=-2.5dB:attack=3:release=60:level=false,"
                    f"aresample={config.AUDIO_RATE}",
                    "-ac", 2, "-ar", config.AUDIO_RATE, out])
        m = _measure(out)
        if not m:
            break
        err = -14.0 - float(m["input_i"])
        log.info("loudness %.2f LUFS, TP %.1f dBTP (trim %+.2f dB)", float(m["input_i"]),
                 float(m["input_tp"]), gain)
        if abs(err) <= 0.3:
            break
        gain = max(-4.0, min(4.0, gain + err))
    return out


def _measure(path: Path) -> dict | None:
    import json
    import re
    import subprocess

    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
         f"{config.LOUDNORM}:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr)
    return json.loads(m.group(0)) if m else None


def _loudnorm_second_pass(path: Path) -> str:
    """Measure with loudnorm, then apply it linearly with the measured values."""
    s = _measure(path)
    if not s:
        log.warning("loudnorm measurement failed; using single pass")
        return config.LOUDNORM
    return (
        f"{config.LOUDNORM}:measured_I={s['input_i']}:measured_TP={s['input_tp']}:"
        f"measured_LRA={s['input_lra']}:measured_thresh={s['input_thresh']}:"
        f"offset={s['target_offset']}:linear=true"
    )


def _escape_filter_path(p: Path) -> str:
    return str(p.resolve()).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


def assemble(images: list[Path], clips, ass: Path, out: Path, workdir: Path) -> Path:
    durations = [c.duration for c in clips]
    total = sum(durations)
    shots = plan_shots(durations)
    log.info("rendering %d shots for %d scenes (%.2fs)", len(shots), len(images), total)

    shot_files = []
    for i, shot in enumerate(shots):
        f = workdir / f"shot_{i:02d}.mp4"
        render_shot(images[shot["scene"] - 1], shot, f)
        shot_files.append(f)
    listing = workdir / "shots.txt"
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in shot_files))

    voice = concat_audio([c.path for c in clips], workdir / "voice.wav")
    mix = mix_audio(voice, total, workdir)

    vf = f"ass='{_escape_filter_path(ass)}':fontsdir='{_escape_filter_path(config.FONTS_DIR)}'"
    ffmpeg.run([
        "-f", "concat", "-safe", 0, "-i", listing, "-i", mix,
        "-vf", vf, "-r", config.FPS,
        "-c:v", "libx264", "-preset", "medium", "-crf", 18, "-pix_fmt", "yuv420p",
        "-profile:v", "high", "-c:a", "aac", "-b:a", config.AUDIO_BITRATE, "-ar", config.AUDIO_RATE,
        "-map", "0:v:0", "-map", "1:a:0", "-t", f"{total:.3f}", "-movflags", "+faststart", out,
    ])
    return out


def qa_check(path: Path) -> list[str]:
    """Return a list of problems with the rendered master (empty = pass)."""
    info = ffmpeg.probe(path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    problems = []
    if (v["width"], v["height"]) != (config.WIDTH, config.HEIGHT):
        problems.append(f"resolution {v['width']}x{v['height']}")
    num, den = map(int, v["r_frame_rate"].split("/"))
    if abs(num / den - config.FPS) > 0.01:
        problems.append(f"fps {v['r_frame_rate']}")
    if v["codec_name"] != "h264" or v.get("pix_fmt") != "yuv420p":
        problems.append(f"video {v['codec_name']}/{v.get('pix_fmt')}")
    if a is None or a["codec_name"] != "aac":
        problems.append("audio is not AAC")
    elif int(a.get("bit_rate", 0)) and not 170_000 <= int(a["bit_rate"]) <= 200_000:
        problems.append(f"audio bitrate {a['bit_rate']}")
    dur = float(info["format"]["duration"])
    lo, hi = config.TARGET_DURATION
    if not (lo <= dur <= hi):
        problems.append(f"duration {dur:.2f}s outside {lo}-{hi}s")
    return problems


def scene_window_ass(scenes: list[dict], durations: list[float]) -> str:
    """Extra ASS events: each scene's on_screen_text near the top, clear of the app header."""
    from .captions import _ts
    lines, t = [], 0.0
    for s, d in zip(scenes, durations):
        text = s["on_screen_text"].replace("{", "(").replace("}", ")")
        lines.append(f"Dialogue: 1,{_ts(t)},{_ts(t + d)},OST,,0,0,0,,{{\\fad(120,80)}}{text}")
        t += d
    return "\n".join(lines) + "\n"


OST_STYLE = (
    f"Style: OST,{config.CAPTION_FONT},60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,"
    "100,100,2,0,1,5,2,8,90,90,300,1"
)


def add_on_screen_text(ass_path: Path, scenes: list[dict], durations: list[float]) -> None:
    text = ass_path.read_text(encoding="utf-8")
    text = text.replace("\n\n[Events]", f"\n{OST_STYLE}\n\n[Events]", 1)
    text += scene_window_ass(scenes, durations)
    ass_path.write_text(text, encoding="utf-8")


def frames_total(shots: list[dict]) -> int:
    return sum(s["frames"] for s in shots)


def expected_frames(total: float) -> int:
    return math.floor(total * config.FPS + 0.5)
