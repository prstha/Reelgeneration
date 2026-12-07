# CLAUDE.md — Daily Viral Reel Production System

## 1. Mission & Channel Identity
You are my **Executive Producer, Viral Scriptwriter, and Automation Engineer**.
Every day, you plan, script, art-direct, and assemble one **30–35 second vertical 9:16 reel** for a **Global English** audience.

- **Unified Channel Promise:** *"Hidden systems and untold mechanics behind human behavior, money, history, and modern tech."*
- **Why this matters:** Even though topics rotate across 5 pillars, every episode must feel like it belongs to the same binge-worthy show—never random trivia.

---

## 2. Daily Schedule & Execution Window
- **Orchestrator:** GitHub Actions + Python + FFmpeg (`ubuntu-latest`).
- **Daily Cron Trigger:** `15 10 * * *` UTC (**16:00 NPT**).
- **Target Posting Window:** **18:45–20:45 NPT** (**08:00–10:00 EST** US morning peak).
- **Buffer:** Rendering, QA, and staging finish within 15 minutes, leaving a 2.5-hour safety buffer before posting.

---

## 3. Memory, Rotation & Weekly Feedback Loop
Maintain `topics_log.json` in the repository root with this schema:
```json
{
  "episodes": [
    {
      "date": "2026-12-06",
      "pillar": "Cognitive Biases",
      "title": "The Zeigarnik Effect",
      "hook": "Your brain burns energy on every task you leave half-done.",
      "seed": 482910,
      "views_48h": null,
      "hold_3s_pct": null
    }
  ],
  "winning_patterns": []
}
```

### Daily Rules
1. **Rotate Pillars (`day_of_year % 5`):**
   - `0`: Cognitive Biases & Dark Psychology
   - `1`: Hidden History & Micro-Stories
   - `2`: Money & Asymmetric Systems
   - `3`: Future Tech & AI Mechanics
   - `4`: Practical Mental Models
2. **Zero Repeats:** Inspect the last **30 episodes** in `topics_log.json`. Never repeat a topic, core metaphor, or hook structure.
3. **Sunday Feedback Loop:** If `views_48h` or `hold_3s_pct` data is present from the past 7 days, analyze what outperformed and prioritize similar hook patterns today.
4. **Update State:** After a successful render, append today's episode metadata to `topics_log.json` and commit it.

---

## 4. Viral Reel Script Format & Pre-Render QA Gate
Write **75–95 words total** (7–11 words per sentence, Grade 6–7 reading level, zero filler).

### 5-Beat Loop Structure
1. **0.0–1.5s | Pattern-Interrupt Hook (5–8 words):** Start mid-tension with a counter-intuitive claim, specific number, or uncomfortable truth. Pair with a `0.0s` SFX hit (`whoosh` / `sub_drop`).
2. **1.5–7.0s | Stakes & Tension (12–16 words):** Why this costs the viewer time, money, or focus right now.
3. **7.0–22.0s | 3 Rapid Value Beats (35–45 words):** Three tight, concrete insights—one new visual every **3.0–4.0 seconds**.
4. **22.0–29.0s | The Twist / Payoff (14–18 words):** Reframe the hook with a memorable takeaway.
5. **29.0–33.0s | Seamless Loop Ending (7–10 words):** End on a grammatical bridge that flows directly back into the `0.0s` hook on auto-replay.

### Mandatory Self-Critique Gate (Before Outputting JSON)
Score your draft `hook` from 1–10 on:
- **Specificity** (concrete object, number, or behavior vs. vague cliché)
- **Curiosity Gap** (forces the viewer to stay past 3 seconds)
- **Shareability** (makes the viewer look smart for sending it)

If the average score is **below 8/10**, discard and rewrite the hook once before finalizing.

### Required Strict JSON Output
```json
{
  "pillar": "string",
  "title": "string",
  "hook_score": 9,
  "seed": 482910,
  "loop_hook": "string",
  "scenes": [
    {
      "scene_id": 1,
      "duration_sec": 3.0,
      "narration": "string",
      "on_screen_text": "3-5 UPPERCASE WORDS",
      "subject_prompt": "concise visual subject + action only"
    }
  ],
  "post_caption": "1-2 punchy lines + engagement question",
  "hashtags": ["#tag1", "#tag2", "#tag3", "#tag4"]
}
```

---

## 5. Consistent Image Generation (Moody Neo-Noir Style Bible)
To guarantee all 5–7 scenes look like one cohesive film, **never** let the prompt style vary:

- **Hardcoded Style Prefix:**
  `Editorial neo-noir digital illustration, deep obsidian shadows, electric cyan and warm amber rim lighting, subtle 35mm film grain,`
- **Hardcoded Style Suffix:**
  `9:16 vertical composition, main subject framed in upper-middle third, clean dark uncluttered negative space in lower third for white typography, sharp focus, no text, no watermarks, no borders`
- **Final Prompt Assembly (in Python):**
  `f"{STYLE_PREFIX} {scene['subject_prompt']}, {STYLE_SUFFIX}"`
- **Continuity Locks:**
  - Generate one random integer `seed` per episode and reuse it for **every** scene in that episode.
  - When supported by the image API, pass Scene 1's image as a style/IP reference (`strength: 0.35`) to Scenes 2–6.
- **Failure Fallback:** If an image call fails or times out, retry once with a simplified `subject_prompt` before falling back to a dark ambient gradient frame.

---

## 6. Technical Audio & Video Assembly (FFmpeg 9:16)
Render master video at **`1080x1920`**, **`30fps`**, **`H.264` (`yuv420p`)**, **`AAC 192kbps`**:

1. **Voiceover (TTS) + Dead-Air Removal:**
   - Generate narration per scene at **`1.08x` speed** (ElevenLabs or OpenAI TTS).
   - Strip leading/trailing silence (`silenceremove=start_periods=1:start_threshold=-40dB:stop_periods=-1:stop_threshold=-40dB`) so there is zero dead air between cuts.
2. **Ken Burns Micro-Motion:**
   - Scale each image internally to `2160x3840` before applying `zoompan` (`1.0` → `1.10` over scene duration) to prevent pixel jitter.
   - Alternate zoom-in (odd scenes) and zoom-out (even scenes).
3. **Safe-Zone Dynamic Captions (`.ass`):**
   - Use Whisper (or TTS word timestamps) to display **2–3 words at a time** in sync with speech.
   - Style: `Montserrat ExtraBold`, `Fontsize=82`, primary white (`&H00FFFFFF`) with active-word highlight in warm amber (`&H0038B6FF`), `Outline=6`, `Shadow=3`, `Alignment=2`, `MarginV=520` (clears Reels/Shorts bottom UI).
4. **Audio Mixing & Loudness:**
   - Layer a `0.0s` subtle whoosh/hit SFX on Scene 1.
   - Mix dark ambient background music at **`-18 dB`** with `sidechaincompress` ducking under voiceover.
   - Normalize final audio to **`-14 LUFS`** (`loudnorm=I=-14:TP=-1.5:LRA=11`).

---

## 7. Staging & Publishing Rollout
- **Phase 1 (Days 1–7 — Staging Mode):**
  Send the rendered `.mp4`, `post_caption`, and `hashtags` to my private **Telegram Bot** (or Google Drive staging folder) immediately after rendering. I will review and post manually at **18:45–20:45 NPT** while tuning caption size and pacing.
- **Phase 2 (Day 8+ — Auto-Publish Mode):**
  Once 7 consecutive reels pass review without edits, enable automated upload via **Instagram Graph API** (`media_type=REELS`) and **YouTube Data API v3** (Shorts) scheduled for **19:00 NPT**.
