"""One-time helper: get a Google Drive refresh token for the staging upload.

Run this on your own computer (it opens a browser for the Google sign-in):

    pip install google-auth-oauthlib
    python scripts/get_drive_token.py path/to/client_secret.json

It prints GDRIVE_CLIENT_ID, GDRIVE_CLIENT_SECRET and GDRIVE_REFRESH_TOKEN. Paste them into
GitHub: Settings > Secrets and variables > Actions > New repository secret.
Never commit the client_secret JSON or the printed values.
"""
import json
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/drive.file"]


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    path = sys.argv[1]
    flow = InstalledAppFlow.from_client_secrets_file(path, SCOPES)
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    info = json.load(open(path))
    client = info.get("installed") or info.get("web")
    print("\nAdd these as GitHub Actions secrets:\n")
    print(f"GDRIVE_CLIENT_ID={client['client_id']}")
    print(f"GDRIVE_CLIENT_SECRET={client['client_secret']}")
    print(f"GDRIVE_REFRESH_TOKEN={creds.refresh_token}")


if __name__ == "__main__":
    main()
