"""Phase 1 staging: upload the reel + caption to a Google Drive folder for manual review.

Auth is an OAuth refresh token for your own Google account (service accounts have no
Drive storage quota on personal accounts). Scope is drive.file, so the app can only see
files and folders it created itself: it creates and reuses a folder named
GDRIVE_FOLDER_NAME (default "Reel Staging").
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

log = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/drive.file"]
FOLDER_MIME = "application/vnd.google-apps.folder"


def _service():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    missing = [k for k in ("GDRIVE_CLIENT_ID", "GDRIVE_CLIENT_SECRET", "GDRIVE_REFRESH_TOKEN")
               if not os.environ.get(k)]
    if missing:
        raise RuntimeError(f"missing Drive secrets: {', '.join(missing)}")
    creds = Credentials(
        None,
        refresh_token=os.environ["GDRIVE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["GDRIVE_CLIENT_ID"],
        client_secret=os.environ["GDRIVE_CLIENT_SECRET"],
        scopes=SCOPES,
    )
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _folder_id(svc) -> str:
    if os.environ.get("GDRIVE_FOLDER_ID"):
        return os.environ["GDRIVE_FOLDER_ID"]
    name = os.environ.get("GDRIVE_FOLDER_NAME", "Reel Staging")
    q = f"mimeType='{FOLDER_MIME}' and name='{name}' and trashed=false"
    found = svc.files().list(q=q, fields="files(id)", pageSize=1).execute().get("files", [])
    if found:
        return found[0]["id"]
    folder = svc.files().create(body={"name": name, "mimeType": FOLDER_MIME}, fields="id").execute()
    log.info("created Drive folder '%s'", name)
    return folder["id"]


def upload(files: list[Path]) -> list[str]:
    from googleapiclient.http import MediaFileUpload

    svc = _service()
    parent = _folder_id(svc)
    links = []
    for f in files:
        mime = "video/mp4" if f.suffix == ".mp4" else "text/plain"
        media = MediaFileUpload(str(f), mimetype=mime, resumable=f.suffix == ".mp4")
        meta = svc.files().create(body={"name": f.name, "parents": [parent]}, media_body=media,
                                  fields="id,webViewLink").execute()
        log.info("uploaded %s -> %s", f.name, meta.get("webViewLink"))
        links.append(meta.get("webViewLink", meta["id"]))
    return links
