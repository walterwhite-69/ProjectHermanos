
from __future__ import annotations

import argparse
import base64
import hashlib
import http.server
import json
import logging
import os
import re
import secrets
import socket
import socketserver
import sqlite3
import struct
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator
from urllib.parse import parse_qs, urlsplit

SERVER_DIR = Path(__file__).resolve().parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from battle import SPEED_GAME_MODES, BattleServer, CustomMatch, build_check_ingame_player_res
from lobby import adverts, art, codec, loadouts as lobby_loadouts, modes, pets, rooms, store as lobby_store
from lobby.ledger import Account, LEVEL_EXP_THRESHOLDS, LobbyError, level_for_exp
from lobby.service import Lobby

DEFAULT_AUTH_HOST = "0.0.0.0"
DEFAULT_AUTH_PORT = 18787
DEFAULT_GUEST_DB = SERVER_DIR / "config" / "local-guest-auth.sqlite3"
DEFAULT_PLAYERS_DB = SERVER_DIR / "config" / "players.sqlite"
DEFAULT_LOG_PATH = SERVER_DIR / "logs" / "freefire-server.log"
DEFAULT_HTTP_HOST = "0.0.0.0"
DEFAULT_HTTP_PORT = 18788
DEFAULT_TCP_HOST = "0.0.0.0"
DEFAULT_TCP_PORT = 18789
DEFAULT_BATTLE_HOST = ""
DEFAULT_BATTLE_PORT = 18790
MAX_PACKET = 2 * 1024 * 1024
DEFAULT_ACCOUNT_ID = 1_000_001
STARTING_COINS = 2_000_000_000
STARTING_GEMS = 2_000_000_000
CLIENT_PROFILE_AVATAR_IDS = (
    101000001,
    101000005,
    101000006,
    101000007,
    101000008,
    101000009,
    101000010,
    102000004,
    102000005,
    102000006,
    102000007,
    102000008,
    102000009,
    102000010,
    102000011,
)



GUEST_APP_ID = "100067"


def init_guest_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(db_path)) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS guest_accounts ("
            "uid INTEGER PRIMARY KEY, password_sha256 TEXT NOT NULL UNIQUE, created_at INTEGER NOT NULL)"
        )


def init_players_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(db_path)) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS players ("
            "account_id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "username TEXT NOT NULL, "
            "username_lower TEXT NOT NULL UNIQUE, "
            "password_hash TEXT NOT NULL, "
            "open_id TEXT NOT NULL UNIQUE, "
            "created_at INTEGER NOT NULL, "
            "last_login_at INTEGER NOT NULL)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS player_sessions ("
            "token TEXT PRIMARY KEY, "
            "account_id INTEGER NOT NULL, "
            "open_id TEXT NOT NULL, "
            "expires_at INTEGER NOT NULL)"
        )
        row = db.execute("SELECT MAX(account_id) FROM players").fetchone()
        if row and row[0] is None:
            db.execute("INSERT OR IGNORE INTO sqlite_sequence(name, seq) VALUES('players', 1000000)")
            db.execute("UPDATE sqlite_sequence SET seq = 1000000 WHERE name = 'players' AND seq < 1000000")


def _hash_player_password(password: str, salt: bytes | None = None) -> str:
    salt_bytes = salt if salt is not None else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_bytes, 100_000)
    return f"{salt_bytes.hex()}:{digest.hex()}"


def _verify_player_password(password: str, stored: str) -> bool:
    try:
        salt_hex, digest_hex = stored.split(":", 1)
        expected = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 100_000
        ).hex()
        return secrets.compare_digest(expected, digest_hex)
    except (ValueError, TypeError):
        return False


def _valid_username(username: str) -> str | None:
    cleaned = username.strip()
    if len(cleaned) < 3 or len(cleaned) > 15:
        return None
    for ch in cleaned:
        if not (ch.isalnum() or ch in "_.-"):
            return None
    return cleaned


