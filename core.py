import base64
import os
import hashlib
import hmac
import secrets
import re
import sqlite3
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).parent
DB_PATH = BASE_DIR / "creator_outreach.db"
TOKEN_PATH = BASE_DIR / "token.json"
SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]
OLLAMA_URL = "http://localhost:11434"
OLLAMA_MODEL = "qwen2.5:3b"

def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with _connect() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS creators (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            platform TEXT NOT NULL DEFAULT 'Other',
            profile_url TEXT DEFAULT '',
            email TEXT DEFAULT '',
            niche TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'New',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS campaigns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            brand_context TEXT DEFAULT '',
            offer TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS drafts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            creator_id INTEGER,
            campaign_id INTEGER,
            recipient TEXT NOT NULL,
            subject TEXT NOT NULL,
            gmail_draft_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(creator_id) REFERENCES creators(id),
            FOREIGN KEY(campaign_id) REFERENCES campaigns(id)
        );
        """)

def valid_email(email):
    return bool(re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", email or ""))

def add_creator(name, platform="Other", profile_url="", email="", niche="", notes=""):
    if not name.strip():
        raise ValueError("Creator name is required")
    if email and not valid_email(email):
        raise ValueError("Invalid email address")
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO creators(name,platform,profile_url,email,niche,notes,status,created_at) VALUES(?,?,?,?,?,?,?,?)",
            (name, platform, profile_url, email, niche, notes, "New", datetime.now().isoformat(timespec="seconds"))
        )
        return cur.lastrowid

def list_creators():
    with _connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM creators ORDER BY id DESC").fetchall()]

def update_creator_status(creator_id, email, status):
    if email and not valid_email(email):
        raise ValueError("Invalid email address")
    with _connect() as conn:
        conn.execute("UPDATE creators SET email=?, status=? WHERE id=?", (email, status, creator_id))

def add_campaign(name, brand_context="", offer=""):
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO campaigns(name,brand_context,offer,created_at) VALUES(?,?,?,?)",
            (name, brand_context, offer, datetime.now().isoformat(timespec="seconds"))
        )
        return cur.lastrowid

def list_campaigns():
    with _connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM campaigns ORDER BY id DESC").fetchall()]

def log_draft(creator_id, campaign_id, recipient, subject, gmail_draft_id):
    with _connect() as conn:
        conn.execute(
            "INSERT INTO drafts(creator_id,campaign_id,recipient,subject,gmail_draft_id,created_at) VALUES(?,?,?,?,?,?)",
            (creator_id, campaign_id, recipient, subject, gmail_draft_id, datetime.now().isoformat(timespec="seconds"))
        )

def list_drafts():
    with _connect() as conn:
        return [dict(r) for r in conn.execute("""
            SELECT drafts.id, creators.name AS creator, drafts.recipient, drafts.subject,
                   drafts.gmail_draft_id, drafts.created_at
            FROM drafts LEFT JOIN creators ON creators.id=drafts.creator_id
            ORDER BY drafts.id DESC
        """).fetchall()]

def extract_public_emails(url):
    from urllib.parse import urlparse
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Enter a valid http/https URL")
    response = requests.get(
        url, headers={"User-Agent": "CreatorOutreachResearch/1.0"},
        timeout=(5, 15), allow_redirects=True
    )
    response.raise_for_status()
    if "text/html" not in response.headers.get("content-type", "").lower():
        raise ValueError("URL did not return an HTML page")
    soup = BeautifulSoup(response.text, "html.parser")
    text = soup.get_text(" ", strip=True)
    found = set(re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text))
    for anchor in soup.select('a[href^="mailto:"]'):
        value = anchor.get("href", "")[7:].split("?")[0].strip()
        if valid_email(value):
            found.add(value)
    return sorted(x for x in found if valid_email(x))

def _fallback_email(creator, brand, offer):
    subject = f"Collaboration opportunity with {brand[:45].strip()}"
    body = (
        f"Hi {creator['name']},\n\n"
        f"I’m reaching out from {brand}. We’re exploring creator partnerships and thought "
        f"there may be a fit based on your work in {creator.get('niche') or 'your content area'}.\n\n"
        f"{offer}\n\n"
        "Would you be open to discussing this? If this isn't relevant, just let me know and "
        "I won't follow up.\n\nBest,\n[Your name]"
    )
    return {"subject": subject, "body": body}

def generate_email(creator, brand, offer, tone):
    prompt = f"""Create a truthful, concise creator partnership email.
