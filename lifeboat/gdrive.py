"""Lifeboat — Google Drive, stdlib only (no google-api-python-client).

OAuth 2.0 "installed app" flow with PKCE and a loopback redirect, then the
Drive v3 REST API. Scope is drive.appdata only: Lifeboat gets its own hidden
folder on the user's Drive and cannot see any of their other files. Backups
count against the user's own Drive quota (15 GB free), not ours.
"""
import base64
import hashlib
import http.server
import json
import os
import secrets
import threading
import time
import urllib.parse
import urllib.request
import urllib.error
import webbrowser
from pathlib import Path

from . import core

SCOPE = "https://www.googleapis.com/auth/drive.appdata"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/drive/v3"
UPLOAD = "https://www.googleapis.com/upload/drive/v3"
TOKEN_FILE = core.CONF_DIR / "google-token.json"
CLIENT_FILE = Path(__file__).with_name("google-client.json")  # shipped with the app
CHUNK = 8 * 1024 * 1024


class NotSignedIn(Exception):
    pass


def _client():
    try:
        d = json.loads(CLIENT_FILE.read_text())
        d = d.get("installed", d)
        return d["client_id"], d.get("client_secret", "")
    except Exception:
        raise RuntimeError("Google sign-in isn't configured in this build (google-client.json missing)")


def _save_token(tok):
    core.CONF_DIR.mkdir(parents=True, exist_ok=True)
    fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(tok, f)


def _load_token():
    try:
        return json.loads(TOKEN_FILE.read_text())
    except Exception:
        return None


def signed_in():
    t = _load_token()
    return bool(t and t.get("refresh_token"))


def sign_out():
    t = _load_token()
    if t and t.get("refresh_token"):
        try:
            urllib.request.urlopen(urllib.request.Request(
                "https://oauth2.googleapis.com/revoke",
                data=urllib.parse.urlencode({"token": t["refresh_token"]}).encode()), timeout=10)
        except Exception:
            pass
    try:
        TOKEN_FILE.unlink()
    except FileNotFoundError:
        pass


def _post_form(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def sign_in(open_browser=webbrowser.open, timeout=300):
    """Run the OAuth flow. Opens the browser; waits for Google to call back.
    Returns the account's email when done."""
    client_id, client_secret = _client()
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(24)
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if self.path.startswith("/favicon"):
                self.send_response(404); self.end_headers(); return
            core.log(f"oauth callback path={self.path[:60]}")
            ok = q.get("state", [""])[0] == state and "code" in q
            if ok:
                got["code"] = q["code"][0]
            else:
                got["error"] = q.get("error", ["unknown"])[0]
            body = ("<html><body style='font-family:sans-serif;background:#0b0b0f;color:#eee;"
                    "display:flex;align-items:center;justify-content:center;height:100vh;margin:0'>"
                    "<div style='text-align:center'><div style='font-size:48px'>🛟</div>"
                    f"<h2>{'Lifeboat is connected to your Google Drive.' if ok else 'Sign-in failed.'}</h2>"
                    "<p>You can close this tab and go back to Lifeboat.</p></div></body></html>")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body.encode())
            threading.Thread(target=self.server.shutdown, daemon=True).start()

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    port = srv.server_address[1]
    redirect = f"http://127.0.0.1:{port}/"
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code",
        "scope": SCOPE, "access_type": "offline", "prompt": "consent",
        "code_challenge": challenge, "code_challenge_method": "S256", "state": state,
    })
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    open_browser(url)
    t.join(timeout)
    srv.server_close()
    if "code" not in got:
        err = got.get("error")
        if err == "access_denied":
            raise RuntimeError("Google refused the sign-in (access_denied). While Lifeboat is in Google's testing mode, "
                               "only approved test accounts can connect.")
        raise TimeoutError("Sign-in was not completed" + (f" ({err})" if err else ""))
    tok = _post_form(TOKEN_URL, {
        "client_id": client_id, "client_secret": client_secret, "code": got["code"],
        "code_verifier": verifier, "grant_type": "authorization_code", "redirect_uri": redirect,
    })
    tok["expires_at"] = time.time() + int(tok.get("expires_in", 3600)) - 60
    # who signed in (id_token is a JWT; payload is the middle part)
    try:
        payload = tok.get("id_token", "").split(".")[1]
        payload += "=" * (-len(payload) % 4)
        tok["email"] = json.loads(base64.urlsafe_b64decode(payload)).get("email", "")
    except Exception:
        tok["email"] = ""
    _save_token(tok)
    # The drive.appdata scope does not include openid/email, so the id_token is
    # usually absent. Ask Drive who we are and store it for `lifeboat status`.
    try:
        tok["email"] = quota().get("email", "")
        _save_token(tok)
    except Exception:
        pass
    core.log(f"google sign-in {tok['email'] or '(unknown account)'}")
    return tok["email"]