PROJECT_HERMANOS_AUTH_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>Project Hermanos by Walter</title>
<style>
*{box-sizing:border-box;margin:0;padding:0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif}
html,body{height:100%;background:#070b12;color:#eef2f7;overflow:hidden}
body{display:flex;align-items:center;justify-content:center;padding:16px;background:radial-gradient(120% 100% at 15% 10%,#15243b 0%,#090e17 55%,#05070c 100%)}
.glow{position:fixed;inset:0;pointer-events:none;background:radial-gradient(circle at 85% 20%,rgba(0,229,255,.12),transparent 42%),radial-gradient(circle at 15% 85%,rgba(255,179,0,.11),transparent 45%)}
.card{position:relative;width:100%;max-width:390px;background:rgba(15,22,35,.88);backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px);border:1px solid rgba(255,255,255,.1);border-radius:18px;padding:24px 22px 20px;box-shadow:0 24px 60px rgba(0,0,0,.65),inset 0 1px 0 rgba(255,255,255,.08)}
.brand{display:flex;align-items:center;justify-content:space-between;margin-bottom:18px}
.brand-left{display:flex;align-items:center;gap:10px}
.emblem{width:36px;height:36px;border-radius:10px;background:linear-gradient(135deg,#ffb300,#ff6d00);display:flex;align-items:center;justify-content:center;box-shadow:0 6px 18px rgba(255,145,0,.35)}
.emblem svg{width:20px;height:20px;fill:#0a0e17}
.title{font-size:18px;font-weight:800;letter-spacing:.6px;background:linear-gradient(90deg,#ffffff,#cbe7ff);-webkit-background-clip:text;-webkit-text-fill-color:transparent}
.sub{font-size:11px;color:#7f92ad;letter-spacing:1.2px;text-transform:uppercase;margin-top:1px}
.badge{font-size:10px;font-weight:700;padding:4px 8px;border-radius:999px;background:rgba(0,229,255,.12);color:#53e9ff;border:1px solid rgba(0,229,255,.28)}
.tabs{display:grid;grid-template-columns:1fr 1fr;gap:6px;background:rgba(7,11,18,.75);padding:4px;border-radius:12px;border:1px solid rgba(255,255,255,.06);margin-bottom:16px}
.tab{border:none;background:transparent;color:#8aa0bc;font-size:13px;font-weight:700;padding:9px 0;border-radius:9px;cursor:pointer;transition:all .18s ease}
.tab.active{background:linear-gradient(135deg,#ffb300,#ff8f00);color:#090d14;box-shadow:0 4px 14px rgba(255,160,0,.3)}
.field{margin-bottom:13px}
.label-row{display:flex;justify-content:space-between;align-items:center;margin-bottom:6px}
label{font-size:12px;font-weight:600;color:#b8c7dc}
.counter{font-size:11px;color:#6e829e;font-variant-numeric:tabular-nums}
.input-wrap{position:relative}
input{width:100%;height:42px;background:rgba(6,10,17,.85);border:1px solid rgba(255,255,255,.12);border-radius:10px;padding:0 13px;color:#f3f7fc;font-size:14px;outline:none;transition:border-color .18s,box-shadow .18s}
input:focus{border-color:#ffb300;box-shadow:0 0 0 3px rgba(255,179,0,.16)}
.toggle-pw{position:absolute;right:8px;top:50%;transform:translateY(-50%);border:none;background:transparent;color:#7f92ad;font-size:11px;font-weight:700;padding:6px 8px;cursor:pointer}
.btn{width:100%;height:44px;margin-top:4px;border:none;border-radius:11px;background:linear-gradient(135deg,#ffb300 0%,#ff7b00 100%);color:#0a0e16;font-size:14px;font-weight:800;letter-spacing:.5px;cursor:pointer;box-shadow:0 10px 24px rgba(255,136,0,.32);transition:transform .12s,opacity .15s}
.btn:active{transform:scale(.985)}
.btn:disabled{opacity:.6;cursor:not-allowed}
.msg{min-height:18px;margin-top:10px;font-size:12px;text-align:center;color:#ff6b7a;font-weight:600}
.msg.ok{color:#4ef0a8}
.foot{margin-top:14px;padding-top:12px;border-top:1px solid rgba(255,255,255,.07);display:flex;justify-content:space-between;align-items:center;font-size:11px;color:#6c7f99}
</style>
</head>
<body>
<div class="glow"></div>
<div class="card">
  <div class="brand">
    <div class="brand-left">
      <div class="emblem">
        <svg viewBox="0 0 24 24"><path d="M12 2L4 5v6.09c0 5.05 3.41 9.76 8 10.91 4.59-1.15 8-5.86 8-10.91V5l-8-3zm0 10.99h6c-.53 3.72-2.89 7.05-6 8.11V13H6V6.3l6-2.25v8.94z"/></svg>
      </div>
      <div>
        <div class="title">PROJECT HERMANOS BY WALTER</div>
        <div class="sub">https://github.com/walterwhite-69/projecthermanos</div>
      </div>
    </div>
    <span class="badge">ASIA</span>
  </div>
  <div class="tabs">
    <button type="button" class="tab active" id="tab-login" onclick="setMode('login')">Sign In</button>
    <button type="button" class="tab" id="tab-register" onclick="setMode('register')">Create Account</button>
  </div>
  <form id="auth-form" onsubmit="return submitForm(event)">
    <div class="field">
      <div class="label-row">
        <label for="username">Username</label>
        <span class="counter" id="u-count">0/15</span>
      </div>
      <div class="input-wrap">
        <input id="username" name="username" type="text" maxlength="15" autocomplete="username" placeholder="3-15 chars (A-Z, 0-9, _.-)" required oninput="updateCount()">
      </div>
    </div>
    <div class="field">
      <div class="label-row">
        <label for="password">Password</label>
        <span class="counter">min 4 chars</span>
      </div>
      <div class="input-wrap">
        <input id="password" name="password" type="password" maxlength="64" autocomplete="current-password" placeholder="Enter password" required>
        <button type="button" class="toggle-pw" onclick="togglePw()">SHOW</button>
      </div>
    </div>
    <button type="submit" class="btn" id="submit-btn">SIGN IN</button>
    <div class="msg" id="msg"></div>
  </form>
  <div class="foot">
    <span>Saved to server profile</span>
    <span>Max 15 chars</span>
  </div>
</div>
<script>
var mode='login';
function setMode(m){
  mode=m;
  document.getElementById('tab-login').classList.toggle('active',m==='login');
  document.getElementById('tab-register').classList.toggle('active',m==='register');
  document.getElementById('submit-btn').textContent=m==='login'?'SIGN IN':'CREATE ACCOUNT';
  document.getElementById('password').setAttribute('autocomplete',m==='login'?'current-password':'new-password');
  setMsg('');
}
function updateCount(){
  var v=document.getElementById('username').value;
  document.getElementById('u-count').textContent=v.length+'/15';
}
function togglePw(){
  var el=document.getElementById('password');
  var btn=document.querySelector('.toggle-pw');
  if(el.type==='password'){el.type='text';btn.textContent='HIDE';}
  else{el.type='password';btn.textContent='SHOW';}
}
function setMsg(t,ok){
  var el=document.getElementById('msg');
  el.textContent=t||'';
  el.className=ok?'msg ok':'msg';
}
function submitForm(e){
  e.preventDefault();
  var u=document.getElementById('username').value.trim();
  var p=document.getElementById('password').value;
  if(u.length<3||u.length>15){setMsg('Username must be 3 to 15 characters.');return false;}
  if(!/^[A-Za-z0-9_.-]+$/.test(u)){setMsg('Use only letters, numbers, _, ., -');return false;}
  if(p.length<4){setMsg('Password must be at least 4 characters.');return false;}
  var btn=document.getElementById('submit-btn');
  btn.disabled=true;
  setMsg('Connecting...',true);
  fetch(mode==='login'?'/auth/api/login':'/auth/api/register',{
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({username:u,password:p})
  }).then(function(r){return r.json();}).then(function(d){
    if(d&&d.ok&&d.redirect){
      setMsg('Authenticated. Entering lobby...',true);
      window.location.href=d.redirect;
    }else{
      btn.disabled=false;
      setMsg((d&&d.message)||'Authentication failed.');
    }
  }).catch(function(){
    btn.disabled=false;
    setMsg('Server unreachable.');
  });
  return false;
}
</script>
</body>
</html>"""


class GuestAuthHandler(http.server.BaseHTTPRequestHandler):
    server_version = "FreeFireLocalGuest/0.2"

    def log_message(self, fmt: str, *args: object) -> None:
        status = str(args[1]) if len(args) > 1 else "?"
        path = urlsplit(self.path).path
        logging.info("LOCAL-AUTH %s %s %s status=%s", self.address_string(), self.command, path, status)

    def _json(self, status: int, payload: dict[str, object]) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _html(self, status: int, html: str) -> None:
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _parse_post_fields(self) -> tuple[dict[str, str], dict[str, object]] | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 16_384:
                return None
            raw = self.rfile.read(length).decode("utf-8", "strict")
            ctype = (self.headers.get("Content-Type") or "").lower()
            if "application/json" in ctype:
                data = json.loads(raw)
                if not isinstance(data, dict):
                    return None
                return ({k: str(v) for k, v in data.items()}, data)
            form = parse_qs(raw, strict_parsing=True)
            fields = {key: values[-1] for key, values in form.items() if values}
            return (fields, dict(fields))
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            return None

    def do_POST(self) -> None:
        parsed = self._parse_post_fields()
        path = urlsplit(self.path).path
        if parsed is None:
            logging.warning("LOCAL-AUTH rejected POST %s reason=malformed-form", path)
            self._json(400, {"error": "error_params"})
            return
        fields, _ = parsed
        if path == "/oauth/guest/register":
            self._register(fields)
        elif path == "/oauth/guest/token/grant":
            self._grant(fields)
        elif path == "/auth/api/login":
            self._player_login(fields)
        elif path == "/auth/api/register":
            self._player_register(fields)
        elif path == "/oauth/token/facebook/exchange":
            self._fb_exchange(fields)
        elif path == "/oauth/token/inspect":
            self._token_inspect(fields)
        elif path == "/oauth/logout":
            self._logout(fields)
        elif path == "/oauth/user/info/get":
            self._user_info(fields)
        else:
            self._json(404, {"error": "error_params"})

    def do_GET(self) -> None:
        parsed_url = urlsplit(self.path)
        path = parsed_url.path
        query = {k: v[-1] for k, v in parse_qs(parsed_url.query).items() if v}
        if path in {"/v2.5/dialog/oauth", "/dialog/oauth", "/auth/login"}:
            self._html(200, PROJECT_HERMANOS_AUTH_HTML)
        elif path == "/oauth/token/inspect":
            self._token_inspect(query)
        elif path == "/oauth/user/info/get":
            self._user_info(query)
        elif path.startswith("/v2.5/") and path[6:].isdigit():
            self._json(200, {"id": path[6:], "supports_implicit_sdk_logging": False})
        elif path == "/pay/options/get":
            self._json(200, {"channels": [], "items": [], "rebates": []})
        elif path == "/pay/rebate/options/get":
            self._json(200, {"rebates": []})
        elif path == "/app/point/get_balance":
            self._json(200, {"result": 0, "balance": 0})
        else:
            self._json(404, {"error": "error_params"})

    def _issue_player_session(self, db: sqlite3.Connection, account_id: int, open_id: str) -> tuple[str, int]:
        token = secrets.token_urlsafe(32)
        expires_at = int(time.time()) + 86_400 * 30
        db.execute(
            "INSERT INTO player_sessions(token, account_id, open_id, expires_at) VALUES(?,?,?,?)",
            (token, account_id, open_id, expires_at),
        )
        return token, expires_at

    def _build_fb_redirect(self, token: str, account_id: int) -> str:
        payload = json.dumps({"user_id": str(account_id)}, separators=(",", ":")).encode("utf-8")
        sr_payload = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
        return f"fbconnect://success#access_token={token}&expires_in=86400&signed_request=ph.{sr_payload}"

    def _player_register(self, fields: dict[str, str]) -> None:
        username = _valid_username(fields.get("username", ""))
        password = fields.get("password", "")
        if not username:
            self._json(200, {"ok": False, "message": "Username must be 3-15 chars (A-Z, 0-9, _.-)."})
            return
        if len(password) < 4:
            self._json(200, {"ok": False, "message": "Password must be at least 4 characters."})
            return
        now = int(time.time())
        pw_hash = _hash_player_password(password)
        with sqlite3.connect(str(self.server.players_db_path)) as db:
            existing = db.execute(
                "SELECT account_id FROM players WHERE username_lower = ?",
                (username.lower(),),
            ).fetchone()
            if existing:
                self._json(200, {"ok": False, "message": "Username already exists."})
                return
            cur = db.execute(
                "INSERT INTO players(username, username_lower, password_hash, open_id, created_at, last_login_at) "
                "VALUES(?,?,?,?,?,?)",
                (username, username.lower(), pw_hash, f"pending-{secrets.token_hex(8)}", now, now),
            )
            account_id = int(cur.lastrowid)
            open_id = f"ph-{account_id}"
            db.execute("UPDATE players SET open_id = ? WHERE account_id = ?", (open_id, account_id))
            token, _ = self._issue_player_session(db, account_id, open_id)
        logging.info("PLAYER-AUTH register account_id=%d username=%s", account_id, username)
        self._json(
            200,
            {
                "ok": True,
                "account_id": account_id,
                "username": username,
                "redirect": self._build_fb_redirect(token, account_id),
            },
        )

    def _player_login(self, fields: dict[str, str]) -> None:
        username = fields.get("username", "").strip()
        password = fields.get("password", "")
        if not username or len(username) > 15 or not password:
            self._json(200, {"ok": False, "message": "Invalid username or password."})
            return
        now = int(time.time())
        with sqlite3.connect(str(self.server.players_db_path)) as db:
            row = db.execute(
                "SELECT account_id, username, password_hash, open_id FROM players WHERE username_lower = ?",
                (username.lower(),),
            ).fetchone()
            if not row or not _verify_player_password(password, str(row[2])):
                self._json(200, {"ok": False, "message": "Wrong username or password."})
                return
            account_id = int(row[0])
            canonical_name = str(row[1])
            open_id = str(row[3])
            db.execute("UPDATE players SET last_login_at = ? WHERE account_id = ?", (now, account_id))
            token, _ = self._issue_player_session(db, account_id, open_id)
        logging.info("PLAYER-AUTH login account_id=%d username=%s", account_id, canonical_name)
        self._json(
            200,
            {
                "ok": True,
                "account_id": account_id,
                "username": canonical_name,
                "redirect": self._build_fb_redirect(token, account_id),
            },
        )

    def _fb_exchange(self, fields: dict[str, str]) -> None:
        fb_token = fields.get("facebook_access_token", "") or fields.get("access_token", "")
        now = int(time.time())
        with sqlite3.connect(str(self.server.players_db_path)) as db:
            row = db.execute(
                "SELECT account_id, open_id, expires_at FROM player_sessions WHERE token = ? AND expires_at > ?",
                (fb_token, now),
            ).fetchone()
            if not row:
                self._json(200, {"error": "error_token"})
                return
            account_id, open_id, expires_at = int(row[0]), str(row[1]), int(row[2])
        logging.info("PLAYER-AUTH fb_exchange account_id=%d open_id=%s", account_id, open_id)
        self._json(
            200,
            {
                "open_id": open_id,
                "access_token": fb_token,
                "refresh_token": fb_token,
                "expiry_time": expires_at,
                "platform": 0,
            },
        )

    def _token_inspect(self, fields: dict[str, str]) -> None:
        token = fields.get("token", "") or fields.get("access_token", "")
        now = int(time.time())
        with sqlite3.connect(str(self.server.players_db_path)) as db:
            row = db.execute(
                "SELECT account_id, open_id, expires_at FROM player_sessions WHERE token = ? AND expires_at > ?",
                (token, now),
            ).fetchone()
            if not row:
                self._json(200, {"error": "invalid_grant"})
                return
            _, open_id, expires_at = int(row[0]), str(row[1]), int(row[2])
        self._json(
            200,
            {
                "open_id": open_id,
                "access_token": token,
                "expiry_time": expires_at,
                "platform": 0,
            },
        )

    def _logout(self, fields: dict[str, str]) -> None:
        token = fields.get("access_token", "") or fields.get("token", "")
        if token:
            with sqlite3.connect(str(self.server.players_db_path)) as db:
                db.execute("DELETE FROM player_sessions WHERE token = ?", (token,))
        self._json(200, {"result": 0})

    def _user_info(self, fields: dict[str, str]) -> None:
        token = fields.get("access_token", "")
        open_id = fields.get("open_id", "")
        with sqlite3.connect(str(self.server.players_db_path)) as db:
            row = None
            if token:
                row = db.execute(
                    "SELECT p.open_id, p.username FROM player_sessions s JOIN players p ON p.account_id = s.account_id WHERE s.token = ?",
                    (token,),
                ).fetchone()
            elif open_id:
                row = db.execute(
                    "SELECT open_id, username FROM players WHERE open_id = ?",
                    (open_id,),
                ).fetchone()
        if not row:
            self._json(200, {"error": "error_token"})
            return
        self._json(200, {"open_id": str(row[0]), "nickname": str(row[1]), "gender": 1, "icon": ""})

    def _register(self, fields: dict[str, str]) -> None:
        password = fields.get("password", "")
        if not password or fields.get("app_id") != GUEST_APP_ID:
            logging.warning(
                "LOCAL-AUTH guest register rejected password_present=%s app_id_match=%s",
                bool(password),
                fields.get("app_id") == GUEST_APP_ID,
            )
            self._json(200, {"error": "error_params"})
            return
        password_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
        with sqlite3.connect(str(self.server.db_path)) as db:
            row = db.execute(
                "SELECT uid FROM guest_accounts WHERE password_sha256 = ?", (password_hash,)
            ).fetchone()
            if row:
                uid = int(row[0])
                reused = True
            else:
                uid = secrets.randbelow(8_000_000_000_000_000) + 1_000_000_000_000_000
                db.execute(
                    "INSERT INTO guest_accounts(uid,password_sha256,created_at) VALUES(?,?,?)",
                    (uid, password_hash, int(time.time())),
                )
                reused = False
        logging.info("LOCAL-AUTH guest register success uid=%d reused=%s", uid, reused)
        self._json(200, {"uid": uid})

    def _grant(self, fields: dict[str, str]) -> None:
        try:
            uid = int(fields.get("uid", ""))
        except ValueError:
            uid = 0
        password = fields.get("password", "")
        password_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
        with sqlite3.connect(str(self.server.db_path)) as db:
            row = db.execute(
                "SELECT 1 FROM guest_accounts WHERE uid = ? AND password_sha256 = ?",
                (uid, password_hash),
            ).fetchone()
        if not row:
            logging.warning("LOCAL-AUTH guest token rejected reason=unknown-credentials uid=%d", uid)
            self._json(200, {"error": "error_token"})
            return
        if fields.get("response_type") != "token":
            logging.warning("LOCAL-AUTH guest token rejected reason=response-type uid=%d", uid)
            self._json(200, {"error": "error_token"})
            return
        logging.info("LOCAL-AUTH guest token granted uid=%d", uid)
        self._json(
            200,
            {
                "open_id": f"local-{uid}",
                "access_token": secrets.token_urlsafe(32),
                "refresh_token": secrets.token_urlsafe(32),
                "expiry_time": int(time.time()) + 86_400,
            },
        )


class GuestHTTPServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def make_guest_server(
    host: str,
    port: int,
    db_path: Path,
    players_db_path: Path = DEFAULT_PLAYERS_DB,
) -> GuestHTTPServer:
    init_guest_db(db_path)
    init_players_db(players_db_path)
    server = GuestHTTPServer((host, port), GuestAuthHandler)
    server.db_path = db_path
    server.players_db_path = players_db_path
    return server


def _varint(value: int) -> bytes:
    if value < 0:
        value &= (1 << 64) - 1
    out = bytearray()
    while value > 0x7F:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _field_varint(tag: int, value: int) -> bytes:
    return _varint((tag << 3) | 0) + _varint(value)


def _field_bytes(tag: int, value: str | bytes) -> bytes:
    raw = value.encode("utf-8") if isinstance(value, str) else value
    return _varint((tag << 3) | 2) + _varint(len(raw)) + raw


def _field_double(tag: int, value: float) -> bytes:
    return _varint((tag << 3) | 1) + struct.pack("<d", float(value))


DEFAULT_LOBBY_SHOW_WEAPON_ID = 907000010


def build_tcp_message_notify(
    account_id: int, protocol: int, command: int, content: bytes, ret: int = 0
) -> bytes:
    return b"".join(
        [
            _field_varint(1, account_id),
            _field_varint(2, protocol),
            _field_varint(3, ret),
            _field_varint(4, command),
            _field_bytes(5, content),
        ]
    )


def parse_proto_fields(buf: bytes) -> dict[int, list[int | bytes]]:
    fields: dict[int, list[int | bytes]] = {}
    pos = 0
    while pos < len(buf):
        key, pos = _read_varint(buf, pos)
        tag, wire = key >> 3, key & 7
        if tag == 0:
            raise ValueError("invalid protobuf tag 0")
        if wire == 0:
            value, pos = _read_varint(buf, pos)
        elif wire == 1:
            if pos + 8 > len(buf):
                raise ValueError("truncated fixed64 field")
            value = buf[pos : pos + 8]
            pos += 8
        elif wire == 2:
            size, pos = _read_varint(buf, pos)
            if size > len(buf) - pos:
                raise ValueError("truncated length-delimited field")
            value = buf[pos : pos + size]
            pos += size
        elif wire == 5:
            if pos + 4 > len(buf):
                raise ValueError("truncated fixed32 field")
            value = buf[pos : pos + 4]
            pos += 4
        else:
            raise ValueError(f"unsupported protobuf wire type {wire}")
        fields.setdefault(tag, []).append(value)
    return fields


def _packed_uints(fields: dict[int, list[int | bytes]], tag: int) -> list[int]:
    values: list[int] = []
    for value in fields.get(tag, []):
        if isinstance(value, int):
            values.append(value)
            continue
        if not isinstance(value, bytes):
            continue
        pos = 0
        while pos < len(value):
            item, pos = _read_varint(value, pos)
            values.append(item)
    return values


def _scalar(fields: dict[int, list[int | bytes]], tag: int, default: int = 0) -> int:
    value = fields.get(tag, [default])[-1]
    return int(value) if isinstance(value, int) else default


def _str_field(fields: dict[int, list[int | bytes]], tag: int, default: str = "") -> str:
    value = fields.get(tag, [None])[-1]
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else default


def _pack_uints(tag: int, values: list[int]) -> bytes:
    if not values:
        return b""
    return _field_bytes(tag, b"".join(_varint(int(v)) for v in values))


STARTING_LEVEL = 10
SESSION_TOKEN = re.compile(r"local-session-(\d+)-")
STARTING_EXP = LEVEL_EXP_THRESHOLDS[STARTING_LEVEL - 1]


def _encode_item(item: dict[str, int]) -> bytes:
    item_id = item.get("id", item.get("item_id", 0))
    return b"".join(
        [
            _field_varint(1, item_id),
            _field_varint(2, item["cnt"]),
            _field_varint(3, item.get("expire_time", 0)),
            _field_varint(4, item.get("left_use_times", 0)),
            _field_varint(5, item.get("history_owned_cnt", 0)),
            _field_varint(6, item.get("left_expire_time", 0)),
            _field_varint(7, item.get("item_status", 1)),
            _field_varint(8, item.get("item_type", 0)),
            _field_varint(9, item.get("item_sub_type", 0)),
        ]
    )


class LocalStore:

    def __init__(self, db_path: Path, item_catalog_path: Path, *, unlock_all_items: bool = True):
        self.db_path = db_path
        self.item_catalog_path = item_catalog_path
        self.unlock_all_items = unlock_all_items
        self.lock = threading.RLock()
        self._groups: dict[int, dict[str, object]] = {}
        self._groups_by_id: dict[int, dict[str, object]] = {}
        self._pending_invites: dict[int, int] = {}
        self._next_group_id = 10001
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.item_catalog = self._read_item_catalog()
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS wallet (
                    account_id INTEGER PRIMARY KEY,
                    coins INTEGER NOT NULL,
                    gems INTEGER NOT NULL,
                    gop_gems INTEGER NOT NULL DEFAULT 0,
                    total_topup INTEGER NOT NULL DEFAULT 0
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS inventory (
                    account_id INTEGER NOT NULL,
                    item_id INTEGER NOT NULL,
                    cnt INTEGER NOT NULL,
                    expire_time INTEGER NOT NULL DEFAULT 0,
                    left_use_times INTEGER NOT NULL DEFAULT 0,
                    history_owned_cnt INTEGER NOT NULL DEFAULT 0,
                    left_expire_time INTEGER NOT NULL DEFAULT 0,
                    item_status INTEGER NOT NULL DEFAULT 1,
                    item_type INTEGER NOT NULL DEFAULT 0,
                    item_sub_type INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (account_id, item_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS lottery_draws (
                    draw_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    chest_id INTEGER NOT NULL,
                    draw_count INTEGER NOT NULL,
                    cost_gems INTEGER NOT NULL,
                    reward_ids_json TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS inventory_seeded (
                    account_id INTEGER PRIMARY KEY
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS selected_items_state (
                    account_id INTEGER PRIMARY KEY,
                    avatar_id INTEGER NOT NULL DEFAULT 101000001,
                    skin_color INTEGER NOT NULL DEFAULT 0,
                    clothes_json TEXT NOT NULL DEFAULT '[]',
                    banner_id INTEGER NOT NULL DEFAULT 0,
                    head_pic INTEGER NOT NULL DEFAULT 0,
                    slots_json TEXT NOT NULL DEFAULT '[]',
                    loadouts_json TEXT NOT NULL DEFAULT '[]',
                    emotes_json TEXT NOT NULL DEFAULT '[]',
                    shows_json TEXT NOT NULL DEFAULT '[]'
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS avatar_outfits (
                    account_id INTEGER NOT NULL,
                    avatar_id INTEGER NOT NULL,
                    skin_color INTEGER NOT NULL DEFAULT 0,
                    clothes_json TEXT NOT NULL DEFAULT '[]',
                    PRIMARY KEY(account_id, avatar_id)
                )"""
            )
            db.execute(
                """INSERT OR IGNORE INTO avatar_outfits(account_id,avatar_id,skin_color,clothes_json)
                   SELECT account_id,avatar_id,skin_color,clothes_json FROM selected_items_state"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS local_account_profile (
                    account_id INTEGER PRIMARY KEY,
                    nickname TEXT NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS account_progress (
                    account_id INTEGER PRIMARY KEY,
                    level INTEGER NOT NULL DEFAULT 1,
                    exp INTEGER NOT NULL DEFAULT 0,
                    clan_id INTEGER NOT NULL DEFAULT 0,
                    rank INTEGER NOT NULL DEFAULT 1,
                    max_rank INTEGER NOT NULL DEFAULT 1,
                    ranking_points INTEGER NOT NULL DEFAULT 1000,
                    need_last_season INTEGER NOT NULL DEFAULT 0
                )"""
            )
            try:
                db.execute(
                    "ALTER TABLE account_progress ADD COLUMN need_last_season INTEGER NOT NULL DEFAULT 0"
                )
            except sqlite3.OperationalError:
                pass
            db.execute("UPDATE account_progress SET need_last_season = 0 WHERE need_last_season != 0")
            db.execute(
                "UPDATE account_progress SET level=?, exp=? WHERE exp<?",
                (STARTING_LEVEL, STARTING_EXP, STARTING_EXP),
            )
            for level_row in db.execute("SELECT account_id, exp FROM account_progress").fetchall():
                db.execute(
                    "UPDATE account_progress SET level=? WHERE account_id=?",
                    (level_for_exp(int(level_row["exp"])), int(level_row["account_id"])),
                )
            db.execute(
                """CREATE TABLE IF NOT EXISTS avatar_skills (
                    account_id INTEGER NOT NULL,
                    avatar_id INTEGER NOT NULL,
                    slot_id INTEGER NOT NULL,
                    skill_id INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(account_id, avatar_id, slot_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS mails_seeded (
                    account_id INTEGER PRIMARY KEY
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS mails (
                    account_id INTEGER NOT NULL,
                    mail_id INTEGER NOT NULL,
                    type INTEGER NOT NULL DEFAULT 0,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    receive_time INTEGER NOT NULL,
                    status INTEGER NOT NULL DEFAULT 0,
                    source INTEGER NOT NULL DEFAULT 1,
                    action_type INTEGER NOT NULL DEFAULT 0,
                    awards_json TEXT NOT NULL DEFAULT '{}',
                    PRIMARY KEY(account_id, mail_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS broadcast_state (
                    account_id INTEGER PRIMARY KEY,
                    broadcast_switch INTEGER NOT NULL DEFAULT 1,
                    closed_chests_json TEXT NOT NULL DEFAULT '[]'
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS activity_progress (
                    account_id INTEGER NOT NULL,
                    activity_id INTEGER NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 1,
                    state INTEGER NOT NULL DEFAULT 1,
                    PRIMARY KEY(account_id, activity_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS clans (
                    clan_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    clan_name TEXT NOT NULL UNIQUE,
                    captain_id INTEGER NOT NULL,
                    create_at INTEGER NOT NULL,
                    clan_level INTEGER NOT NULL DEFAULT 1,
                    capacity INTEGER NOT NULL DEFAULT 20,
                    entry_level INTEGER NOT NULL DEFAULT 1,
                    entry_type INTEGER NOT NULL DEFAULT 2,
                    clan_logo INTEGER NOT NULL DEFAULT 1,
                    announcement TEXT NOT NULL DEFAULT '',
                    slogan TEXT NOT NULL DEFAULT '',
                    region TEXT NOT NULL DEFAULT 'BD',
                    honor_point INTEGER NOT NULL DEFAULT 1000,
                    race_point INTEGER NOT NULL DEFAULT 500,
                    extended_times INTEGER NOT NULL DEFAULT 0,
                    claimed_race_stage INTEGER NOT NULL DEFAULT 0
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS clan_members (
                    clan_id INTEGER NOT NULL,
                    account_id INTEGER NOT NULL,
                    member_type INTEGER NOT NULL DEFAULT 1,
                    join_at INTEGER NOT NULL,
                    honor_point INTEGER NOT NULL DEFAULT 0,
                    race_point INTEGER NOT NULL DEFAULT 0,
                    last_gain_rp_at INTEGER NOT NULL DEFAULT 0,
                    signin_mask INTEGER NOT NULL DEFAULT 0,
                    signin_claimed_mask INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(clan_id, account_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS clan_applicants (
                    clan_id INTEGER NOT NULL,
                    applicant_id INTEGER NOT NULL,
                    create_at INTEGER NOT NULL,
                    PRIMARY KEY(clan_id, applicant_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS match_history (
                    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    match_id INTEGER NOT NULL,
                    rank INTEGER NOT NULL,
                    player_count INTEGER NOT NULL,
                    kills INTEGER NOT NULL,
                    damage INTEGER NOT NULL,
                    survival_time INTEGER NOT NULL,
                    map_id INTEGER NOT NULL,
                    game_mode INTEGER NOT NULL,
                    match_mode INTEGER NOT NULL,
                    group_mode INTEGER NOT NULL,
                    created_at INTEGER NOT NULL,
                    headshots INTEGER NOT NULL DEFAULT 0,
                    headshot_kills INTEGER NOT NULL DEFAULT 0,
                    knockdowns INTEGER NOT NULL DEFAULT 0,
                    moving_distance INTEGER NOT NULL DEFAULT 0,
                    coins_gain INTEGER NOT NULL DEFAULT 0,
                    exp_gain INTEGER NOT NULL DEFAULT 0,
                    rp_before INTEGER NOT NULL DEFAULT 1000,
                    rp_after INTEGER NOT NULL DEFAULT 1000,
                    rp_delta INTEGER NOT NULL DEFAULT 0,
                    rank_before INTEGER NOT NULL DEFAULT 1,
                    rank_after INTEGER NOT NULL DEFAULT 1,
                    level_before INTEGER NOT NULL DEFAULT 1,
                    level_after INTEGER NOT NULL DEFAULT 1,
                    exp_before INTEGER NOT NULL DEFAULT 0,
                    exp_after INTEGER NOT NULL DEFAULT 0,
                    avatar_id INTEGER NOT NULL DEFAULT 101000001,
                    banner_id INTEGER NOT NULL DEFAULT 901000001,
                    head_pic INTEGER NOT NULL DEFAULT 902000001
                )"""
            )
            existing_prog = {r[1] for r in db.execute("PRAGMA table_info(account_progress)")}
            for col_name, col_def in (
                ("rank", "INTEGER NOT NULL DEFAULT 1"),
                ("max_rank", "INTEGER NOT NULL DEFAULT 1"),
                ("ranking_points", "INTEGER NOT NULL DEFAULT 1000"),
            ):
                if col_name not in existing_prog:
                    db.execute(f"ALTER TABLE account_progress ADD COLUMN {col_name} {col_def}")
            existing_hist = {r[1] for r in db.execute("PRAGMA table_info(match_history)")}
            for col_name, col_def in (
                ("headshots", "INTEGER NOT NULL DEFAULT 0"),
                ("headshot_kills", "INTEGER NOT NULL DEFAULT 0"),
                ("knockdowns", "INTEGER NOT NULL DEFAULT 0"),
                ("moving_distance", "INTEGER NOT NULL DEFAULT 0"),
                ("coins_gain", "INTEGER NOT NULL DEFAULT 0"),
                ("exp_gain", "INTEGER NOT NULL DEFAULT 0"),
                ("rp_before", "INTEGER NOT NULL DEFAULT 1000"),
                ("rp_after", "INTEGER NOT NULL DEFAULT 1000"),
                ("rp_delta", "INTEGER NOT NULL DEFAULT 0"),
                ("rank_before", "INTEGER NOT NULL DEFAULT 1"),
                ("rank_after", "INTEGER NOT NULL DEFAULT 1"),
                ("level_before", "INTEGER NOT NULL DEFAULT 1"),
                ("level_after", "INTEGER NOT NULL DEFAULT 1"),
                ("exp_before", "INTEGER NOT NULL DEFAULT 0"),
                ("exp_after", "INTEGER NOT NULL DEFAULT 0"),
                ("avatar_id", "INTEGER NOT NULL DEFAULT 101000001"),
                ("banner_id", "INTEGER NOT NULL DEFAULT 901000001"),
                ("head_pic", "INTEGER NOT NULL DEFAULT 902000001"),
            ):
                if col_name not in existing_hist:
                    db.execute(f"ALTER TABLE match_history ADD COLUMN {col_name} {col_def}")
            existing_sel = {r[1] for r in db.execute("PRAGMA table_info(selected_items_state)")}
            if "loadouts_json" not in existing_sel:
                db.execute("ALTER TABLE selected_items_state ADD COLUMN loadouts_json TEXT NOT NULL DEFAULT '[]'")
            db.execute(
                """CREATE TABLE IF NOT EXISTS friends (
                    account_id INTEGER NOT NULL,
                    friend_id INTEGER NOT NULL,
                    created_at INTEGER NOT NULL,
                    PRIMARY KEY (account_id, friend_id)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS friend_requests (
                    adder INTEGER NOT NULL,
                    addee INTEGER NOT NULL,
                    created_at INTEGER NOT NULL,
                    PRIMARY KEY (adder, addee)
                )"""
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.db_path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def _read_item_catalog(self) -> list[dict[str, int]]:
        data = json.loads(self.item_catalog_path.read_text(encoding="utf-8"))
        items = data.get("items", [])
        if not isinstance(items, list):
            raise ValueError("item catalog 'items' must be an array")
        clean: list[dict[str, int]] = []
        seen: set[int] = set()
        for raw in items:
            if not isinstance(raw, dict):
                raise ValueError("each item definition must be an object")
            item_id = raw.get("item_id")
            item_type = raw.get("item_type")
            subtype = raw.get("item_sub_type", 0)
            if not all(isinstance(value, int) and value >= 0 for value in (item_id, item_type, subtype)):
                raise ValueError("item definitions require non-negative integer item_id, item_type, and item_sub_type")
            if item_id in seen:
                raise ValueError(f"duplicate item_id {item_id}")
            seen.add(item_id)
            clean.append({"item_id": item_id, "item_type": item_type, "item_sub_type": subtype})
        return clean

    def _ensure_account(self, db: sqlite3.Connection, account_id: int) -> sqlite3.Row:
        default_avatar = next(
            (item["item_id"] for item in self.item_catalog if item["item_type"] == 1),
            101000001,
        )
        db.execute(
            "INSERT OR IGNORE INTO wallet(account_id, coins, gems) VALUES (?, ?, ?)",
            (account_id, STARTING_COINS, STARTING_GEMS),
        )
        db.execute(
            """INSERT OR IGNORE INTO selected_items_state(account_id, avatar_id, shows_json)
               VALUES (?, ?, ?)""",
            (account_id, default_avatar, json.dumps([DEFAULT_LOBBY_SHOW_WEAPON_ID])),
        )
        if self.unlock_all_items:
            seeded = db.execute(
                "INSERT OR IGNORE INTO inventory_seeded(account_id) VALUES (?)", (account_id,)
            ).rowcount
            if seeded:
                db.executemany(
                    """INSERT OR IGNORE INTO inventory(account_id,item_id,cnt,item_type,item_sub_type)
                       VALUES(?,?,1,?,?)""",
                    [
                        (account_id, item["item_id"], item["item_type"], item["item_sub_type"])
                        for item in self.item_catalog
                    ],
                )
        db.execute(
            """INSERT OR IGNORE INTO account_progress(
                   account_id, level, exp, clan_id, rank, max_rank, ranking_points
               ) VALUES (?, ?, ?, 0, 1, 1, ?)""",
            (account_id, STARTING_LEVEL, STARTING_EXP, RANK_STARTING_POINTS),
        )
        db.execute(
            """INSERT OR IGNORE INTO broadcast_state(account_id, broadcast_switch, closed_chests_json)
               VALUES (?, 1, '[]')""",
            (account_id,),
        )
        mail_seeded = db.execute(
            "INSERT OR IGNORE INTO mails_seeded(account_id) VALUES (?)",
            (account_id,),
        ).rowcount
        if mail_seeded:
            now_ts = int(time.time())
            db.executemany(
                """INSERT OR IGNORE INTO mails(
                       account_id, mail_id, type, title, content, receive_time, status, source, action_type, awards_json
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        account_id,
                        1001,
                        0,
                        "10,000 EXP Level-Up Pack",
                        "Claim your 10,000 EXP reward to level up instantly along with Gold and Diamonds!",
                        now_ts,
                        0,
                        1,
                        0,
                        json.dumps({"items": [{"item_id": 1102000002, "cnt": 1, "item_type": 11}, {"item_id": 1102000001, "cnt": 1, "item_type": 11}], "coins": 5000, "gems": 100, "exps": 10000}),
                    ),
                    (
                        account_id,
                        1002,
                        0,
                        "Local Server Welcome Gift",
                        "Welcome to Free Fire 1.25.3 Local Server. Enjoy Luck Royale, Guilds, Events, and Squad Mode!",
                        now_ts - 60,
                        0,
                        1,
                        0,
                        json.dumps({"items": [{"item_id": 802000001, "cnt": 5, "item_type": 8}], "coins": 10000, "gems": 200, "exps": 0}),
                    ),
                ],
            )
        has_pack3 = db.execute(
            "SELECT 1 FROM mails WHERE account_id=? AND mail_id=1003",
            (account_id,),
        ).fetchone()
        if has_pack3 is None:
            now_ts = int(time.time())
            db.execute(
                """INSERT OR IGNORE INTO mails(
                       account_id, mail_id, type, title, content, receive_time, status, source, action_type, awards_json
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    account_id,
                    1003,
                    0,
                    "10,000 EXP & Luck Royale Starter Pack",
                    "Contains 100% & 50% EXP Cards, Diamond & Gold Royale Vouchers, 10,000 Coins, 500 Diamonds, and 10,000 EXP (relog updates HUD level).",
                    now_ts,
                    0,
                    1,
                    0,
                    json.dumps(
                        {
                            "items": [
                                {"item_id": 1102000002, "cnt": 2, "item_type": 11},
                                {"item_id": 1102000001, "cnt": 2, "item_type": 11},
                                {"item_id": 802000001, "cnt": 10, "item_type": 8},
                                {"item_id": 802000000, "cnt": 10, "item_type": 8},
                            ],
                            "coins": 10000,
                            "gems": 500,
                            "exps": 10000,
                        }
                    ),
                ),
            )
        return db.execute("SELECT * FROM wallet WHERE account_id=?", (account_id,)).fetchone()

    def nickname_for(self, account_id: int, fallback: str) -> str:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            db.execute(
                "INSERT OR IGNORE INTO local_account_profile(account_id,nickname) VALUES(?,?)",
                (account_id, fallback),
            )
            row = db.execute(
                "SELECT nickname FROM local_account_profile WHERE account_id=?", (account_id,)
            ).fetchone()
        return str(row["nickname"])

    def set_nickname(self, account_id: int, nickname: str) -> str:
        clean = " ".join(nickname.split())[:24]
        if not clean:
            raise ValueError("nickname cannot be empty")
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            db.execute(
                """INSERT INTO local_account_profile(account_id,nickname) VALUES(?,?)
                   ON CONFLICT(account_id) DO UPDATE SET nickname=excluded.nickname""",
                (account_id, clean),
            )
        return clean

    def profile_state(self, account_id: int) -> dict[str, object]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            row = db.execute(
                "SELECT * FROM selected_items_state WHERE account_id=?", (account_id,)
            ).fetchone()
            outfit = db.execute(
                "SELECT skin_color,clothes_json FROM avatar_outfits WHERE account_id=? AND avatar_id=?",
                (account_id, int(row["avatar_id"])),
            ).fetchone()
        outfit = outfit or row
        return {
            "avatar_id": int(row["avatar_id"]),
            "skin_color": int(outfit["skin_color"]),
            "clothes": [int(value) for value in json.loads(outfit["clothes_json"])],
            "banner_id": int(row["banner_id"]),
            "head_pic": int(row["head_pic"]),
        }

    def profile_avatar_ids(self) -> tuple[int, ...]:
        catalog_ids = {
            int(item["item_id"])
            for item in self.item_catalog
            if int(item.get("item_type", 0)) == 1
        }
        return tuple(
            avatar_id
            for avatar_id in CLIENT_PROFILE_AVATAR_IDS
            if avatar_id in catalog_ids
        )

    def unlock_avatar(self, account_id: int, avatar_id: int) -> bool:
        item = next(
            (item for item in self.item_catalog
             if int(item.get("item_type", 0)) == 1
             and int(item["item_id"]) == int(avatar_id)),
            None,
        )
        if item is None:
            return False
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            db.execute(
                """INSERT INTO inventory(account_id,item_id,cnt,item_type,item_sub_type,item_status)
                   VALUES(?,?,1,1,?,1)
                   ON CONFLICT(account_id,item_id) DO UPDATE SET
                   cnt=MAX(inventory.cnt,1), item_type=1,
                   item_sub_type=excluded.item_sub_type, item_status=1""",
                (account_id, int(avatar_id), int(item.get("item_sub_type", 0))),
            )
        return True

    def set_profile(
        self,
        account_id: int,
        *,
        avatar_id: int | None = None,
        clothes: list[int] | None = None,
        skin_color: int | None = None,
    ) -> dict[str, object]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            current = db.execute(
                "SELECT avatar_id,skin_color,clothes_json FROM selected_items_state WHERE account_id=?",
                (account_id,),
            ).fetchone()
            target_avatar = int(avatar_id if avatar_id is not None else current["avatar_id"])
            updates: dict[str, object] = {}
            if avatar_id is not None:
                updates["avatar_id"] = target_avatar
                if target_avatar != int(current["avatar_id"]):
                    target_outfit = db.execute(
                        "SELECT skin_color,clothes_json FROM avatar_outfits WHERE account_id=? AND avatar_id=?",
                        (account_id, target_avatar),
                    ).fetchone()
                    updates["skin_color"] = int(target_outfit["skin_color"]) if target_outfit else 0
                    updates["clothes_json"] = str(target_outfit["clothes_json"]) if target_outfit else "[]"
            if clothes is not None:
                updates["clothes_json"] = json.dumps([int(value) for value in clothes])
            if skin_color is not None:
                updates["skin_color"] = int(skin_color)
            if updates:
                assignments = ", ".join(f"{key}=?" for key in updates)
                db.execute(
                    f"UPDATE selected_items_state SET {assignments} WHERE account_id=?",
                    (*updates.values(), account_id),
                )
            selected = db.execute(
                "SELECT skin_color,clothes_json FROM selected_items_state WHERE account_id=?",
                (account_id,),
            ).fetchone()
            db.execute(
                """INSERT INTO avatar_outfits(account_id,avatar_id,skin_color,clothes_json)
                   VALUES(?,?,?,?)
                   ON CONFLICT(account_id,avatar_id) DO UPDATE SET
                   skin_color=excluded.skin_color,clothes_json=excluded.clothes_json""",
                (account_id, target_avatar, int(selected["skin_color"]), str(selected["clothes_json"])),
            )
        return self.profile_state(account_id)

    def wallet_values(self, account_id: int) -> tuple[int, int]:
        with self.lock, self._connect() as db:
            wallet = self._ensure_account(db, account_id)
            return int(wallet["coins"]), int(wallet["gems"])

    def wallet_response(self, account_id: int) -> bytes:
        with self.lock, self._connect() as db:
            wallet = self._ensure_account(db, account_id)
            encoded_wallet = b"".join(
                [
                    _field_varint(1, wallet["coins"]),
                    _field_varint(2, wallet["gems"]),
                    _field_varint(3, wallet["gop_gems"]),
                    _field_varint(4, wallet["total_topup"]),
                ]
            )
        return _field_varint(1, account_id) + _field_bytes(2, encoded_wallet)

    def items_response(self, account_id: int) -> bytes:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            rows = db.execute(
                "SELECT * FROM inventory WHERE account_id=? ORDER BY item_id", (account_id,)
            ).fetchall()
        return b"".join(_field_bytes(1, _encode_item(dict(row))) for row in rows)

    def backpack_response(self, account_id: int) -> bytes:
        with self.lock, self._connect() as db:
            wallet = self._ensure_account(db, account_id)
            rows = db.execute(
                "SELECT * FROM inventory WHERE account_id=? ORDER BY item_id", (account_id,)
            ).fetchall()
        wallet_message = b"".join(
            [
                _field_varint(1, wallet["coins"]),
                _field_varint(2, wallet["gems"]),
                _field_varint(3, wallet["gop_gems"]),
                _field_varint(4, wallet["total_topup"]),
            ]
        )
        selected_items = self.selected_items_message(account_id)
        items = b"".join(_field_bytes(3, _encode_item(dict(row))) for row in rows)

        return _field_bytes(1, wallet_message) + _field_bytes(2, selected_items) + items

    def selected_items_message(self, account_id: int) -> bytes:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            row = db.execute(
                "SELECT * FROM selected_items_state WHERE account_id=?", (account_id,)
            ).fetchone()
            outfit = db.execute(
                "SELECT skin_color,clothes_json FROM avatar_outfits WHERE account_id=? AND avatar_id=?",
                (account_id, int(row["avatar_id"])),
            ).fetchone()
            loadouts = lobby_loadouts.stock(
                Account(db, account_id, {}), [int(value) for value in json.loads(row["loadouts_json"])], self.unlock_all_items
            )
        slots = [int(value) for value in json.loads(row["slots_json"])]
        outfit = outfit or row
        clothes = [int(value) for value in json.loads(outfit["clothes_json"])]
        skin_color = int(outfit["skin_color"])
        shows = [int(value) for value in json.loads(row["shows_json"])] or [DEFAULT_LOBBY_SHOW_WEAPON_ID]
        emotes = json.loads(row["emotes_json"])
        logging.info(
            "Serving selected items account=%d avatar=%d clothes=%s loadouts=%s emotes=%s",
            account_id,
            int(row["avatar_id"]),
            clothes,
            [entry["loadout_id"] for entry in loadouts],
            [(int(item["slot_id"]), int(item["emote_id"])) for item in emotes],
        )
        selected = bytearray()
        selected.extend(_field_varint(1, int(row["avatar_id"])))
        selected.extend(_field_varint(2, skin_color))
        for value in clothes:
            selected.extend(_field_varint(3, value))
        for entry in loadouts:
            selected.extend(_field_bytes(4, codec.encode("LoadoutInfo", entry)))
        selected.extend(_field_varint(5, int(row["banner_id"])))
        selected.extend(_field_varint(6, int(row["head_pic"])))
        for value in slots:
            selected.extend(_field_varint(7, value))
        encoded_emotes = bytearray()
        for item in emotes:
            encoded_emotes.extend(
                _field_bytes(
                    1,
                    _field_varint(1, int(item["slot_id"]))
                    + _field_varint(2, int(item["emote_id"])),
                )
            )


        selected.extend(_field_bytes(8, bytes(encoded_emotes)))
        for value in shows:
            selected.extend(_field_varint(9, value))
        return bytes(selected)

    def selected_items_response(
        self,
        account_id: int,
        *,
        avatar_id: int | None = None,
        clothes: list[int] | None = None,
        skin_color: int | None = None,
        slots: list[int] | None = None,
        loadouts: list[int] | None = None,
        emote: tuple[int, int] | None = None,
        head_pic: int | None = None,
        banner_id: int | None = None,
        shows: list[int] | None = None,
    ) -> bytes:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            row = db.execute(
                "SELECT * FROM selected_items_state WHERE account_id=?", (account_id,)
            ).fetchone()
            updates: dict[str, object] = {}
            if avatar_id is not None:
                updates["avatar_id"] = avatar_id
            if clothes is not None:
                updates["clothes_json"] = json.dumps(clothes)
            if skin_color is not None:
                updates["skin_color"] = skin_color
            if slots is not None:
                updates["slots_json"] = json.dumps(slots)
            if loadouts is not None:
                updates["loadouts_json"] = json.dumps(loadouts)
            if shows is not None:
                updates["shows_json"] = json.dumps(shows)
            if head_pic is not None:
                updates["head_pic"] = head_pic
            if banner_id is not None:
                updates["banner_id"] = banner_id
            if emote is not None:
                emotes = json.loads(row["emotes_json"])
                slot_id, emote_id = emote
                emotes = [item for item in emotes if int(item["slot_id"]) != slot_id]
                if emote_id:
                    emotes.append({"slot_id": slot_id, "emote_id": emote_id})
                updates["emotes_json"] = json.dumps(sorted(emotes, key=lambda item: int(item["slot_id"])))
            if updates:
                assignments = ", ".join(f"{key}=?" for key in updates)
                db.execute(
                    f"UPDATE selected_items_state SET {assignments} WHERE account_id=?",
                    (*updates.values(), account_id),
                )
        return _field_bytes(1, self.selected_items_message(account_id))

    def account_progress(self, account_id: int) -> dict[str, object]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            row = db.execute(
                """SELECT p.level, p.exp, p.clan_id, p.rank, p.max_rank, p.ranking_points,
                          COALESCE(p.need_last_season, 0) AS need_last_season,
                          COALESCE(c.clan_name, '') AS clan_name
                   FROM account_progress p
                   LEFT JOIN clans c ON c.clan_id = p.clan_id
                   WHERE p.account_id=?""",
                (account_id,),
            ).fetchone()
        return {
            "level": int(row["level"]),
            "exp": int(row["exp"]),
            "clan_id": int(row["clan_id"]),
            "clan_name": str(row["clan_name"]),
            "rank": int(row["rank"]),
            "max_rank": int(row["max_rank"]),
            "ranking_points": int(row["ranking_points"]),
            "need_last_season": int(row["need_last_season"]),
        }

    def reset_need_last_season_info(self, account_id: int) -> None:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            db.execute(
                "UPDATE account_progress SET need_last_season = 0 WHERE account_id=?",
                (account_id,),
            )

    def ranking_season_stats(self, account_id: int, season_id: int) -> dict[str, int]:
        prog = self.account_progress(account_id)
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            agg = db.execute(
                """SELECT COUNT(*) AS games,
                          SUM(CASE WHEN rank = 1 THEN 1 ELSE 0 END) AS wins,
                          SUM(CASE WHEN rank <= MAX(1, player_count / 10) THEN 1 ELSE 0 END) AS top10,
                          SUM(CASE WHEN rank <= MAX(1, player_count / 2) THEN 1 ELSE 0 END) AS top50,
                          COALESCE(SUM(survival_time), 0) AS surv,
                          COALESCE(SUM(kills), 0) AS kills,
                          COALESCE(SUM(damage), 0) AS dmg,
                          COALESCE(MAX(kills), 0) AS most_kills,
                          COALESCE(MAX(damage), 0) AS most_dmg
                   FROM match_history WHERE account_id=? AND match_mode=2""",
                (account_id,),
            ).fetchone()
        return {
            "season_id": int(season_id or RANK_SEASON_ID),
            "games_played": int(agg["games"] or 0),
            "max_rank": int(prog["max_rank"]),
            "max_ranking_points": int(prog["ranking_points"]),
            "wins": int(agg["wins"] or 0),
            "top_10_percent_times": int(agg["top10"] or 0),
            "top_50_percent_times": int(agg["top50"] or 0),
            "survival_time": int(agg["surv"] or 0),
            "moving_distance": 0,
            "kills": int(agg["kills"] or 0),
            "damage": int(agg["dmg"] or 0),
            "one_game_most_kills": int(agg["most_kills"] or 0),
            "one_game_most_damage": int(agg["most_dmg"] or 0),
            "head_shot_kills": 0,
            "revivals": 0,
        }

    def rank_state(self, account_id: int) -> dict[str, int]:
        prog = self.account_progress(account_id)
        return current_rank_state(
            db_rank=int(prog["rank"]),
            db_max_rank=int(prog["max_rank"]),
            db_points=int(prog["ranking_points"]),
        )

    def skill_ids(self) -> list[int]:
        return [
            int(item["item_id"])
            for item in self.item_catalog
            if int(item.get("item_type", 0)) == 8
        ]

    def avatar_skills_map(self, account_id: int) -> dict[int, list[tuple[int, int]]]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            rows = db.execute(
                """SELECT avatar_id, slot_id, skill_id
                   FROM avatar_skills
                   WHERE account_id=?
                   ORDER BY avatar_id, slot_id""",
                (account_id,),
            ).fetchall()
        out: dict[int, list[tuple[int, int]]] = {}
        for row in rows:
            out.setdefault(int(row["avatar_id"]), []).append(
                (int(row["slot_id"]), int(row["skill_id"]))
            )
        return out

    def unlock_skill_slot(self, account_id: int, avatar_id: int, slot_id: int) -> list[tuple[int, int]]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            db.execute(
                """INSERT INTO avatar_skills(account_id, avatar_id, slot_id, skill_id)
                   VALUES (?, ?, ?, 0)
                   ON CONFLICT(account_id, avatar_id, slot_id) DO NOTHING""",
                (account_id, int(avatar_id), int(slot_id)),
            )
            rows = db.execute(
                """SELECT slot_id, skill_id FROM avatar_skills
                   WHERE account_id=? AND avatar_id=? ORDER BY slot_id""",
                (account_id, int(avatar_id)),
            ).fetchall()
        return [(int(r["slot_id"]), int(r["skill_id"])) for r in rows]

    def equip_skill(
        self, account_id: int, avatar_id: int, slot_id: int, skill_id: int
    ) -> list[tuple[int, int]]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            db.execute(
                """INSERT INTO avatar_skills(account_id, avatar_id, slot_id, skill_id)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(account_id, avatar_id, slot_id) DO UPDATE SET
                   skill_id=excluded.skill_id""",
                (account_id, int(avatar_id), int(slot_id), int(skill_id)),
            )
            rows = db.execute(
                """SELECT slot_id, skill_id FROM avatar_skills
                   WHERE account_id=? AND avatar_id=? ORDER BY slot_id""",
                (account_id, int(avatar_id)),
            ).fetchall()
        return [(int(r["slot_id"]), int(r["skill_id"])) for r in rows]

    def player_stats_response(self, account_id: int, match_mode: int = 0) -> bytes:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            if match_mode in (1, 2):
                rows = db.execute(
                    "SELECT * FROM match_history WHERE account_id=? AND match_mode=?",
                    (account_id, int(match_mode)),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM match_history WHERE account_id=?",
                    (account_id,),
                ).fetchall()

        buckets: dict[int, list[sqlite3.Row]] = {1: [], 2: [], 4: []}
        for row in rows:
            gm = int(row["group_mode"])
            key = 2 if gm == 2 else (4 if gm == 4 else 1)
            buckets[key].append(row)

        def _encode_bucket(top_n: int, group_rows: list[sqlite3.Row]) -> bytes:
            games = len(group_rows)
            wins = sum(1 for r in group_rows if int(r["rank"]) == 1)
            kills = sum(int(r["kills"]) for r in group_rows)
            deaths = sum(0 if int(r["rank"]) == 1 else 1 for r in group_rows)
            detail = {
                "deaths": deaths,
                "top10_times": sum(1 for r in group_rows if int(r["rank"]) <= 10),
                "top_n_times": sum(1 for r in group_rows if int(r["rank"]) <= top_n),
                "distance_travelled": sum(int(r["moving_distance"]) for r in group_rows),
                "survival_time": sum(int(r["survival_time"]) for r in group_rows),
                "revives": 0,
                "highest_kills": max((int(r["kills"]) for r in group_rows), default=0),
                "damage": sum(int(r["damage"]) for r in group_rows),
                "road_kills": 0,
                "headshots": sum(int(r["headshots"]) for r in group_rows),
                "headshot_kills": sum(int(r["headshot_kills"]) for r in group_rows),
                "knock_down": sum(int(r["knockdowns"]) for r in group_rows),
                "pick_ups": games * 5,
            }
            return b"".join(
                [
                    _field_varint(1, account_id),
                    _field_varint(2, games),
                    _field_varint(3, wins),
                    _field_varint(4, kills),
                    _field_bytes(5, json.dumps(detail, separators=(",", ":"))),
                ]
            )

        return b"".join(
            [
                _field_bytes(1, _encode_bucket(10, buckets[1])),
                _field_bytes(2, _encode_bucket(5, buckets[2])),
                _field_bytes(3, _encode_bucket(3, buckets[4])),
            ]
        )

    def match_history_response(self, account_id: int, limit: int = 20) -> bytes:
        import battle

        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            nick_row = db.execute(
                "SELECT nickname FROM local_account_profile WHERE account_id=?",
                (account_id,),
            ).fetchone()
            prog = db.execute(
                """SELECT COALESCE(c.clan_name, '') AS clan_name
                   FROM account_progress p
                   LEFT JOIN clans c ON c.clan_id = p.clan_id
                   WHERE p.account_id=?""",
                (account_id,),
            ).fetchone()
            rows = db.execute(
                """SELECT * FROM match_history
                   WHERE account_id=?
                   ORDER BY history_id DESC
                   LIMIT ?""",
                (account_id, max(1, int(limit))),
            ).fetchall()

        nickname = str(nick_row["nickname"]) if nick_row else "LocalPlayer"
        clan_name = str(prog["clan_name"]) if prog else ""
        items: list[bytes] = []
        for r in rows:
            surv = int(r["survival_time"])
            end_time = int(r["created_at"])
            create_time = max(0, end_time - surv)
            full_res = battle.build_match_stats_res(
                account_id=account_id,
                match_id=int(r["match_id"]),
                rank=int(r["rank"]),
                player_count=int(r["player_count"]),
                kills=int(r["kills"]),
                damage=int(r["damage"]),
                survival_time=surv,
                headshots=int(r["headshots"]),
                headshot_kills=int(r["headshot_kills"]),
                knockdowns=int(r["knockdowns"]),
                moving_distance=int(r["moving_distance"]),
                map_id=int(r["map_id"]),
                game_mode=int(r["game_mode"]),
                match_mode=int(r["match_mode"]),
                group_mode=int(r["group_mode"]),
                avatar_id=int(r["avatar_id"]),
                banner_id=int(r["banner_id"]),
                head_pic=int(r["head_pic"]),
                clothes=[],
                clan_name=clan_name,
                nickname=nickname,
                level_before=int(r["level_before"]),
                level_after=int(r["level_after"]),
                exp_before=int(r["exp_before"]),
                exp_after=int(r["exp_after"]),
                exp_gain=int(r["exp_gain"]),
                coins_before=0,
                coins_after=int(r["coins_gain"]),
                coins_gain=int(r["coins_gain"]),
                rank_before=int(r["rank_before"]),
                rank_after=int(r["rank_after"]),
                rp_before=int(r["rp_before"]),
                rp_after=int(r["rp_after"]),
                rp_delta=int(r["rp_delta"]),
            )
            parsed = parse_proto_fields(full_res)
            income_raw = parsed.get(7, [b""])[-1]
            stats_raw = parsed.get(8, [b""])[-1]
            income_bytes = income_raw if isinstance(income_raw, bytes) else b""
            stats_bytes = stats_raw if isinstance(stats_raw, bytes) else b""
            entry = b"".join(
                [
                    _field_varint(1, int(r["match_id"])),
                    _field_varint(2, account_id),
                    _field_varint(3, create_time),
                    _field_varint(4, end_time),
                    _field_bytes(5, income_bytes),
                    _field_bytes(6, stats_bytes),
                ]
            )
            items.append(_field_bytes(1, entry))
        return b"".join(items)

    def add_exp(self, account_id: int, exp_delta: int) -> dict[str, int]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            if exp_delta > 0:
                row = db.execute(
                    "SELECT exp FROM account_progress WHERE account_id=?", (account_id,)
                ).fetchone()
                new_exp = int(row["exp"]) + int(exp_delta)
                new_level = level_for_exp(new_exp)
                db.execute(
                    "UPDATE account_progress SET exp=?, level=? WHERE account_id=?",
                    (new_exp, new_level, account_id),
                )
            else:
                row = db.execute(
                    "SELECT level, exp FROM account_progress WHERE account_id=?", (account_id,)
                ).fetchone()
                new_level, new_exp = int(row["level"]), int(row["exp"])
        return {"level": new_level, "exp": new_exp}

    def get_group(self, account_id: int) -> dict[str, object] | None:
        with self.lock:
            grp = self._groups.get(account_id)
            return dict(grp) if grp is not None else None

    def _snapshot_group(self, grp: dict[str, object]) -> dict[str, object]:
        snap = dict(grp)
        snap["members"] = {int(k): dict(v) for k, v in dict(grp.get("members", {})).items()}
        snap["map_ids"] = list(grp.get("map_ids", [1]))
        return snap


    def get_group_by_id(self, group_id: int) -> dict[str, object] | None:
        with self.lock:
            grp = self._groups_by_id.get(int(group_id))
            return self._snapshot_group(grp) if grp is not None else None

    def create_group(
        self,
        account_id: int,
        region: str,
        *,
        is_ranking_match: bool = False,
        map_ids: list[int] | None = None,
        game_mode: int = 1,
        group_mode: int = 0,
    ) -> dict[str, object]:
        with self.lock:
            aid = int(account_id)
            old = self._groups.get(aid)
            if old is not None:
                self.leave_group(aid)
            gid = aid
            now = int(time.time())
            grp: dict[str, object] = {
                "group_id": gid,
                "leader_id": aid,
                "region": region,
                "auto_group": False,
                "group_mode": int(group_mode),
                "is_ranking_match": bool(is_ranking_match),
                "map_ids": list(map_ids or [1]),
                "game_mode": int(game_mode or 1),
                "join_time": now,
                "ready": False,
                "members": {
                    aid: {"role": 1, "ready": False, "join_time": now},
                },
            }
            self._groups[aid] = grp
            self._groups_by_id[gid] = grp
            return self._snapshot_group(grp)

    def invite_to_group(self, inviter_id: int, invitee_id: int, region: str) -> dict[str, object]:
        with self.lock:
            aid = int(inviter_id)
            grp = self._groups.get(aid)
            if grp is None:
                self.create_group(aid, region, group_mode=3)
                grp = self._groups[aid]
            grp["group_mode"] = max(int(grp["group_mode"]), 1)
            self._pending_invites[int(invitee_id)] = int(grp["group_id"])
            return self._snapshot_group(grp)

    def accept_group_invite(self, invitee_id: int, group_id: int) -> dict[str, object] | None:
        with self.lock:
            aid = int(invitee_id)
            gid = int(group_id) or int(self._pending_invites.get(aid, 0))
            self._pending_invites.pop(aid, None)
            grp = self._groups_by_id.get(gid)
            if grp is None:
                return None
            max_members = modes.team_size(int(grp.get("group_mode", 0)))
            members = grp["members"]
            if aid not in members and len(members) >= max_members:
                return None
            old = self._groups.get(aid)
            if old is not None and old is not grp:
                self.leave_group(aid)
            if aid not in members:
                members[aid] = {"role": 0, "ready": False, "join_time": int(time.time())}
            self._groups[aid] = grp
            return self._snapshot_group(grp)

    def refuse_group_invite(self, invitee_id: int) -> None:
        with self.lock:
            self._pending_invites.pop(int(invitee_id), None)

    def change_group(
        self,
        account_id: int,
        region: str,
        *,
        auto_group: bool,
        group_mode: int,
        game_mode: int,
        map_ids: list[int],
        is_ranking_match: bool,
    ) -> dict[str, object]:
        with self.lock:
            aid = int(account_id)
            if aid not in self._groups:
                self.create_group(aid, region)
            grp = self._groups[aid]
            if int(grp["leader_id"]) == aid:
                grp.update(
                    auto_group=bool(auto_group),
                    group_mode=max(int(group_mode), len(grp["members"]) - 1),
                    game_mode=int(game_mode) or 1,
                    map_ids=list(map_ids) or [1],
                    is_ranking_match=bool(is_ranking_match),
                )
                for member_id, member in grp["members"].items():
                    member["ready"] = member_id == aid
            return self._snapshot_group(grp)

    def set_group_ready(self, account_id: int, ready: bool) -> dict[str, object] | None:
        with self.lock:
            aid = int(account_id)
            grp = self._groups.get(aid)
            if grp is None:
                return None
            members = grp.get("members", {})
            if aid in members:
                members[aid]["ready"] = bool(ready)
            if aid == int(grp.get("leader_id", aid)):
                grp["ready"] = bool(ready)
            return self._snapshot_group(grp)

    def leave_group(self, account_id: int) -> tuple[int, dict[str, object] | None]:
        with self.lock:
            aid = int(account_id)
            grp = self._groups.pop(aid, None)
            if grp is None:
                return 0, None
            gid = int(grp["group_id"])
            members = grp.get("members", {})
            members.pop(aid, None)
            if not members:
                self._groups_by_id.pop(gid, None)
                return gid, None
            if int(grp.get("leader_id", 0)) == aid:
                new_leader = next(iter(members.keys()))
                grp["leader_id"] = new_leader
                members[new_leader]["role"] = 1
                self._groups_by_id.pop(gid, None)
                grp["group_id"] = new_leader
                self._groups_by_id[new_leader] = grp
            return gid, self._snapshot_group(grp)

    def _encode_account_with_presence(
        self,
        account_id: int,
        region: str,
        fallback_nick: str,
        *,
        is_online: bool = False,
        in_game: bool = False,
    ) -> bytes:
        aid = int(account_id)
        prog = self.account_progress(aid)
        nick = self.nickname_for(aid, fallback_nick)
        rstate = current_rank_state(
            db_rank=int(prog["rank"]),
            db_max_rank=int(prog["max_rank"]),
            db_points=int(prog["ranking_points"]),
        )
        pstate = normalized_profile_state(self, aid)
        status = 2 if in_game else (1 if is_online else 0)
        presence = _field_varint(1, aid) + _field_bytes(2, region) + _field_varint(3, status)
        return b"".join(
            [
                _field_varint(1, aid),
                _field_varint(2, 1),
                _field_bytes(3, nick),
                _field_bytes(6, region),
                _field_varint(8, int(prog["level"])),
                _field_varint(9, int(prog["exp"])),
                _field_varint(10, int(time.time())),
                _field_varint(18, rstate["rank"]),
                _field_varint(19, rstate["points"]),
                _field_varint(23, int(pstate["banner_id"])),
                _field_varint(24, int(pstate["head_pic"])),
                _field_bytes(25, presence),
            ]
        )

    def friend_ids(self, account_id: int) -> list[int]:
        with self.lock, self._connect() as db:
            rows = db.execute(
                "SELECT friend_id FROM friends WHERE account_id = ? ORDER BY created_at DESC",
                (int(account_id),),
            ).fetchall()
        return [int(r[0]) for r in rows]

    def friend_request_adders(self, account_id: int) -> list[int]:
        with self.lock, self._connect() as db:
            rows = db.execute(
                "SELECT adder FROM friend_requests WHERE addee = ? ORDER BY created_at DESC",
                (int(account_id),),
            ).fetchall()
        return [int(r[0]) for r in rows]

    def add_friend_request(self, adder: int, addee: int) -> bool:
        a, b = int(adder), int(addee)
        if a <= 0 or b <= 0 or a == b:
            return False
        now = int(time.time())
        with self.lock, self._connect() as db:
            already = db.execute(
                "SELECT 1 FROM friends WHERE account_id = ? AND friend_id = ?",
                (a, b),
            ).fetchone()
            if already:
                return False
            db.execute(
                "INSERT OR IGNORE INTO friend_requests(adder, addee, created_at) VALUES(?,?,?)",
                (a, b, now),
            )
        return True

    def confirm_friend_request(self, adder: int, addee: int) -> None:
        a, b = int(adder), int(addee)
        now = int(time.time())
        with self.lock, self._connect() as db:
            db.execute("DELETE FROM friend_requests WHERE adder = ? AND addee = ?", (a, b))
            db.execute("DELETE FROM friend_requests WHERE adder = ? AND addee = ?", (b, a))
            db.execute("INSERT OR IGNORE INTO friends(account_id, friend_id, created_at) VALUES(?,?,?)", (a, b, now))
            db.execute("INSERT OR IGNORE INTO friends(account_id, friend_id, created_at) VALUES(?,?,?)", (b, a, now))

    def decline_friend_request(self, adder: int, addee: int) -> None:
        with self.lock, self._connect() as db:
            db.execute("DELETE FROM friend_requests WHERE adder = ? AND addee = ?", (int(adder), int(addee)))

    def remove_friend(self, remover: int, removee: int) -> None:
        a, b = int(remover), int(removee)
        with self.lock, self._connect() as db:
            db.execute("DELETE FROM friends WHERE account_id = ? AND friend_id = ?", (a, b))
            db.execute("DELETE FROM friends WHERE account_id = ? AND friend_id = ?", (b, a))

    def get_broadcast_state(self, account_id: int) -> tuple[bool, list[int]]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            row = db.execute(
                "SELECT broadcast_switch, closed_chests_json FROM broadcast_state WHERE account_id=?",
                (account_id,),
            ).fetchone()
        return bool(int(row["broadcast_switch"])), [int(x) for x in json.loads(row["closed_chests_json"])]

    def set_broadcast_switch(self, account_id: int, enabled: bool) -> None:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            db.execute(
                "UPDATE broadcast_state SET broadcast_switch=? WHERE account_id=?",
                (1 if enabled else 0, account_id),
            )

    def set_broadcast_sub_switch(self, account_id: int, chest_id: int, enabled: bool) -> None:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            row = db.execute(
                "SELECT closed_chests_json FROM broadcast_state WHERE account_id=?",
                (account_id,),
            ).fetchone()
            closed = {int(x) for x in json.loads(row["closed_chests_json"])}
            if enabled:
                closed.discard(int(chest_id))
            else:
                closed.add(int(chest_id))
            db.execute(
                "UPDATE broadcast_state SET closed_chests_json=? WHERE account_id=?",
                (json.dumps(sorted(closed)), account_id),
            )

    def _encode_award_data(self, awards: dict[str, object]) -> bytes:
        items_bytes = [
            _encode_item(
                {
                    "item_id": int(it["item_id"]),
                    "cnt": int(it.get("cnt", 1)),
                    "item_type": int(it.get("item_type", 0)),
                    "item_sub_type": int(it.get("item_sub_type", 0)),
                }
            )
            for it in awards.get("items", [])
        ]
        parts = [_field_bytes(1, b) for b in items_bytes]
        parts.append(_field_varint(2, int(awards.get("coins", 0))))
        parts.append(_field_varint(3, int(awards.get("gems", 0))))
        parts.append(_field_varint(4, int(awards.get("exps", 0))))
        return b"".join(parts)

    def battle_player_profile(
        self, account_id: int, fallback_nickname: str = "LocalPlayer"
    ) -> dict[str, object]:
        with self.lock, self._connect() as db:
            self._ensure_account(db, account_id)
            sel = db.execute(
                "SELECT * FROM selected_items_state WHERE account_id=?", (account_id,)
            ).fetchone()
            avatar_id = int(sel["avatar_id"]) if sel else 101000001
            outfit = db.execute(
                "SELECT skin_color,clothes_json FROM avatar_outfits WHERE account_id=? AND avatar_id=?",
                (account_id, avatar_id),
            ).fetchone()
            prog = db.execute(
                "SELECT level,exp,clan_id,rank,ranking_points FROM account_progress WHERE account_id=?",
                (account_id,),
            ).fetchone()
            clan_name = ""
            if prog and int(prog["clan_id"]) > 0:
                crow = db.execute(
                    "SELECT clan_name FROM clans WHERE clan_id=?", (int(prog["clan_id"]),)
                ).fetchone()
                if crow:
                    clan_name = str(crow["clan_name"])
            skill_rows = db.execute(
                "SELECT skill_id FROM avatar_skills WHERE account_id=? AND avatar_id=? AND skill_id>0 ORDER BY slot_id",
                (account_id, avatar_id),
            ).fetchall()
            nrow = db.execute(
                "SELECT nickname FROM local_account_profile WHERE account_id=?", (account_id,)
            ).fetchone()
        nick = str(nrow["nickname"]) if nrow else fallback_nickname
        clothes_src = outfit["clothes_json"] if outfit else (sel["clothes_json"] if sel else "[]")
        skin_color = int(outfit["skin_color"] if outfit else (sel["skin_color"] if sel else 0))
        rstate = current_rank_state(
            db_rank=int(prog["rank"]) if prog else 1,
            db_points=int(prog["ranking_points"]) if prog else RANK_STARTING_POINTS,
        )
        return {
            "nickname": nick,
            "avatar_id": avatar_id,
            "skin_color": skin_color,
            "clothes": [int(c) for c in json.loads(str(clothes_src))],
            "skills": [int(sr["skill_id"]) for sr in skill_rows],
            "banner_id": int(sel["banner_id"]) if sel else 901000001,
            "head_pic": int(sel["head_pic"]) if sel else 902000001,
            "clan_name": clan_name,
            "season_rank": rstate["rank"],
            "level": int(prog["level"]) if prog else 1,
            "slots": [int(s) for s in json.loads(str(sel["slots_json"]))] if sel else [],
            "loadouts": [int(s) for s in json.loads(str(sel["loadouts_json"]))] if sel else [],
            "shows": ([int(s) for s in json.loads(str(sel["shows_json"]))] if sel else []) or [DEFAULT_LOBBY_SHOW_WEAPON_ID],
            "group_name": "",
            "group_icon": 0,
        }

    def record_match_result(self, account_id: int, stats: dict[str, object]) -> dict[str, int]:
        coins_gain = max(0, int(stats.get("coins_gain", 0)))
        exp_gain = max(0, int(stats.get("exp_gain", 0)))
        match_mode = int(stats.get("match_mode", 1))
        rp_delta = int(stats.get("rp_delta", 0)) if match_mode == 2 else 0
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            wallet = self._ensure_account(db, account_id)
            prog = db.execute(
                "SELECT level,exp,rank,max_rank,ranking_points FROM account_progress WHERE account_id=?",
                (account_id,),
            ).fetchone()
            coins_before = int(wallet["coins"])
            coins_after = coins_before + coins_gain
            exp_before = int(prog["exp"]) if prog else 0
            level_before = int(prog["level"]) if prog else 1
            exp_after = exp_before + exp_gain
            level_after = level_for_exp(exp_after)
            rank_before = max(1, int(prog["rank"])) if prog else 1
            max_rank_before = max(rank_before, int(prog["max_rank"])) if prog else rank_before
            rp_before = max(RANK_STARTING_POINTS, int(prog["ranking_points"])) if prog else RANK_STARTING_POINTS
            if match_mode == 2:
                rp_after = max(RANK_STARTING_POINTS, rp_before + rp_delta)
                rank_after = _rank_for_points(rp_after)
                max_rank_after = max(max_rank_before, rank_after)
            else:
                rp_after = rp_before
                rank_after = rank_before
                max_rank_after = max_rank_before
            db.execute(
                "UPDATE wallet SET coins=? WHERE account_id=?",
                (coins_after, account_id),
            )
            db.execute(
                """UPDATE account_progress
                   SET exp=?, level=?, rank=?, max_rank=?, ranking_points=?
                   WHERE account_id=?""",
                (exp_after, level_after, rank_after, max_rank_after, rp_after, account_id),
            )
            db.execute(
                """INSERT INTO match_history(
                    account_id,match_id,rank,player_count,kills,damage,survival_time,
                    map_id,game_mode,match_mode,group_mode,created_at,
                    headshots,headshot_kills,knockdowns,moving_distance,
                    coins_gain,exp_gain,rp_before,rp_after,rp_delta,
                    rank_before,rank_after,level_before,level_after,
                    exp_before,exp_after,avatar_id,banner_id,head_pic
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    account_id,
                    int(stats.get("match_id", 0)),
                    int(stats.get("rank", 1)),
                    int(stats.get("player_count", 50)),
                    int(stats.get("kills", 0)),
                    int(stats.get("damage", 0)),
                    int(stats.get("survival_time", 0)),
                    int(stats.get("map_id", 1)),
                    int(stats.get("game_mode", 1)),
                    match_mode,
                    int(stats.get("group_mode", 0)),
                    int(time.time()),
                    int(stats.get("headshots", 0)),
                    int(stats.get("headshot_kills", 0)),
                    int(stats.get("knockdowns", 0)),
                    int(stats.get("moving_distance", 0)),
                    coins_gain,
                    exp_gain,
                    rp_before,
                    rp_after,
                    rp_after - rp_before,
                    rank_before,
                    rank_after,
                    level_before,
                    level_after,
                    exp_before,
                    exp_after,
                    int(stats.get("avatar_id", 101000001)),
                    int(stats.get("banner_id", 901000001)),
                    int(stats.get("head_pic", 902000001)),
                ),
            )
        return {
            "level_before": level_before,
            "level_after": level_after,
            "exp_before": exp_before,
            "exp_after": exp_after,
            "coins_before": coins_before,
            "coins_after": coins_after,
            "rank_before": rank_before,
            "rank_after": rank_after,
            "rp_before": rp_before,
            "rp_after": rp_after,
            "rp_delta": rp_after - rp_before,
            "max_rank_before": max_rank_before,
        }


def build_login_res(
    nickname: str,
    region: str,
    tcp_addr: str,
    tcp_port: int,
    *,
    account_id: int = DEFAULT_ACCOUNT_ID,
    coins: int = STARTING_COINS,
    gems: int = STARTING_GEMS,
    level: int = 1,
    exp: int = 0,
    clan_id: int = 0,
    rank_state: dict[str, int] | None = None,
    include_last_season: bool = False,
    elite_pass: dict[str, object] | None = None,
) -> bytes:
    now = int(time.time())
    token = f"local-session-{account_id}-{now:x}"
    pass_info = elite_pass or {}
    rank_info = build_rank_info_message(
        account_id,
        rank_state=rank_state,
        include_last_season=include_last_season,
    )
    fields = [
        _field_varint(1, account_id),
        _field_varint(2, 1),
        _field_bytes(3, region),
        _field_bytes(4, nickname),
        _field_varint(5, now),
        _field_varint(6, max(1, int(level))),
        _field_varint(7, max(0, int(exp))),
        _field_varint(8, 0),
        _field_varint(9, coins),
        _field_varint(10, gems),
        _field_bytes(14, f"{tcp_addr}:{tcp_port}"),
        _field_bytes(16, ""),
        _field_bytes(17, token),
        _field_varint(18, 86400),
        _field_varint(20, max(0, int(clan_id))),
        _field_varint(23, now),
        _field_bytes(24, region),
        _field_varint(29, int(bool(pass_info.get("owned_pass")))),
        _field_varint(30, int(pass_info.get("ep_badge", 0))),
        _field_varint(31, int(pass_info.get("badge_cnt", 0))),
        _field_varint(33, 1),
        _field_bytes(34, codec.encode("GetBasicEPInfoRes", pass_info)),
        _field_bytes(35, rank_info),
        _field_varint(37, 2),
        _field_bytes(38, ""),
    ]
    return b"".join(fields)


def build_unlock_profile_info_res(avatar_ids: list[int]) -> bytes:
    return b"".join(
        _field_bytes(
            1,
            b"".join(
                [
                    _field_varint(1, avatar_id),
                    _field_varint(2, 1),
                    _field_varint(3, 0),
                    _field_varint(4, 0),
                    _field_varint(5, 0),
                ]
            ),
        )
        for avatar_id in avatar_ids
    )


def build_login_desc_res(
    avatar_ids: list[int] | None = None,
    *,
    gacha_res: bytes = b"",
    activity_res: bytes = b"",
    advert_res: bytes = b"",
    ranking_res: bytes = b"",
    avatar_res: bytes = b"",
) -> bytes:
    profile_info = build_unlock_profile_info_res(avatar_ids or [])
    mapping = {
        1: advert_res,
        3: activity_res,
        4: gacha_res,
        5: ranking_res,
        6: profile_info,
        7: avatar_res or build_avatar_skill_slots_res(avatar_ids or []),
    }
    return b"".join(
        _field_bytes(tag, mapping.get(tag, b""))
        for tag in range(1, 14)
    )


def _catalog_ids(item_catalog: list[dict[str, int]], item_type: int) -> list[int]:
    return [
        int(item["item_id"])
        for item in item_catalog
        if int(item.get("item_type", 0)) == item_type
    ]


def build_avatar_profile(
    avatar_id: int,
    *,
    selected: bool = True,
    unlocked_level: int = 8,
    skin_color: int = 0,
    clothes: list[int] | None = None,
    equiped_skills: list[tuple[int, int]] | None = None,
) -> bytes:
    fields = [
        _field_varint(1, avatar_id),
        _field_varint(2, unlocked_level),
        _field_varint(3, skin_color),
    ]
    fields.extend(_field_varint(4, item_id) for item_id in clothes or [])
    for slot_id, skill_id in equiped_skills or []:
        slot_msg = _field_varint(1, int(slot_id)) + _field_varint(2, int(skill_id))
        fields.append(_field_bytes(5, slot_msg))
    if selected:
        fields.append(_field_varint(6, 1))
    return b"".join(fields)


def normalized_profile_state(store: LocalStore, account_id: int) -> dict[str, object]:
    profile_state = store.profile_state(account_id)
    if int(profile_state["avatar_id"]) not in store.profile_avatar_ids():
        profile_state = store.set_profile(
            account_id, avatar_id=CLIENT_PROFILE_AVATAR_IDS[0]
        )
    return profile_state


def build_profile_list_res(
    avatar_id: int,
    avatar_ids: list[int] | None = None,
    *,
    skin_color: int = 0,
    clothes: list[int] | None = None,
    skills_by_avatar: dict[int, list[tuple[int, int]]] | None = None,
) -> bytes:
    ids = list(dict.fromkeys(avatar_ids or [avatar_id]))
    if avatar_id not in ids:
        ids.insert(0, avatar_id)
    skills_map = skills_by_avatar or {}
    return b"".join(
        _field_bytes(
            1,
            build_avatar_profile(
                item_id,
                selected=item_id == avatar_id,
                skin_color=skin_color if item_id == avatar_id else 0,
                clothes=clothes if item_id == avatar_id else None,
                equiped_skills=skills_map.get(item_id),
            ),
        )
        for item_id in ids
    )


RANK_TABLE = (
    (1, "Bronze I", 1000, 1100), (2, "Bronze II", 1050, 1200), (3, "Bronze III", 1150, 1300),
    (4, "Silver I", 1250, 1400), (5, "Silver II", 1350, 1500), (6, "Silver III", 1450, 1600),
    (7, "Gold I", 1550, 1725), (8, "Gold II", 1663, 1850), (9, "Gold III", 1788, 1975),
    (10, "Gold IV", 1913, 2100), (11, "Platinum I", 2038, 2225), (12, "Platinum II", 2163, 2350),
    (13, "Platinum III", 2288, 2475), (14, "Platinum IV", 2413, 2600), (15, "Diamond I", 2538, 2750),
    (16, "Diamond II", 2675, 2900), (17, "Diamond III", 2825, 3050), (18, "Diamond IV", 2975, 3200),
    (19, "Heroic", 3125, 6500),
)
RANK_SEASON_ID = int(modes.current_season()["id"])
RANK_STARTING_POINTS = 1000
_RANK_WARNED: set[str] = set()


def _rank_for_points(points: int) -> int:
    pts = max(RANK_STARTING_POINTS, int(points))
    resolved = 1
    for rank_id, _, lower, _ in RANK_TABLE:
        if pts >= lower:
            resolved = rank_id
    return resolved


def current_rank_state(
    *,
    db_rank: int | None = None,
    db_max_rank: int | None = None,
    db_points: int | None = None,
) -> dict[str, int]:
    raw = os.environ.get("FF_RANK", "").strip()
    if raw:
        try:
            rank = int(raw)
        except ValueError:
            rank = 0
        if not 1 <= rank <= len(RANK_TABLE):
            if raw not in _RANK_WARNED:
                _RANK_WARNED.add(raw)
                logging.warning(
                    "FF_RANK=%r is not a valid rank id (the client has ids 1..%d); using 1 (Bronze I). "
                    "An invalid id is what made the lobby show Heroic.", raw, len(RANK_TABLE),
                )
            rank = 1
        max_rank = rank
        _, _, lower, upper = RANK_TABLE[rank - 1]
        points = lower
    elif db_rank is not None or db_points is not None:
        points = max(RANK_STARTING_POINTS, int(db_points if db_points is not None else RANK_STARTING_POINTS))
        rank = int(db_rank) if db_rank is not None else _rank_for_points(points)
        if not 1 <= rank <= len(RANK_TABLE):
            rank = _rank_for_points(points)
        max_rank = max(rank, min(len(RANK_TABLE), int(db_max_rank if db_max_rank is not None else rank)))
    else:
        rank = 1
        max_rank = 1
        points = RANK_STARTING_POINTS
    _, _, lower, upper = RANK_TABLE[rank - 1]
    raw_points = os.environ.get("FF_RANK_POINTS", "").strip()
    if raw_points:
        try:
            points = min(max(int(raw_points), lower), upper)
        except ValueError:
            logging.warning("FF_RANK_POINTS=%r ignored", raw_points)
    return {"rank": rank, "max_rank": max_rank, "points": points, "season_id": RANK_SEASON_ID}


def build_rank_info_message(
    account_id: int,
    *,
    rank_state: dict[str, int] | None = None,
    include_last_season: bool = False,
) -> bytes:
    state = rank_state or current_rank_state()
    fields = [
        _field_varint(1, account_id),
        _field_varint(2, state["season_id"]),
        _field_varint(3, state["rank"]),
        _field_varint(4, state["max_rank"]),
        _field_varint(5, state["points"]),
        _field_varint(6, 1),
    ]
    if include_last_season:
        last_season = b"".join([_field_varint(1, 0), _field_varint(2, 0), _field_varint(3, 0), _field_varint(4, 0)])
        fields.append(_field_bytes(7, last_season))
    fields.append(_field_varint(8, 0))
    return b"".join(fields)


def build_player_ranking_season_stats_res(account_id: int, stats: dict[str, int]) -> bytes:
    return b"".join(
        [
            _field_varint(1, account_id),
            _field_varint(2, stats["season_id"]),
            _field_varint(3, stats["games_played"]),
            _field_varint(4, stats["max_rank"]),
            _field_varint(5, stats["max_ranking_points"]),
            _field_varint(6, stats["wins"]),
            _field_varint(7, stats["top_10_percent_times"]),
            _field_varint(8, stats["top_50_percent_times"]),
            _field_varint(9, stats["survival_time"]),
            _field_varint(10, stats["moving_distance"]),
            _field_varint(11, stats["kills"]),
            _field_varint(12, stats["damage"]),
            _field_varint(13, stats["one_game_most_kills"]),
            _field_varint(14, stats["one_game_most_damage"]),
            _field_varint(15, stats["head_shot_kills"]),
            _field_varint(16, stats["revivals"]),
        ]
    )


def build_avatar_skill_slots_res(avatar_ids: list[int]) -> bytes:
    infos: list[bytes] = []
    for avatar_id in avatar_ids:
        for slot_id in (1, 2, 3):
            infos.append(
                _field_bytes(
                    1,
                    b"".join(
                        [
                            _field_varint(1, int(avatar_id)),
                            _field_varint(2, slot_id),
                            _field_varint(3, 0),
                            _field_varint(4, 2000 * slot_id),
                        ]
                    ),
                )
            )
    return b"".join(infos)


def build_account_info_basic(
    account_id: int,
    nickname: str,
    region: str,
    *,
    banner_id: int = 0,
    head_pic: int = 0,
    level: int = 1,
    exp: int = 0,
    clan_name: str = "",
    rank_state: dict[str, int] | None = None,
) -> bytes:
    rstate = rank_state or current_rank_state()
    fields = [
        _field_varint(1, account_id),
        _field_bytes(3, nickname),
        _field_bytes(5, region),
        _field_varint(6, max(1, int(level))),
        _field_varint(7, max(0, int(exp))),
        _field_varint(11, banner_id),
        _field_varint(12, head_pic),
        _field_varint(14, rstate["rank"]),
        _field_varint(15, rstate["points"]),
        _field_varint(20, rstate["season_id"]),
        _field_varint(23, 1),
    ]
    if clan_name:
        fields.append(_field_bytes(13, clan_name))
    return b"".join(fields)


def build_player_personal_show_res(
    account_id: int,
    nickname: str,
    region: str,
    avatar_id: int,
    *,
    skin_color: int = 0,
    clothes: list[int] | None = None,
    equiped_skills: list[tuple[int, int]] | None = None,
    banner_id: int = 0,
    head_pic: int = 0,
    level: int = 1,
    exp: int = 0,
    clan_name: str = "",
    rank_state: dict[str, int] | None = None,
    clan_basic_info: bytes = b"",
    captain_basic_info: bytes = b"",
    pet: dict[str, object] | None = None,
) -> bytes:
    basic = build_account_info_basic(
        account_id,
        nickname,
        region,
        banner_id=banner_id,
        head_pic=head_pic,
        level=level,
        exp=exp,
        clan_name=clan_name,
        rank_state=rank_state,
    )
    fields = [
        _field_bytes(1, basic),
        _field_bytes(
            2,
            build_avatar_profile(
                avatar_id,
                skin_color=skin_color,
                clothes=clothes,
                equiped_skills=equiped_skills,
            ),
        ),
    ]
    if clan_basic_info:
        fields.append(_field_bytes(6, clan_basic_info))
    if captain_basic_info:
        fields.append(_field_bytes(7, captain_basic_info))
    if pet:
        fields.append(_field_bytes(8, codec.encode("PetInfo", pet)))
    return b"".join(fields)


def build_collection_hide_res() -> bytes:
    return _field_varint(1, 0)


def _encode_award_desc(award_id: int, award_num: int, award_type: int = 1) -> bytes:
    return b"".join(
        [
            _field_varint(1, award_type),
            _field_varint(2, award_id),
            _field_varint(3, award_num),
            _field_varint(4, 0),
            _field_varint(5, 0),
            _field_varint(6, 0),
        ]
    )


def build_player_ranking_info_res(
    account_id: int,
    *,
    rank_state: dict[str, int] | None = None,
    include_last_season: bool = False,
) -> bytes:
    return build_rank_info_message(account_id, rank_state=rank_state, include_last_season=include_last_season)


def build_skill_list_res(account_id: int, skill_ids: list[int] | None = None) -> bytes:
    parts = [_field_varint(1, account_id)]
    for sid in skill_ids or []:
        parts.append(_field_varint(2, int(sid)))
    return b"".join(parts)


def build_login_profile_res(
    account_id: int,
    avatar_id: int,
    avatar_ids: list[int] | None = None,
    *,
    skin_color: int = 0,
    clothes: list[int] | None = None,
    skills_by_avatar: dict[int, list[tuple[int, int]]] | None = None,
    skill_ids: list[int] | None = None,
    pet: dict[str, object] | None = None,
) -> bytes:
    profile_res = build_profile_list_res(
        avatar_id,
        avatar_ids,
        skin_color=skin_color,
        clothes=clothes,
        skills_by_avatar=skills_by_avatar,
    )
    skill_res = build_skill_list_res(account_id, skill_ids=skill_ids)
    return b"".join(
        [
            _field_bytes(1, profile_res),
            _field_bytes(2, skill_res),
            _field_bytes(3, codec.encode("PetInfo", pet or {})),
        ]
    )


def build_platform_profile_res(account_id: int, nickname: str) -> bytes:
    return b"".join(
        [
            _field_bytes(1, str(account_id)),
            _field_varint(2, 0),
            _field_bytes(3, nickname),
            _field_bytes(4, b""),
        ]
    )


def _read_varint(buf: bytes, pos: int) -> tuple[int, int]:
    value = shift = 0
    while pos < len(buf) and shift < 70:
        byte = buf[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, pos
        shift += 7
    raise ValueError("truncated varint")


def protobuf_field_numbers(buf: bytes) -> list[int]:
    tags: list[int] = []
    pos = 0
    while pos < len(buf):
        key, pos = _read_varint(buf, pos)
        tag, wire = key >> 3, key & 7
        if tag == 0:
            raise ValueError("invalid protobuf tag 0")
        tags.append(tag)
        if wire == 0:
            _, pos = _read_varint(buf, pos)
        elif wire == 1:
            pos += 8
        elif wire == 2:
            size, pos = _read_varint(buf, pos)
            pos += size
        elif wire == 5:
            pos += 4
        else:
            raise ValueError(f"unsupported protobuf wire type {wire}")
        if pos > len(buf):
            raise ValueError("truncated protobuf field")
    return tags


def protobuf_tag_text(buf: bytes) -> str:
    if not buf:
        return "none"
    try:
        return ",".join(map(str, protobuf_field_numbers(buf)))
    except ValueError:
        return "invalid-protobuf"


def frame(cmd: int, region: int, body: bytes = b"") -> bytes:
    if cmd == 2 and not body:
        return bytes((cmd & 0xFF,))
    return bytes((cmd & 0xFF,)) + struct.pack("!I", len(body)) + body


def server_message_frame(cmd: int, body: bytes = b"", region: int = 0) -> bytes:
    if os.environ.get("FF_TCP_APP_FRAME", "noregion").strip().lower() == "region":
        return bytes((cmd & 0xFF, region & 0xFF)) + struct.pack("!I", len(body)) + body
    return bytes((cmd & 0xFF,)) + struct.pack("!I", len(body)) + body


def recv_exact(sock: socket.socket, size: int) -> bytes | None:
    chunks = bytearray()
    while len(chunks) < size:
        part = sock.recv(size - len(chunks))
        if not part:
            return None
        chunks.extend(part)
    return bytes(chunks)


def build_group_member_info(
    store: LocalStore | None,
    account_id: int,
    region: str,
    fallback_nickname: str = "LocalPlayer",
    *,
    join_time: int = 0,
    ready: bool = False,
    role: int = 1,
) -> bytes:
    if store is not None:
        nick = store.nickname_for(account_id, fallback_nickname)
        prog = store.account_progress(account_id)
        rank_state = current_rank_state(
            db_rank=int(prog["rank"]),
            db_max_rank=int(prog["max_rank"]),
            db_points=int(prog["ranking_points"]),
        )
        prof = normalized_profile_state(store, account_id)
        level = int(prog["level"])
        avatar_id = int(prof["avatar_id"])
        skin_color = int(prof["skin_color"])
        clothes = [int(x) for x in prof["clothes"]]
        banner_id = int(prof["banner_id"])
        head_pic = int(prof["head_pic"])
        shows = [int(x) for x in prof.get("shows", [])]
        pet = pets.carried(store, account_id)
    else:
        pet = None
        nick = fallback_nickname
        level = 1
        avatar_id = CLIENT_PROFILE_AVATAR_IDS[0]
        rank_state = current_rank_state()
        skin_color = 0
        clothes = []
        banner_id = 0
        head_pic = 0
        shows = []
    return b"".join(
        [
            _field_varint(1, account_id),
            _field_bytes(2, nick),
            _field_bytes(3, region),
            _field_varint(4, join_time or int(time.time())),
            _field_varint(5, level),
            _field_varint(6, avatar_id),
            _field_varint(7, skin_color),
            _pack_uints(8, clothes),
            _field_varint(9, 1 if ready else 0),
            _field_varint(10, rank_state["rank"]),
            _field_varint(11, rank_state["points"]),
            _field_varint(12, banner_id),
            _field_varint(13, head_pic),
            _field_varint(14, role),
            _pack_uints(15, shows),
            _field_bytes(16, codec.encode("GroupMemberPetInfo", {name: pet[name] for name in ("id", "name", "level")})) if pet else b"",
        ]
    )


def build_group_info(
    store: LocalStore | None,
    account_id: int,
    group_state: dict[str, object],
    fallback_nickname: str = "LocalPlayer",
) -> bytes:
    region_str = str(group_state.get("region", "ASIA"))
    members_map = group_state.get("members")
    if isinstance(members_map, dict) and members_map:
        member_chunks = [
            _field_bytes(
                6,
                build_group_member_info(
                    store,
                    int(mid),
                    region_str,
                    fallback_nickname,
                    join_time=int(minfo.get("join_time", int(time.time()))),
                    ready=(True if int(minfo.get("role", 1 if int(mid) == int(group_state.get("leader_id", account_id)) else 0)) == 1 else bool(minfo.get("ready", False))),
                    role=int(minfo.get("role", 1 if int(mid) == int(group_state.get("leader_id", account_id)) else 0)),
                ),
            )
            for mid, minfo in members_map.items()
        ]
    else:
        member_chunks = [
            _field_bytes(
                6,
                build_group_member_info(
                    store,
                    account_id,
                    region_str,
                    fallback_nickname,
                    join_time=int(group_state.get("join_time", int(time.time()))),
                    ready=True,
                    role=1,
                ),
            )
        ]
    map_ids = [int(m) for m in group_state.get("map_ids", [1])] or [1]
    return b"".join(
        [
            _field_varint(1, int(group_state["group_id"])),
            _field_bytes(2, region_str),
            _field_varint(3, 1 if group_state.get("auto_group") else 0),
            _field_varint(4, int(group_state.get("group_mode", 0))),
            _field_varint(5, 1 if group_state.get("is_ranking_match") else 0),
            *member_chunks,
            _pack_uints(7, map_ids),
            _field_varint(8, int(group_state.get("game_mode", 1))),
        ]
    )


class LobbyTCPHandler(socketserver.BaseRequestHandler):
    def _handle_group_tcp(
        self,
        sock: socket.socket,
        region: int,
        account_id: int,
        app_command: int,
        content: bytes,
    ) -> None:
        store: LocalStore | None = getattr(self.server, "store", None)
        region_str = str(getattr(self.server, "region", "BD"))
        fallback_nick = str(getattr(self.server, "nickname", "LocalPlayer"))
        req = parse_proto_fields(content) if content else {}
        acct = account_id or DEFAULT_ACCOUNT_ID

        def send_group(reply_cmd: int, payload: bytes, ret: int = 0) -> None:
            notify = build_tcp_message_notify(
                account_id=acct,
                protocol=5,
                command=reply_cmd,
                content=payload,
                ret=ret,
            )
            sock.sendall(server_message_frame(5, notify, region))

        if app_command == 1:
            create = codec.decode("GroupCreateReq", content)
            grp = store.create_group(
                acct,
                region_str,
                is_ranking_match=create["is_ranking_match"],
                map_ids=create["map_ids"],
                game_mode=create["game_mode"],
                group_mode=create["group_mode"],
            )
            send_group(1, build_group_info(store, acct, grp, fallback_nick))
            logging.info("TCP_GROUP CREATE account=%d %s", acct, create)
            return

        def broadcast_group(cmd_id: int, grp_obj: dict[str, object], payload: bytes) -> None:
            members = grp_obj.get("members") or {acct: {}}
            tcp_srv = self.server if isinstance(self.server, ThreadedTCPServer) else None
            for mid in members:
                mid_int = int(mid)
                if mid_int == acct:
                    send_group(cmd_id, payload)
                elif tcp_srv is not None:
                    tcp_srv.push_notify(mid_int, 5, cmd_id, payload)

        if app_command == 2:
            invitee_id = _scalar(req, 1, 0)
            if store is not None and invitee_id > 0:
                grp = store.invite_to_group(acct, invitee_id, region_str)
                inviter_info = build_group_member_info(store, acct, region_str, fallback_nick, role=1)
                map_ids = [int(m) for m in grp.get("map_ids", [1])] or [1]
                invite_ntf = b"".join([
                    _field_varint(1, int(grp["group_id"])),
                    _field_bytes(2, inviter_info),
                    _field_varint(3, 1 if grp.get("is_ranking_match") else 0),
                    _pack_uints(4, map_ids),
                    _field_varint(5, int(grp.get("game_mode", 1))),
                    _field_varint(6, int(grp.get("group_mode", 3))),
                ])
                if isinstance(self.server, ThreadedTCPServer):
                    self.server.push_notify(invitee_id, 5, 3, invite_ntf)
                send_group(2, build_group_info(store, acct, grp, fallback_nick))
                logging.info("TCP_GROUP INVITE inviter=%d invitee=%d group_id=%s", acct, invitee_id, grp["group_id"])
            return

        if app_command == 4:
            gid = _scalar(req, 1, 0)
            grp = store.accept_group_invite(acct, gid) if store is not None else None
            if grp is not None:
                info_bytes = build_group_info(store, acct, grp, fallback_nick)
                broadcast_group(6, grp, info_bytes)
                broadcast_group(14, grp, info_bytes)
                logging.info("TCP_GROUP ACCEPT account=%d group_id=%s members=%s", acct, grp["group_id"], list((grp.get("members") or {}).keys()))
            else:
                send_group(4, b"", ret=8 if store.get_group_by_id(gid) else 2)
            return

        if app_command == 5:
            if store is not None:
                store.refuse_group_invite(acct)
            send_group(5, b"")
            return

        if app_command == 17:
            change = codec.decode("GroupChangeReq", content)
            grp = store.change_group(
                acct,
                region_str,
                auto_group=change["auto_group"],
                group_mode=change["group_mode"],
                game_mode=change["game_mode"],
                map_ids=change["map_ids"],
                is_ranking_match=change["is_ranking_match"],
            )
            send_group(17, b"")
            broadcast_group(18, grp, build_group_info(store, acct, grp, fallback_nick))
            logging.info("TCP_GROUP CHANGE account=%d %s", acct, change)
            return

        if app_command == 7:
            gid = acct
            remaining_grp = None
            if store is not None:
                gid, remaining_grp = store.leave_group(acct)
                gid = gid or acct
            send_group(7, b"")
            if remaining_grp is not None:
                rem_info = build_group_info(store, int(remaining_grp.get("leader_id", gid)), remaining_grp, fallback_nick)
                leave_ntf = _field_varint(1, acct) + _field_varint(2, 0) + _field_bytes(3, rem_info)
                broadcast_group(8, remaining_grp, leave_ntf)
                broadcast_group(14, remaining_grp, rem_info)
            logging.info("TCP_GROUP LEAVE account=%d group_id=%d", acct, gid)
            return

        if app_command == 9:
            grp = store.get_group(acct) if store is not None else None
            if grp is None and store is not None:
                grp = store.create_group(acct, region_str)
            if grp is not None:
                send_group(9, b"")
                broadcast_group(10, grp, build_group_info(store, acct, grp, fallback_nick))
                tcp_srv = self.server if isinstance(self.server, ThreadedTCPServer) else None
                battle_srv = getattr(tcp_srv, "battle_server", None) if tcp_srv is not None else None
                if tcp_srv is not None and battle_srv is not None:
                    map_ids = [int(m) for m in (grp.get("map_ids") or [1])] or [1]
                    is_ranked = bool(grp.get("is_ranking_match", False))
                    sel_map = modes.pick_map(map_ids, is_ranked)
                    member_ids = [int(m) for m in (grp.get("members") or {acct: {}}).keys()]
                    if acct not in member_ids:
                        member_ids.insert(0, acct)
                    tcp_srv.enqueue_matchmaking(
                        account_id=acct,
                        member_ids=member_ids,
                        map_id=sel_map,
                        game_mode=int(grp.get("game_mode", 1)),
                        match_mode=(2 if is_ranked else 1),
                        group_mode=int(grp.get("group_mode", 1)),
                        auto_group=bool(grp.get("auto_group", False)),
                        server_addr=self._battle_server_addr(sock),
                    )
            return

        if app_command == 11:
            grp = store.get_group(acct) if store is not None else None
            tcp_srv = self.server if isinstance(self.server, ThreadedTCPServer) else None
            if tcp_srv is not None:
                tcp_srv.cancel_matchmaking_queue(acct)
                battle_srv = getattr(tcp_srv, "battle_server", None)
                if battle_srv is not None:
                    battle_srv.cancel_matchmaking(acct)
            if grp is not None:
                member = build_group_member_info(store, acct, region_str, fallback_nick, ready=bool(grp.get("ready")))
                stop_ntf = _field_bytes(1, member) + _field_bytes(2, build_group_info(store, acct, grp, fallback_nick))
                broadcast_group(12, grp, stop_ntf)
            return

        if app_command == 14:
            grp = store.get_group(acct) if store is not None else None
            if grp is not None:
                send_group(14, build_group_info(store, acct, grp, fallback_nick))
            else:
                send_group(13, _field_varint(1, acct) + _field_varint(2, 0) + _field_varint(3, 0))
            return

        if app_command == 15:
            ready = codec.decode("GroupReadyReq", content)["ready"]
            grp = store.set_group_ready(acct, ready)
            if grp is None:
                send_group(15, b"", ret=2)
                return
            info = build_group_info(store, acct, grp, fallback_nick)
            send_group(15, info)
            broadcast_group(16, grp, info)
            return

        logging.warning("TCP_GROUP UNHANDLED command=%d account=%d content_tags=%s", app_command, acct, protobuf_tag_text(content))

    def _handle_room_tcp(self, sock: socket.socket, region: int, account_id: int, command: int, content: bytes) -> None:
        self.server.active_sessions[f"battle:{account_id}"] = self._battle_server_addr(sock)
        try:
            reply = self.server.rooms.handle(account_id, command, content)
        except ValueError as exc:
            logging.warning("TCP_ROOM malformed request: %s", exc)
            return
        if reply is None:
            logging.warning("TCP_ROOM UNHANDLED command=%d account=%d", command, account_id)
            return
        ret, payload = reply
        notify = build_tcp_message_notify(account_id, rooms.PROTOCOL, command, payload, ret=ret)
        sock.sendall(server_message_frame(rooms.PROTOCOL, notify, region))
        logging.info("TCP_ROOM command=%d account=%d ret=%d", command, account_id, ret)

    def _detect_lan_udp_host(self) -> str:
        cached = str(getattr(self.server, "_detected_battle_host", "")).strip()
        if cached:
            return cached
        resolved = ""
        try:
            probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            probe.connect(("8.8.8.8", 80))
            resolved = probe.getsockname()[0]
            probe.close()
        except OSError:
            resolved = "127.0.0.1"
        self.server._detected_battle_host = resolved
        logging.info("Resolved LAN UDP battle host -> %s", resolved)
        return resolved

    def _battle_server_addr(self, sock: socket.socket) -> str:
        battle_srv: BattleServer | None = getattr(self.server, "battle_server", None)
        port = battle_srv.port if battle_srv is not None else DEFAULT_BATTLE_PORT
        override = str(getattr(self.server, "battle_host", "") or os.environ.get("FF_BATTLE_HOST", "")).strip()
        if override:
            return f"{override}:{port}"
        try:
            peer_ip = sock.getpeername()[0]
        except OSError:
            peer_ip = ""
        sessions_map = getattr(self.server, "active_sessions", {})
        http_host = str(sessions_map.get(f"host:{peer_ip}") or "").strip()
        try:
            local_ip = sock.getsockname()[0]
        except OSError:
            local_ip = "127.0.0.1"
        if local_ip in ("127.0.0.1", "::1", "0.0.0.0"):
            return f"{self._detect_lan_udp_host()}:{port}"
        if http_host and http_host not in ("127.0.0.1", "localhost", "0.0.0.0"):
            return f"{http_host}:{port}"
        return f"{local_ip}:{port}"

    def _register_client(self, account_id: int, sock: socket.socket, region: int) -> None:
        if isinstance(self.server, ThreadedTCPServer):
            self.server.register_client(account_id, sock, region)

    def handle(self) -> None:
        peer = self.client_address[0]
        logging.info("TCP connected from %s", peer)
        sock: socket.socket = self.request
        sock.settimeout(45)
        registered_aid = DEFAULT_ACCOUNT_ID
        self._register_client(registered_aid, sock, 0)
        try:
            while True:
                prefix = recv_exact(sock, 2)
                if prefix is None:
                    logging.info("TCP peer closed")
                    return
                cmd, region = prefix[0], prefix[1]
                if cmd == 2:
                    size = 0
                    body = b""
                else:
                    length_bytes = recv_exact(sock, 4)
                    if length_bytes is None:
                        logging.warning("TCP truncated frame header cmd=%d region=%d", cmd, region)
                        return
                    size = struct.unpack("!I", length_bytes)[0]
                    if size > MAX_PACKET:
                        little_size = struct.unpack("<I", length_bytes)[0]
                        if little_size > MAX_PACKET:
                            logging.warning("TCP invalid frame header cmd=%d region=%d; closing", cmd, region)
                            return
                        size = little_size
                        logging.warning("TCP frame length looked little-endian; using %d", size)
                    body = recv_exact(sock, size)
                    if body is None:
                        logging.warning("TCP truncated body cmd=%d expected=%d", cmd, size)
                        return
                logging.info("TCP packet cmd=%d region=%d payload_bytes=%d", cmd, region, size)
                if cmd == 1:
                    sock.sendall(frame(1, region))
                    logging.info("TCP sent empty TCP_INIT confirmation")
                    sock.sendall(frame(2, region))
                    logging.info("TCP sent initial TCP_HEARTBEAT; client requires it to confirm the server")
                    logging.info("TCP_INIT acknowledged; waiting for an app-level request")
                elif cmd == 2:
                    sock.sendall(frame(2, region))
                    logging.debug("TCP echoed heartbeat")
                elif cmd >= 3:
                    try:
                        fields = parse_proto_fields(body)
                        is_proto_req = (
                            1 in fields
                            and not any(tag in fields for tag in (3, 4, 5))
                            and (2 not in fields or isinstance(fields[2][-1], bytes))
                        )
                        sessions_map = getattr(self.server, "active_sessions", {})
                        resolved_aid = int(sessions_map.get(peer) or sessions_map.get("_latest") or DEFAULT_ACCOUNT_ID)
                        if is_proto_req:
                            app_command = _scalar(fields, 1, -1)
                            content = fields[2][-1] if 2 in fields else b""
                            protocol = cmd
                            ret = 0
                            account_id = resolved_aid
                            envelope_kind = "ProtoReq"
                        else:
                            protocol = _scalar(fields, 2, -1)
                            app_command = _scalar(fields, 4, -1)
                            ret = _scalar(fields, 3, 0)
                            account_id = _scalar(fields, 1, 0) or resolved_aid
                            content_values = fields.get(5, [])
                            content = content_values[-1] if content_values and isinstance(content_values[-1], bytes) else b""
                            envelope_kind = "MessageNotify"
                    except (ValueError, IndexError) as exc:
                        logging.warning("TCP_USER malformed request: %s", exc)
                        continue
                    if account_id != registered_aid:
                        registered_aid = account_id
                    self._register_client(registered_aid, sock, region)

                    if envelope_kind == "ProtoReq":
                        logging.info(
                            "TCP_USER received ProtoReq cmd=%d command=%d inferred_protocol=%d content_bytes=%d content_tags=%s",
                            cmd,
                            app_command,
                            protocol,
                            len(content),
                            protobuf_tag_text(content),
                        )

                    if protocol == 5:
                        try:
                            self._handle_group_tcp(sock, region, account_id, app_command, content)
                        except ValueError as exc:
                            logging.warning("TCP_GROUP malformed request: %s", exc)
                        continue

                    if protocol == rooms.PROTOCOL:
                        self._handle_room_tcp(sock, region, account_id, app_command, content)
                        continue

                    if protocol == 18:
                        try:
                            cfields = parse_proto_fields(content) if content else {}
                        except ValueError:
                            cfields = {}
                        tcp_srv = self.server if isinstance(self.server, ThreadedTCPServer) else None
                        store_chat: LocalStore | None = getattr(self.server, "store", None)
                        if app_command in (3, 4):
                            notify = build_tcp_message_notify(account_id, 18, app_command, b"")
                            sock.sendall(server_message_frame(18, notify, region))
                        elif app_command == 1:
                            ch_id = _scalar(cfields, 2, 0)
                            ch_type = _scalar(cfields, 3, 0)
                            msg_text = _str_field(cfields, 4)
                            grp_id = _scalar(cfields, 6, 0)
                            now_ts = int(time.time())
                            msg_ntf = b"".join([
                                _field_varint(1, account_id),
                                _field_varint(2, ch_id),
                                _field_varint(3, ch_type),
                                _field_bytes(4, msg_text),
                                _field_varint(5, now_ts),
                                _field_varint(6, grp_id),
                            ])
                            targets: set[int] = {account_id}
                            if ch_type == 0 and store_chat is not None:
                                grp = store_chat.get_group(account_id) or store_chat.get_group_by_id(grp_id or ch_id)
                                if grp is not None:
                                    targets.update(int(m) for m in (grp.get("members") or {}).keys())
                            elif ch_type == 1 and tcp_srv is not None:
                                targets.update(tcp_srv.lobby.guild.mates(account_id))
                            elif ch_type == 2 and ch_id > 0:
                                targets.add(int(ch_id))
                            elif tcp_srv is not None:
                                with tcp_srv._clients_lock:
                                    targets.update(tcp_srv._active_clients.keys())
                            for tid in targets:
                                if tid == account_id:
                                    sock.sendall(server_message_frame(18, build_tcp_message_notify(tid, 18, 2, msg_ntf), region))
                                elif tcp_srv is not None:
                                    tcp_srv.push_notify(tid, 18, 2, msg_ntf)
                        continue

                    if protocol == 15:
                        try:
                            pfields = parse_proto_fields(content) if content else {}
                        except ValueError:
                            pfields = {}
                        req_ids = _packed_uints(pfields, 1)
                        list_type = _scalar(pfields, 2, 0)
                        tcp_srv = self.server if isinstance(self.server, ThreadedTCPServer) else None
                        online_ids = set(tcp_srv._active_clients.keys()) if tcp_srv is not None else {account_id}
                        region_str = str(getattr(self.server, "region", "ASIA"))
                        pchunks = []
                        for pid in req_ids:
                            st = 1 if int(pid) in online_ids else 0
                            pchunks.append(_field_bytes(1, _field_varint(1, int(pid)) + _field_bytes(2, region_str) + _field_varint(3, st)))
                        pres_res = b"".join(pchunks) + _field_varint(2, list_type)
                        sock.sendall(server_message_frame(15, build_tcp_message_notify(account_id, 15, app_command, pres_res), region))
                        continue

                    battle_srv: BattleServer | None = getattr(self.server, "battle_server", None)
                    store: LocalStore | None = getattr(self.server, "store", None)

                    if protocol == 3 and app_command == 7:
                        response = modes.opening_info(codec.decode("GameOpeningInfoReq", content)["language"] or "en")
                        notify = build_tcp_message_notify(
                            account_id=account_id,
                            protocol=protocol,
                            command=app_command,
                            content=response,
                        )
                        framed = server_message_frame(3, notify, region)
                        sock.sendall(framed)
                    elif protocol == 3 and app_command in (1, 3):
                        solo_start = app_command == 1
                        start = codec.decode("MatchmakingStartReq" if solo_start else "MatchmakingGroupStartReq", content)
                        map_ids = start["map_ids"]
                        game_mode = start["game_mode"] or 1
                        is_ranking_match = start["is_ranking_match"]
                        group_mode = 0 if solo_start else start["group_mode"]

                        selected_map = modes.pick_map(map_ids, is_ranking_match)
                        match_mode = 2 if is_ranking_match else 1
                        notify = build_tcp_message_notify(
                            account_id=account_id,
                            protocol=protocol,
                            command=app_command,
                            content=b"",
                        )
                        sock.sendall(server_message_frame(3, notify, region))

                        if battle_srv is not None:
                            grp = store.get_group(account_id) if store is not None else None
                            member_ids = [int(m) for m in (grp.get("members") or {account_id: {}}).keys()] if grp is not None else [account_id]
                            if account_id not in member_ids:
                                member_ids.insert(0, account_id)
                            auto_group = bool(grp.get("auto_group", False)) if grp is not None else False
                            eff_group_mode = int(grp["group_mode"]) if grp is not None and solo_start else group_mode
                            saddr = self._battle_server_addr(sock)
                            tcp_srv = self.server if isinstance(self.server, ThreadedTCPServer) else None
                            if tcp_srv is not None:
                                tcp_srv.enqueue_matchmaking(
                                    account_id=account_id,
                                    member_ids=member_ids,
                                    map_id=selected_map,
                                    game_mode=game_mode,
                                    match_mode=match_mode,
                                    group_mode=eff_group_mode,
                                    auto_group=auto_group,
                                    server_addr=saddr,
                                )
                    elif protocol == 3 and app_command in (2, 4, 6, 9):
                        if isinstance(self.server, ThreadedTCPServer):
                            self.server.cancel_matchmaking_queue(account_id)
                        if battle_srv is not None:
                            battle_srv.cancel_matchmaking(account_id)
                        notify = build_tcp_message_notify(account_id, 3, app_command, b"")
                        sock.sendall(server_message_frame(3, notify, region))
                        logging.info("TCP MATCHMAKING cancel/drop/clear command=%d account=%d", app_command, account_id)
                    elif protocol == 3 and app_command == 8:
                        info = battle_srv.reconnect_info(account_id) if battle_srv else None
                        resp = build_check_ingame_player_res(
                            in_match=bool(info),
                            reconnect_ntf=info["ntf_bytes"] if info else b"",
                        )
                        notify = build_tcp_message_notify(account_id, 3, 8, resp)
                        sock.sendall(server_message_frame(3, notify, region))
                    elif protocol == 17 and app_command == 1:
                        info = battle_srv.reconnect_info(account_id) if battle_srv else None
                        if info:
                            notify = build_tcp_message_notify(account_id, 17, 3, info["ntf_bytes"])
                        else:
                            notify = build_tcp_message_notify(account_id, 17, 1, b"", ret=1)
                        sock.sendall(server_message_frame(17, notify, region))
                    elif protocol == 17 and app_command == 2:
                        if battle_srv is not None:
                            battle_srv.cancel_matchmaking(account_id)
                        notify = build_tcp_message_notify(account_id, 17, 2, b"")
                        sock.sendall(server_message_frame(17, notify, region))
                    else:
                        logging.warning(
                            "TCP_USER UNHANDLED (no reply sent) kind=%s protocol=%d command=%d ret=%d account=%d content_bytes=%d content_tags=%s",
                            envelope_kind,
                            protocol,
                            app_command,
                            ret,
                            account_id,
                            len(content),
                            protobuf_tag_text(content),
                        )
        except (OSError, TimeoutError) as exc:
            logging.info("TCP session ended: %s", exc.__class__.__name__)
        finally:
            if isinstance(self.server, ThreadedTCPServer):
                self.server.unregister_client(registered_aid, sock)


class ThreadedTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address: tuple[str, int], RequestHandlerClass: type) -> None:
        self._clients_lock = threading.Lock()
        self._active_clients: dict[int, tuple[socket.socket, int]] = {}
        self._mm_lock = threading.Lock()
        self._mm_queue: list[dict[str, object]] = []
        self.battle_server: BattleServer | None = None
        self.battle_host: str = ""
        self.store: LocalStore | None = None
        self.nickname: str = "LocalPlayer"
        self.active_sessions: dict[str, object] = {}
        self.rooms = rooms.RoomService(
            push=self.push_notify,
            is_online=self.is_online,
            identity=self._room_identity,
            party=self._room_party,
            launch=self._launch_room,
        )
        super().__init__(server_address, RequestHandlerClass)
        t = threading.Thread(target=self._mm_loop, name="freefire-mm-queue", daemon=True)
        t.start()

    def is_online(self, account_id: int) -> bool:
        with self._clients_lock:
            return account_id in self._active_clients

    def _battle_profile(self, account_id: int) -> dict[str, object]:
        return self.lobby.battle_profile(account_id, self.nickname)

    def _match_profile(self, account_id: int, game_mode: int) -> dict[str, object]:
        return self.lobby.match_profile(account_id, self.nickname, game_mode not in SPEED_GAME_MODES)

    def _room_identity(self, account_id: int) -> tuple[str, int]:
        profile = self._battle_profile(account_id)
        return str(profile["nickname"]), int(profile["head_pic"])

    def _room_party(self, account_id: int, group_id: int) -> tuple[list[int], str]:
        group = self.store.get_group_by_id(group_id) or self.store.get_group(account_id)
        members = [int(member) for member in (group or {}).get("members") or {}]
        others = [member for member in members if member != account_id] if account_id in members else []
        return [account_id, *others], self._room_identity(account_id)[0]

    def _launch_room(self, room: rooms.Room) -> None:
        teams = [
            [(p.account_id, self._match_profile(p.account_id, room.game_mode)) for p in team if p is not None and not p.is_bot]
            for team in room.teams()
        ]
        custom = CustomMatch(
            lobby_room_id=room.room_id,
            room_type=room.room_type,
            owner_id=room.owner,
            max_members=room.max_members,
            death_spectate=room.death_spectate,
            spectators=[(p.account_id, self._battle_profile(p.account_id)) for p in room.spectators],
        )
        server_addr = str(self.active_sessions[f"battle:{room.owner}"])
        match = self.battle_server.create_match_for_teams(
            [team for team in teams if team],
            group_id=room.owner,
            map_id=room.map_id,
            game_mode=room.game_mode,
            group_mode=room.group_mode,
            server_addr=server_addr,
            custom=custom,
        )
        for player in room.everyone():
            self.push_notify(player.account_id, rooms.PROTOCOL, rooms.CMD_MATCH_READY_NTF, match["ntf_bytes"])
        logging.info("ROOM START id=%d battle=%d players=%d", room.room_id, match["battle_id"], len(room.humans()))

    def enqueue_matchmaking(
        self,
        *,
        account_id: int,
        member_ids: list[int],
        map_id: int,
        game_mode: int,
        match_mode: int,
        group_mode: int,
        auto_group: bool,
        server_addr: str,
    ) -> None:
        wait_s = float(os.environ.get("FF_MATCHMAKING_WAIT_S", "10.0"))
        now = time.monotonic()
        with self._mm_lock:
            self._mm_queue = [
                q for q in self._mm_queue if not (set(q["member_ids"]) & set(member_ids))
            ]
            self._mm_queue.append(
                {
                    "account_id": int(account_id),
                    "member_ids": [int(m) for m in member_ids],
                    "map_id": int(map_id),
                    "game_mode": int(game_mode),
                    "match_mode": int(match_mode),
                    "group_mode": int(group_mode),
                    "auto_group": bool(auto_group),
                    "server_addr": str(server_addr),
                    "ready_at": now + max(0.0, wait_s),
                }
            )
        logging.info(
            "MATCHMAKING QUEUED account=%d members=%s map=%d mode=%d group_mode=%d auto_group=%s wait=%.1fs",
            account_id,
            member_ids,
            map_id,
            game_mode,
            group_mode,
            auto_group,
            wait_s,
        )

    def cancel_matchmaking_queue(self, account_id: int) -> None:
        with self._mm_lock:
            self._mm_queue = [q for q in self._mm_queue if int(account_id) not in q["member_ids"]]

    def _mm_loop(self) -> None:
        while True:
            time.sleep(0.5)
            now = time.monotonic()
            batches: list[list[dict[str, object]]] = []
            with self._mm_lock:
                if not self._mm_queue:
                    continue
                pools: dict[tuple[int, int, int, int], list[dict[str, object]]] = {}
                for q in self._mm_queue:
                    key = (int(q["map_id"]), int(q["game_mode"]), int(q["match_mode"]), int(q["group_mode"]))
                    pools.setdefault(key, []).append(q)
                consumed_ids: set[int] = set()
                for key, entries in pools.items():
                    max_players = 20 if key[1] == 2 else 50
                    total_humans = sum(len(e["member_ids"]) for e in entries)
                    oldest_ready = min(float(e["ready_at"]) for e in entries)
                    if now >= oldest_ready or total_humans >= max_players:
                        batch: list[dict[str, object]] = []
                        running = 0
                        for e in entries:
                            sz = len(e["member_ids"])
                            if running + sz <= max_players or not batch:
                                batch.append(e)
                                running += sz
                                consumed_ids.update(e["member_ids"])
                        if batch:
                            batches.append(batch)
                if consumed_ids:
                    self._mm_queue = [
                        q for q in self._mm_queue if not (set(q["member_ids"]) & consumed_ids)
                    ]
            for batch in batches:
                self._launch_mm_batch(batch)

    def _launch_mm_batch(self, batch: list[dict[str, object]]) -> None:
        battle_srv = getattr(self, "battle_server", None)
        store = getattr(self, "store", None)
        fallback_nick = str(getattr(self, "nickname", "LocalPlayer"))
        if battle_srv is None:
            return
        lead = batch[0]
        group_mode = int(lead["group_mode"])
        max_team_sz = modes.team_size(group_mode)
        teams_ids: list[list[int]] = []
        open_auto_teams: list[list[int]] = []
        for e in batch:
            mids = list(e["member_ids"])
            if e["auto_group"] and max_team_sz > 1:
                placed = False
                for ot in open_auto_teams:
                    if len(ot) + len(mids) <= max_team_sz:
                        ot.extend(mids)
                        placed = True
                        break
                if not placed:
                    nt = list(mids)
                    teams_ids.append(nt)
                    if len(nt) < max_team_sz:
                        open_auto_teams.append(nt)
            else:
                teams_ids.append(mids)
        teams_profiles: list[list[tuple[int, dict]]] = []
        for tid_list in teams_ids:
            tprofs = [
                (
                    mid,
                    self._match_profile(mid, int(lead["game_mode"])) if store is not None else {"nickname": fallback_nick},
                )
                for mid in tid_list
            ]
            teams_profiles.append(tprofs)
        saddr = str(lead["server_addr"])
        match_info = battle_srv.create_match_for_teams(
            teams_profiles,
            group_id=int(lead["account_id"]),
            map_id=int(lead["map_id"]),
            game_mode=int(lead["game_mode"]),
            match_mode=int(lead["match_mode"]),
            group_mode=group_mode,
            server_addr=saddr,
        )
        for tid_list in teams_ids:
            for mid in tid_list:
                self.push_notify(mid, 3, 5, match_info["ntf_bytes"])
        logging.info(
            "MATCHMAKING LAUNCHED -> %s waiting_id=%d battle_id=%d teams=%s map=%d mode=%d group_mode=%d",
            saddr,
            match_info["match_id"],
            match_info["battle_id"],
            teams_ids,
            int(lead["map_id"]),
            int(lead["game_mode"]),
            group_mode,
        )

    def register_client(self, account_id: int, sock: socket.socket, region: int) -> None:
        with self._clients_lock:
            self._active_clients[account_id] = (sock, region)
        active_sessions = getattr(self, "active_sessions", None)
        if isinstance(active_sessions, dict):
            active_sessions[f"tcp:{account_id}"] = int(account_id)

    def unregister_client(self, account_id: int, sock: socket.socket) -> None:
        with self._clients_lock:
            cur = self._active_clients.get(account_id)
            if cur is not None and cur[0] is sock:
                self._active_clients.pop(account_id, None)
        if not self.is_online(account_id):
            self.rooms.player_offline(account_id)
        active_sessions = getattr(self, "active_sessions", None)
        if isinstance(active_sessions, dict):
            active_sessions.pop(f"tcp:{account_id}", None)

    def push_notify(self, account_id: int, protocol: int, command: int, content: bytes) -> bool:
        with self._clients_lock:
            cur = self._active_clients.get(account_id)
        if cur is None:
            return False
        sock, region = cur
        notify = build_tcp_message_notify(
            account_id=account_id,
            protocol=protocol,
            command=command,
            content=content,
        )
        try:
            sock.sendall(server_message_frame(protocol, notify, region))
            return True
        except OSError:
            return False



def _resolve_login_player(players_db_path: Path | None, body: bytes) -> tuple[int, str] | None:
    if players_db_path is None or not players_db_path.is_file():
        return None
    candidates: list[str] = []
    try:
        fields = parse_proto_fields(body)
        for vals in fields.values():
            for v in vals:
                if isinstance(v, bytes):
                    try:
                        s = v.decode("utf-8", "strict").strip()
                        if 3 <= len(s) <= 128:
                            candidates.append(s)
                    except UnicodeDecodeError:
                        pass
    except ValueError:
        pass
    now = int(time.time())
    with sqlite3.connect(str(players_db_path)) as db:
        for cand in candidates:
            row = db.execute(
                "SELECT p.account_id, p.username FROM player_sessions s "
                "JOIN players p ON p.account_id = s.account_id "
                "WHERE (s.token = ? OR p.open_id = ?) AND s.expires_at > ? "
                "ORDER BY s.expires_at DESC LIMIT 1",
                (cand, cand, now),
            ).fetchone()
            if row:
                return int(row[0]), str(row[1])
            row = db.execute(
                "SELECT account_id, username FROM players WHERE open_id = ? LIMIT 1",
                (cand,),
            ).fetchone()
            if row:
                return int(row[0]), str(row[1])
        row = db.execute(
            "SELECT p.account_id, p.username FROM player_sessions s "
            "JOIN players p ON p.account_id = s.account_id "
            "WHERE s.expires_at > ? ORDER BY s.rowid DESC LIMIT 1",
            (now,),
        ).fetchone()
        if row:
            return int(row[0]), str(row[1])
    return None


def make_http_handler(
    nickname: str,
    region: str,
    tcp_host: str,
    tcp_port: int,
    store: LocalStore,
    http_port: int = DEFAULT_HTTP_PORT,
    players_db_path: Path | None = DEFAULT_PLAYERS_DB,
    active_sessions: dict[str, int] | None = None,
    lobby: Lobby | None = None,
):
    active_state = active_sessions if active_sessions is not None else {"_latest": DEFAULT_ACCOUNT_ID}

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: object) -> None:
            logging.debug("HTTP " + fmt, *args)

        def do_GET(self) -> None:
            path = urlsplit(self.path).path
            if path.startswith("/cdn/"):
                found = art.load(path.rsplit("/", 1)[-1])
                if found is None:
                    self.send_error(404)
                    return
                payload, content_type = found
                self._send_proto(payload, content_type=content_type)
                logging.info("HTTP GET CDN %s bytes=%d", path, len(payload))
                return
            logging.info("HTTP GET %s", path)
            payload, response_name = self._dispatch(path, b"")
            self._send_proto(payload)
            logging.info("HTTP returned %s bytes=%d", response_name, len(payload))

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0 or length > MAX_PACKET:
                self.send_error(413)
                return
            body = self.rfile.read(length) if length else b""
            path = urlsplit(self.path).path
            tail = path.rstrip("/").rsplit("/", 1)[-1].lower()
            is_login = tail in {"login", "platformlogin"}
            try:
                tags = protobuf_field_numbers(body)
                tag_text = ",".join(map(str, tags)) if tags else "none"
            except ValueError:
                tag_text = "invalid-protobuf"
            logging.info("HTTP POST %s body_bytes=%d request_tags=%s", path, length, tag_text)
            try:
                payload, response_name = self._dispatch(path, body, is_login=is_login)
            except LobbyError as exc:
                logging.warning("HTTP rejected %s: %s", path, exc.key)
                self._send_proto(exc.key.encode("ascii"), status=400)
                return
            self._send_proto(payload)
            logging.info("HTTP returned %s bytes=%d", response_name, len(payload))

        def _dispatch(
            self,
            path: str,
            body: bytes,
            *,
            is_login: bool = False,
        ) -> tuple[bytes, str]:
            host_hdr = (self.headers.get("Host") or "").strip()
            req_host = host_hdr.split(":", 1)[0] if host_hdr else "127.0.0.1"
            if not req_host or req_host == "0.0.0.0":
                req_host = "127.0.0.1"
            effective_tcp_host = req_host if tcp_host in {"0.0.0.0", ""} else tcp_host
            base_url = f"http://{req_host}:{http_port}"
            peer_ip = self.client_address[0]
            session = SESSION_TOKEN.search(self.headers.get("Authorization") or "")
            account_id = int(
                session.group(1) if session else active_state.get(peer_ip) or active_state.get("_latest") or DEFAULT_ACCOUNT_ID
            )
            tail = path.rstrip("/").rsplit("/", 1)[-1].lower()
            art.base_url.set(base_url)
            if tail in lobby.routes:
                return lobby.dispatch(tail, account_id, body)
            if is_login:
                resolved = _resolve_login_player(players_db_path, body)
                if resolved is not None:
                    account_id, resolved_name = resolved
                    active_state[peer_ip] = account_id
                    active_state["_latest"] = account_id
                    active_state[f"host:{peer_ip}"] = req_host
                    store.set_nickname(account_id, resolved_name)
                coins, gems = store.wallet_values(account_id)
                prog = store.account_progress(account_id)
                rstate = current_rank_state(
                    db_rank=int(prog["rank"]),
                    db_max_rank=int(prog["max_rank"]),
                    db_points=int(prog["ranking_points"]),
                )
                logging.info("LoginRes account_id=%d lobby endpoint=%s:%d", account_id, effective_tcp_host, tcp_port)
                return (
                    build_login_res(
                        store.nickname_for(account_id, nickname),
                        region,
                        effective_tcp_host,
                        tcp_port,
                        account_id=account_id,
                        coins=coins,
                        gems=gems,
                        level=int(prog["level"]),
                        exp=int(prog["exp"]),
                        clan_id=int(prog["clan_id"]),
                        rank_state=rstate,
                        include_last_season=bool(prog.get("need_last_season", 0)),
                        elite_pass=lobby.elite_pass.summary(account_id),
                    ),
                    "LoginRes",
                )
            if tail == "logingetdesc":
                avatar_ids = list(store.profile_avatar_ids())
                logging.info("LoginGetDesc profile configs=%d", len(avatar_ids))
                return (
                    build_login_desc_res(
                        avatar_ids,
                        advert_res=codec.encode("GetAdvertRes", adverts.advert_list()),
                        activity_res=codec.encode("ActivityMsg.GetActivityDescRes", lobby.events.descriptions()),
                        gacha_res=codec.encode("GetGachaDescRes", lobby.royale.describe()),
                        ranking_res=modes.season_config(),
                        avatar_res=build_avatar_skill_slots_res(avatar_ids),
                    ),
                    "LoginDescRes",
                )
            if tail == "getunlockprofileinfo":
                avatar_ids = list(store.profile_avatar_ids())
                logging.info("GetUnlockProfileInfo profile configs=%d", len(avatar_ids))
                return build_unlock_profile_info_res(avatar_ids), "GetUnlockProfileInfoRes"
            if tail in {"getgameopeninginfo", "getmapopeninginfo"}:
                return modes.opening_info("en"), "GameOpeningInfoRes"
            if tail == "logingetprofile":
                profile_state = normalized_profile_state(store, account_id)
                avatar_id = int(profile_state["avatar_id"])
                avatar_ids = list(store.profile_avatar_ids())
                skills_map = store.avatar_skills_map(account_id)
                skill_ids = store.skill_ids()
                logging.info(
                    "LoginGetProfile selected=%d clothes=%s profiles=%d skills=%d",
                    avatar_id,
                    list(profile_state["clothes"]),
                    len(avatar_ids),
                    len(skill_ids),
                )
                return (
                    build_login_profile_res(
                        account_id,
                        avatar_id,
                        avatar_ids,
                        skin_color=int(profile_state["skin_color"]),
                        clothes=list(profile_state["clothes"]),
                        skills_by_avatar=skills_map,
                        skill_ids=skill_ids,
                        pet=pets.carried(store, account_id),
                    ),
                    "LoginProfileRes",
                )
            if tail in {"getmyavatarlist", "getprofiles"}:
                profile_state = normalized_profile_state(store, account_id)
                avatar_id = int(profile_state["avatar_id"])
                avatar_ids = list(store.profile_avatar_ids())
                skills_map = store.avatar_skills_map(account_id)
                logging.info(
                    "GetMyAvatarList selected=%d clothes=%s profiles=%d",
                    avatar_id,
                    list(profile_state["clothes"]),
                    len(avatar_ids),
                )
                return (
                    build_profile_list_res(
                        avatar_id,
                        avatar_ids,
                        skin_color=int(profile_state["skin_color"]),
                        clothes=list(profile_state["clothes"]),
                        skills_by_avatar=skills_map,
                    ),
                    "GetProfileListRes",
                )
            if tail in {"getskilllist", "getskills"}:
                return build_skill_list_res(account_id, store.skill_ids()), "GetSkillListRes"
            if tail == "getavatarskillslots":
                return build_avatar_skill_slots_res(list(store.profile_avatar_ids())), "GetAvatarSkillSlotsRes"
            if tail == "getplatformprofile":
                return (
                    build_platform_profile_res(
                        account_id,
                        store.nickname_for(account_id, nickname),
                    ),
                    "PlatformProfileRes",
                )
            if tail == "getagoratoken":
                return _field_bytes(1, ""), "GetAgoraTokenRes"
            if tail == "getfriendids":
                fids = store.friend_ids(account_id)
                return _pack_uints(1, fids), "AccountIDSlice"
            if tail == "getfriend":
                fids = store.friend_ids(account_id)
                online_set = {v for v in active_state.values() if isinstance(v, int)}
                chunks = [
                    _field_bytes(
                        1,
                        store._encode_account_with_presence(
                            fid, region, nickname, is_online=(fid in online_set)
                        ),
                    )
                    for fid in fids
                ]
                return b"".join(chunks), "AccountFriendRes"
            if tail == "getfriendrequestlist":
                adders = store.friend_request_adders(account_id)
                online_set = set(active_state.values())
                chunks = [
                    _field_bytes(
                        1,
                        store._encode_account_with_presence(
                            fid, region, nickname, is_online=(fid in online_set)
                        ),
                    )
                    for fid in adders
                ]
                return b"".join(chunks), "AccountFriendRes"
            if tail == "requestaddingfriend":
                fields = parse_proto_fields(body) if body else {}
                adder = _scalar(fields, 1, 0) or account_id
                addee = _scalar(fields, 2, 0)
                store.add_friend_request(adder, addee)
                return b"", "Empty"
            if tail == "confirmfriendrequest":
                fields = parse_proto_fields(body) if body else {}
                adder = _scalar(fields, 1, 0)
                addee = _scalar(fields, 2, 0) or account_id
                if adder > 0:
                    store.confirm_friend_request(adder, addee)
                return b"", "Empty"
            if tail == "declinefriendrequest":
                fields = parse_proto_fields(body) if body else {}
                adder = _scalar(fields, 1, 0)
                addee = _scalar(fields, 2, 0) or account_id
                if adder > 0:
                    store.decline_friend_request(adder, addee)
                return b"", "Empty"
            if tail == "removefriend":
                fields = parse_proto_fields(body) if body else {}
                remover = _scalar(fields, 1, 0) or account_id
                removee = _scalar(fields, 2, 0)
                if removee > 0:
                    store.remove_friend(remover, removee)
                return _field_varint(1, removee), "RemoveFriendRes"
            if tail in {"fuzzysearchaccountbyname", "getrecommendedfriend", "getaccountinfobyaccountid"}:
                fields = parse_proto_fields(body) if body else {}
                matches: list[int] = []
                if tail == "fuzzysearchaccountbyname":
                    q = _str_field(fields, 1).strip().lower()
                    found_ids: list[int] = []
                    if q and players_db_path is not None and players_db_path.is_file():
                        with sqlite3.connect(str(players_db_path)) as pdb:
                            rows = pdb.execute(
                                "SELECT account_id FROM players WHERE username_lower LIKE ? AND account_id != ? LIMIT 20",
                                (f"%{q}%", account_id),
                            ).fetchall()
                            found_ids.extend(int(r[0]) for r in rows)
                    if q:
                        with store.lock, store._connect() as sdb:
                            srows = sdb.execute(
                                "SELECT account_id FROM local_account_profile WHERE LOWER(nickname) LIKE ? AND account_id != ? LIMIT 20",
                                (f"%{q}%", account_id),
                            ).fetchall()
                            found_ids.extend(int(r[0]) for r in srows)
                    if q.isdigit():
                        qid = int(q)
                        if qid > 0 and qid != account_id:
                            found_ids.append(qid)
                    matches = list(dict.fromkeys(found_ids))[:20]
                elif tail == "getaccountinfobyaccountid":
                    target_id = _scalar(fields, 1, 0)
                    if target_id > 0:
                        matches = [target_id]
                else:
                    existing = set(store.friend_ids(account_id))
                    existing.add(account_id)
                    if players_db_path is not None and players_db_path.is_file():
                        with sqlite3.connect(str(players_db_path)) as pdb:
                            rows = pdb.execute("SELECT account_id FROM players ORDER BY account_id DESC LIMIT 25").fetchall()
                            matches = [int(r[0]) for r in rows if int(r[0]) not in existing]
                online_set = set(active_state.values())
                chunks = [
                    _field_bytes(
                        1,
                        store._encode_account_with_presence(
                            mid, region, nickname, is_online=(mid in online_set)
                        ),
                    )
                    for mid in matches
                ]
                return b"".join(chunks), "AccountFriendRes"
            if tail == "getpresencebyaccountids":
                fields = parse_proto_fields(body) if body else {}
                req_ids = _packed_uints(fields, 1)
                online_set = set(active_state.values())
                chunks = []
                for pid in req_ids:
                    st = 1 if int(pid) in online_set else 0
                    chunks.append(_field_bytes(1, _field_varint(1, int(pid)) + _field_bytes(2, region) + _field_varint(3, st)))
                return b"".join(chunks), "AccountListPresenceRes"
            if tail == "getbroadcastswitch":
                enabled, _ = store.get_broadcast_state(account_id)
                return _field_varint(1, 1 if enabled else 0), "GetBroadcastSwitchRes"
            if tail == "setbroadcastswitch":
                fields = parse_proto_fields(body) if body else {}
                enabled = bool(_scalar(fields, 3, 1))
                store.set_broadcast_switch(account_id, enabled)
                return b"", "Empty"
            if tail == "getbroadcastsubswitch":
                _, closed = store.get_broadcast_state(account_id)
                return _pack_uints(1, closed), "GetBroadcastSubSwitchRes"
            if tail == "setbroadcastsubswitch":
                fields = parse_proto_fields(body) if body else {}
                store.set_broadcast_sub_switch(account_id, _scalar(fields, 1, 0), bool(_scalar(fields, 2, 1)))
                return b"", "Empty"
            try:
                request_fields = parse_proto_fields(body)
            except ValueError as exc:
                logging.warning("HTTP invalid protobuf for %s: %s", path, exc)
                return b"", "empty protobuf (invalid request)"
            if tail == "modifynickname":
                raw_name = request_fields.get(1, [b""])[-1]
                if not isinstance(raw_name, bytes):
                    return b"", "nickname rejected: malformed request"
                try:
                    new_name = store.set_nickname(account_id, raw_name.decode("utf-8"))
                except (UnicodeDecodeError, ValueError) as exc:
                    logging.warning("Rejected local nickname update: %s", exc)
                    return b"", "nickname rejected"
                response = _field_bytes(1, new_name)
                if _scalar(request_fields, 2):
                    response += _field_varint(2, 1)
                logging.info("Persisted nickname change for account=%d", account_id)
                return response, "ModifyNicknameReq"
            if tail == "chooseslots":
                slots = _packed_uints(request_fields, 1)
                response = store.selected_items_response(account_id, slots=slots)
                logging.info("Persisted %d selected collection slots for account=%d", len(slots), account_id)
                return response, "GetAccountSelectedItemsRes"
            if tail == "chooseloadout":
                loadouts = _packed_uints(request_fields, 4) or _packed_uints(request_fields, 1)
                response = store.selected_items_response(account_id, loadouts=loadouts)
                logging.info("Persisted %d selected loadouts for account=%d", len(loadouts), account_id)
                return response, "ChooseLoadoutRes"
            if tail == "chooseemote":
                slot_id = _scalar(request_fields, 1)
                emote_id = _scalar(request_fields, 2)
                response = store.selected_items_response(
                    account_id, emote=(slot_id, emote_id)
                )
                logging.info(
                    "Persisted emote selection for account=%d slot=%d emote=%d",
                    account_id,
                    slot_id,
                    emote_id,
                )
                return response, "GetAccountSelectedItemsRes"
            if tail == "chooseheadpic":
                response = store.selected_items_response(
                    account_id, head_pic=_scalar(request_fields, 1)
                )
                return response, "GetAccountSelectedItemsRes"
            if tail == "choosebanner":
                response = store.selected_items_response(
                    account_id, banner_id=_scalar(request_fields, 1)
                )
                return response, "GetAccountSelectedItemsRes"
            if tail == "chooseshow":
                response = store.selected_items_response(
                    account_id, shows=_packed_uints(request_fields, 4)
                )
                return response, "GetAccountSelectedItemsRes"
            if tail in {"getaccountwallet", "accountwallet", "getwallet"}:
                if account_id != account_id:
                    logging.info(
                        "Mapped local wallet request account=%d to account=%d",
                        account_id,
                        account_id,
                    )
                return store.wallet_response(account_id), "GetAccountWalletRes"
            if tail in {"getbackpack", "getaccountbackpack"}:
                if account_id != account_id:
                    logging.info(
                        "Mapped local backpack request account=%d to account=%d",
                        account_id,
                        account_id,
                    )
                return store.backpack_response(account_id), "GetAccountBackpackRes"
            if tail in {"getaccountitems", "accountitems", "getitems"}:
                if account_id != account_id:
                    logging.info(
                        "Mapped local inventory request account=%d to account=%d",
                        account_id,
                        account_id,
                    )
                return store.items_response(account_id), "GetAccountItemsRes"
            if tail == "getcollectionhide":
                return build_collection_hide_res(), "GetHideCollectionsRes"
            if tail == "getplayerpersonalshow":
                pfields = parse_proto_fields(body) if body else {}
                profile_account_id = _scalar(pfields, 1, 0) or account_id
                profile_state = normalized_profile_state(store, profile_account_id)
                prog = store.account_progress(profile_account_id)
                rstate = current_rank_state(
                    db_rank=int(prog["rank"]),
                    db_max_rank=int(prog["max_rank"]),
                    db_points=int(prog["ranking_points"]),
                )
                skills_map = store.avatar_skills_map(profile_account_id)
                avatar_id = int(profile_state["avatar_id"])
                nick = store.nickname_for(profile_account_id, nickname)
                clan_profile = lobby.guild.profile(profile_account_id)
                clan_basic_bytes = codec.encode("ClanInfoBasic", clan_profile[0]) if clan_profile else b""
                cap_basic_bytes = codec.encode("AccountInfoBasic", clan_profile[1]) if clan_profile else b""
                logging.info(
                    "Served personal profile account=%d avatar=%d banner=%d head_pic=%d rank=%d rp=%d",
                    profile_account_id,
                    avatar_id,
                    int(profile_state["banner_id"]),
                    int(profile_state["head_pic"]),
                    rstate["rank"],
                    rstate["points"],
                )
                return (
                    build_player_personal_show_res(
                        profile_account_id,
                        nick,
                        region,
                        avatar_id,
                        skin_color=int(profile_state["skin_color"]),
                        clothes=list(profile_state["clothes"]),
                        equiped_skills=skills_map.get(avatar_id),
                        banner_id=int(profile_state["banner_id"]),
                        head_pic=int(profile_state["head_pic"]),
                        level=int(prog["level"]),
                        exp=int(prog["exp"]),
                        clan_name=str(prog["clan_name"]),
                        rank_state=rstate,
                        clan_basic_info=clan_basic_bytes,
                        captain_basic_info=cap_basic_bytes,
                        pet=pets.carried(store, profile_account_id),
                    ),
                    "AccountPersonalShowInfo",
                )
            if tail == "getcurorrecentrankingconfig":
                return modes.season_config(), "GetCurrentOrRecentRankingSeasonConfigRes"
            if tail == "getplayerrankinginfo":
                prog = store.account_progress(account_id)
                rstate = store.rank_state(account_id)
                return (
                    build_player_ranking_info_res(
                        account_id,
                        rank_state=rstate,
                        include_last_season=bool(prog.get("need_last_season", 0)),
                    ),
                    "PlayerRankingInfoRes",
                )
            if tail == "resetneedlastseasoninfo":
                store.reset_need_last_season_info(account_id)
                return b"", "Empty"
            if tail == "getplayerrankingseasonstats":
                fields = parse_proto_fields(body) if body else {}
                sid = _scalar(fields, 1, RANK_SEASON_ID)
                stats = store.ranking_season_stats(account_id, sid)
                return build_player_ranking_season_stats_res(account_id, stats), "PlayerRankingSeasonStats"
            if tail == "getplayerstats":
                fields = parse_proto_fields(body) if body else {}
                match_mode = _scalar(fields, 2, 0)
                return store.player_stats_response(account_id, match_mode=match_mode), "GetPlayerStatsRes"
            if tail == "getmatchstatshistory":
                return store.match_history_response(account_id), "GetMatchStatsList"
            if tail == "unlockskillslot":
                fields = parse_proto_fields(body) if body else {}
                profile_state = normalized_profile_state(store, account_id)
                if isinstance(fields.get(2, [None])[-1], bytes):
                    avatar_id = _scalar(fields, 4, 0) or int(profile_state["avatar_id"])
                    slot_id = _scalar(fields, 5, 1)
                elif _scalar(fields, 1, 0) > 1000000000:
                    avatar_id = _scalar(fields, 2, 0) or int(profile_state["avatar_id"])
                    slot_id = _scalar(fields, 3, 1)
                else:
                    avatar_id = _scalar(fields, 1, 0) or int(profile_state["avatar_id"])
                    slot_id = _scalar(fields, 2, 1)
                if avatar_id not in store.profile_avatar_ids():
                    avatar_id = int(profile_state["avatar_id"])
                slots = store.unlock_skill_slot(account_id, avatar_id, slot_id)
                profile = build_avatar_profile(
                    avatar_id,
                    selected=avatar_id == int(profile_state["avatar_id"]),
                    skin_color=int(profile_state["skin_color"]) if avatar_id == int(profile_state["avatar_id"]) else 0,
                    clothes=list(profile_state["clothes"]) if avatar_id == int(profile_state["avatar_id"]) else None,
                    equiped_skills=slots,
                )
                change_data = codec.encode("ExchangeChangeData", {"trans_id": int(time.time() * 1000)})
                return _field_bytes(1, profile) + _field_bytes(2, change_data), "UnlockSkillSlotRes"
            if tail == "equipskill":
                fields = parse_proto_fields(body) if body else {}
                profile_state = normalized_profile_state(store, account_id)
                if _scalar(fields, 1, 0) > 1000000000:
                    avatar_id = _scalar(fields, 2, 0) or int(profile_state["avatar_id"])
                    slot_id = _scalar(fields, 3, 0)
                    skill_id = _scalar(fields, 4, 0)
                else:
                    avatar_id = _scalar(fields, 1, 0) or int(profile_state["avatar_id"])
                    slot_id = _scalar(fields, 2, 0)
                    skill_id = _scalar(fields, 3, 0)
                if avatar_id not in store.profile_avatar_ids():
                    avatar_id = int(profile_state["avatar_id"])
                slots = store.equip_skill(account_id, avatar_id, slot_id, skill_id)
                logging.info(
                    "Equipped skill account=%d avatar=%d slot=%d skill=%d",
                    account_id,
                    avatar_id,
                    slot_id,
                    skill_id,
                )
                profile = build_avatar_profile(
                    avatar_id,
                    selected=avatar_id == int(profile_state["avatar_id"]),
                    skin_color=int(profile_state["skin_color"]) if avatar_id == int(profile_state["avatar_id"]) else 0,
                    clothes=list(profile_state["clothes"]) if avatar_id == int(profile_state["avatar_id"]) else None,
                    equiped_skills=slots,
                )
                return _field_bytes(1, profile), "EquipSkillRes"
            if tail == "unlockprofile":
                fields = parse_proto_fields(body)
                legacy_level = fields.get(2, [None])[-1]
                if isinstance(legacy_level, int):
                    avatar_id = _scalar(fields, 1, 0)
                    unlock_level = _scalar(fields, 2, 1)
                    currency_type = _scalar(fields, 3, 0)
                else:
                    avatar_id = _scalar(fields, 4, 0)
                    unlock_level = _scalar(fields, 5, 1)
                    currency_type = _scalar(fields, 6, 0)
                if not store.unlock_avatar(account_id, avatar_id):
                    avatar_id = CLIENT_PROFILE_AVATAR_IDS[0]
                    store.unlock_avatar(account_id, avatar_id)
                logging.info(
                    "Unlocked profile avatar=%d level=%d currency_type=%d",
                    avatar_id,
                    unlock_level,
                    currency_type,
                )
                profile = build_avatar_profile(
                    avatar_id,
                    selected=False,
                    unlocked_level=max(1, unlock_level),
                    equiped_skills=store.avatar_skills_map(account_id).get(avatar_id),
                )
                return _field_bytes(1, profile), "UnlockProfileRes"
            if tail == "selectprofile":
                fields = parse_proto_fields(body)
                avatar_id = _scalar(fields, 1, 0)
                if avatar_id not in store.profile_avatar_ids():
                    avatar_id = CLIENT_PROFILE_AVATAR_IDS[0]
                store.unlock_avatar(account_id, avatar_id)
                profile_state = store.set_profile(account_id, avatar_id=avatar_id)
                logging.info("Persisted selected avatar for account=%d avatar=%d", account_id, avatar_id)
                return (
                    _field_bytes(
                        1,
                        build_avatar_profile(
                            avatar_id,
                            skin_color=int(profile_state["skin_color"]),
                            clothes=list(profile_state["clothes"]),
                            equiped_skills=store.avatar_skills_map(account_id).get(avatar_id),
                        ),
                    ),
                    "SelectProfileRes",
                )
            if tail == "changeclothes":
                fields = parse_proto_fields(body)
                profile_account_id = account_id
                profile_state = normalized_profile_state(store, profile_account_id)
                avatar_id = _scalar(fields, 1, 0) or int(profile_state["avatar_id"])
                if avatar_id not in store.profile_avatar_ids():
                    avatar_id = int(profile_state["avatar_id"])
                clothes = _packed_uints(fields, 2)
                skin_color = _scalar(fields, 3, 0)
                profile_state = store.set_profile(
                    profile_account_id,
                    avatar_id=avatar_id,
                    clothes=clothes,
                    skin_color=skin_color,
                )
                logging.info(
                    "Persisted outfit for account=%d avatar=%d clothes=%s skin=%d",
                    profile_account_id,
                    avatar_id,
                    clothes,
                    skin_color,
                )
                profile = build_avatar_profile(
                    avatar_id,
                    skin_color=int(profile_state["skin_color"]),
                    clothes=list(profile_state["clothes"]),
                    equiped_skills=store.avatar_skills_map(profile_account_id).get(avatar_id),
                )
                return _field_bytes(1, profile), "ChangeClothesRes"
            if tail in {"gettopndailyleaderboard", "getdailyleaderboardbyaccountid"}:
                entries: list[bytes] = []
                if players_db_path is not None and players_db_path.is_file():
                    with sqlite3.connect(str(players_db_path)) as pdb:
                        prows = pdb.execute("SELECT account_id, username FROM players").fetchall()
                    scored: list[tuple[int, int, str, int, int]] = []
                    for aid_r, uname_r in prows:
                        aid_i = int(aid_r)
                        pr = store.account_progress(aid_i)
                        scored.append((int(pr["ranking_points"]), aid_i, str(uname_r), int(pr["rank"]), int(pr["level"])))
                    scored.sort(key=lambda x: (-x[0], x[1]))
                    for idx, (rp_v, aid_i, uname_r, rk_v, lvl_v) in enumerate(scored[:50], 1):
                        entries.append(
                            _field_bytes(
                                1,
                                b"".join([
                                    _field_varint(1, aid_i),
                                    _field_bytes(2, uname_r),
                                    _field_varint(3, rk_v),
                                    _field_varint(4, rp_v),
                                    _field_varint(5, idx),
                                    _field_varint(6, lvl_v),
                                    _field_bytes(7, region),
                                ]),
                            )
                        )
                return b"".join(entries), "DailyLeaderboardRes"
            if "report" in tail:
                logging.info("PLAYER-REPORT account=%d endpoint=%s bytes=%d", account_id, tail, len(body))
                return b"", "Empty"
            logging.warning(
                "UNIMPLEMENTED endpoint tail=%r body_bytes=%d (answered empty) - send me this line if its screen is blank",
                tail, len(body),
            )
            return b"", "empty protobuf for unimplemented endpoint"

        def _send_proto(self, payload: bytes, status: int = 200, content_type: str = "application/x-protobuf") -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type if status == 200 else "text/plain")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Connection", "close")
            self.end_headers()
            if payload:
                self.wfile.write(payload)
            self.close_connection = True

    return Handler


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--auth-host", default=DEFAULT_AUTH_HOST)
    parser.add_argument("--auth-port", type=int, default=DEFAULT_AUTH_PORT)
    parser.add_argument("--guest-db", type=Path, default=DEFAULT_GUEST_DB)
    parser.add_argument("--players-db", type=Path, default=DEFAULT_PLAYERS_DB)
    parser.add_argument("--http-host", default=DEFAULT_HTTP_HOST)
    parser.add_argument("--http-port", type=int, default=DEFAULT_HTTP_PORT)
    parser.add_argument("--tcp-host", default=DEFAULT_TCP_HOST)
    parser.add_argument("--tcp-port", type=int, default=DEFAULT_TCP_PORT)
    parser.add_argument("--battle-host", default=DEFAULT_BATTLE_HOST)
    parser.add_argument("--battle-port", type=int, default=DEFAULT_BATTLE_PORT)
    parser.add_argument("--nickname", default="LocalPlayer")
    parser.add_argument("--region", default="ASIA")
    parser.add_argument(
        "--state-db",
        type=Path,
        default=SERVER_DIR / "config" / "freefire-local-state.sqlite3",
    )
    parser.add_argument(
        "--item-catalog",
        type=Path,
        default=SERVER_DIR / "assets" / "freefire-item-catalog.json",
    )
    parser.add_argument(
        "--empty-inventory",
        action="store_true",
        help="do not seed each account with all IDs from the bundled Item catalog",
    )
    parser.add_argument("--log-file", type=Path, default=DEFAULT_LOG_PATH)
    parser.add_argument("--verbose", action="store_true")
    return parser.parse_args()


class _ColorFormatter(logging.Formatter):
    _RESET = "\x1b[0m"
    _DIM = "\x1b[90m"
    _BOLD = "\x1b[1m"
    _LEVEL_COLORS = {
        logging.DEBUG: "\x1b[36m",
        logging.INFO: "\x1b[92m",
        logging.WARNING: "\x1b[93m",
        logging.ERROR: "\x1b[91m",
        logging.CRITICAL: "\x1b[97;41m",
    }
    _TAG_COLORS = (
        ("PLAYER-AUTH", "\x1b[96m"),
        ("MATCHMAKING", "\x1b[95m"),
        ("TCP_GROUP", "\x1b[94m"),
        ("UDP ", "\x1b[93m"),
        ("BATTLE", "\x1b[91m"),
        ("ADB ", "\x1b[92m"),
        ("HTTP ", "\x1b[36m"),
    )

    def format(self, record: logging.LogRecord) -> str:
        ts = self.formatTime(record, "%H:%M:%S")
        lvl_color = self._LEVEL_COLORS.get(record.levelno, "")
        lvl = f"{lvl_color}{record.levelname:<7}{self._RESET}"
        msg = record.getMessage()
        for prefix, col in self._TAG_COLORS:
            if prefix in msg:
                msg = f"{col}{msg}{self._RESET}"
                break
        if record.exc_info:
            msg = f"{msg}\n{self.formatException(record.exc_info)}"
        return f"{self._DIM}{ts}{self._RESET} {lvl} {msg}"


def _print_banner(args: argparse.Namespace, store: LocalStore) -> None:
    banner = (
        "\n\x1b[93m"
        "  ____            _           _   _   _                                          \n"
        " |  _ \\ _ __ ___ (_) ___  ___| |_| | | | ___ _ __ _ __ ___   __ _ _ __   ___  ___ \n"
        " | |_) | '__/ _ \\| |/ _ \\/ __| __| |_| |/ _ \\ '__| '_ ` _ \\ / _` | '_ \\ / _ \\/ __|\n"
        " |  __/| | | (_) | |  __/ (__| |_|  _  |  __/ |  | | | | | | (_| | | | | (_) \\__ \\\n"
        " |_|   |_|  \\___// |\\___|\\___|\\__|_| |_|\\___|_|  |_| |_| |_|\\__,_|_| |_|\\___/|___/\n"
        "               |__/                                                               \n"
        "\x1b[0m"
        "\x1b[96m  ================================================================================\x1b[0m\n"
        f"  \x1b[1mRegion:\x1b[0m {args.region:<8}  "
        f"\x1b[1mAuth:\x1b[0m {args.auth_host}:{args.auth_port}  "
        f"\x1b[1mHTTP:\x1b[0m {args.http_host}:{args.http_port}  "
        f"\x1b[1mTCP:\x1b[0m {args.tcp_host}:{args.tcp_port}  "
        f"\x1b[1mUDP:\x1b[0m {args.battle_port}\n"
        f"  \x1b[1mCatalog:\x1b[0m {len(lobby_store.catalogue())} store items  |  "
        f"\x1b[1mDefinitions:\x1b[0m {len(store.item_catalog)} items  |  "
        f"\x1b[1mLog:\x1b[0m {args.log_file.name}\n"
        "\x1b[96m  ================================================================================\x1b[0m\n"
    )
    print(banner, flush=True)


def main() -> None:
    if os.name == "nt":
        os.system("")
    args = parse_args()
    args.log_file.parent.mkdir(parents=True, exist_ok=True)
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(_ColorFormatter())
    file_handler = logging.FileHandler(args.log_file, encoding="utf-8")
    file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        handlers=[stream_handler, file_handler],
    )

    servers: list[http.server.ThreadingHTTPServer | ThreadedTCPServer] = []
    threads: list[threading.Thread] = []
    battle_server: BattleServer | None = None

    try:
        guest_server = make_guest_server(args.auth_host, args.auth_port, args.guest_db, args.players_db)
        servers.append(guest_server)
        store = LocalStore(
            args.state_db,
            args.item_catalog,
            unlock_all_items=not args.empty_inventory,
        )
        _print_banner(args, store)
        active_sessions: dict[str, int] = {"_latest": DEFAULT_ACCOUNT_ID}
        tcp = ThreadedTCPServer((args.tcp_host, args.tcp_port), LobbyTCPHandler)
        tcp.store = store
        tcp.lobby = lobby = Lobby(store, tcp.push_notify, args.region)
        tcp.region = args.region
        tcp.nickname = args.nickname
        tcp.battle_host = args.battle_host
        tcp.active_sessions = active_sessions
        battle_server = BattleServer(
            host="0.0.0.0",
            port=args.battle_port,
            on_match_result=lobby.record_match,
            on_match_report=lobby.accounts.save_report,
            on_push_tcp=tcp.push_notify,
            on_custom_closed=tcp.rooms.match_closed,
        )
        battle_server.start()
        tcp.battle_server = battle_server
        servers.append(tcp)
        lobby_http = http.server.ThreadingHTTPServer(
            (args.http_host, args.http_port),
            make_http_handler(
                args.nickname,
                args.region,
                args.tcp_host,
                args.tcp_port,
                store,
                args.http_port,
                args.players_db,
                active_sessions,
                lobby,
            ),
        )
        servers.append(lobby_http)

        for server, name in (
            (guest_server, "freefire-guest-auth"),
            (tcp, "freefire-lobby-tcp"),
            (lobby_http, "freefire-lobby-http"),
        ):
            thread = threading.Thread(target=server.serve_forever, name=name, daemon=True)
            thread.start()
            threads.append(thread)

        logging.info("ProjectHermanos 1.25.3 server ready")
        logging.info("Guest auth listening at %s:%d", args.auth_host, args.auth_port)
        logging.info("Lobby HTTP listening at %s:%d", args.http_host, args.http_port)
        logging.info("Lobby TCP listening at %s:%d", args.tcp_host, args.tcp_port)
        logging.info("Store catalog entries: %d", len(lobby_store.catalogue()))
        logging.info("Item definitions: %d; unlock all: %s", len(store.item_catalog), not args.empty_inventory)
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        logging.info("Stopping local guest and lobby servers")
    finally:
        if battle_server is not None:
            battle_server.stop()
        for server, thread in zip(servers, threads):
            if thread.is_alive():
                server.shutdown()
            server.server_close()
        for server in servers[len(threads):]:
            server.server_close()

if __name__ == "__main__":
    main()