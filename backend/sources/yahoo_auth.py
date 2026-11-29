"""One-time Yahoo OAuth2 setup for the Euless Dragons lineup app.

Run once from the backend directory before starting the server with SOURCE=yahoo:

    cd backend && python3 -m sources.yahoo_auth

This opens a browser window to Yahoo's OAuth page. After granting access, Yahoo
redirects to localhost and the code is captured automatically.
The token is saved to backend/private/oauth2.json and auto-refreshed on all future
API calls — you should not need to run this again unless you revoke the app's access.

Prerequisites:
    YAHOO_CLIENT_ID and YAHOO_CLIENT_SECRET must be set in backend/.env
    http://localhost:8080/callback must be listed as a Redirect URI in the Yahoo app.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
import webbrowser
from pathlib import Path

# Allow running as `python3 -m sources.yahoo_auth` from backend/
sys.path.insert(0, str(Path(__file__).parent.parent))

import requests
from dotenv import load_dotenv

load_dotenv()

TOKEN_FILE = Path(__file__).parent.parent / "private" / "oauth2.json"
LEAGUE_ID  = os.environ.get("YAHOO_LEAGUE_ID", "703668")

_AUTHORIZE_URL = "https://api.login.yahoo.com/oauth2/request_auth"
_TOKEN_URL     = "https://api.login.yahoo.com/oauth2/get_token"
_CALLBACK_URI  = "https://fantasyfootball.gocloudapps.com"


def main() -> None:
    client_id     = os.environ.get("YAHOO_CLIENT_ID")
    client_secret = os.environ.get("YAHOO_CLIENT_SECRET")

    if not client_id or not client_secret:
        print(
            "\nERROR: YAHOO_CLIENT_ID and YAHOO_CLIENT_SECRET must be set in backend/.env\n"
            "See .env.example for instructions.\n"
        )
        sys.exit(1)

    # Build the authorization URL with Fantasy Sports scope
    params = urllib.parse.urlencode({
        "client_id":     client_id,
        "redirect_uri":  _CALLBACK_URI,
        "response_type": "code",
        "scope":         "fspt-r",   # Fantasy Sports: Read
    })
    auth_url = f"{_AUTHORIZE_URL}?{params}"

    print("\n=== Yahoo OAuth2 Setup — Euless Dragons ===\n")
    print("Opening browser for Yahoo login...")
    print(f"Authorization URL:\n  {auth_url}\n")
    print("After authorizing, Yahoo will redirect to fantasy.gocloudapps.com.")
    print("Copy the full URL from your browser's address bar and paste it below.\n")

    try:
        webbrowser.open(auth_url)
    except Exception:
        pass

    redirected = input("Paste the full redirected URL: ").strip()
    parsed = urllib.parse.urlparse(redirected)
    params = urllib.parse.parse_qs(parsed.query)
    code_list = params.get("code")
    if not code_list:
        print("\nERROR: No 'code' found in the URL. Make sure you copied the full address bar URL.\n")
        sys.exit(1)
    code = code_list[0]

    # Exchange the authorization code for access + refresh tokens
    resp = requests.post(
        _TOKEN_URL,
        data={
            "grant_type":   "authorization_code",
            "code":         code,
            "redirect_uri": _CALLBACK_URI,
        },
        auth=(client_id, client_secret),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=15,
    )

    if not resp.ok:
        print(f"\nERROR: Token exchange failed ({resp.status_code}):\n{resp.text}\n")
        sys.exit(1)

    token_data = resp.json()
    if "error" in token_data:
        print(f"\nERROR from Yahoo: {token_data}\n")
        sys.exit(1)

    # Save in the format yfpy expects (see yfpy/query.py _yahoo_access_token_required_fields)
    guid = token_data.get("xoauth_yahoo_guid") or ""
    token = {
        "access_token":  token_data["access_token"],
        "consumer_key":  client_id,
        "consumer_secret": client_secret,
        "guid":          guid,
        "refresh_token": token_data["refresh_token"],
        "token_time":    time.time(),
        "token_type":    token_data.get("token_type", "bearer"),
    }

    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(json.dumps(token, indent=2))
    print(f"\nToken saved to: {TOKEN_FILE}")

    # Verify it works with a Fantasy Sports API call
    print("Verifying Fantasy Sports access...")
    headers = {"Authorization": f"Bearer {token['access_token']}"}
    check = requests.get(
        f"https://fantasysports.yahooapis.com/fantasy/v2/users;use_login=1/games?format=json",
        headers=headers,
        timeout=10,
    )
    if check.ok:
        print("Auth successful! Fantasy Sports access confirmed.")
        print("\nYou can now start the server:")
        print("  cd backend && uvicorn api:app --host 0.0.0.0 --port 8000 --reload\n")
    else:
        print(f"Warning: verification call returned {check.status_code}: {check.text[:200]}")
        print("Token saved — if the app has Fantasy Sports permission, it should work.\n")


if __name__ == "__main__":
    main()