def account_email():
    t = _load_token()
    return (t or {}).get("email", "")


def _access_token():
    t = _load_token()
    if not t or not t.get("refresh_token"):
        raise NotSignedIn("Not signed in to Google")
    if t.get("expires_at", 0) > time.time() and t.get("access_token"):
        return t["access_token"]
    client_id, client_secret = _client()
    try:
        new = _post_form(TOKEN_URL, {"client_id": client_id, "client_secret": client_secret,
                                     "refresh_token": t["refresh_token"], "grant_type": "refresh_token"})
    except urllib.error.HTTPError as e:
        if e.code in (400, 401):
            raise NotSignedIn("Google sign-in expired — please sign in again")
        raise
    t.update(new)
    t["expires_at"] = time.time() + int(new.get("expires_in", 3600)) - 60
    _save_token(t)
    return t["access_token"]


def _req(method, url, data=None, headers=None, raw=False, timeout=60):
    h = {"Authorization": "Bearer " + _access_token()}
    if headers:
        h.update(headers)
    if data is not None and not raw:
        data = json.dumps(data).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            return (json.loads(body) if body and r.headers.get_content_type() == "application/json" else body), r
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors="replace")[:300]
        if e.code == 401:
            raise NotSignedIn("Google sign-in expired — please sign in again")
        raise RuntimeError(f"Google Drive error {e.code}: {msg}")


def quota():
    d, _ = _req("GET", API + "/about?fields=storageQuota,user")
    q = d.get("storageQuota", {})
    return {"used": int(q.get("usage", 0)), "limit": int(q.get("limit", 0)),
            "email": d.get("user", {}).get("emailAddress", "")}


def list_backups():
    out = []
    page = None
    while True:
        qs = {"spaces": "appDataFolder", "fields": "nextPageToken,files(id,name,size,createdTime)",
              "pageSize": 100, "q": f"name contains '{core.SUFFIX}'"}
        if page:
            qs["pageToken"] = page
        d, _ = _req("GET", API + "/files?" + urllib.parse.urlencode(qs))
        for f in d.get("files", []):
            out.append({"id": f["id"], "name": f["name"], "size": int(f.get("size", 0)),
                        "time": f.get("createdTime", "")[:16].replace("T", " "), "where": "drive"})
        page = d.get("nextPageToken")
        if not page:
            break
    return sorted(out, key=lambda b: b["time"], reverse=True)


def upload(path, name, progress=None):
    """Resumable upload. progress(done_bytes, total_bytes)."""
    path = Path(path)
    total = path.stat().st_size
    meta = {"name": name, "parents": ["appDataFolder"]}
    _, r = _req("POST", UPLOAD + "/files?uploadType=resumable", data=meta,
                headers={"X-Upload-Content-Type": "application/octet-stream",
                         "X-Upload-Content-Length": str(total)})
    session = r.headers["Location"]
    sent = 0
    with open(path, "rb") as f:
        while sent < total:
            chunk = f.read(CHUNK)
            end = sent + len(chunk) - 1
            req = urllib.request.Request(session, data=chunk, method="PUT", headers={
                "Content-Length": str(len(chunk)),
                "Content-Range": f"bytes {sent}-{end}/{total}"})
            for attempt in range(5):
                try:
                    with urllib.request.urlopen(req, timeout=120) as resp:
                        body = resp.read()
                        sent = end + 1
                        if resp.status in (200, 201):
                            fid = json.loads(body)["id"]
                            if progress:
                                progress(total, total)
                            core.log(f"uploaded {name} to Drive ({fid})")
                            return fid
                        break
                except urllib.error.HTTPError as e:
                    if e.code == 308:  # resume incomplete — normal between chunks
                        sent = end + 1
                        break
                    if attempt == 4 or e.code < 500:
                        raise RuntimeError(f"Upload failed ({e.code}): {e.read().decode(errors='replace')[:200]}")
                    time.sleep(2 ** attempt)
            if progress:
                progress(sent, total)
    raise RuntimeError("Upload ended unexpectedly")


def download(file_id, dest, progress=None):
    d, _ = _req("GET", f"{API}/files/{file_id}?fields=size")
    total = int(d.get("size", 0))
    req = urllib.request.Request(f"{API}/files/{file_id}?alt=media",
                                 headers={"Authorization": "Bearer " + _access_token()})
    done = 0
    part = str(dest) + ".part"
    with urllib.request.urlopen(req, timeout=120) as r, open(part, "wb") as f:
        while True:
            b = r.read(1024 * 1024)
            if not b:
                break
            f.write(b)
            done += len(b)
            if progress:
                progress(done, total)
    os.replace(part, dest)
    return dest


def delete(file_id):
    _req("DELETE", f"{API}/files/{file_id}")


def prune(keep):
    for b in list_backups()[keep:]:
        try:
            delete(b["id"])
            core.log(f"pruned {b['name']} from Drive")
        except Exception:
            pass
