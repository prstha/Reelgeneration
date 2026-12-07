"""Phase 2 (day 8+): auto-publish to Instagram Reels and YouTube Shorts.

Not built yet on purpose. CLAUDE.md says to switch this on only after 7 consecutive
reels pass review without edits. When that happens, implement:
  - Instagram Graph API: POST /{ig-user-id}/media (media_type=REELS, video_url, caption),
    poll status_code, then POST /{ig-user-id}/media_publish. Needs a public video URL.
  - YouTube Data API v3: videos.insert (snippet + status.publishAt for 19:00 NPT).
"""
from __future__ import annotations

import logging
import os

log = logging.getLogger(__name__)


def enabled() -> bool:
    return os.environ.get("AUTO_PUBLISH", "0") == "1"


def publish(video_path, caption: str, hashtags: list[str]) -> None:
    if not enabled():
        log.info("auto-publish is off (Phase 1 staging mode)")
        return
    raise NotImplementedError("Phase 2 auto-publish is not implemented yet; see reelgen/publish.py")
