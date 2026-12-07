# Daily Viral Reel Production System

Every day at **16:00 NPT** (10:15 UTC), GitHub Actions writes, voices, illustrates and renders one 30–35 s vertical reel. It then drops the reel into a Google Drive folder for you to review and post at 18:45–20:45 NPT. The full creative and technical spec is in [`CLAUDE.md`](CLAUDE.md).

```
topics_log.json ─► Claude (script JSON + QA gate) ─► Kokoro TTS ─► length check
      ▲                                                     │
      │            Cloudflare FLUX.2 images ◄───────────────┘
      │                     │
      │   faster-whisper word timings ─► .ass captions
      │                     │
      └── commit ◄── Google Drive ◄── FFmpeg (Ken Burns, captions, SFX, ducked bed, -14 LUFS)
```

## What it costs

| Piece | Tool | Cost |
|---|---|---|
| Script | Claude API (`claude-opus-5-5`, effort `medium`) | Paid: roughly $3–6/month. Set the `REEL_CLAUDE_MODEL` variable to `claude-sonnet-5-5` to cut it. |
| Images | Cloudflare Workers AI `flux-2-klein-4b` | Free: about 2,300 of the 10,000 free neurons a day. |
| Voice | Kokoro-82M (open source, runs on CPU) | Free |
| Caption timing | faster-whisper `base.en` (open source) | Free |
| SFX and music | Synthesized with numpy (`reelgen/sfx.py`) | Free, nothing to license |
| Rendering | FFmpeg on GitHub Actions | Free; about 10 min a day, within the free minutes |
| Staging | Google Drive (your account) | Free; a reel is about 15 MB |

## One-time setup

Add these in **GitHub → Settings → Secrets and variables → Actions → New repository secret**.

1. **`ANTHROPIC_API_KEY`**: create a key at console.anthropic.com → API keys.
2. **`CF_ACCOUNT_ID`** and **`CF_API_TOKEN`**: in the Cloudflare dashboard (a free account is fine), copy your Account ID. Then go to *My Profile → API Tokens → Create Token → "Workers AI" template* and create a token with *Workers AI: Read* and *Edit*.
3. **Google Drive**: `GDRIVE_CLIENT_ID`, `GDRIVE_CLIENT_SECRET`, `GDRIVE_REFRESH_TOKEN`.
   1. In console.cloud.google.com, create a project and enable the **Google Drive API**.
   2. Under *OAuth consent screen*, choose External and add yourself as a test user. Then click **Publish app** ("In production"). Apps left in "Testing" get refresh tokens that expire after 7 days. The `drive.file` scope is non-sensitive, so publishing needs no Google review.
   3. Under *Credentials → Create credentials → OAuth client ID → Desktop app*, download the JSON.
   4. On your computer, run `pip install google-auth-oauthlib && python scripts/get_drive_token.py client_secret.json`, then paste the three printed values into the secrets.
   5. The first run creates a Drive folder named **Reel Staging** and reuses it after that. To change the name, set the repository variable `GDRIVE_FOLDER_NAME`.
4. Merge this branch into the default branch. GitHub only runs `schedule:` triggers from the default branch.
5. To try it now: *Actions → Daily reel → Run workflow*. Tick **dry run** first to test the render with no API calls.

## What a run does (`python -m reelgen.main`)