Creator name: {creator['name']}
Platform: {creator['platform']}
Niche: {creator.get('niche') or 'not specified'}
Profile URL: {creator.get('profile_url') or 'not supplied'}
Research notes: {creator.get('notes') or 'none'}
Brand details: {brand}
Collaboration offer: {offer}
Tone: {tone}
Do not invent audience size, achievements, prior interactions, or facts.
Include a polite opt-out line. Output exactly:
SUBJECT: ...
BODY:
...
"""
    try:
        response = requests.post(
            f"{OLLAMA_URL}/api/generate",
            json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False},
            timeout=(5, 120)
        )
        response.raise_for_status()
        raw = response.json().get("response", "").strip()
        match = re.search(r"SUBJECT:\s*(.*?)\s*BODY:\s*(.*)", raw, re.S | re.I)
        if match and match.group(1).strip() and match.group(2).strip():
            return {"subject": match.group(1).strip(), "body": match.group(2).strip()}
    except (requests.RequestException, ValueError, KeyError):
        pass
    return _fallback_email(creator, brand, offer)

def _load_credentials():
    from google.oauth2.credentials import Credentials
    if not TOKEN_PATH.exists():
        return None
    creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)
    if creds and creds.expired and creds.refresh_token:
        from google.auth.transport.requests import Request
        creds.refresh(Request())
        TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
    return creds if creds and creds.valid else None

def gmail_status():
    try:
        return _load_credentials() is not None
    except Exception:
        return False

def _web_flow(client_config, redirect_uri, state=None):
    from google_auth_oauthlib.flow import Flow
    config = {
        "web": {
            "client_id": client_config["client_id"],
            "client_secret": client_config["client_secret"],
            "auth_uri": client_config.get("auth_uri", "https://accounts.google.com/o/oauth2/auth"),
            "token_uri": client_config.get("token_uri", "https://oauth2.googleapis.com/token"),
            "redirect_uris": [redirect_uri],
        }
    }
    flow = Flow.from_client_config(config, scopes=SCOPES, state=state)
    flow.redirect_uri = redirect_uri
    return flow

def _signed_oauth_state(client_secret):
    nonce = secrets.token_urlsafe(24)
    signature = hmac.new(client_secret.encode("utf-8"), nonce.encode("utf-8"), hashlib.sha256).hexdigest()
    return nonce + "." + signature

def _valid_oauth_state(state, client_secret):
    try:
        nonce, signature = state.rsplit(".", 1)
        expected = hmac.new(client_secret.encode("utf-8"), nonce.encode("utf-8"), hashlib.sha256).hexdigest()
        return hmac.compare_digest(signature, expected)
    except (ValueError, AttributeError):
        return False

def gmail_auth_url(client_config, redirect_uri):
    state = _signed_oauth_state(client_config["client_secret"])
    flow = _web_flow(client_config, redirect_uri, state=state)
    url, _ = flow.authorization_url(state=state, access_type="offline", include_granted_scopes="true", prompt="consent")
    return url, state

def complete_gmail_oauth(code, client_config, redirect_uri, state):
    if not _valid_oauth_state(state, client_config["client_secret"]):
        raise ValueError("OAuth state verification failed. Settings se fresh connection start karein.")
    flow = _web_flow(client_config, redirect_uri, state=state)
    flow.fetch_token(code=code)
    creds = flow.credentials
    TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
    return True

def connect_gmail(credentials_path):
    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
    creds = flow.run_local_server(host="localhost", port=0, open_browser=True, access_type="offline", prompt="consent")
    TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
    return True

def disconnect_gmail():
    if TOKEN_PATH.exists():
        TOKEN_PATH.unlink()

def create_gmail_draft(to_email, subject, body):
    if not valid_email(to_email):
        raise ValueError("Recipient email is invalid")
    creds = _load_credentials()
    if not creds:
        raise RuntimeError("Gmail is not connected. Connect it from Settings.")
    from googleapiclient.discovery import build
    message = EmailMessage()
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(body)
    encoded = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")
    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    result = service.users().drafts().create(userId="me", body={"message": {"raw": encoded}}).execute()
    return result["id"]
