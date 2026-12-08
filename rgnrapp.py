#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ragnar_hostinger.py
Tek dosyalik Telegram Bot Hosting, MiniApp Dashboard & Admin Kontrol Sistemi.
Tek JSON Veritabani: ragnar_hostinger.json (+ GitHub otomatik yedekleme)
5 Saatlik /start Dongusu + 10 Saniyelik Yasakli Modul & Mantikli AI Aciklama Taramasi
"""

from __future__ import annotations

import ast
import base64
import html
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import requests  # type: ignore
except ImportError:
    requests = None  # type: ignore

try:
    from flask import Flask, jsonify, request  # type: ignore
except ImportError:
    Flask = None  # type: ignore


# ==============================================================================
# 1. KONFİGÜRASYON, SABİTLER VE YASAKLI MODÜLLER
# ==============================================================================

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "9156785648:AAF3ttmJxxJgJ-i7BH4J7DZXz7LrobenokU").strip()
BOT_USERNAME: str = os.getenv("BOT_USERNAME", "@RagnarHostingApp").strip()
MAIN_ADMIN_ID: int = int(os.getenv("MAIN_ADMIN_ID", "8813958289") or "8813958289")
HTTP_HOST: str = os.getenv("HOST", "0.0.0.0")
HTTP_PORT: int = int(os.getenv("PORT", "10000") or "10000")

NVIDIA_NIM_ENDPOINT: str = "https://integrate.api.nvidia.com/v1/chat/completions"
NVIDIA_NIM_MODEL: str = "nvidia/nemotron-3.5-lightning-30b-a3b"
DEFAULT_NVIDIA_API_KEY: str = os.getenv(
    "NVIDIA_API_KEY",
    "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",
).strip()

FIVE_HOURS_SECONDS: float = 5.0 * 3600.0  # 18000 saniye (5 saat)
SCAN_DURATION_SECONDS: float = 10.0  # 10 saniyelik AI + yasakli modul taramasi

DEFAULT_FORBIDDEN_MODULES: List[str] = [
    "subprocess",
    "ctypes",
    "pty",
    "resource",
    "socket",
    "winreg",
    "fcntl",
    "termios",
    "multiprocessing",
    "cffi",
]

FORBIDDEN_CALL_PATTERNS: List[Tuple[str, str]] = [
    ("os.system", "Kabuk komutu calistirma (os.system)"),
    ("os.popen", "Kabuk borusu acma (os.popen)"),
    ("os.execv", "Surec degistirme (os.execv)"),
    ("os.fork", "Alt surec dallandirma (os.fork)"),
    ("shutil.rmtree", "Dizin agacini kokten silme (shutil.rmtree)"),
    ("eval(", "Dinamik kod degerlendirme (eval)"),
    ("exec(", "Dinamik kod yurutme (exec)"),
    ("__import__", "Dinamik modul ice aktarma (__import__)"),
]

PREMIUM_EMOJI_TABLE: str = """
🚀 5296738580654221916
📦 5323289282499064033
➕ 5039891861246838069
📁 5298853345241358103
💳 5364111181415996352
🛒 6275859676668106463
🪙 5359584650958226302
👤 5902335789798265487
🔨 5071505715353356159
📨 5253742260054409879
👑 5956130804936482991
🟢 4987757216040747796
⛔ 5247149163132493357
🔄 5346269127059196142
📋 5197269100878907942
🗑 5262728675962397918
🔙 5469755973759413789
✅ 5296767301100513078
⚠️ 5039665997506675838
❌ 5954107450138304985
🔗 5954218633956694461
🔑 5330115548900501467
📊 6012529369119987828
🔹 5357080315657473665
"""


def _parse_emoji_map(raw: str) -> Dict[str, Tuple[str, str]]:
    out: Dict[str, Tuple[str, str]] = {}
    for line in raw.strip().splitlines():
        parts = line.strip().split()
        if len(parts) >= 2:
            glyph = " ".join(parts[:-1]).strip()
            eid = parts[-1].strip()
            out[glyph] = (glyph, eid)
    return out


EMOJI_MAP: Dict[str, Tuple[str, str]] = _parse_emoji_map(PREMIUM_EMOJI_TABLE)
API_BASE: str = f"https://api.telegram.org/bot{BOT_TOKEN}"

BASE_DIR: Path = Path(__file__).resolve().parent
DB_JSON_PATH: Path = BASE_DIR / "ragnar_hostinger.json"
HOSTING_ROOT: Path = BASE_DIR / "hosted_bots"
UPLOADS_ROOT: Path = BASE_DIR / "uploads_staging"
RUNTIME_ROOT: Path = BASE_DIR / "runtime_env"
LOCAL_SITE_PACKAGES: Path = RUNTIME_ROOT / "site-packages"
MINIAPP_DIR: Path = BASE_DIR / "miniapp_dist"

for _p in (HOSTING_ROOT, UPLOADS_ROOT, RUNTIME_ROOT, LOCAL_SITE_PACKAGES, MINIAPP_DIR):
    _p.mkdir(parents=True, exist_ok=True)

TOKEN_REGEX = re.compile(r"\b(\d{7,12}:[A-Za-z0-9_-]{25,60})\b")
URL_REGEX = re.compile(r"^https?://[^\s/$.?#].[^\s]*$", re.IGNORECASE)

db_lock = threading.RLock()
state_lock = threading.RLock()
worker_pool = ThreadPoolExecutor(max_workers=24, thread_name_prefix="ragnar_host")
stop_event = threading.Event()
bot_processes: Dict[int, subprocess.Popen] = {}
user_states: Dict[int, Dict[str, Any]] = {}
pending_reviews: Dict[str, Dict[str, Any]] = {}


def pe(glyph: str) -> str:
    """Returns `<tg-emoji>` HTML tag from `EMOJI_MAP`."""
    g = glyph if glyph in EMOJI_MAP else "🔹"
    _, eid = EMOJI_MAP[g]
    return f'<tg-emoji emoji-id="{html.escape(eid, quote=True)}">{html.escape(g)}</tg-emoji>'


def make_btn(
    text: str,
    callback_data: Optional[str] = None,
    url: Optional[str] = None,
    web_app_url: Optional[str] = None,
    style: Optional[str] = None,
    emoji: str = "🔹",
) -> Dict[str, Any]:
    """Builds a Telegram inline button with optional `style` and `icon_custom_emoji_id`."""
    g = emoji if emoji in EMOJI_MAP else "🔹"
    _, eid = EMOJI_MAP[g]
    btn: Dict[str, Any] = {"text": text.strip()}
    if web_app_url:
        btn["web_app"] = {"url": web_app_url}
    elif url:
        btn["url"] = url
    elif callback_data is not None:
        btn["callback_data"] = callback_data[:64]
    if style in {"primary", "success", "danger"}:
        btn["style"] = style
    if eid:
        btn["icon_custom_emoji_id"] = eid
    return btn


def style_buttons(rows: List[List[Dict[str, Any]]]) -> Dict[str, Any]:
    return {"inline_keyboard": rows}


def _strip_button_extras(markup: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not markup or "inline_keyboard" not in markup:
        return markup
    return {
        "inline_keyboard": [
            [{k: v for k, v in b.items() if k not in {"style", "icon_custom_emoji_id"}} for b in row]
            for row in markup["inline_keyboard"]
        ]
    }


def _strip_tg_emoji(text: str) -> str:
    return re.sub(r"<tg-emoji\b[^>]*>(.*?)</tg-emoji>", r"\1", text, flags=re.DOTALL)


def _html_to_plain(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text))


# ==============================================================================
# 2. TEK JSON VERİTABANI (`ragnar_hostinger.json`) & GITHUB OTOMATİK YEDEKLEME
# ==============================================================================

def _default_db_payload() -> Dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    return {
        "meta": {
            "version": "2.0.0",
            "created_at": now_iso,
            "updated_at": now_iso,
            "last_start_cycle_at": None,
            "last_github_backup_at": None,
            "heartbeat_seconds": int(FIVE_HOURS_SECONDS),
        },
        "settings": {
            "maintenance_mode": False,
            "miniapp_url": "",
            "github_repo": os.getenv("GITHUB_REPO", "").strip(),
            "github_token": os.getenv("GITHUB_TOKEN", "").strip(),
            "ai_keys": [
                {"name": "Api 1", "key": DEFAULT_NVIDIA_API_KEY}
            ] if DEFAULT_NVIDIA_API_KEY else [],
            "forbidden_modules": list(DEFAULT_FORBIDDEN_MODULES),
        },
        "admins": [int(MAIN_ADMIN_ID)],
        "users": {
            str(MAIN_ADMIN_ID): {
                "user_id": int(MAIN_ADMIN_ID),
                "username": "RagnarOwner",
                "first_name": "Ragnar",
                "last_name": "",
                "is_premium": True,
                "can_add_bot": True,
                "max_bots": 50,
                "banned": False,
                "muted": False,
                "joined_at": now_iso,
                "last_seen": now_iso,
            }
        },
        "bots": {},
        "scan_logs": [],
        "support_tickets": [],
    }


def _push_json_to_github_sync(raw_json_str: str) -> Tuple[bool, str]:
    """Uploads `ragnar_hostinger.json` to GitHub repository via Contents API when configured."""
    try:
        parsed = json.loads(raw_json_str)
    except Exception:
        parsed = {}
    settings = parsed.get("settings") or {}
    gh_repo = str(settings.get("github_repo") or os.getenv("GITHUB_REPO") or "").strip()
    gh_token = str(settings.get("github_token") or os.getenv("GITHUB_TOKEN") or "").strip()
    if not gh_repo or "/" not in gh_repo or not gh_token:
        return False, "GitHub repo/token ayarlanmamis."

    # Hassas alanlari yedek icinde bosaltmadan once temel kopyayi koru
    safe_backup_obj = json.loads(raw_json_str)
    if isinstance(safe_backup_obj.get("settings"), dict):
        safe_backup_obj["settings"]["github_token"] = ""
    payload_bytes = json.dumps(safe_backup_obj, ensure_ascii=False, indent=2).encode("utf-8")
    b64_content = base64.b64encode(payload_bytes).decode("ascii")

    api_url = f"https://api.github.com/repos/{gh_repo}/contents/ragnar_hostinger.json"
    headers = {
        "Authorization": f"Bearer {gh_token}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
    }
    sha: Optional[str] = None
    try:
        req_get = urllib.request.Request(api_url, headers=headers, method="GET")
        with urllib.request.urlopen(req_get, timeout=15) as r_get:
            info = json.loads(r_get.read().decode("utf-8", errors="replace"))
            sha = str(info.get("sha") or "") or None
    except Exception:
        sha = None

    body: Dict[str, Any] = {
        "message": f"Backup ragnar_hostinger.json ({datetime.now(timezone.utc).isoformat()})",
        "content": b64_content,
    }
    if sha:
        body["sha"] = sha

    try:
        req_put = urllib.request.Request(
            api_url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="PUT",
        )
        with urllib.request.urlopen(req_put, timeout=20):
            pass
        return True, f"GitHub ({gh_repo}) yedeklendi."
    except Exception as exc:
        return False, f"GitHub yedekleme hatasi: {exc}"


def _try_restore_from_github_if_missing() -> None:
    """If `ragnar_hostinger.json` does not exist locally yet and GitHub env is set, pulls it."""
    if DB_JSON_PATH.exists() and DB_JSON_PATH.stat().st_size > 0:
        return
    gh_repo = os.getenv("GITHUB_REPO", "").strip()
    gh_token = os.getenv("GITHUB_TOKEN", "").strip()
    if not gh_repo or "/" not in gh_repo or not gh_token:
        return
    api_url = f"https://api.github.com/repos/{gh_repo}/contents/ragnar_hostinger.json"
    headers = {
        "Authorization": f"Bearer {gh_token}",
        "Accept": "application/vnd.github+json",
    }
    try:
        req = urllib.request.Request(api_url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=15) as resp:
            info = json.loads(resp.read().decode("utf-8", errors="replace"))
            b64_c = str(info.get("content") or "").replace("\n", "")
            if b64_c:
                decoded = base64.b64decode(b64_c).decode("utf-8", errors="replace")
                json.loads(decoded)
                DB_JSON_PATH.write_text(decoded, encoding="utf-8")
                print(f"[DB] ragnar_hostinger.json GitHub'dan ({gh_repo}) geri yuklendi.")
    except Exception:
        pass


def load_db() -> Dict[str, Any]:
    """Loads and normalizes `ragnar_hostinger.json`."""
    with db_lock:
        _try_restore_from_github_if_missing()
        if not DB_JSON_PATH.exists():
            data = _default_db_payload()
            DB_JSON_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            return data
        try:
            raw = json.loads(DB_JSON_PATH.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raw = _default_db_payload()
        except Exception:
            raw = _default_db_payload()

        base = _default_db_payload()
        for k, v in base.items():
            if k not in raw or not isinstance(raw[k], type(v)):
                raw[k] = v
        for sk, sv in base["settings"].items():
            if sk not in raw["settings"]:
                raw["settings"][sk] = sv
        if int(MAIN_ADMIN_ID) not in [int(x) for x in raw["admins"] if str(x).lstrip("-").isdigit()]:
            raw["admins"].append(int(MAIN_ADMIN_ID))
        return raw


def save_db(data: Dict[str, Any], backup_github: bool = True) -> None:
    """Atomically saves `ragnar_hostinger.json` and optionally triggers GitHub backup."""
    with db_lock:
        data.setdefault("meta", {})
        data["meta"]["updated_at"] = datetime.now(timezone.utc).isoformat()
        serialized = json.dumps(data, ensure_ascii=False, indent=2)
        tmp_path = DB_JSON_PATH.with_suffix(".json.tmp")
        tmp_path.write_text(serialized, encoding="utf-8")
        os.replace(str(tmp_path), str(DB_JSON_PATH))

    if backup_github:
        worker_pool.submit(_push_json_to_github_sync, serialized)


def ensure_user_in_db(
    user_id: int,
    username: str = "",
    first_name: str = "",
    last_name: str = "",
    is_premium: bool = False,
) -> Dict[str, Any]:
    """Ensures a user exists in `ragnar_hostinger.json` and returns their dict."""
    uid = int(user_id)
    now_iso = datetime.now(timezone.utc).isoformat()
    with db_lock:
        db = load_db()
        users = db["users"]
        key = str(uid)
        if key not in users:
            users[key] = {
                "user_id": uid,
                "username": (username or "").lstrip("@"),
                "first_name": first_name or "Kullanici",
                "last_name": last_name or "",
                "is_premium": bool(is_premium),
                "can_add_bot": True,
                "max_bots": 50 if uid == MAIN_ADMIN_ID else 3,
                "banned": False,
                "muted": False,
                "joined_at": now_iso,
                "last_seen": now_iso,
            }
            save_db(db, backup_github=True)
        else:
            u = users[key]
            changed = False
            if username and u.get("username") != username.lstrip("@"):
                u["username"] = username.lstrip("@")
                changed = True
            if first_name and u.get("first_name") != first_name:
                u["first_name"] = first_name
                changed = True
            if last_name and u.get("last_name") != last_name:
                u["last_name"] = last_name
                changed = True
            if is_premium and not u.get("is_premium"):
                u["is_premium"] = True
                changed = True
            u["last_seen"] = now_iso
            if changed:
                save_db(db, backup_github=False)
        return dict(db["users"][key])


def resolve_user_identifier(identifier: str) -> Optional[Dict[str, Any]]:
    """
    Resolves a user by numeric `user_id` OR `@username` from `ragnar_hostinger.json`.
    If not yet in `users` dict and numeric ID is given, creates a record.
    """
    raw = (identifier or "").strip()
    if not raw:
        return None
    db = load_db()
    users = db.get("users") or {}

    if raw.lstrip("-").isdigit():
        uid = int(raw)
        if str(uid) in users:
            return dict(users[str(uid)])
        return ensure_user_in_db(uid, first_name=f"User {uid}")

    uname_clean = raw.lstrip("@").strip().lower()
    for _, u_obj in users.items():
        u_name = str(u_obj.get("username") or "").lstrip("@").lower()
        if u_name and u_name == uname_clean:
            return dict(u_obj)
    return None


def is_admin_id(user_id: int) -> bool:
    uid = int(user_id)
    if uid == int(MAIN_ADMIN_ID):
        return True
    db = load_db()
    return uid in [int(x) for x in (db.get("admins") or []) if str(x).lstrip("-").isdigit()]


def is_user_banned(user_id: int) -> bool:
    if int(user_id) == int(MAIN_ADMIN_ID):
        return False
    u = load_db().get("users", {}).get(str(int(user_id)))
    return bool(u and u.get("banned"))


def is_user_muted(user_id: int) -> bool:
    if int(user_id) == int(MAIN_ADMIN_ID):
        return False
    u = load_db().get("users", {}).get(str(int(user_id)))
    return bool(u and u.get("muted"))


def can_user_add_bot(user_id: int) -> bool:
    if is_admin_id(user_id):
        return True
    u = load_db().get("users", {}).get(str(int(user_id)))
    if not u:
        return True
    if not u.get("can_add_bot", True):
        return False
    max_b = int(u.get("max_bots", 3))
    owned = len(get_user_bots(user_id))
    return owned < max_b


def get_user_bots(user_id: int) -> List[Dict[str, Any]]:
    uid = int(user_id)
    db = load_db()
    bots = [dict(b) for b in (db.get("bots") or {}).values() if int(b.get("owner_id", 0)) == uid]
    bots.sort(key=lambda x: int(x.get("id", 0)))
    return bots


def get_all_bots() -> List[Dict[str, Any]]:
    db = load_db()
    bots = [dict(b) for b in (db.get("bots") or {}).values()]
    bots.sort(key=lambda x: int(x.get("id", 0)))
    return bots


def get_bot(bot_id: int) -> Optional[Dict[str, Any]]:
    b = load_db().get("bots", {}).get(str(int(bot_id)))
    return dict(b) if isinstance(b, dict) else None


def _next_bot_id(db: Dict[str, Any]) -> int:
    bots = db.get("bots") or {}
    ids = [int(k) for k in bots.keys() if str(k).isdigit()]
    return (max(ids) + 1) if ids else 1


def create_bot_entry(
    owner_id: int,
    name: str,
    bot_token: str,
    folder_path: str,
    entry_file: str,
    ai_description: str = "",
    forbidden_hits: Optional[List[str]] = None,
) -> Dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    with db_lock:
        db = load_db()
        bid = _next_bot_id(db)
        entry = {
            "id": bid,
            "owner_id": int(owner_id),
            "name": name or f"Bot #{bid}",
            "bot_token": bot_token,
            "folder_path": str(folder_path),
            "entry_file": entry_file,
            "status": "stopped",
            "pid": None,
            "ai_description": ai_description,
            "forbidden_hits": forbidden_hits or [],
            "last_start_at": None,
            "last_heartbeat_at": None,
            "created_at": now_iso,
        }
        db["bots"][str(bid)] = entry
        save_db(db, backup_github=True)
        return dict(entry)


def update_bot_entry(bot_id: int, **fields: Any) -> None:
    with db_lock:
        db = load_db()
        b = db.get("bots", {}).get(str(int(bot_id)))
        if isinstance(b, dict):
            b.update(fields)
            save_db(db, backup_github=False)


def delete_bot_entry(bot_id: int) -> None:
    with db_lock:
        db = load_db()
        if str(int(bot_id)) in db.get("bots", {}):
            del db["bots"][str(int(bot_id))]
            save_db(db, backup_github=True)


def get_miniapp_url() -> str:
    db = load_db()
    cfg_url = str((db.get("settings") or {}).get("miniapp_url") or os.getenv("MINIAPP_URL") or "").strip()
    if cfg_url:
        return cfg_url
    render_url = os.getenv("RENDER_EXTERNAL_URL", "").strip()
    if render_url.startswith("http"):
        return f"{render_url.rstrip('/')}/miniapp"
    return f"http://127.0.0.1:{HTTP_PORT}/miniapp"


# ==============================================================================
# 3. TELEGRAM API KATMANI (401 KORUMALI + 3 NOKTA MENÜ + MİNİ APP BUTONU)
# ==============================================================================

def _is_401(data: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(data, dict):
        return False
    desc = str(data.get("description") or "").lower()
    return data.get("error_code") == 401 or "unauthorized" in desc


def _tg_post(method: str, payload: Dict[str, Any], timeout: int = 20) -> Tuple[bool, Dict[str, Any]]:
    url = f"{API_BASE}/{method}"
    if requests is not None:
        try:
            r = requests.post(url, json=payload, timeout=timeout)
            d = r.json() if r.content else {}
            if r.status_code == 401 or _is_401(d):
                return False, {"error_code": 401, "description": "Unauthorized (401)"}
            if r.status_code == 200 and d.get("ok"):
                return True, d
            return False, d if isinstance(d, dict) else {"description": f"HTTP {r.status_code}"}
        except Exception:
            pass
    try:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=raw, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            d = json.loads(resp.read().decode("utf-8", errors="replace"))
            if _is_401(d):
                return False, {"error_code": 401, "description": "Unauthorized (401)"}
            return bool(d.get("ok")), d
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return False, {"error_code": 401, "description": "Unauthorized (401)"}
        return False, {"error_code": e.code, "description": str(e)}
    except Exception as exc:
        return False, {"description": str(exc)}


def _tg_get(method: str, params: Optional[Dict[str, Any]] = None, timeout: int = 20) -> Tuple[bool, Dict[str, Any]]:
    q = urllib.parse.urlencode(params or {})
    url = f"{API_BASE}/{method}" + (f"?{q}" if q else "")
    if requests is not None:
        try:
            r = requests.get(url, timeout=timeout)
            d = r.json() if r.content else {}
            if r.status_code == 401 or _is_401(d):
                return False, {"error_code": 401, "description": "Unauthorized (401)"}
            if r.status_code == 200 and d.get("ok"):
                return True, d
            return False, d if isinstance(d, dict) else {"description": f"HTTP {r.status_code}"}
        except Exception:
            pass
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            d = json.loads(resp.read().decode("utf-8", errors="replace"))
            if _is_401(d):
                return False, {"error_code": 401, "description": "Unauthorized (401)"}
            return bool(d.get("ok")), d
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return False, {"error_code": 401, "description": "Unauthorized (401)"}
        return False, {"error_code": e.code, "description": str(e)}
    except Exception as exc:
        return False, {"description": str(exc)}


def send_msg(
    chat_id: int,
    text: str,
    reply_markup: Optional[Dict[str, Any]] = None,
    parse_mode: Optional[str] = "HTML",
) -> Optional[Dict[str, Any]]:
    variants = [
        (parse_mode, reply_markup, text),
        (parse_mode, _strip_button_extras(reply_markup), text),
        (None, _strip_button_extras(reply_markup), _html_to_plain(_strip_tg_emoji(text))),
    ]
    for pm, mk, txt in variants:
        payload: Dict[str, Any] = {"chat_id": int(chat_id), "text": txt[:4096], "disable_web_page_preview": True}
        if pm:
            payload["parse_mode"] = pm
        if mk:
            payload["reply_markup"] = mk
        ok, res = _tg_post("sendMessage", payload, timeout=15)
        if ok:
            return res.get("result")
        if _is_401(res):
            return None
    return None


def edit_msg(
    chat_id: int,
    message_id: int,
    text: str,
    reply_markup: Optional[Dict[str, Any]] = None,
    parse_mode: Optional[str] = "HTML",
) -> Optional[Dict[str, Any]]:
    variants = [
        (parse_mode, reply_markup, text),
        (parse_mode, _strip_button_extras(reply_markup), text),
        (None, _strip_button_extras(reply_markup), _html_to_plain(_strip_tg_emoji(text))),
    ]
    for pm, mk, txt in variants:
        payload: Dict[str, Any] = {
            "chat_id": int(chat_id),
            "message_id": int(message_id),
            "text": txt[:4096],
            "disable_web_page_preview": True,
        }
        if pm:
            payload["parse_mode"] = pm
        if mk:
            payload["reply_markup"] = mk
        ok, res = _tg_post("editMessageText", payload, timeout=15)
        if ok:
            return res.get("result")
        if "message is not modified" in str(res.get("description", "")).lower():
            return res.get("result") or {"message_id": message_id}
    return send_msg(chat_id, text, reply_markup=reply_markup, parse_mode=parse_mode)


def answer_cb(cb_id: str, text: str = "", alert: bool = False) -> None:
    p: Dict[str, Any] = {"callback_query_id": cb_id, "show_alert": alert}
    if text:
        p["text"] = text[:200]
    _tg_post("answerCallbackQuery", p, timeout=10)


def setup_menu_button_and_commands() -> None:
    """Configures 3-dot Menu Button (Mini App) and slash commands."""
    mini_url = get_miniapp_url()
    if mini_url.startswith("https://"):
        _tg_post(
            "setChatMenuButton",
            {
                "menu_button": {
                    "type": "web_app",
                    "text": "Mini App",
                    "web_app": {"url": mini_url},
                }
            },
            timeout=15,
        )
    _tg_post(
        "setMyCommands",
        {
            "commands": [
                {"command": "start", "description": "Botu ve menuyu baslat"},
                {"command": "bots", "description": "Botlarimi listele"},
                {"command": "admin", "description": "Admin panelini ac"},
            ]
        },
        timeout=15,
    )


def _download_doc(file_id: str, dest: Path) -> Tuple[bool, str]:
    ok, info = _tg_get("getFile", {"file_id": file_id}, timeout=15)
    if not ok:
        return False, str(info.get("description") or "getFile hatasi")
    fpath = (info.get("result") or {}).get("file_path")
    if not fpath:
        return False, "file_path yok"
    url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{fpath}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        urllib.request.urlretrieve(url, str(dest))
        return True, str(dest)
    except Exception as exc:
        return False, str(exc)


# ==============================================================================
# 4. YASAKLI MODÜL TARAMA + 10 SANİYELİK MANTIKLI AI AÇIKLAMASI
# ==============================================================================

def _normalize_pip_pkg(spec: str) -> str:
    raw = (spec or "").strip()
    base = re.split(r"[=<>!~;\[ ]", raw)[0].strip().lower()
    if base == "telegram":
        return "python-telegram-bot" + raw[len(base):]
    return raw


def _install_pip_pkg_safe(pkg_spec: str) -> Tuple[bool, str]:
    """Installs pip package into `LOCAL_SITE_PACKAGES` with `telegram` -> `python-telegram-bot` mapping."""
    pkg = _normalize_pip_pkg(pkg_spec)
    env = os.environ.copy()
    env["PYTHONPATH"] = f"{LOCAL_SITE_PACKAGES}{os.pathsep}{env.get('PYTHONPATH', '')}".rstrip(os.pathsep)
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"

    subprocess.run([sys.executable, "-m", "pip", "--version"], env=env, capture_output=True)
    proc = subprocess.run(
        [sys.executable, "-m", "pip", "install", "--break-system-packages", "--target", str(LOCAL_SITE_PACKAGES), pkg],
        env=env,
        text=True,
        capture_output=True,
        timeout=150,
    )
    if proc.returncode == 0:
        return True, f"{pkg} basariyla kuruldu."
    return False, (proc.stderr or proc.stdout or "Kurulum hatasi")[-500:]


def scan_forbidden_modules_in_folder(folder: Path) -> List[str]:
    """Scans all `.py` files in `folder` for user-defined forbidden modules and dangerous calls."""
    db = load_db()
    forbidden_set = {str(m).strip().lower() for m in ((db.get("settings") or {}).get("forbidden_modules") or []) if str(m).strip()}
    hits: List[str] = []
    seen = set()

    for py_file in sorted(folder.rglob("*.py")):
        try:
            src = py_file.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        rel = os.path.relpath(py_file, folder).replace("\\", "/")

        try:
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top_mod = alias.name.split(".")[0].lower()
                        if top_mod in forbidden_set:
                            tag = f"{rel}: import {alias.name}"
                            if tag not in seen:
                                seen.add(tag)
                                hits.append(tag)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top_mod = node.module.split(".")[0].lower()
                    if top_mod in forbidden_set:
                        tag = f"{rel}: from {node.module} import ..."
                        if tag not in seen:
                            seen.add(tag)
                            hits.append(tag)
        except SyntaxError:
            pass

        for mod_name in forbidden_set:
            if re.search(rf"(?m)^\s*(?:import|from)\s+{re.escape(mod_name)}\b", src):
                tag = f"{rel}: {mod_name}"
                if tag not in seen:
                    seen.add(tag)
                    hits.append(tag)

        for pat, label in FORBIDDEN_CALL_PATTERNS:
            if pat in src:
                tag = f"{rel}: {label}"
                if tag not in seen:
                    seen.add(tag)
                    hits.append(tag)

    return hits


def call_nvidia_ai(system_prompt: str, user_prompt: str, max_tokens: int = 350, temperature: float = 0.25) -> str:
    db = load_db()
    keys_cfg = (db.get("settings") or {}).get("ai_keys") or []
    candidates: List[str] = []
    for item in keys_cfg:
        if isinstance(item, dict) and str(item.get("key") or "").strip():
            candidates.append(str(item["key"]).strip())
    if DEFAULT_NVIDIA_API_KEY and DEFAULT_NVIDIA_API_KEY not in candidates:
        candidates.append(DEFAULT_NVIDIA_API_KEY)

    payload = {
        "model": NVIDIA_NIM_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    for api_key in candidates:
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        try:
            if requests is not None:
                r = requests.post(NVIDIA_NIM_ENDPOINT, json=payload, headers=headers, timeout=25)
                if r.status_code == 200:
                    ch = (r.json().get("choices") or [])
                    if ch:
                        txt = str(((ch[0] or {}).get("message") or {}).get("content") or "").strip()
                        if txt:
                            return txt
            else:
                req = urllib.request.Request(
                    NVIDIA_NIM_ENDPOINT,
                    data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                    headers=headers,
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=25) as resp:
                    d = json.loads(resp.read().decode("utf-8", errors="replace"))
                    ch = d.get("choices") or []
                    if ch:
                        txt = str(((ch[0] or {}).get("message") or {}).get("content") or "").strip()
                        if txt:
                            return txt
        except Exception:
            continue
    return ""


def ai_analyze_code_logically(code_text: str, filename: str, forbidden_hits: List[str]) -> Tuple[bool, str]:
    """
    Asks AI to produce a logical, accurate explanation of what the code does
    and whether it is safe (`GUVENLI` / `RISKLI`), taking forbidden module hits into account.
    """
    hits_summary = ", ".join(forbidden_hits[:10]) if forbidden_hits else "Yok"
    sys_p = (
        "Sen deneyimli bir Python kod denetimcisisin. Sana verilen kodu incele ve "
        "kodun gercekte ne ise yaradigini mantikli, net ve abartisiz 2-3 cumle ile acikla. "
        "Ayrica guvenlik kararini 'KARAR: GUVENLI' veya 'KARAR: RISKLI' olarak belirt. "
        "Yasakli modul/cagri bulunduysa bunu aciklamada mutlaka mantikli sekilde ele al."
    )
    usr_p = (
        f"Dosya: {filename}\n"
        f"Tespit edilen yasakli modul/cagri bulgulari: {hits_summary}\n"
        f"Kod:\n{code_text[:8000]}"
    )
    ai_reply = call_nvidia_ai(sys_p, usr_p, max_tokens=320, temperature=0.2)
    if ai_reply:
        is_risky = bool(forbidden_hits) or ("KARAR: RISKLI" in ai_reply.upper())
        return is_risky, ai_reply.strip()

    # Fallback mantikli aciklama (AI ag hatasi durumunda kod icerigine gore uretilir)
    funcs = re.findall(r"(?m)^\s*(?:async\s+)?def\s+([a-zA-Z0-9_]+)", code_text)
    cmds = re.findall(r'["\']/([a-zA-Z0-9_]{2,25})["\']', code_text)
    detail_parts: List[str] = []
    if cmds:
        detail_parts.append(f"/{', /'.join(dict.fromkeys(cmds[:5]))} komutlarini isleyen bir bot/betik")
    elif funcs:
        detail_parts.append(f"{', '.join(dict.fromkeys(funcs[:5]))} fonksiyonlarini iceren bir Python betigi")
    else:
        detail_parts.append("temel Python islemleri yapan bir betik")

    if forbidden_hits:
        desc = f"Bu dosya ({filename}), {detail_parts[0]}; ancak yasakli bulunan ({hits_summary}) kullanimini icerdigi icin riskli goruldu. KARAR: RISKLI"
        return True, desc
    desc = f"Bu dosya ({filename}), {detail_parts[0]} olarak gorunuyor ve yasakli modul tespit edilmedi. KARAR: GUVENLI"
    return False, desc


def run_10s_scan_with_ai_explanation(
    chat_id: int,
    folder: Path,
    user_id: int,
    filename: str,
) -> Dict[str, Any]:
    """
    Runs forbidden module scan + AI logical explanation over 10 seconds with live progress
    and displays AI's explanation during/after scanning.
    """
    status_msg = send_msg(
        chat_id,
        f"{pe('📊')} <b>10 Saniyelik Kod & AI Taramasi Basladi</b>\n"
        f"{pe('🔹')} Yasakli moduller ve kod mantigi inceleniyor...",
    )
    msg_id = (status_msg or {}).get("message_id")

    combined = ""
    for py_f in sorted(folder.rglob("*.py")):
        try:
            combined += f"\n# --- {py_f.name} ---\n" + py_f.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            pass

    result_box: Dict[str, Any] = {
        "forbidden_hits": [],
        "ai_risky": False,
        "ai_explanation": "",
        "done": False,
    }

    def _worker() -> None:
        hits = scan_forbidden_modules_in_folder(folder)
        risky, expl = ai_analyze_code_logically(combined, filename, hits)
        result_box["forbidden_hits"] = hits
        result_box["ai_risky"] = risky
        result_box["ai_explanation"] = expl
        result_box["done"] = True

    t = threading.Thread(target=_worker, daemon=True)
    t.start()

    steps = 5
    for step in range(1, steps + 1):
        if stop_event.is_set():
            break
        time.sleep(SCAN_DURATION_SECONDS / steps)
        pct = step * 20
        if result_box["done"] and result_box["ai_explanation"]:
            ai_line = f"\n{pe('🔹')} <b>AI Aciklamasi:</b>\n{html.escape(str(result_box['ai_explanation'])[:450])}"
        else:
            ai_line = f"\n{pe('🔹')} <b>AI Durum:</b> Kodun amaci ve modulleri analiz ediliyor..."
        if msg_id:
            edit_msg(
                chat_id,
                int(msg_id),
                f"{pe('📊')} <b>Kod & AI Taramasi — %{pct}</b>{ai_line}",
            )

    t.join(timeout=20.0)
    hits = list(result_box["forbidden_hits"])
    ai_risky = bool(result_box["ai_risky"])
    ai_expl = str(result_box["ai_explanation"] or "Kod incelendi.")

    exempt = is_admin_id(user_id)
    blocked = (not exempt) and (bool(hits) or ai_risky)

    with db_lock:
        db = load_db()
        db["scan_logs"].append(
            {
                "id": uuid.uuid4().hex[:8],
                "user_id": int(user_id),
                "filename": filename,
                "forbidden_hits": hits,
                "blocked": blocked,
                "ai_explanation": ai_expl,
                "at": datetime.now(timezone.utc).isoformat(),
            }
        )
        db["scan_logs"] = db["scan_logs"][-100:]
        save_db(db, backup_github=True)

    if msg_id:
        verdict_icon = pe("❌") if blocked else pe("✅")
        verdict_txt = "ENGELLENDI (Riskli)" if blocked else ("ONAYLANDI (Admin Muaf)" if exempt else "ONAYLANDI (Guvenli)")
        edit_msg(
            chat_id,
            int(msg_id),
            f"{verdict_icon} <b>Tarama Tamamlandi: {verdict_txt}</b>\n\n"
            f"{pe('🔹')} <b>AI Aciklamasi:</b>\n{html.escape(ai_expl[:900])}",
        )

    return {
        "blocked": blocked,
        "forbidden_hits": hits,
        "ai_explanation": ai_expl,
    }


# ==============================================================================
# 5. BOT SÜREÇ YÖNETİMİ VE 5 SAATLİK `/start` DÖNGÜSÜ
# ==============================================================================

def _detect_entry_file(folder: Path) -> str:
    for cand in ("main.py", "bot.py", "run.py", "app.py"):
        if (folder / cand).is_file():
            return cand
    pys = sorted(folder.rglob("*.py"))
    if pys:
        return os.path.relpath(pys[0], folder).replace("\\", "/")
    return "main.py"


def _extract_token_from_folder(folder: Path) -> str:
    for f in folder.rglob("*"):
        if f.is_file() and f.suffix.lower() in {".py", ".env", ".txt", ".json"}:
            try:
                m = TOKEN_REGEX.search(f.read_text(encoding="utf-8", errors="ignore"))
                if m:
                    return m.group(1)
            except Exception:
                pass
    return ""


def _verify_token_401(token: str) -> Tuple[bool, bool, str]:
    """Returns `(ok, is_401, bot_name)`."""
    if not token or not TOKEN_REGEX.match(token.strip()):
        return False, True, ""
    url = f"https://api.telegram.org/bot{token.strip()}/getMe"
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=10) as resp:
            d = json.loads(resp.read().decode("utf-8", errors="replace"))
            if d.get("ok"):
                res = d.get("result") or {}
                name = res.get("first_name") or res.get("username") or "Bot"
                return True, False, str(name)
            return False, _is_401(d), ""
    except urllib.error.HTTPError as e:
        return False, (e.code == 401), ""
    except Exception:
        return False, False, ""


def start_hosted_bot(bot_id: int) -> Tuple[bool, str]:
    bot = get_bot(bot_id)
    if not bot:
        return False, f"{pe('❌')} Bot #{bot_id} bulunamadi."
    folder = Path(bot["folder_path"])
    entry = folder / str(bot.get("entry_file") or "main.py")
    if not entry.exists():
        return False, f"{pe('❌')} Giris dosyasi bulunamadi: {html.escape(entry.name)}"

    tok = str(bot.get("bot_token") or "").strip() or _extract_token_from_folder(folder)
    if tok:
        ok_me, is_401, _ = _verify_token_401(tok)
        if not ok_me and is_401:
            update_bot_entry(bot_id, status="error_401", pid=None)
            return False, f"{pe('❌')} <b>401 Unauthorized:</b> Bot tokeni gecersiz veya yetkisiz."

    stop_hosted_bot(bot_id, silent=True)

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONPATH"] = f"{LOCAL_SITE_PACKAGES}{os.pathsep}{env.get('PYTHONPATH', '')}".rstrip(os.pathsep)
    if tok:
        env["BOT_TOKEN"] = tok
        env["TOKEN"] = tok

    log_path = folder / "runtime.log"
    lf = open(log_path, "a", encoding="utf-8", errors="replace")
    lf.write(f"\n=== [{datetime.now(timezone.utc).isoformat()}] Start: {entry.name} ===\n")
    lf.flush()

    kwargs: Dict[str, Any] = {"cwd": str(folder), "env": env, "stdout": lf, "stderr": subprocess.STDOUT}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kwargs["start_new_session"] = True

    try:
        proc = subprocess.Popen([sys.executable, str(entry)], **kwargs)
    finally:
        lf.close()

    time.sleep(0.4)
    if proc.poll() is not None:
        tail = read_bot_log(bot_id, 10)
        if "401" in tail.lower() or "unauthorized" in tail.lower():
            update_bot_entry(bot_id, status="error_401", pid=None)
            return False, f"{pe('❌')} <b>401 Unauthorized:</b> Token hatasi nedeniyle bot baslatilamadi."
        update_bot_entry(bot_id, status="stopped", pid=None)
        return False, f"{pe('❌')} Bot baslarken kapandi.\n<pre>{html.escape(tail)}</pre>"

    now_iso = datetime.now(timezone.utc).isoformat()
    with state_lock:
        bot_processes[int(bot_id)] = proc
    update_bot_entry(bot_id, status="running", pid=proc.pid, last_start_at=now_iso)
    return True, f"{pe('✅')} <b>{html.escape(bot['name'])}</b> (#{bot_id}) baslatildi (PID: <code>{proc.pid}</code>)."


def stop_hosted_bot(bot_id: int, silent: bool = False) -> Tuple[bool, str]:
    bot = get_bot(bot_id)
    if not bot:
        return False, f"{pe('❌')} Bot bulunamadi."
    with state_lock:
        proc = bot_processes.pop(int(bot_id), None)
    if proc is not None and proc.poll() is None:
        try:
            if os.name != "nt":
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            else:
                proc.terminate()
            proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    update_bot_entry(bot_id, status="stopped", pid=None)
    if silent:
        return True, "Durduruldu."
    return True, f"{pe('⛔')} <b>{html.escape(bot['name'])}</b> (#{bot_id}) durduruldu."


def read_bot_log(bot_id: int, lines: int = 30) -> str:
    bot = get_bot(bot_id)
    if not bot:
        return "Bot bulunamadi."
    p = Path(bot["folder_path"]) / "runtime.log"
    if not p.exists():
        return "Log kaydi yok."
    all_l = p.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(all_l[-lines:])[-3000:] or "Log bos."


def _send_start_heartbeat_to_bot(bot: Dict[str, Any]) -> None:
    """Sends `/start` to bot owner chat every 5 hours for active bots with valid tokens."""
    tok = str(bot.get("bot_token") or "").strip()
    owner_id = int(bot.get("owner_id") or 0)
    if not tok or not TOKEN_REGEX.match(tok) or owner_id <= 0:
        return
    ok_me, is_401, _ = _verify_token_401(tok)
    if not ok_me or is_401:
        return
    try:
        urllib.request.urlopen(
            urllib.request.Request(
                f"https://api.telegram.org/bot{tok}/sendMessage",
                data=json.dumps({"chat_id": owner_id, "text": "/start"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            ),
            timeout=8,
        )
    except Exception:
        pass


def five_hour_start_loop() -> None:
    """Every 5 hours (`FIVE_HOURS_SECONDS`), triggers `/start` on running bots and backs up JSON."""
    print(f"[BOOT] 5 saatlik /start dongusu aktif ({int(FIVE_HOURS_SECONDS)}s).")
    while not stop_event.is_set():
        stop_event.wait(FIVE_HOURS_SECONDS)
        if stop_event.is_set():
            break
        now_iso = datetime.now(timezone.utc).isoformat()
        with db_lock:
            db = load_db()
            db["meta"]["last_start_cycle_at"] = now_iso
            save_db(db, backup_github=True)
        for b in get_all_bots():
            if b.get("status") == "running":
                _send_start_heartbeat_to_bot(b)
                update_bot_entry(int(b["id"]), last_heartbeat_at=now_iso)


# ==============================================================================
# 6. MİNİ APP DASHBOARD + PROFİL + ADMİN PANEL (TEK DOSYADA)
# ==============================================================================

MINIAPP_HTML: str = """<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>RagnarHostinger MiniApp</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
  :root {
    --bg: #050814;
    --panel: rgba(16, 23, 48, 0.84);
    --line: rgba(139, 92, 246, 0.35);
    --accent1: #8b5cf6;
    --accent2: #06b6d4;
    --ok: #22c55e;
    --err: #ef4444;
    --txt: #f8fafc;
    --muted: #94a3b8;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; font-family: Inter, system-ui, sans-serif; }
  body {
    min-height: 100vh;
    color: var(--txt);
    background: radial-gradient(circle at 12% 12%, rgba(139,92,246,0.28), transparent 45%),
                radial-gradient(circle at 88% 85%, rgba(6,182,212,0.22), transparent 45%),
                var(--bg);
    padding: 16px;
  }
  .wrap { max-width: 780px; margin: 0 auto; }
  .card {
    background: var(--panel);
    backdrop-filter: blur(14px);
    border: 1px solid var(--line);
    border-radius: 18px;
    padding: 16px;
    margin-bottom: 14px;
    box-shadow: 0 12px 32px rgba(0,0,0,0.45);
  }
  .top { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
  .title {
    font-size: 1.2rem; font-weight: 800;
    background: linear-gradient(90deg, var(--accent1), var(--accent2));
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  }
  .pill {
    padding: 5px 10px; border-radius: 999px; font-size: 0.75rem; font-weight: 700;
    background: rgba(6,182,212,0.15); color: var(--accent2); border: 1px solid rgba(6,182,212,0.4);
  }
  .tabs { display: flex; gap: 8px; margin-top: 12px; flex-wrap: wrap; }
  .tab {
    padding: 8px 14px; border-radius: 12px; border: 1px solid var(--line);
    background: rgba(9,13,28,0.8); color: var(--txt); font-weight: 700; cursor: pointer; font-size: 0.85rem;
  }
  .tab.active { background: linear-gradient(90deg, var(--accent1), var(--accent2)); border-color: transparent; }
  .grid3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-top: 12px; }
  .stat { background: rgba(8,12,24,0.8); border-radius: 14px; padding: 12px; text-align: center; border: 1px solid rgba(148,163,184,0.15); }
  .stat .v { font-size: 1.25rem; font-weight: 800; color: var(--accent2); }
  .muted { color: var(--muted); font-size: 0.82rem; }
  .row-item {
    display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap;
    background: rgba(9,13,28,0.85); border: 1px solid rgba(139,92,246,0.25);
    border-radius: 14px; padding: 12px; margin-top: 10px;
  }
  .btn {
    padding: 7px 12px; border-radius: 10px; border: none; font-weight: 700; cursor: pointer; font-size: 0.8rem;
    color: #fff; background: var(--accent1);
  }
  .btn.ok { background: var(--ok); }
  .btn.err { background: var(--err); }
  .adm-form { display: grid; grid-template-columns: 1fr auto; gap: 8px; margin-top: 10px; }
  input {
    width: 100%; padding: 10px 12px; border-radius: 11px; border: 1px solid var(--line);
    background: rgba(6,10,22,0.9); color: var(--txt); font-size: 0.88rem;
  }
  .hidden { display: none; }
  pre {
    margin-top: 10px; background: rgba(4,7,16,0.92); padding: 10px; border-radius: 12px;
    font-size: 0.76rem; overflow-x: auto; color: #cbd5e1; max-height: 200px;
  }
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <div class="top">
      <div class="title">RAGNAR HOSTINGER DASHBOARD</div>
      <span class="pill" id="dbBadge">ragnar_hostinger.json</span>
    </div>
    <div class="row-item" id="profileBox">
      <div>
        <div id="pName" style="font-weight:800;">Yukleniyor...</div>
        <div class="muted" id="pMeta">ID: - | @username | Durum: -</div>
      </div>
      <span class="pill" id="pRole">Kullanici</span>
    </div>

    <div class="tabs">
      <button class="tab active" onclick="showTab('dash', this)">Dashboard</button>
      <button class="tab" onclick="showTab('bots', this)">Botlar</button>
      <button class="tab" id="admTabBtn" onclick="showTab('admin', this)">Admin Panel</button>
    </div>
  </div>

  <div id="tab-dash" class="card">
    <b>Genel Durum & 5 Saatlik /start Dongusu</b>
    <div class="grid3">
      <div class="stat"><div class="v" id="sBots">0</div><div class="muted">Botlarim</div></div>
      <div class="stat"><div class="v" id="sRun">0</div><div class="muted">Aktif Bot</div></div>
      <div class="stat"><div class="v" id="sSlot">Evet</div><div class="muted">Bot Ekleme Hakki</div></div>
    </div>
    <div class="muted" style="margin-top:10px;" id="lastCycle">Son 5 Saatlik /start: -</div>
  </div>

  <div id="tab-bots" class="card hidden">
    <b>Botlarim</b>
    <div id="botsList"><div class="muted" style="margin-top:8px;">Yukleniyor...</div></div>
    <pre id="logBox" class="hidden"></pre>
  </div>

  <div id="tab-admin" class="card hidden">
    <b>Admin Panel (ID veya @kullanici_adi)</b>
    <div class="muted" style="margin-top:4px;">Ornek hedef: <code>8813958289</code> veya <code>@RagnarOwner</code></div>
    <div class="adm-form">
      <input id="targetInput" placeholder="ID veya @kullanici_adi girin..." />
      <button class="btn ok" onclick="refreshAll()">Yenile</button>
    </div>
    <div class="tabs">
      <button class="btn ok" onclick="admAction('add_admin')">Admin Ekle</button>
      <button class="btn err" onclick="admAction('rem_admin')">Admin Cikar</button>
      <button class="btn err" onclick="admAction('ban')">Banla</button>
      <button class="btn ok" onclick="admAction('unban')">Ban Ac</button>
      <button class="btn err" onclick="admAction('mute')">Mute Et</button>
      <button class="btn ok" onclick="admAction('unmute')">Mute Ac</button>
      <button class="btn ok" onclick="admAction('grant_bot')">Bot Ekleme Hakki Ekle</button>
      <button class="btn err" onclick="admAction('revoke_bot')">Bot Ekleme Hakki Sil</button>
    </div>
    <div class="muted" id="admMsg" style="margin-top:10px;"></div>
  </div>
</div>

<script>
const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
if (tg) { tg.ready(); tg.expand(); }

function getUser() {
  const u = tg && tg.initDataUnsafe ? tg.initDataUnsafe.user : null;
  if (u && u.id) {
    return {
      user_id: u.id,
      username: u.username || "",
      first_name: u.first_name || "Kullanici",
      last_name: u.last_name || "",
      is_premium: !!u.is_premium
    };
  }
  const q = new URLSearchParams(window.location.search);
  return {
    user_id: Number(q.get("user_id") || "0"),
    username: q.get("username") || "",
    first_name: q.get("first_name") || "Ziyaretci",
    last_name: "",
    is_premium: false
  };
}

function showTab(name, el) {
  ["dash", "bots", "admin"].forEach(t => {
    document.getElementById("tab-" + t).classList.toggle("hidden", t !== name);
  });
  document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
  if (el) el.classList.add("active");
}

async function refreshAll() {
  const u = getUser();
  const q = new URLSearchParams({
    user_id: String(u.user_id),
    username: u.username,
    first_name: u.first_name,
    last_name: u.last_name,
    is_premium: u.is_premium ? "1" : "0"
  });
  const res = await fetch("/api/miniapp/state?" + q.toString());
  const data = await res.json();
  if (!data.ok) return;

  const prof = data.user || {};
  document.getElementById("pName").textContent = (prof.first_name || "Kullanici") + (prof.last_name ? " " + prof.last_name : "");
  document.getElementById("pMeta").textContent =
    "ID: " + (prof.user_id || 0) +
    " | @" + (prof.username || "-") +
    (prof.is_premium ? " | ⭐ Premium" : "") +
    (prof.banned ? " | 🚫 BANLI" : "") +
    (prof.muted ? " | 🔇 MUTELI" : "");
  document.getElementById("pRole").textContent = data.is_admin ? "Admin" : "Kullanici";

  const bots = data.bots || [];
  document.getElementById("sBots").textContent = String(bots.length);
  document.getElementById("sRun").textContent = String(bots.filter(b => b.status === "running").length);
  document.getElementById("sSlot").textContent = prof.can_add_bot !== false ? "Acik" : "Kapali";
  document.getElementById("lastCycle").textContent = "Son 5 Saatlik /start: " + ((data.meta && data.meta.last_start_cycle_at) || "Henuz calismadi");

  const list = document.getElementById("botsList");
  if (!bots.length) {
    list.innerHTML = '<div class="muted" style="margin-top:8px;">Kayitli bot yok.</div>';
  } else {
    list.innerHTML = bots.map(b => `
      <div class="row-item">
        <div>
          <b>#${b.id} — ${esc(b.name)}</b>
          <div class="muted">Durum: ${esc(b.status)} | ${esc((b.ai_description || "").slice(0, 90))}</div>
        </div>
        <div>
          <button class="btn ok" onclick="botCtl(${b.id}, 'start')">Baslat</button>
          <button class="btn err" onclick="botCtl(${b.id}, 'stop')">Durdur</button>
          <button class="btn" onclick="botLog(${b.id})">Log</button>
        </div>
      </div>
    `).join("");
  }
}

async function botCtl(botId, act) {
  const u = getUser();
  const r = await fetch("/api/miniapp/bot_action", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({actor_id: u.user_id, bot_id: botId, action: act})
  });
  const d = await r.json();
  alert(d.message || "Islem tamamlandi.");
  refreshAll();
}