1. **Plan:** picks the pillar from `day_of_year % 5` and gives Claude the last 30 episodes to avoid. On Sundays it also gives the last 7 days' performance data (`views_48h`, `hold_3s_pct`). You fill those in by hand in `topics_log.json`.
2. **Script:** Claude returns the strict JSON from CLAUDE.md §4. `reelgen/validate.py` enforces word counts, the 7-scene beat layout, hook length, `hook_score ≥ 8`, UPPERCASE on-screen text and no repeats. Claude is re-asked with the exact failures, up to 3 tries.
3. **Voice:** Kokoro at 1.08× speed, one clip per scene, with leading and trailing silence trimmed. If the spoken total falls outside 29–36 s, Claude is asked once to lengthen or shorten.
4. **Images:** prompt = `STYLE_PREFIX + subject_prompt + STYLE_SUFFIX`, with one seed shared by all scenes, and Scene 1 sent as the reference image for scenes 2+. A failed image is retried once with a simpler prompt. If that also fails, a dark cyan/amber gradient frame is used.
5. **Captions:** faster-whisper word timings are aligned to the script's own words. Captions show 2–3 words at a time in Montserrat ExtraBold 82, with an amber active word and MarginV 520. Each scene's `on_screen_text` appears near the top.
6. **Render:**
   - Each image is upscaled to 2160x3840, then given zoompan 1.0→1.10. Odd scenes zoom in, even scenes zoom out, and a new shot starts at least every 4 s.
   - The output is 1080x1920 at 30 fps, H.264 yuv420p, AAC 192k.
   - Audio: a whoosh and sub-drop at 0.0 s, and an ambient bed at −18 dB ducked under the voice with `sidechaincompress`. Loudness is normalized to −14 LUFS (two-pass loudnorm plus a peak-safe trim).
7. **QA:** ffprobe checks resolution, fps, codecs and duration. Any failure fails the workflow, and GitHub emails you.
8. **Stage:** `reel_YYYY-MM-DD.mp4` and `reel_YYYY-MM-DD_caption.txt` are uploaded to Drive. The same files are also kept for 14 days as a workflow artifact.
9. **Memory:** the episode is appended to `topics_log.json` and committed.

A re-run on the same day does nothing unless you tick **force**.

## Where this differs from CLAUDE.md, and why

- **Silence removal:** the spec's filter has `stop_periods=-1`, which deletes every pause *inside* the speech. With that filter, 84 words collapsed to about 23 s and could never reach 30 s. The build instead trims only the leading and trailing silence of each scene clip, which keeps the "zero dead air at every cut" intent. Script length is then tuned for about 2.9 words/s. Set `REEL_SILENCE_MODE=spec` to get the literal filter.
- **TTS:** Kokoro (free, open source) instead of ElevenLabs or OpenAI. If Kokoro fails, espeak-ng is the fallback.
- **Style reference strength:** FLUX.2 takes Scene 1 as a reference image but has no `strength: 0.35` setting.
- **On-screen text:** the spec doesn't say where `on_screen_text` goes. It is drawn near the top of the frame (y≈300 px), clear of the app header and away from the bottom captions.

## Local run

```bash
python3.11 -m venv .venv && . .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu && pip install -r requirements.txt
sudo apt-get install ffmpeg espeak-ng
python -m pytest -q
python -m reelgen.main --dry-run --no-upload      # canned script + gradient frames, real voice/captions/render
python -m reelgen.main --no-upload --no-log       # real APIs, nothing staged or logged
```

Output goes to `output/` (git-ignored). Optional environment variables:

| Variable | Default | What it sets |
|---|---|---|
| `REEL_CLAUDE_MODEL` | `claude-opus-5-5` | Script model |
| `REEL_CLAUDE_EFFORT` | `medium` | Script model effort |
| `REEL_KOKORO_VOICE` | `am_michael` | TTS voice |
| `REEL_WHISPER_MODEL` | `base.en` | Caption timing model |
| `REEL_CF_IMAGE_MODEL` | `@cf/black-forest-labs/flux-2-klein-4b` | Image model |
| `REEL_CF_USE_REFERENCE` | `1` | Send Scene 1 as the reference image |
| `REEL_OUTPUT_DIR` | `output/` | Where renders are written |

## Phase 2: auto-publish (day 8+)

Once 7 reels in a row pass review without edits, implement `reelgen/publish.py` and set `AUTO_PUBLISH=1`. That module uses the Instagram Graph API (`media_type=REELS`) and YouTube Data API v3, scheduled for 19:00 NPT. It is a stub for now, by design.

## Layout

```
reelgen/   config · state · validate · script_writer · tts · images · captions · sfx · render · stage · publish · main
tests/     pytest suite (no network needed)
assets/fonts/Montserrat-ExtraBold.ttf   (SIL OFL 1.1, see OFL.txt)
scripts/get_drive_token.py
```