async function botLog(botId) {
  const r = await fetch("/api/miniapp/bot_log?bot_id=" + botId);
  const d = await r.json();
  const box = document.getElementById("logBox");
  box.classList.remove("hidden");
  box.textContent = d.log || "Log yok.";
}

async function admAction(act) {
  const u = getUser();
  const target = document.getElementById("targetInput").value.trim();
  const r = await fetch("/api/miniapp/admin_action", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({actor_id: u.user_id, target: target, action: act})
  });
  const d = await r.json();
  document.getElementById("admMsg").textContent = d.message || (d.ok ? "Basarili" : "Hata");
  refreshAll();
}

function esc(s) {
  return String(s || "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}

refreshAll();
</script>
</body>
</html>
"""


def _miniapp_state_dict(user_id: int, username: str = "", first_name: str = "", last_name: str = "", is_premium: bool = False) -> Dict[str, Any]:
    db = load_db()
    if int(user_id) > 0:
        prof = ensure_user_in_db(int(user_id), username, first_name, last_name, is_premium)
        bots = get_user_bots(int(user_id))
    else:
        prof = {"user_id": 0, "username": username, "first_name": first_name or "Ziyaretci", "can_add_bot": True}
        bots = get_all_bots()
    safe_bots = [
        {k: v for k, v in b.items() if k != "bot_token"}
        for b in bots
    ]
    return {
        "ok": True,
        "user": prof,
        "is_admin": is_admin_id(int(user_id)),
        "bots": safe_bots,
        "meta": db.get("meta") or {},
    }


def _apply_admin_action(actor_id: int, target_ident: str, action: str) -> Tuple[bool, str]:
    if not is_admin_id(actor_id):
        return False, "Admin yetkiniz yok."
    target = resolve_user_identifier(target_ident)
    if not target:
        return False, f"Hedef bulunamadi ({target_ident})."
    tid = int(target["user_id"])

    with db_lock:
        db = load_db()
        u = db["users"].setdefault(
            str(tid),
            {
                "user_id": tid,
                "username": target.get("username", ""),
                "first_name": target.get("first_name", f"User {tid}"),
                "last_name": "",
                "is_premium": False,
                "can_add_bot": True,
                "max_bots": 3,
                "banned": False,
                "muted": False,
            },
        )
        admins = [int(x) for x in db.get("admins", []) if str(x).lstrip("-").isdigit()]

        if action == "add_admin":
            if tid not in admins:
                admins.append(tid)
            db["admins"] = admins
            msg = f"Admin eklendi: {tid} (@{u.get('username') or '-'})"
        elif action == "rem_admin":
            if tid == int(MAIN_ADMIN_ID):
                return False, "Ana admin cikarilamaz."
            db["admins"] = [x for x in admins if x != tid]
            msg = f"Admin cikarildi: {tid}"
        elif action == "ban":
            if tid == int(MAIN_ADMIN_ID):
                return False, "Ana admin banlanamaz."
            u["banned"] = True
            msg = f"Kullanici banlandi: {tid}"
        elif action == "unban":
            u["banned"] = False
            msg = f"Kullanici bani acildi: {tid}"
        elif action == "mute":
            if tid == int(MAIN_ADMIN_ID):
                return False, "Ana admin mute edilemez."
            u["muted"] = True
            msg = f"Kullanici mute edildi: {tid}"
        elif action == "unmute":
            u["muted"] = False
            msg = f"Kullanici mute acildi: {tid}"
        elif action == "grant_bot":
            u["can_add_bot"] = True
            msg = f"Bot ekleme hakki verildi: {tid}"
        elif action == "revoke_bot":
            u["can_add_bot"] = False
            msg = f"Bot ekleme hakki silindi: {tid}"
        else:
            return False, "Bilinmeyen islem."

        save_db(db, backup_github=True)
    return True, msg


class _FallbackMiniAppHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        if parsed.path == "/api/miniapp/state":
            uid = int((qs.get("user_id") or ["0"])[0] or "0")
            uname = (qs.get("username") or [""])[0]
            fname = (qs.get("first_name") or [""])[0]
            body = json.dumps(_miniapp_state_dict(uid, uname, fname), ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if parsed.path == "/api/miniapp/bot_log":
            bid = int((qs.get("bot_id") or ["0"])[0] or "0")
            body = json.dumps({"ok": True, "log": read_bot_log(bid, 40)}, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        html_b = MINIAPP_HTML.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html_b)))
        self.end_headers()
        self.wfile.write(html_b)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(length).decode("utf-8", errors="replace") if length > 0 else "{}"
        try:
            payload = json.loads(raw)
        except Exception:
            payload = {}
        if self.path == "/api/miniapp/admin_action":
            ok, msg = _apply_admin_action(int(payload.get("actor_id") or 0), str(payload.get("target") or ""), str(payload.get("action") or ""))
            out = json.dumps({"ok": ok, "message": msg}, ensure_ascii=False).encode("utf-8")
        elif self.path == "/api/miniapp/bot_action":
            bid = int(payload.get("bot_id") or 0)
            act = str(payload.get("action") or "")
            ok, msg = start_hosted_bot(bid) if act == "start" else stop_hosted_bot(bid)
            out = json.dumps({"ok": ok, "message": _html_to_plain(_strip_tg_emoji(msg))}, ensure_ascii=False).encode("utf-8")
        else:
            out = b'{"ok":false,"message":"Not found"}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, format: str, *args: Any) -> None:
        return


def http_miniapp_loop() -> None:
    if Flask is not None:
        app = Flask("RagnarHostingerApp")

        @app.get("/")
        @app.get("/miniapp")
        def _index() -> Any:
            return MINIAPP_HTML, 200, {"Content-Type": "text/html; charset=utf-8"}

        @app.get("/api/miniapp/state")
        def _state() -> Any:
            uid = int(request.args.get("user_id", "0") or "0")
            uname = request.args.get("username", "")
            fname = request.args.get("first_name", "")
            lname = request.args.get("last_name", "")
            prem = request.args.get("is_premium", "0") == "1"
            return jsonify(_miniapp_state_dict(uid, uname, fname, lname, prem)), 200

        @app.get("/api/miniapp/bot_log")
        def _log() -> Any:
            bid = int(request.args.get("bot_id", "0") or "0")
            return jsonify({"ok": True, "log": read_bot_log(bid, 40)}), 200

        @app.post("/api/miniapp/bot_action")
        def _bot_act() -> Any:
            p = request.get_json(silent=True) or {}
            actor_id = int(p.get("actor_id") or 0)
            bid = int(p.get("bot_id") or 0)
            b = get_bot(bid)
            if not b or (int(b.get("owner_id", 0)) != actor_id and not is_admin_id(actor_id)):
                return jsonify({"ok": False, "message": "Yetkisiz islem."}), 403
            ok, msg = start_hosted_bot(bid) if p.get("action") == "start" else stop_hosted_bot(bid)
            return jsonify({"ok": ok, "message": _html_to_plain(_strip_tg_emoji(msg))}), 200

        @app.post("/api/miniapp/admin_action")
        def _adm_act() -> Any:
            p = request.get_json(silent=True) or {}
            ok, msg = _apply_admin_action(
                int(p.get("actor_id") or 0),
                str(p.get("target") or ""),
                str(p.get("action") or ""),
            )
            return jsonify({"ok": ok, "message": msg}), 200

        try:
            app.run(host=HTTP_HOST, port=HTTP_PORT, debug=False, use_reloader=False, threaded=True)
            return
        except Exception as exc:
            print(f"[HTTP] Flask hatasi ({exc}), fallback sunucuya geciliyor.")

    srv = ThreadingHTTPServer((HTTP_HOST, HTTP_PORT), _FallbackMiniAppHandler)
    srv.timeout = 1.0
    while not stop_event.is_set():
        srv.handle_request()
    srv.server_close()


# ==============================================================================
# 7. BOT MENÜLERİ, KOMUTLARI, CALLBACK VE DOSYA AKIŞI
# ==============================================================================

def _set_state(uid: int, state: str, data: Optional[Dict[str, Any]] = None) -> None:
    with state_lock:
        user_states[int(uid)] = {"state": state, "data": data or {}}


def _get_state(uid: int) -> Optional[Dict[str, Any]]:
    with state_lock:
        s = user_states.get(int(uid))
        return dict(s) if s else None


def _clear_state(uid: int) -> None:
    with state_lock:
        user_states.pop(int(uid), None)


def build_main_menu(user_id: int) -> Tuple[str, Dict[str, Any]]:
    u = ensure_user_in_db(user_id)
    bots = get_user_bots(user_id)
    running = sum(1 for b in bots if b.get("status") == "running")
    mini_url = get_miniapp_url()
    top_btn = (
        make_btn("Mini App", web_app_url=mini_url, style="success", emoji="🚀")
        if mini_url.startswith("https://")
        else make_btn("Mini App", url=mini_url, style="success", emoji="🚀")
    )
    txt = (
        f"{pe('🚀')} <b>RagnarHostinger Kontrol Paneli</b>\n"
        f"{pe('👤')} <b>Kullanici:</b> {html.escape(u.get('first_name') or 'Kullanici')} (<code>{user_id}</code>)\n"
        f"{pe('📦')} <b>Botlar:</b> {len(bots)} | {pe('✅')} <b>Aktif:</b> {running} | "
        f"{pe('🔑')} <b>Bot Ekleme:</b> {'Acik' if can_user_add_bot(user_id) else 'Kapali'}"
    )
    rows: List[List[Dict[str, Any]]] = [
        [top_btn],
        [
            make_btn("Botlarim", callback_data="menu:bots", style="primary", emoji="📦"),
            make_btn("Bot Yukle", callback_data="menu:upload", style="success", emoji="➕"),
        ],
        [
            make_btn("Pip Yukle", callback_data="menu:pip_pick", style="primary", emoji="📦"),
            make_btn("Profilim", callback_data="menu:profile", style="primary", emoji="👤"),
        ],
    ]
    if is_admin_id(user_id):
        rows.append([make_btn("Admin Panel", callback_data="menu:admin", style="danger", emoji="👑")])
    return txt, style_buttons(rows)


def build_bots_menu(user_id: int) -> Tuple[str, Dict[str, Any]]:
    bots = get_user_bots(user_id)
    lines = [f"{pe('📦')} <b>Botlarim ({len(bots)})</b>\n"]
    rows: List[List[Dict[str, Any]]] = []
    for b in bots:
        st_lbl = "Aktif" if b.get("status") == "running" else "Durdu"
        lines.append(f"{pe('✅') if b.get('status') == 'running' else pe('⛔')} <b>{html.escape(b['name'])}</b> (#{b['id']}) — {st_lbl}")
        rows.append([make_btn(f"{b['name'][:18]} (#{b['id']})", callback_data=f"bot_panel:{b['id']}", style="primary", emoji="📦")])
    rows.append([make_btn("Ana Menu", callback_data="menu:main", style="primary", emoji="🔙")])
    return "\n".join(lines), style_buttons(rows)


def build_bot_panel(bot_id: int) -> Optional[Tuple[str, Dict[str, Any]]]:
    b = get_bot(bot_id)
    if not b:
        return None
    running = b.get("status") == "running"
    ai_desc = str(b.get("ai_description") or "")
    txt = (
        f"{pe('📦')} <b>Bot Paneli: {html.escape(b['name'])}</b> (#{b['id']})\n"
        f"{pe('✅') if running else pe('⛔')} <b>Durum:</b> {'Aktif' if running else b.get('status')}\n"
        f"{pe('📁')} <b>Dosya:</b> <code>{html.escape(str(b.get('entry_file') or 'main.py'))}</code>\n"
        f"{pe('🔹')} <b>AI Aciklamasi:</b> {html.escape(ai_desc[:350])}"
    )
    rows = [
        [
            make_btn("Durdur", callback_data=f"bot_stop:{bot_id}", style="danger", emoji="⛔")
            if running
            else make_btn("Baslat", callback_data=f"bot_start:{bot_id}", style="success", emoji="🚀"),
            make_btn("Loglar", callback_data=f"bot_logs:{bot_id}", style="primary", emoji="📋"),
        ],
        [
            make_btn("Pip Yukle", callback_data=f"bot_pip:{bot_id}", style="success", emoji="📦"),
            make_btn("Sil", callback_data=f"bot_del:{bot_id}", style="danger", emoji="🗑"),
        ],
        [make_btn("Botlarim", callback_data="menu:bots", style="primary", emoji="🔙")],
    ]
    return txt, style_buttons(rows)


def build_admin_panel() -> Tuple[str, Dict[str, Any]]:
    db = load_db()
    txt = (
        f"{pe('👑')} <b>Admin Panel</b>\n"
        f"{pe('📊')} <b>Kullanici:</b> {len(db.get('users') or {})} | "
        f"{pe('📦')} <b>Bot:</b> {len(db.get('bots') or {})} | "
        f"{pe('👑')} <b>Admin:</b> {len(db.get('admins') or [])}\n"
        f"{pe('🔹')} Tum islemlerde <b>ID</b> veya <b>@kullanici_adi</b> girebilirsiniz."
    )
    rows = [
        [
            make_btn("Admin Ekle", callback_data="adm_inp:add_admin", style="success", emoji="👑"),
            make_btn("Admin Cikar", callback_data="adm_inp:rem_admin", style="danger", emoji="🗑"),
        ],
        [
            make_btn("Banla", callback_data="adm_inp:ban", style="danger", emoji="⛔"),
            make_btn("Ban Ac", callback_data="adm_inp:unban", style="success", emoji="✅"),
        ],
        [
            make_btn("Mute Et", callback_data="adm_inp:mute", style="danger", emoji="⚠️"),
            make_btn("Mute Ac", callback_data="adm_inp:unmute", style="success", emoji="✅"),
        ],
        [
            make_btn("Bot Ekleme Hakki Ekle", callback_data="adm_inp:grant_bot", style="success", emoji="➕"),
            make_btn("Bot Ekleme Hakki Sil", callback_data="adm_inp:revoke_bot", style="danger", emoji="🗑"),
        ],
        [
            make_btn("GitHub Yedekle", callback_data="adm_gh_backup", style="primary", emoji="🔄"),
            make_btn("Ana Menu", callback_data="menu:main", style="primary", emoji="🔙"),
        ],
    ]
    return txt, style_buttons(rows)


def _process_uploaded_folder(chat_id: int, user_id: int, folder: Path, base_name: str, filename: str) -> None:
    if not can_user_add_bot(user_id):
        send_msg(chat_id, f"{pe('❌')} Bot ekleme hakkiniz kapali veya limitiniz dolu.")
        return

    scan = run_10s_scan_with_ai_explanation(chat_id, folder, user_id, filename)
    if scan["blocked"]:
        return

    entry_rel = _detect_entry_file(folder)
    tok = _extract_token_from_folder(folder)
    bot_title = base_name
    if tok:
        ok_me, _, remote_name = _verify_token_401(tok)
        if ok_me and remote_name:
            bot_title = remote_name

    dest_dir = HOSTING_ROOT / f"u{user_id}_{int(time.time())}_{uuid.uuid4().hex[:6]}"
    shutil.copytree(folder, dest_dir, dirs_exist_ok=True)

    entry = create_bot_entry(
        owner_id=user_id,
        name=bot_title,
        bot_token=tok,
        folder_path=str(dest_dir.resolve()),
        entry_file=entry_rel,
        ai_description=str(scan["ai_explanation"]),
        forbidden_hits=list(scan["forbidden_hits"]),
    )
    bid = int(entry["id"])
    ok_s, msg_s = start_hosted_bot(bid)
    kb = style_buttons([[make_btn("Bot Paneli", callback_data=f"bot_panel:{bid}", style="primary", emoji="📦")]])
    send_msg(chat_id, f"{pe('✅')} Bot #{bid} (<b>{html.escape(bot_title)}</b>) kaydedildi.\n{msg_s}", reply_markup=kb)


def handle_doc(msg: Dict[str, Any]) -> None:
    chat_id = int((msg.get("chat") or {}).get("id") or 0)
    u = msg.get("from") or {}
    uid = int(u.get("id") or chat_id)
    ensure_user_in_db(uid, u.get("username", ""), u.get("first_name", ""), u.get("last_name", ""), bool(u.get("is_premium")))

    if is_user_banned(uid):
        send_msg(chat_id, f"{pe('❌')} Hesabiniz banlanmis.")
        return
    if is_user_muted(uid) and not is_admin_id(uid):
        send_msg(chat_id, f"{pe('⚠️')} Hesabiniz mute edilmis.")
        return

    doc = msg.get("document") or {}
    fname = str(doc.get("file_name") or "bot.py")
    ext = Path(fname).suffix.lower()
    if ext not in {".py", ".zip"}:
        send_msg(chat_id, f"{pe('⚠️')} Sadece <code>.py</code> veya <code>.zip</code> dosyasi yukleyin.")
        return

    tmp = Path(tempfile.mkdtemp(prefix="ragnar_up_", dir=str(UPLOADS_ROOT)))
    raw_p = tmp / Path(fname).name
    ok_d, err_d = _download_doc(str(doc.get("file_id") or ""), raw_p)
    if not ok_d:
        shutil.rmtree(tmp, ignore_errors=True)
        send_msg(chat_id, f"{pe('❌')} Indirme hatasi: {html.escape(err_d)}")
        return

    work = tmp / "work"
    work.mkdir(parents=True, exist_ok=True)
    if ext == ".zip":
        try:
            with zipfile.ZipFile(raw_p, "r") as zf:
                zf.extractall(work)
        except Exception as exc:
            shutil.rmtree(tmp, ignore_errors=True)
            send_msg(chat_id, f"{pe('❌')} ZIP acma hatasi: {html.escape(str(exc))}")
            return
    else:
        shutil.copy2(raw_p, work / raw_p.name)

    _process_uploaded_folder(chat_id, uid, work, Path(fname).stem or "Bot", fname)
    shutil.rmtree(tmp, ignore_errors=True)


def handle_cb(cb: Dict[str, Any]) -> None:
    cb_id = str(cb.get("id") or "")
    u = cb.get("from") or {}
    uid = int(u.get("id") or 0)
    msg = cb.get("message") or {}
    chat_id = int((msg.get("chat") or {}).get("id") or uid)
    mid = int(msg.get("message_id") or 0)
    data = str(cb.get("data") or "")

    ensure_user_in_db(uid, u.get("username", ""), u.get("first_name", ""), u.get("last_name", ""), bool(u.get("is_premium")))
    answer_cb(cb_id)

    if is_user_banned(uid):
        send_msg(chat_id, f"{pe('❌')} Hesabiniz banlanmis.")
        return
    if is_user_muted(uid) and not is_admin_id(uid):
        send_msg(chat_id, f"{pe('⚠️')} Hesabiniz mute edilmis.")
        return

    if data == "menu:main":
        _clear_state(uid)
        t, k = build_main_menu(uid)
        edit_msg(chat_id, mid, t, k)
    elif data == "menu:bots":
        t, k = build_bots_menu(uid)
        edit_msg(chat_id, mid, t, k)
    elif data == "menu:upload":
        _set_state(uid, "await_upload")
        edit_msg(chat_id, mid, f"{pe('➕')} <code>.py</code>, <code>.zip</code> dosyasi veya GitHub URL gonderin:", style_buttons([[make_btn("Geri", callback_data="menu:main", emoji="🔙")]]))
    elif data == "menu:profile":
        pr = ensure_user_in_db(uid)
        edit_msg(
            chat_id,
            mid,
            f"{pe('👤')} <b>Profilim</b>\n"
            f"ID: <code>{pr['user_id']}</code> | @{html.escape(pr.get('username') or '-')}\n"
            f"Ad: {html.escape(pr.get('first_name') or '-')} | Bot Ekleme: {'Acik' if can_user_add_bot(uid) else 'Kapali'}",
            style_buttons([[make_btn("Ana Menu", callback_data="menu:main", emoji="🔙")]]),
        )
    elif data == "menu:pip_pick":
        bots = get_user_bots(uid)
        if not bots:
            send_msg(chat_id, f"{pe('⚠️')} Once bir bot yukleyin.")
            return
        _set_state(uid, "await_pip_pkg", {"bot_id": int(bots[0]["id"])})
        edit_msg(chat_id, mid, f"{pe('📦')} Bot #{bots[0]['id']} icin paket yazin (orn: <code>telegram</code> -> <code>python-telegram-bot</code>):", style_buttons([[make_btn("Geri", callback_data="menu:main", emoji="🔙")]]))
    elif data.startswith("bot_panel:"):
        bid = int(data.split(":", 1)[1])
        vp = build_bot_panel(bid)
        if vp:
            edit_msg(chat_id, mid, vp[0], vp[1])
    elif data.startswith("bot_start:"):
        bid = int(data.split(":", 1)[1])
        _, m = start_hosted_bot(bid)
        vp = build_bot_panel(bid)
        if vp:
            edit_msg(chat_id, mid, f"{m}\n\n{vp[0]}", vp[1])
    elif data.startswith("bot_stop:"):
        bid = int(data.split(":", 1)[1])
        _, m = stop_hosted_bot(bid)
        vp = build_bot_panel(bid)
        if vp:
            edit_msg(chat_id, mid, f"{m}\n\n{vp[0]}", vp[1])
    elif data.startswith("bot_logs:"):
        bid = int(data.split(":", 1)[1])
        edit_msg(chat_id, mid, f"{pe('📋')} <b>Log #{bid}</b>\n<pre>{html.escape(read_bot_log(bid))}</pre>", style_buttons([[make_btn("Geri", callback_data=f"bot_panel:{bid}", emoji="🔙")]]))
    elif data.startswith("bot_pip:"):
        bid = int(data.split(":", 1)[1])
        _set_state(uid, "await_pip_pkg", {"bot_id": bid})
        edit_msg(chat_id, mid, f"{pe('📦')} Bot #{bid} icin paket yazin:", style_buttons([[make_btn("Geri", callback_data=f"bot_panel:{bid}", emoji="🔙")]]))
    elif data.startswith("bot_del:"):
        bid = int(data.split(":", 1)[1])
        b = get_bot(bid)
        if b:
            stop_hosted_bot(bid, silent=True)
            shutil.rmtree(Path(b["folder_path"]), ignore_errors=True)
            delete_bot_entry(bid)
        t, k = build_bots_menu(uid)
        edit_msg(chat_id, mid, f"{pe('🗑')} Bot #{bid} silindi.\n\n{t}", k)
    elif data == "menu:admin":
        if not is_admin_id(uid):
            send_msg(chat_id, f"{pe('❌')} Admin yetkiniz yok.")
            return
        t, k = build_admin_panel()
        edit_msg(chat_id, mid, t, k)
    elif data.startswith("adm_inp:"):
        if not is_admin_id(uid):
            return
        act = data.split(":", 1)[1]
        _set_state(uid, "await_adm_target", {"action": act})
        edit_msg(chat_id, mid, f"{pe('👑')} Hedef kullanicinin <b>ID</b> veya <b>@kullanici_adi</b> bilgisini yazin:", style_buttons([[make_btn("Iptal", callback_data="menu:admin", emoji="🔙")]]))
    elif data == "adm_gh_backup":
        if not is_admin_id(uid):
            return
        raw_j = DB_JSON_PATH.read_text(encoding="utf-8") if DB_JSON_PATH.exists() else json.dumps(load_db())
        ok_g, msg_g = _push_json_to_github_sync(raw_j)
        send_msg(chat_id, (pe("✅") if ok_g else pe("⚠️")) + " " + html.escape(msg_g))


def handle_msg(msg: Dict[str, Any]) -> None:
    chat_id = int((msg.get("chat") or {}).get("id") or 0)
    if chat_id == 0:
        return
    u = msg.get("from") or {}
    uid = int(u.get("id") or chat_id)
    ensure_user_in_db(uid, u.get("username", ""), u.get("first_name", ""), u.get("last_name", ""), bool(u.get("is_premium")))

    if is_user_banned(uid):
        send_msg(chat_id, f"{pe('❌')} Hesabiniz banlanmis.")
        return
    if is_user_muted(uid) and not is_admin_id(uid):
        send_msg(chat_id, f"{pe('⚠️')} Hesabiniz mute edilmis.")
        return

    if msg.get("document"):
        handle_doc(msg)
        return

    txt = str(msg.get("text") or "").strip()
    if not txt:
        return

    if txt.lower() in {"/start", "/menu"}:
        _clear_state(uid)
        t, k = build_main_menu(uid)
        send_msg(chat_id, t, k)
        return

    if txt.lower() == "/admin" and is_admin_id(uid):
        _clear_state(uid)
        t, k = build_admin_panel()
        send_msg(chat_id, t, k)
        return

    st = _get_state(uid)
    if st:
        sname = st.get("state")
        sdata = st.get("data") or {}
        _clear_state(uid)
        if sname == "await_adm_target" and is_admin_id(uid):
            ok_a, msg_a = _apply_admin_action(uid, txt, str(sdata.get("action") or ""))
            send_msg(chat_id, (pe("✅") if ok_a else pe("❌")) + " " + html.escape(msg_a))
            return
        if sname == "await_pip_pkg":
            bid = int(sdata.get("bot_id") or 0)
            ok_p, msg_p = _install_pip_pkg_safe(txt)
            send_msg(chat_id, (pe("✅") if ok_p else pe("❌")) + f" Bot #{bid}: " + html.escape(msg_p))
            return
        if sname == "await_upload" and URL_REGEX.match(txt):
            tmp = Path(tempfile.mkdtemp(prefix="ragnar_repo_", dir=str(UPLOADS_ROOT)))
            subprocess.run(["git", "clone", "--depth", "1", txt, str(tmp / "repo")], capture_output=True, timeout=30)
            src_dir = tmp / "repo" if (tmp / "repo").exists() else tmp
            _process_uploaded_folder(chat_id, uid, src_dir, txt.rstrip("/").split("/")[-1] or "RepoBot", txt)
            shutil.rmtree(tmp, ignore_errors=True)
            return

    t, k = build_main_menu(uid)
    send_msg(chat_id, t, k)


# ==============================================================================
# 8. BAŞLATMA & 401 KORUMALI LONG POLLING
# ==============================================================================

def polling_loop() -> None:
    ok_me, is_401, bot_nm = _verify_token_401(BOT_TOKEN)
    if not ok_me and is_401:
        print("[AUTH] 401 Unauthorized: BOT_TOKEN gecersiz veya yetkisiz. Polling durduruldu.")
        while not stop_event.is_set():
            stop_event.wait(30.0)
        return

    print(f"[AUTH] Bot dogrulandi: {bot_nm or BOT_USERNAME}")
    _tg_post("deleteWebhook", {"drop_pending_updates": False}, timeout=15)
    setup_menu_button_and_commands()

    offset: Optional[int] = None
    while not stop_event.is_set():
        params: Dict[str, Any] = {"timeout": 25}
        if offset is not None:
            params["offset"] = offset
        ok, res = _tg_get("getUpdates", params=params, timeout=32)
        if not ok:
            if _is_401(res):
                print("[AUTH] 401 Unauthorized: getUpdates yetkisiz. Polling durduruldu.")
                while not stop_event.is_set():
                    stop_event.wait(30.0)
                return
            stop_event.wait(2.0)
            continue

        for upd in res.get("result") or []:
            uid_upd = int(upd.get("update_id") or 0)
            if uid_upd >= (offset or 0):
                offset = uid_upd + 1
            if "callback_query" in upd:
                worker_pool.submit(handle_cb, upd["callback_query"] or {})
            elif "message" in upd:
                worker_pool.submit(handle_msg, upd["message"] or {})


def _shutdown(signum: Any = None, frame: Any = None) -> None:
    _ = (signum, frame)
    if stop_event.is_set():
        return
    stop_event.set()
    save_db(load_db(), backup_github=False)
    with state_lock:
        pids = list(bot_processes.keys())
    for bid in pids:
        stop_hosted_bot(bid, silent=True)
    worker_pool.shutdown(wait=False, cancel_futures=True)


def main() -> None:
    signal.signal(signal.SIGINT, _shutdown)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _shutdown)

    save_db(load_db(), backup_github=False)
    threading.Thread(target=http_miniapp_loop, name="miniapp_http", daemon=True).start()
    threading.Thread(target=five_hour_start_loop, name="five_hour_start", daemon=True).start()

    try:
        polling_loop()
    finally:
        _shutdown()


if __name__ == "__main__":
    main()
