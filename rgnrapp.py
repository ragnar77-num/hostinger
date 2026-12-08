

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RagnarHosting v5.0 (`vds_hosting_bot.py`)
Single-file Telegram Bot Hosting & MiniApp Controller powered by NVIDIA NIM
(`nvidia/nemotron-3.5-lightning-30b-a3b`).
"""

from __future__ import annotations

import base64
import html
import json
import os
import platform
import re
import shutil
import signal
import sqlite3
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
except ImportError:  # pragma: no cover
    requests = None  # type: ignore

try:
    import psutil  # type: ignore
except ImportError:  # pragma: no cover
    psutil = None  # type: ignore

try:
    from flask import Flask, jsonify, request  # type: ignore
except ImportError:  # pragma: no cover
    Flask = None  # type: ignore


# ==============================================================================
# 1. KONFİGÜRASYON, NVIDIA NİM AYARLARI VE SABİTLER
# ==============================================================================

BOT_TOKEN: str = "9156785648:AAF3ttmJxxJgJ-i7BH4J7DZXz7LrobenokU"
BOT_USERNAME: str = "@RagnarHostingApp"
MAIN_ADMIN_ID: int = 8813958289
BLOCK: bool = False
HTTP_HOST: str = os.getenv("HOST", "0.0.0.0")
HTTP_PORT: int = int(os.getenv("PORT", "10000") or "10000")

NVIDIA_NIM_ENDPOINT: str = "https://integrate.api.nvidia.com/v1/chat/completions"
NVIDIA_NIM_MODEL: str = "nvidia/nemotron-3.5-lightning-30b-a3b"
INITIAL_NVIDIA_API_KEY: str = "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"
INITIAL_NVIDIA_API_NAME: str = "Api 1"

API_BASE: str = f"https://api.telegram.org/bot{BOT_TOKEN}"
BASE_DIR: Path = Path(__file__).resolve().parent
DB_PATH: Path = BASE_DIR / "ragnar_hosting.db"
HOSTING_ROOT: Path = BASE_DIR / "hosted_bots"
UPLOADS_ROOT: Path = BASE_DIR / "uploads_staging"
DEPLOY_ROOT: Path = BASE_DIR / "deployed_sites"
TEMPLATES_ROOT: Path = BASE_DIR / "bot_templates_store"
RUNTIME_ROOT: Path = BASE_DIR / "runtime_env"
PER_BOT_DB_ROOT: Path = RUNTIME_ROOT / "per_bot_dbs"
PERSISTED_STATE_JSON: Path = RUNTIME_ROOT / "persisted_state.json"
MINIAPP_DIR: Path = DEPLOY_ROOT / "miniapp"

for _dir in (
    HOSTING_ROOT,
    UPLOADS_ROOT,
    DEPLOY_ROOT,
    TEMPLATES_ROOT,
    RUNTIME_ROOT,
    PER_BOT_DB_ROOT,
    MINIAPP_DIR,
):
    _dir.mkdir(parents=True, exist_ok=True)

PREMIUM_EMOJI_TABLE: str = """
💬 5334998226636390258
🟢 4987757216040747796
📞 5193178118759660952
✈️ 5330237710655306682
🎵 5327982530702359565
📦 5323289282499064033
📸 5319160079465857105
💳 5364111181415996352
👑 5956130804936482991
🌍 5465166522030764559
✅ 5296767301100513078
📊 6012529369119987828
👇 5231102735817918643
🔙 5469755973759413789
❗️ 5953910366973992653
🔗 5954218633956694461
🔄 5346269127059196142
📢 5888899482828938465
🔒 5429405838345265327
🚫 5956373513538378786
❌ 5954107450138304985
📡 5388704211397522006
📨 5253742260054409879
🎉 5863985154933919695
🕐 5388875421678841932
👤 5902335789798265487
➕ 5039891861246838069
📁 5298853345241358103
🗑 5262728675962397918
🔨 5071505715353356159
🔓 5197288647275071607
⚙️ 5954230964807803246
👥 5265155023246992098
📣 5298609030321691620
⚠️ 5039665997506675838
➖ 5224549719530812564
🚀 5296738580654221916
🤖 5864127571754489150
☎️ 5226479577185949100
🛒 6275859676668106463
🏳️ 6057687978120055286
🗺 6323305098055255968
🔷 5458849015980374803
📱 5395804191769763641
📋 5197269100878907942
🔑 5330115548900501467
🔐 6334666897165911599
📧 5208950673189653934
📍 5199754177546306546
🎯 5262812560968655454
🏠 5390820105561059869
⛔ 5247149163132493357
🔸 5273791330600902648
🔹 5357080315657473665
🧮 5837157590907227857
❓ 5954121181148748667
🍎 5307884768111631358
🔎 5454370584861384827
📘 5280815637944344694
🐦 5357203031463050136
🎮 5325612636467903082
👻 5330248916224983855
🪟 5370857634440170316
🚗 5298715455316303708
⚡ 5343587658717219067
🎬 5296258364655805333
💼 5346024520081751155
🟣 5098429426517935029
💚 5267388960291694083
🪙 5359584650958226302
🕹 5373144051690258848
🔻 5310263926590545944
🛍 4965220586335765637
"""


def _parse_premium_emoji_table(raw_table: str) -> Dict[str, Tuple[str, str]]:
    """Parses `PREMIUM_EMOJI_TABLE` into `{glyph: (glyph, emoji_id)}`."""
    parsed: Dict[str, Tuple[str, str]] = {}
    for line in raw_table.strip().splitlines():
        parts = line.strip().split()
        if len(parts) >= 2:
            glyph = " ".join(parts[:-1]).strip()
            eid = parts[-1].strip()
            parsed[glyph] = (glyph, eid)
    return parsed


EMOJI_CATALOG: Dict[str, Tuple[str, str]] = _parse_premium_emoji_table(PREMIUM_EMOJI_TABLE)

PACKAGES: Dict[str, Dict[str, Any]] = {
    "Eco": {
        "max_bots": 2,
        "stars": 0,
        "ram_mb": 512,
        "cpu_cores": 1,
        "desc": "Baslangic paketi: 2 bot slotu, temel izolasyon ve canli log takibi.",
    },
    "Pro": {
        "max_bots": 3,
        "stars": 15,
        "ram_mb": 1024,
        "cpu_cores": 2,
        "desc": "Gelistirici paketi: 3 bot slotu, oncelikli watchdog ve yuksek log kapasitesi.",
    },
    "Premium": {
        "max_bots": 5,
        "stars": 30,
        "ram_mb": 2048,
        "cpu_cores": 4,
        "desc": "Profesyonel paket: 5 bot slotu, coklu surec destegi ve genisletilmis kaynaklar.",
    },
    "Ultra": {
        "max_bots": 10,
        "stars": 50,
        "ram_mb": 4096,
        "cpu_cores": 8,
        "desc": "Kurumsal paket: 10 bot slotu, maksimum kaynak ve tam sablon yetenekleri.",
    },
}

PACKAGE_ORDER: List[str] = ["Eco", "Pro", "Premium", "Ultra"]

BUTTON_ICON_KEYS: Dict[str, str] = {
    "miniapp": "🚀",
    "my_bots": "📦",
    "upload_bot": "➕",
    "templates": "📁",
    "packages": "💳",
    "buy_pkg": "🛒",
    "promo": "🪙",
    "profile": "👤",
    "features": "🔨",
    "admin_contact": "📨",
    "admin_panel": "👑",
    "start_bot": "🚀",
    "stop_bot": "⛔",
    "restart_bot": "🔄",
    "logs_bot": "📋",
    "pip_bot": "📦",
    "replace_bot": "📁",
    "delete_bot": "🗑",
    "back": "🔙",
    "confirm": "✅",
    "stats": "📊",
    "ok": "🟢",
    "warn": "⚠️",
    "err": "❌",
    "time": "🕐",
    "link": "🔗",
    "key": "🔑",
}

TOKEN_REGEX = re.compile(r"\b(\d{7,12}:[A-Za-z0-9_-]{25,60})\b")
REPO_URL_REGEX = re.compile(r"^https?://[^\s/$.?#].[^\s]*$", re.IGNORECASE)

TOKEN_VAR_NAMES: List[str] = [
    "BOT_TOKEN", "bot_token", "TOKEN", "token", "BOT", "bot",
    "TELEGRAM_TOKEN", "telegram_token", "TELEGRAM_BOT_TOKEN", "telegram_bot_token",
    "API_TOKEN", "api_token", "BOT_API_TOKEN", "bot_api_token", "TG_TOKEN", "tg_token",
    "TG_BOT_TOKEN", "tg_bot_token", "CLIENT_TOKEN", "client_token", "SECRET_TOKEN", "secret_token",
    "AUTH_TOKEN", "auth_token", "ACCESS_TOKEN", "access_token", "BEARER_TOKEN", "bearer_token",
    "BOT_KEY", "bot_key", "API_KEY", "api_key", "TELEGRAM_API_KEY", "telegram_api_key",
    "TG_API_KEY", "tg_api_key", "BOT_SECRET", "bot_secret", "TELEGRAM_SECRET", "telegram_secret",
    "TELEBOT_TOKEN", "telebot_token", "AIOGRAM_TOKEN", "aiogram_token", "PYROGRAM_BOT_TOKEN", "pyrogram_bot_token",
    "TELETHON_BOT_TOKEN", "telethon_bot_token", "PTB_TOKEN", "ptb_token", "MAIN_BOT_TOKEN", "main_bot_token",
    "PRIMARY_TOKEN", "primary_token", "DEFAULT_TOKEN", "default_token", "DEFAULT_BOT_TOKEN", "default_bot_token",
    "HOST_BOT_TOKEN", "host_bot_token", "CHILD_BOT_TOKEN", "child_bot_token", "WORKER_TOKEN", "worker_token",
    "WEBHOOK_TOKEN", "webhook_token", "BOT_AUTH_TOKEN", "bot_auth_token", "TG_BOT_KEY", "tg_bot_key",
    "BOTTOKEN", "bottoken", "TELEGRAMTOKEN", "telegramtoken",
]

ADMIN_ID_VAR_NAMES: List[str] = [
    "ADMIN_ID", "admin_id", "admin", "ADMIN", "ID", "id",
    "DEFAULT_ADMIN_ID", "default_admin_id", "MAIN_ADMIN_ID", "main_admin_id",
    "SUPER_ADMIN_ID", "super_admin_id", "ROOT_ADMIN_ID", "root_admin_id",
    "BOT_ADMIN_ID", "bot_admin_id", "OWNER_ID", "owner_id", "BOT_OWNER_ID", "bot_owner_id",
    "DEFAULT_OWNER_ID", "default_owner_id", "SUDO_ID", "sudo_id", "SUPERUSER_ID", "superuser_id",
    "DEV_ID", "dev_id", "DEVELOPER_ID", "developer_id", "MOD_ID", "mod_id",
    "ADMIN_USER_ID", "admin_user_id", "ADMIN_CHAT_ID", "admin_chat_id", "LOG_ADMIN_ID", "log_admin_id",
    "REPORT_ADMIN_ID", "report_admin_id", "NOTIFY_ADMIN_ID", "notify_admin_id", "ADMINID", "adminid",
    "ADMIN_UID", "admin_uid", "OWNER_UID", "owner_uid", "CREATOR_ID", "creator_id",
    "MASTER_ID", "master_id", "CHIEF_ADMIN_ID", "chief_admin_id", "PRIMARY_ADMIN_ID", "primary_admin_id",
    "SEC_ADMIN_ID", "sec_admin_id", "SECOND_ADMIN_ID", "second_admin_id", "BACKUP_ADMIN_ID", "backup_admin_id",
    "SUPPORT_ADMIN_ID", "support_admin_id", "PANEL_ADMIN_ID", "panel_admin_id", "BOT_ADMIN", "bot_admin",
    "ADMIN_IDS", "admin_ids", "ADMINS", "admins", "OWNER_IDS", "owner_ids", "SUDO_USERS", "sudo_users",
    "DEVS", "devs", "DEVELOPERS", "developers",
]

CHANNEL_VAR_NAMES: List[str] = [
    "CHANNEL", "channel", "CHANNEL_ID", "channel_id", "KANAL", "kanal",
    "KANAL_ID", "kanal_id", "DEFAULT_CHANNEL", "default_channel", "MAIN_CHANNEL", "main_channel",
    "ZORUNLU_KANAL", "zorunlu_kanal", "FORCE_CHANNEL", "force_channel", "JOIN_CHANNEL", "join_channel",
    "SUB_CHANNEL", "sub_channel", "SUBSCRIBE_CHANNEL", "subscribe_channel", "REQUIRED_CHANNEL", "required_channel",
    "MUST_JOIN_CHANNEL", "must_join_channel", "LOG_CHANNEL", "log_channel", "LOG_CHANNEL_ID", "log_channel_id",
    "NEWS_CHANNEL", "news_channel", "DUYURU_KANALI", "duyuru_kanali", "VIP_CHANNEL", "vip_channel",
    "PUBLIC_CHANNEL", "public_channel", "PRIVATE_CHANNEL", "private_channel", "CHANNEL_USERNAME", "channel_username",
    "KANAL_ADI", "kanal_adi", "KANAL_USERNAME", "kanal_username", "TARGET_CHANNEL", "target_channel",
]

UPLOAD_RULES_TEXT: str = (
    "📦 <b>Bot Dosyası Yükleme Alanı</b>\n\n"
    "Çalıştırmak istediğiniz <code>.py</code> veya <code>.zip</code> dosyasını doğrudan gönderebilirsiniz.\n"
    "Kodunuz NVIDIA NIM yapay zekası ile incelenir, AI yanıtları gösterilir, benzersiz DB + JSON kaydı oluşturulur ve bot başlatılır."
)

MAINTENANCE_NOTICE_TEXT: str = (
    "🔧 <b>Sistem Bakim Modunda</b>\n\n"
    "Altyapi guncellemesi ve bakim islemleri surmektedir. Lutfen kisa sure sonra tekrar deneyin."
)


def _main_menu_only_keyboard() -> Dict[str, Any]:
    """Returns a single-button inline keyboard containing only `Ana Menu`."""
    return style_buttons([[make_btn("Ana Menu", callback_data="menu:main", style="primary", emoji_key="back")]])


db_lock = threading.RLock()
state_lock = threading.RLock()
worker_pool = ThreadPoolExecutor(max_workers=24, thread_name_prefix="ragnar_worker")
stop_event = threading.Event()
bot_processes: Dict[int, subprocess.Popen] = {}
user_states: Dict[int, Dict[str, Any]] = {}
pending_review_items: Dict[str, Dict[str, Any]] = {}


# ==============================================================================
# 2. BUTON & PREMİUM EMOJİ SİSTEMİ (YALNIZCA PREMIUM_EMOJI_TABLE)
# ==============================================================================

def pe(key_or_glyph: str, custom_id: str = "") -> str:
    """Renders a context-matched `<tg-emoji>` strictly from `PREMIUM_EMOJI_TABLE`."""
    raw = (key_or_glyph or "").strip()
    glyph = BUTTON_ICON_KEYS.get(raw, raw)
    if glyph not in EMOJI_CATALOG:
        glyph = "🔹"
    cid = (custom_id or "").strip() or EMOJI_CATALOG[glyph][1]
    return f'<tg-emoji emoji-id="{html.escape(cid, quote=True)}">{html.escape(glyph)}</tg-emoji>'


def _resolve_premium_icon(
    icon_emoji: Optional[str] = None,
    icon_custom_emoji_id: Optional[str] = None,
    emoji_key: Optional[str] = None,
) -> Tuple[str, str]:
    """Resolves `(glyph, custom_emoji_id)` strictly from `PREMIUM_EMOJI_TABLE`."""
    glyph = ""
    if emoji_key and emoji_key in BUTTON_ICON_KEYS:
        cand_key = BUTTON_ICON_KEYS[emoji_key]
        if cand_key in EMOJI_CATALOG:
            glyph = cand_key

    if not glyph and icon_emoji:
        cand_em = icon_emoji.strip()
        if cand_em in EMOJI_CATALOG:
            glyph = cand_em

    if not glyph:
        glyph = "🔹"

    cid = (icon_custom_emoji_id or "").strip() or EMOJI_CATALOG[glyph][1]
    return glyph, cid


def make_btn(
    text: str,
    callback_data: Optional[str] = None,
    url: Optional[str] = None,
    web_app_url: Optional[str] = None,
    style: Optional[str] = None,
    icon_emoji: Optional[str] = None,
    icon_custom_emoji_id: Optional[str] = None,
    emoji_key: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Constructs an inline button (callback, url, or web_app) using only
    `PREMIUM_EMOJI_TABLE` custom emoji IDs without plain Unicode emojis in text.
    """
    _, resolved_cid = _resolve_premium_icon(icon_emoji, icon_custom_emoji_id, emoji_key)
    btn: Dict[str, Any] = {"text": text.strip()}
    if web_app_url:
        btn["web_app"] = {"url": web_app_url}
    elif url:
        btn["url"] = url
    elif callback_data is not None:
        btn["callback_data"] = callback_data[:64]
    if style in {"primary", "success", "danger"}:
        btn["style"] = style
    if resolved_cid:
        btn["icon_custom_emoji_id"] = resolved_cid
    return btn


def style_buttons(rows: List[List[Dict[str, Any]]]) -> Dict[str, Any]:
    """Wraps rows of inline buttons into a Telegram InlineKeyboardMarkup payload."""
    return {"inline_keyboard": rows}


def _strip_button_extras(markup: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Returns a fallback copy of inline_keyboard without `style` or `icon_custom_emoji_id`."""
    if not markup or "inline_keyboard" not in markup:
        return markup
    clean_rows: List[List[Dict[str, Any]]] = []
    for row in markup["inline_keyboard"]:
        clean_row: List[Dict[str, Any]] = []
        for btn in row:
            b_copy = {k: v for k, v in btn.items() if k not in {"style", "icon_custom_emoji_id"}}
            clean_row.append(b_copy)
        clean_rows.append(clean_row)
    return {"inline_keyboard": clean_rows}


def _strip_tg_emoji_tags(text: str) -> str:
    """Converts `<tg-emoji ...>fallback</tg-emoji>` tags into fallback text."""
    return re.sub(r"<tg-emoji\b[^>]*>(.*?)</tg-emoji>", r"\1", text, flags=re.DOTALL)


def _html_to_plain(text: str) -> str:
    """Strips HTML tags (including `<tg-spoiler>`) and unescapes entities."""
    no_tags = re.sub(r"<[^>]+>", "", text)
    return html.unescape(no_tags)


# ==============================================================================
# 3. VERİTABANI, BENZERSİZ BOT DB + JSON ANLIK GÖRÜNTÜ & RENDER/GİTHUB KALICILIK
# ==============================================================================

def get_conn(db_file: Optional[Path] = None) -> sqlite3.Connection:
    """Creates a thread-safe SQLite3 connection with WAL journal mode and busy timeout."""
    target_db = db_file or DB_PATH
    target_db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target_db), timeout=25.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=25000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def _ensure_schema_columns(cur: sqlite3.Cursor) -> None:
    """Adds missing columns on pre-existing SQLite tables to prevent `no such column` errors."""
    expected_columns: Dict[str, List[Tuple[str, str]]] = {
        "users": [
            ("username", "TEXT DEFAULT ''"),
            ("first_name", "TEXT DEFAULT ''"),
            ("package", "TEXT NOT NULL DEFAULT 'Eco'"),
            ("extra_slots", "INTEGER NOT NULL DEFAULT 0"),
            ("is_admin", "INTEGER NOT NULL DEFAULT 0"),
            ("is_banned", "INTEGER NOT NULL DEFAULT 0"),
            ("scan_exempt", "INTEGER NOT NULL DEFAULT 0"),
            ("joined_at", "TEXT NOT NULL DEFAULT ''"),
        ],
        "bots": [
            ("owner_id", "INTEGER NOT NULL DEFAULT 0"),
            ("name", "TEXT NOT NULL DEFAULT 'Bot'"),
            ("bot_username", "TEXT DEFAULT ''"),
            ("bot_token", "TEXT DEFAULT ''"),
            ("folder_path", "TEXT NOT NULL DEFAULT ''"),
            ("entry_file", "TEXT NOT NULL DEFAULT 'main.py'"),
            ("status", "TEXT NOT NULL DEFAULT 'stopped'"),
            ("pid", "INTEGER"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
            ("last_started_at", "TEXT"),
            ("last_error", "TEXT DEFAULT ''"),
            ("db_file", "TEXT DEFAULT ''"),
            ("json_snapshot", "TEXT DEFAULT ''"),
            ("ai_summary", "TEXT DEFAULT ''"),
        ],
        "repos_projects": [
            ("owner_id", "INTEGER NOT NULL DEFAULT 0"),
            ("project_name", "TEXT NOT NULL DEFAULT ''"),
            ("deploy_type", "TEXT NOT NULL DEFAULT 'render_web'"),
            ("target_url", "TEXT NOT NULL DEFAULT ''"),
            ("custom_domain", "TEXT DEFAULT ''"),
            ("files_count", "INTEGER NOT NULL DEFAULT 0"),
            ("storage_path", "TEXT NOT NULL DEFAULT ''"),
            ("status", "TEXT NOT NULL DEFAULT 'deployed'"),
            ("created_at", "TEXT NOT NULL DEFAULT ''"),
        ],
        "system_settings": [
            ("key", "TEXT PRIMARY KEY"),
            ("value", "TEXT NOT NULL DEFAULT ''"),
        ],
        "ai_api_keys": [
            ("id", "INTEGER PRIMARY KEY AUTOINCREMENT"),
            ("api_name", "TEXT NOT NULL UNIQUE"),
            ("api_key", "TEXT NOT NULL"),
            ("created_at", "TEXT NOT NULL"),
        ],
    }

    for table_name, cols in expected_columns.items():
        tbl_check = cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (table_name,),
        ).fetchone()
        if not tbl_check:
            continue
        existing_cols = {
            str(row[1])
            for row in cur.execute(f"PRAGMA table_info({table_name})").fetchall()
        }
        for col_name, col_def in cols:
            if col_name not in existing_cols:
                cur.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def};")


def create_unique_bot_database(
    bot_id: int,
    bot_name: str,
    folder: Path,
    owner_id: int,
    bot_token: str = "",
    ai_summary: str = "",
) -> Tuple[str, str]:
    """
    Creates a unique per-bot SQLite `.db` file AND an embedded `.json` snapshot file
    inside both the bot folder and `PER_BOT_DB_ROOT`. Returns `(db_path_str, json_snapshot_str)`.
    """
    unique_tag = uuid.uuid4().hex[:10]
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", bot_name or "Bot").strip("_")[:24] or "Bot"
    db_file = (PER_BOT_DB_ROOT / f"bot_{int(bot_id)}_{safe_name}_{unique_tag}.db").resolve()
    json_file = (folder / f"bot_{int(bot_id)}_{unique_tag}_data.json").resolve()
    per_bot_json = (PER_BOT_DB_ROOT / f"bot_{int(bot_id)}_{safe_name}_{unique_tag}.json").resolve()
    folder.mkdir(parents=True, exist_ok=True)

    now_iso = datetime.now(timezone.utc).isoformat()
    b_conn = get_conn(db_file)
    try:
        b_conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS bot_meta (
                id INTEGER PRIMARY KEY,
                bot_id INTEGER NOT NULL,
                owner_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                unique_tag TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS bot_kv (
                k TEXT PRIMARY KEY,
                v TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS bot_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                detail TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        b_conn.execute(
            "INSERT OR REPLACE INTO bot_meta (id, bot_id, owner_id, name, unique_tag, created_at) VALUES (1, ?, ?, ?, ?, ?)",
            (int(bot_id), int(owner_id), bot_name, unique_tag, now_iso),
        )
        b_conn.execute(
            "INSERT OR REPLACE INTO bot_kv (k, v) VALUES ('ai_summary', ?)",
            (ai_summary or "",),
        )
        b_conn.execute(
            "INSERT INTO bot_events (event_type, detail, created_at) VALUES ('created', ?, ?)",
            (f"Bot #{bot_id} ({bot_name}) DB olusturuldu.", now_iso),
        )
        b_conn.commit()
    finally:
        b_conn.close()

    snapshot_obj = {
        "bot_id": int(bot_id),
        "owner_id": int(owner_id),
        "name": bot_name,
        "unique_tag": unique_tag,
        "db_file": str(db_file),
        "has_token": bool((bot_token or "").strip()),
        "ai_summary": ai_summary or "",
        "created_at": now_iso,
        "records": [],
    }
    json_str = json.dumps(snapshot_obj, ensure_ascii=False, indent=2)
    json_file.write_text(json_str, encoding="utf-8")
    per_bot_json.write_text(json_str, encoding="utf-8")
    return str(db_file), json_str


def sync_state_to_github_if_configured(snapshot_json_str: str) -> Tuple[bool, str]:
    """
    Pushes `runtime_env/persisted_state.json` to GitHub via Contents API when
    `github_token` and `github_repo` (`owner/repo`) are configured in settings or env.
    """
    gh_token = (get_setting("github_token", "") or os.getenv("GITHUB_TOKEN", "")).strip()
    gh_repo = (get_setting("github_repo", "") or os.getenv("GITHUB_REPO", "")).strip()
    if not gh_token or not gh_repo or "/" not in gh_repo:
        return False, "GitHub token/repo ayarlanmamis."

    api_url = f"https://api.github.com/repos/{gh_repo}/contents/runtime_env/persisted_state.json"
    headers = {
        "Authorization": f"Bearer {gh_token}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
    }
    sha: Optional[str] = None
    try:
        req_get = urllib.request.Request(api_url, headers=headers, method="GET")
        with urllib.request.urlopen(req_get, timeout=15) as r_get:
            info_g = json.loads(r_get.read().decode("utf-8", errors="replace"))
            sha = str(info_g.get("sha") or "") or None
    except Exception:
        sha = None

    b64_content = base64.b64encode(snapshot_json_str.encode("utf-8")).decode("ascii")
    body_obj: Dict[str, Any] = {
        "message": f"Auto sync DB/JSON snapshot ({datetime.now(timezone.utc).isoformat()})",
        "content": b64_content,
    }
    if sha:
        body_obj["sha"] = sha

    try:
        req_put = urllib.request.Request(
            api_url,
            data=json.dumps(body_obj).encode("utf-8"),
            headers=headers,
            method="PUT",
        )
        with urllib.request.urlopen(req_put, timeout=20):
            pass
        return True, f"GitHub ({gh_repo}) senkronize edildi."
    except Exception as exc:
        return False, f"GitHub senkronizasyon hatasi: {exc}"


def export_state_to_json_and_restore_if_needed(push_github: bool = True) -> None:
    """
    Exports current SQLite state to `PERSISTED_STATE_JSON` so Render / GitHub / redeployments
    preserve data. If `DB_PATH` is missing or empty while `PERSISTED_STATE_JSON` exists, restores it.
    """
    with db_lock:
        need_restore = (not DB_PATH.exists() or DB_PATH.stat().st_size == 0) and PERSISTED_STATE_JSON.exists()
        if need_restore:
            try:
                raw_snap = json.loads(PERSISTED_STATE_JSON.read_text(encoding="utf-8"))
                conn = get_conn(DB_PATH)
                try:
                    for u in raw_snap.get("users") or []:
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO users (user_id, username, first_name, package, extra_slots, is_admin, is_banned, scan_exempt, joined_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                u.get("user_id"), u.get("username", ""), u.get("first_name", ""),
                                u.get("package", "Eco"), u.get("extra_slots", 0), u.get("is_admin", 0),
                                u.get("is_banned", 0), u.get("scan_exempt", 0), u.get("joined_at", ""),
                            ),
                        )
                    for b in raw_snap.get("bots") or []:
                        folder_p = Path(str(b.get("folder_path") or ""))
                        if not folder_p.exists():
                            folder_p = (HOSTING_ROOT / f"restored_bot_{b.get('id')}").resolve()
                            folder_p.mkdir(parents=True, exist_ok=True)
                            snap_json = str(b.get("json_snapshot") or "{}")
                            (folder_p / "bot_data.json").write_text(snap_json, encoding="utf-8")
                            (folder_p / (b.get("entry_file") or "main.py")).write_text(
                                "import time\nprint('[RagnarHosting] Bot geri yuklendi')\nwhile True:\n    time.sleep(60)\n",
                                encoding="utf-8",
                            )
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO bots (id, owner_id, name, bot_username, bot_token, folder_path, entry_file, status, pid, created_at, last_started_at, last_error, db_file, json_snapshot, ai_summary)
                            VALUES (?, ?, ?, ?, ?, ?, ?, 'stopped', NULL, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                b.get("id"), b.get("owner_id", 0), b.get("name", "Bot"),
                                b.get("bot_username", ""), b.get("bot_token", ""), str(folder_p),
                                b.get("entry_file", "main.py"), b.get("created_at", ""),
                                b.get("last_started_at"), b.get("last_error", ""),
                                b.get("db_file", ""), b.get("json_snapshot", ""), b.get("ai_summary", ""),
                            ),
                        )
                    for k in raw_snap.get("ai_api_keys") or []:
                        conn.execute(
                            "INSERT OR IGNORE INTO ai_api_keys (api_name, api_key, created_at) VALUES (?, ?, ?)",
                            (k.get("api_name", ""), k.get("api_key", ""), k.get("created_at", "")),
                        )
                    for s in raw_snap.get("system_settings") or []:
                        if str(s.get("key") or "") not in {"github_token"}:
                            conn.execute(
                                "INSERT OR IGNORE INTO system_settings (key, value) VALUES (?, ?)",
                                (s.get("key", ""), s.get("value", "")),
                            )
                    conn.commit()
                finally:
                    conn.close()
            except Exception as exc:
                print(f"[PERSIST] Geri yukleme hatasi: {exc}")

        if not DB_PATH.exists():
            return

        snap_str = ""
        try:
            conn = get_conn(DB_PATH)
            try:
                safe_settings = [
                    dict(r)
                    for r in conn.execute("SELECT key, value FROM system_settings WHERE key != 'github_token'").fetchall()
                ]
                snap = {
                    "exported_at": datetime.now(timezone.utc).isoformat(),
                    "users": [dict(r) for r in conn.execute("SELECT * FROM users").fetchall()],
                    "bots": [dict(r) for r in conn.execute("SELECT * FROM bots ORDER BY id ASC").fetchall()],
                    "ai_api_keys": [dict(r) for r in conn.execute("SELECT * FROM ai_api_keys ORDER BY id ASC").fetchall()],
                    "system_settings": safe_settings,
                }
                snap_str = json.dumps(snap, ensure_ascii=False, indent=2)
                PERSISTED_STATE_JSON.write_text(snap_str, encoding="utf-8")
            finally:
                conn.close()
        except Exception as exc:
            print(f"[PERSIST] JSON disa aktarma hatasi: {exc}")

    if push_github and snap_str:
        worker_pool.submit(sync_state_to_github_if_configured, snap_str)


def init_db() -> None:
    """Initializes all required tables, migrates columns, seeds `Api 1`, promos & MAIN_ADMIN_ID."""
    with db_lock:
        export_state_to_json_and_restore_if_needed(push_github=False)
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT DEFAULT '',
                    first_name TEXT DEFAULT '',
                    package TEXT NOT NULL DEFAULT 'Eco',
                    extra_slots INTEGER NOT NULL DEFAULT 0,
                    is_admin INTEGER NOT NULL DEFAULT 0,
                    is_banned INTEGER NOT NULL DEFAULT 0,
                    scan_exempt INTEGER NOT NULL DEFAULT 0,
                    joined_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS bots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id INTEGER NOT NULL DEFAULT 0,
                    name TEXT NOT NULL,
                    bot_username TEXT DEFAULT '',
                    bot_token TEXT DEFAULT '',
                    folder_path TEXT NOT NULL,
                    entry_file TEXT NOT NULL DEFAULT 'main.py',
                    status TEXT NOT NULL DEFAULT 'stopped',
                    pid INTEGER,
                    created_at TEXT NOT NULL,
                    last_started_at TEXT,
                    last_error TEXT DEFAULT '',
                    db_file TEXT DEFAULT '',
                    json_snapshot TEXT DEFAULT '',
                    ai_summary TEXT DEFAULT '',
                    FOREIGN KEY (owner_id) REFERENCES users(user_id)
                );

                CREATE TABLE IF NOT EXISTS user_groups (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    chat_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    added_at TEXT NOT NULL,
                    UNIQUE(user_id, chat_id)
                );

                CREATE TABLE IF NOT EXISTS promo_codes (
                    code TEXT PRIMARY KEY,
                    reward_type TEXT NOT NULL,
                    reward_value TEXT NOT NULL,
                    max_uses INTEGER NOT NULL DEFAULT 1,
                    used_count INTEGER NOT NULL DEFAULT 0,
                    is_active INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS promo_redemptions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    redeemed_at TEXT NOT NULL,
                    UNIQUE(code, user_id)
                );

                CREATE TABLE IF NOT EXISTS payments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    package_name TEXT NOT NULL,
                    stars_amount INTEGER NOT NULL,
                    telegram_charge_id TEXT DEFAULT '',
                    provider_charge_id TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS repos_projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id INTEGER NOT NULL,
                    project_name TEXT NOT NULL,
                    deploy_type TEXT NOT NULL,
                    target_url TEXT NOT NULL,
                    custom_domain TEXT DEFAULT '',
                    files_count INTEGER NOT NULL DEFAULT 0,
                    storage_path TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'deployed',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS bot_templates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    entry_file TEXT NOT NULL DEFAULT 'main.py',
                    source_code TEXT NOT NULL,
                    required_vars TEXT NOT NULL DEFAULT 'BOT_TOKEN,ADMIN_ID',
                    created_by INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS support_tickets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS system_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS ai_api_keys (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    api_name TEXT NOT NULL UNIQUE,
                    api_key TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            _ensure_schema_columns(cur)
            cur.executescript(
                """
                CREATE INDEX IF NOT EXISTS idx_bots_owner ON bots(owner_id);
                CREATE INDEX IF NOT EXISTS idx_bots_status ON bots(status);
                CREATE INDEX IF NOT EXISTS idx_repos_owner ON repos_projects(owner_id);
                """
            )
            now_iso = datetime.now(timezone.utc).isoformat()
            cur.execute(
                """
                INSERT INTO users (user_id, username, first_name, package, extra_slots, is_admin, is_banned, scan_exempt, joined_at)
                VALUES (?, 'main_admin', 'Main Admin', 'Ultra', 50, 1, 0, 1, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    is_admin = 1,
                    scan_exempt = 1,
                    is_banned = 0
                """,
                (MAIN_ADMIN_ID, now_iso),
            )
            cur.execute(
                """
                INSERT OR IGNORE INTO ai_api_keys (api_name, api_key, created_at)
                VALUES (?, ?, ?)
                """,
                (INITIAL_NVIDIA_API_NAME, INITIAL_NVIDIA_API_KEY, now_iso),
            )
            cur.execute(
                "INSERT OR IGNORE INTO system_settings (key, value) VALUES ('maintenance_mode', '0')"
            )
            default_promos = [
                ("RAGNARSLOT1", "slot", "1", 100, 0, 1),
                ("RAGNARPRO", "pkg", "Pro", 50, 0, 1),
                ("RAGNARULTRA", "pkg", "Ultra", 10, 0, 1),
            ]
            for code, rtype, rval, max_u, used_c, active in default_promos:
                cur.execute(
                    """
                    INSERT OR IGNORE INTO promo_codes (code, reward_type, reward_value, max_uses, used_count, is_active)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (code, rtype, rval, max_u, used_c, active),
                )
            conn.commit()
        finally:
            conn.close()
        export_state_to_json_and_restore_if_needed(push_github=False)


def set_setting(key: str, value: str) -> None:
    """Sets a system setting in SQLite and exports JSON snapshot."""
    with db_lock:
        conn = get_conn()
        try:
            conn.execute(
                "INSERT INTO system_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )
            conn.commit()
        finally:
            conn.close()
    export_state_to_json_and_restore_if_needed(push_github=(key != "github_token"))


def get_setting(key: str, default: str = "") -> str:
    """Reads a system setting from SQLite."""
    with db_lock:
        conn = get_conn()
        try:
            row = conn.execute("SELECT value FROM system_settings WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row else default
        finally:
            conn.close()


def is_maintenance_enabled() -> bool:
    """Returns True if maintenance mode (`Bakim Ac`) is active."""
    return get_setting("maintenance_mode", "0") == "1"


def get_miniapp_url() -> str:
    """Returns HTTPS MiniApp URL (from setting/env or derived from Render/host)."""
    configured = (get_setting("miniapp_url", "") or os.getenv("MINIAPP_URL", "")).strip()
    if configured.startswith("https://"):
        return configured
    render_url = os.getenv("RENDER_EXTERNAL_URL", "").strip()
    if render_url.startswith("https://"):
        return f"{render_url.rstrip('/')}/miniapp"
    if configured.startswith("http://"):
        return configured
    return f"http://127.0.0.1:{HTTP_PORT}/miniapp"


def add_ai_api_key(api_name: str, api_key: str) -> Tuple[bool, str]:
    """Adds or updates a named NVIDIA NIM API key."""
    clean_name = (api_name or "").strip()
    clean_key = (api_key or "").strip()
    if not clean_name or not clean_key:
        return False, "API adi ve anahtari bos olamaz."
    now_iso = datetime.now(timezone.utc).isoformat()
    with db_lock:
        conn = get_conn()
        try:
            conn.execute(
                """
                INSERT INTO ai_api_keys (api_name, api_key, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(api_name) DO UPDATE SET api_key = excluded.api_key
                """,
                (clean_name, clean_key, now_iso),
            )
            conn.commit()
        finally:
            conn.close()
    export_state_to_json_and_restore_if_needed()
    return True, f"AI API kaydi eklendi: <b>{html.escape(clean_name)}</b>"


def delete_ai_api_key_by_id(key_id: int) -> bool:
    """Deletes an AI API key record by ID."""
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("DELETE FROM ai_api_keys WHERE id = ?", (int(key_id),))
            conn.commit()
            ok_d = cur.rowcount > 0
        finally:
            conn.close()
    export_state_to_json_and_restore_if_needed()
    return ok_d


def list_ai_api_keys() -> List[Dict[str, Any]]:
    """Lists all configured NVIDIA NIM API keys."""
    with db_lock:
        conn = get_conn()
        try:
            rows = conn.execute("SELECT * FROM ai_api_keys ORDER BY id ASC").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def _get_active_ai_keys() -> List[Tuple[str, str]]:
    """Returns list of `(api_name, api_key)` tuples starting with DB entries + initial fallback."""
    keys: List[Tuple[str, str]] = []
    seen = set()
    for row in list_ai_api_keys():
        k_val = str(row.get("api_key") or "").strip()
        k_nm = str(row.get("api_name") or "API").strip()
        if k_val and k_val not in seen:
            seen.add(k_val)
            keys.append((k_nm, k_val))
    if INITIAL_NVIDIA_API_KEY not in seen:
        keys.append((INITIAL_NVIDIA_API_NAME, INITIAL_NVIDIA_API_KEY))
    return keys


def call_nvidia_nim(system_prompt: str, user_prompt: str, max_tokens: int = 900, temperature: float = 0.2) -> str:
    """
    Calls NVIDIA NIM Chat Completions (`nvidia/nemotron-3.5-lightning-30b-a3b`)
    iterating across configured API keys until a valid response is returned.
    """
    key_pool = _get_active_ai_keys()
    payload = {
        "model": NVIDIA_NIM_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    raw_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    for api_name, api_key in key_pool:
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "application/json",
        }
        if requests is not None:
            try:
                resp = requests.post(NVIDIA_NIM_ENDPOINT, json=payload, headers=headers, timeout=35)
                if resp.status_code == 200:
                    data = resp.json()
                    choices = data.get("choices") or []
                    if choices:
                        content = str(((choices[0] or {}).get("message") or {}).get("content") or "").strip()
                        if content:
                            return content
            except Exception as exc:
                print(f"[NIM] requests error ({api_name}): {exc}")

        try:
            req = urllib.request.Request(NVIDIA_NIM_ENDPOINT, data=raw_body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=35) as resp_obj:
                data = json.loads(resp_obj.read().decode("utf-8", errors="replace"))
                choices = data.get("choices") or []
                if choices:
                    content = str(((choices[0] or {}).get("message") or {}).get("content") or "").strip()
                    if content:
                        return content
        except Exception as exc:
            print(f"[NIM] urllib error ({api_name}): {exc}")

    return ""


def ai_judge_code_safety(code_snippet: str, filename: str) -> Tuple[bool, str, str]:
    """
    Sends code directly to NVIDIA NIM (`nvidia/nemotron-3.5-lightning-30b-a3b`).
    Returns `(is_dangerous, short_reason, raw_ai_reply)`.
    """
    sys_p = (
        "Sen bir kod guvenlik denetimcisisin. Sana verilen Python bot kodunu incele. "
        "Ilk satirda TEHLIKELI veya TEHLIKESIZ yaz, ikinci satirda kisa tek cumle ozet ver."
    )
    usr_p = f"Dosya: {filename}\nKod:\n{code_snippet[:9000]}"
    ai_out = call_nvidia_nim(sys_p, usr_p, max_tokens=160, temperature=0.15)
    clean_out = ai_out.strip()
    upper = clean_out.upper()
    if not upper:
        return False, "AI yaniti alinamadigi icin gecici olarak guvenli kabul edildi.", "TEHLIKESIZ — AI yaniti bekleniyor."
    first_line = upper.splitlines()[0] if upper.splitlines() else ""
    first_token = re.split(r"[^A-Z]+", first_line)[0] if first_line else ""
    if "TEHLIKELI" in first_token and "TEHLIKESIZ" not in first_token:
        return True, clean_out[:300], clean_out[:350]
    if "TEHLIKESIZ" in upper:
        return False, "TEHLIKESIZ", clean_out[:350]
    if upper.startswith("TEHLIKELI"):
        return True, clean_out[:300], clean_out[:350]
    return False, "TEHLIKESIZ", clean_out[:350]


def ai_generate_bot_profile(folder: Path, bot_name: str, entry_file: str = "main.py") -> Tuple[str, str, List[Dict[str, str]], str]:
    """
    Uses NVIDIA NIM to inspect the actual code inside `folder` and generate a
    custom description, short description, command list (starting with `start - Start the bot`),
    and a short summary specific to that bot's real features/commands.
    """
    combined = ""
    for root_dir, _, files in os.walk(folder):
        for fname in sorted(files):
            if fname.endswith(".py"):
                try:
                    combined += f"\n# --- {fname} ---\n" + (Path(root_dir) / fname).read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    pass

    sys_p = (
        "Verilen Python Telegram bot kodunu analiz et. Her botun kendi gercek ozelliklerine ve komutlarina "
        "gore ozgun bir aciklama ve komut listesi uret. "
        "Yaniti SADECE gecerli JSON olarak ver, markdown codeblock kullanma. Format:\n"
        '{"summary":"kisa ozet","description":"uzun aciklama","short_description":"kisa aciklama",'
        '"commands":[{"command":"start","description":"Start the bot"},{"command":"...","description":"..."}]}'
    )
    usr_p = f"Bot Adi: {bot_name}\nGiris Dosyasi: {entry_file}\nKod:\n{combined[:8500]}"
    raw_ai = call_nvidia_nim(sys_p, usr_p, max_tokens=800, temperature=0.45)

    parsed: Dict[str, Any] = {}
    if raw_ai:
        clean_json = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_ai.strip(), flags=re.IGNORECASE | re.MULTILINE).strip()
        m_obj = re.search(r"\{.*\}", clean_json, flags=re.DOTALL)
        if m_obj:
            try:
                parsed = json.loads(m_obj.group(0))
            except Exception:
                parsed = {}

    summary_txt = str(parsed.get("summary") or "").strip()
    full_desc = str(parsed.get("description") or "").strip()
    short_desc = str(parsed.get("short_description") or "").strip()
    raw_cmds = parsed.get("commands") if isinstance(parsed.get("commands"), list) else []

    cmds: List[Dict[str, str]] = [{"command": "start", "description": "Start the bot"}]
    seen = {"start"}
    for item in raw_cmds:
        if not isinstance(item, dict):
            continue
        cname = re.sub(r"[^a-z0-9_]", "", str(item.get("command") or "").lower().lstrip("/"))[:28]
        cdesc = str(item.get("description") or "").strip()[:250]
        if cname and len(cname) >= 2 and cname not in seen and cdesc:
            seen.add(cname)
            cmds.append({"command": cname, "description": cdesc})

    found_handlers = re.findall(r'["\']/([a-z0-9_]{2,26})["\']|Command\(\s*["\']([a-z0-9_]{2,26})["\']', combined)
    for h_tup in found_handlers:
        cname = (h_tup[0] or h_tup[1] or "").strip().lower()
        if cname and cname not in seen and len(cmds) < 16:
            seen.add(cname)
            cmds.append({"command": cname, "description": f"{cname.capitalize()} komutunu calistir"})

    fallback_extras = [
        ("menu", "Ana kontrol menusunu ac"),
        ("help", "Komutlari ve yardimi gor"),
        ("info", "Bot detaylarini goruntule"),
        ("status", "Anlik bot durumunu kontrol et"),
        ("profile", "Kullanici bilgilerini gor"),
        ("stats", "Istatistikleri incele"),
        ("settings", "Ayarlar menusunu ac"),
        ("support", "Destek ve iletisim"),
        ("about", "Bot hakkinda bilgi"),
        ("ping", "Baglanti hizini test et"),
        ("vip", "Ozel secenekleri gor"),
        ("promo", "Promosyon kodunu kullan"),
    ]
    for cname, cdesc in fallback_extras:
        if len(cmds) >= 13:
            break
        if cname not in seen:
            seen.add(cname)
            cmds.append({"command": cname, "description": cdesc})

    if not summary_txt:
        detected_feats = [c["command"] for c in cmds[1:5]]
        summary_txt = f"{bot_name} ozel botu ({', '.join(detected_feats) if detected_feats else 'otomasyon'})"
    if not full_desc:
        full_desc = f"{bot_name} — {summary_txt}.\n\nBaslamak icin /start komutunu gonderin."
    if not short_desc:
        short_desc = f"{bot_name}: {summary_txt}"[:120]

    return full_desc[:512], short_desc[:120], cmds[:20], summary_txt[:300]


def ensure_user(user_id: int, username: str = "", first_name: str = "") -> Dict[str, Any]:
    """Ensures a user exists in `users` and updates username/first_name if changed."""
    with db_lock:
        conn = get_conn()
        try:
            now_iso = datetime.now(timezone.utc).isoformat()
            is_main = 1 if int(user_id) == MAIN_ADMIN_ID else 0
            cur = conn.cursor()
            cur.execute("SELECT * FROM users WHERE user_id = ?", (int(user_id),))
            row = cur.fetchone()
            if row is None:
                cur.execute(
                    """
                    INSERT INTO users (user_id, username, first_name, package, extra_slots, is_admin, is_banned, scan_exempt, joined_at)
                    VALUES (?, ?, ?, 'Eco', 0, ?, 0, ?, ?)
                    """,
                    (int(user_id), username or "", first_name or "Kullanici", is_main, is_main, now_iso),
                )
                conn.commit()
                cur.execute("SELECT * FROM users WHERE user_id = ?", (int(user_id),))
                row = cur.fetchone()
            else:
                updates: List[str] = []
                params: List[Any] = []
                if username and row["username"] != username:
                    updates.append("username = ?")
                    params.append(username)
                if first_name and row["first_name"] != first_name:
                    updates.append("first_name = ?")
                    params.append(first_name)
                if int(user_id) == MAIN_ADMIN_ID and (row["is_admin"] != 1 or row["scan_exempt"] != 1):
                    updates.append("is_admin = 1")
                    updates.append("scan_exempt = 1")
                if updates:
                    params.append(int(user_id))
                    cur.execute(f"UPDATE users SET {', '.join(updates)} WHERE user_id = ?", params)
                    conn.commit()
                    cur.execute("SELECT * FROM users WHERE user_id = ?", (int(user_id),))
                    row = cur.fetchone()
            return dict(row)
        finally:
            conn.close()


def get_user(user_id: int) -> Optional[Dict[str, Any]]:
    """Fetches a user row by user_id."""
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM users WHERE user_id = ?", (int(user_id),))
            row = cur.fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def get_all_users() -> List[Dict[str, Any]]:
    """Lists all registered users."""
    with db_lock:
        conn = get_conn()
        try:
            rows = conn.execute("SELECT * FROM users ORDER BY user_id ASC").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def get_admin_user_ids() -> List[int]:
    """Returns all admin user IDs including `MAIN_ADMIN_ID`."""
    ids = {int(MAIN_ADMIN_ID)}
    with db_lock:
        conn = get_conn()
        try:
            rows = conn.execute("SELECT user_id FROM users WHERE is_admin = 1").fetchall()
            for r in rows:
                ids.add(int(r["user_id"]))
        finally:
            conn.close()
    return sorted(ids)


def is_user_admin(user_id: int) -> bool:
    """Returns True if user_id is MAIN_ADMIN_ID or has `is_admin == 1`."""
    if int(user_id) == MAIN_ADMIN_ID:
        return True
    u = get_user(user_id)
    return bool(u and int(u["is_admin"]) == 1)


def is_user_banned(user_id: int) -> bool:
    """Returns True if user is banned (MAIN_ADMIN_ID is never banned)."""
    if int(user_id) == MAIN_ADMIN_ID:
        return False
    u = get_user(user_id)
    return bool(u and int(u["is_banned"]) == 1)


def is_user_scan_exempt(user_id: int) -> bool:
    """Returns True if user is exempt from security scans (admin or scan_exempt == 1)."""
    if int(user_id) == MAIN_ADMIN_ID:
        return True
    u = get_user(user_id)
    if not u:
        return False
    return bool(int(u["is_admin"]) == 1 or int(u["scan_exempt"]) == 1)


def get_user_bot_limit(user_id: int) -> int:
    """Returns total allowed bot slots for a user (`package max_bots + extra_slots`)."""
    u = ensure_user(user_id)
    pkg_name = u.get("package", "Eco")
    base_slots = PACKAGES.get(pkg_name, PACKAGES["Eco"])["max_bots"]
    extra = int(u.get("extra_slots", 0) or 0)
    return max(1, int(base_slots) + extra)


def get_user_bots(user_id: int) -> List[Dict[str, Any]]:
    """Lists all bots owned by a user ordered by ID ascending (1, 2, 3...)."""
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM bots WHERE owner_id = ? ORDER BY id ASC", (int(user_id),))
            return [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()


def get_all_bots() -> List[Dict[str, Any]]:
    """Lists all bots in the system ordered by ID ascending (1, 2, 3...)."""
    with db_lock:
        conn = get_conn()
        try:
            rows = conn.execute("SELECT * FROM bots ORDER BY id ASC").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def get_bot_by_id(bot_id: int) -> Optional[Dict[str, Any]]:
    """Fetches a single bot record by its primary key ID."""
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM bots WHERE id = ?", (int(bot_id),))
            row = cur.fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def _next_sequential_bot_id(cur: sqlite3.Cursor) -> int:
    """Computes the next 1-based sequential bot ID (`1, 2, 3...`)."""
    row = cur.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM bots").fetchone()
    val = int(row[0]) if row and row[0] is not None else 1
    return max(1, val)


def create_bot_record(
    owner_id: int,
    name: str,
    bot_username: str,
    bot_token: str,
    folder_path: str,
    entry_file: str,
    ai_summary: str = "",
) -> int:
    """
    Inserts a new bot entry with a sequential 1-based ID (`1, 2, 3...`),
    creates a dedicated `.db` file + `.json` snapshot, and persists state.
    """
    with db_lock:
        conn = get_conn()
        try:
            now_iso = datetime.now(timezone.utc).isoformat()
            cur = conn.cursor()
            next_id = _next_sequential_bot_id(cur)
            db_file_str, json_snap_str = create_unique_bot_database(
                bot_id=next_id,
                bot_name=name,
                folder=Path(folder_path),
                owner_id=int(owner_id),
                bot_token=bot_token,
                ai_summary=ai_summary,
            )
            cur.execute(
                """
                INSERT INTO bots (
                    id, owner_id, name, bot_username, bot_token, folder_path, entry_file,
                    status, pid, created_at, db_file, json_snapshot, ai_summary
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'stopped', NULL, ?, ?, ?, ?)
                """,
                (
                    next_id, int(owner_id), name, bot_username, bot_token, folder_path,
                    entry_file, now_iso, db_file_str, json_snap_str, ai_summary,
                ),
            )
            conn.commit()
        finally:
            conn.close()
    export_state_to_json_and_restore_if_needed()
    return int(next_id)


def update_bot_status(
    bot_id: int,
    status: str,
    pid: Optional[int] = None,
    last_started_at: Optional[str] = None,
    last_error: Optional[str] = None,
) -> None:
    """Updates bot runtime status, PID, start timestamp, or error note."""
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            if last_started_at is not None:
                cur.execute(
                    """
                    UPDATE bots
                    SET status = ?, pid = ?, last_started_at = ?, last_error = COALESCE(?, last_error)
                    WHERE id = ?
                    """,
                    (status, pid, last_started_at, last_error, int(bot_id)),
                )
            elif last_error is not None:
                cur.execute(
                    """
                    UPDATE bots
                    SET status = ?, pid = ?, last_error = ?
                    WHERE id = ?
                    """,
                    (status, pid, last_error, int(bot_id)),
                )
            else:
                cur.execute(
                    """
                    UPDATE bots
                    SET status = ?, pid = ?
                    WHERE id = ?
                    """,
                    (status, pid, int(bot_id)),
                )
            conn.commit()
        finally:
            conn.close()
    export_state_to_json_and_restore_if_needed(push_github=False)


def update_bot_credentials(bot_id: int, new_token: str, new_name: str, new_username: str) -> None:
    """Updates bot token, display name, and `@username` in SQLite."""
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                UPDATE bots
                SET bot_token = ?, name = ?, bot_username = ?
                WHERE id = ?
                """,
                (new_token, new_name, new_username, int(bot_id)),
            )
            conn.commit()
        finally:
            conn.close()
    export_state_to_json_and_restore_if_needed()


def delete_bot_record(bot_id: int) -> None:
    """Deletes a bot record from the database."""
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("DELETE FROM bots WHERE id = ?", (int(bot_id),))
            conn.commit()
        finally:
            conn.close()
    export_state_to_json_and_restore_if_needed()


def record_user_group(user_id: int, chat_id: int, title: str) -> None:
    """Saves or updates a group/supergroup associated with a user."""
    with db_lock:
        conn = get_conn()
        try:
            now_iso = datetime.now(timezone.utc).isoformat()
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO user_groups (user_id, chat_id, title, added_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id, chat_id) DO UPDATE SET title = excluded.title
                """,
                (int(user_id), int(chat_id), title or f"Grup {chat_id}", now_iso),
            )
            conn.commit()
        finally:
            conn.close()


def get_user_groups(user_id: int) -> List[Dict[str, Any]]:
    """Returns groups recorded for a user."""
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM user_groups WHERE user_id = ? ORDER BY id DESC", (int(user_id),))
            return [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()


def get_global_stats() -> Dict[str, int]:
    """Returns total users, total bots, running bots, and deployed projects."""
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            total_users = int(cur.execute("SELECT COUNT(*) FROM users").fetchone()[0])
            total_bots = int(cur.execute("SELECT COUNT(*) FROM bots").fetchone()[0])
            running_bots = int(cur.execute("SELECT COUNT(*) FROM bots WHERE status = 'running'").fetchone()[0])
            total_repos = int(cur.execute("SELECT COUNT(*) FROM repos_projects").fetchone()[0])
            return {
                "total_users": total_users,
                "total_bots": total_bots,
                "running_bots": running_bots,
                "total_repos": total_repos,
            }
        finally:
            conn.close()


def set_user_flag(user_id: int, field: str, value: Any) -> None:
    """Safely updates a whitelisted column on `users`."""
    allowed = {"package", "extra_slots", "is_admin", "is_banned", "scan_exempt"}
    if field not in allowed:
        raise ValueError(f"Unsupported user field: {field}")
    ensure_user(user_id)
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute(f"UPDATE users SET {field} = ? WHERE user_id = ?", (value, int(user_id)))
            conn.commit()
        finally:
            conn.close()
    export_state_to_json_and_restore_if_needed()


def add_extra_slots(user_id: int, delta: int) -> int:
    """Increments `extra_slots` for a user and returns the new value."""
    u = ensure_user(user_id)
    new_val = max(0, int(u.get("extra_slots", 0)) + int(delta))
    set_user_flag(user_id, "extra_slots", new_val)
    return new_val


def create_promo_code(code: str, reward_type: str, reward_value: str, max_uses: int = 10) -> None:
    """Creates or replaces a promo code (`slot` or `pkg`)."""
    clean_code = code.strip().upper()
    rtype = reward_type.strip().lower()
    if rtype not in {"slot", "pkg"}:
        raise ValueError("reward_type must be 'slot' or 'pkg'")
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO promo_codes (code, reward_type, reward_value, max_uses, used_count, is_active)
                VALUES (?, ?, ?, ?, 0, 1)
                ON CONFLICT(code) DO UPDATE SET
                    reward_type = excluded.reward_type,
                    reward_value = excluded.reward_value,
                    max_uses = excluded.max_uses,
                    is_active = 1
                """,
                (clean_code, rtype, str(reward_value).strip(), max(1, int(max_uses))),
            )
            conn.commit()
        finally:
            conn.close()


def delete_promo_code(code: str) -> bool:
    """Deletes a promo code by code string."""
    clean_code = (code or "").strip().upper()
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("DELETE FROM promo_codes WHERE code = ?", (clean_code,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def list_promo_codes() -> List[Dict[str, Any]]:
    """Lists all promo codes."""
    with db_lock:
        conn = get_conn()
        try:
            rows = conn.execute("SELECT * FROM promo_codes ORDER BY code ASC").fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def redeem_promo_code(user_id: int, raw_code: str) -> Tuple[bool, str]:
    """Validates and applies a promo code for a user."""
    code = (raw_code or "").strip().upper()
    if not code:
        return False, f"{pe('warn')} Gecerli bir promosyon kodu girin."
    ensure_user(user_id)
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM promo_codes WHERE code = ?", (code,))
            promo = cur.fetchone()
            if not promo or int(promo["is_active"]) != 1:
                return False, f"{pe('err')} Bu promosyon kodu bulunamadi veya aktif degil."
            if int(promo["used_count"]) >= int(promo["max_uses"]):
                return False, f"{pe('err')} Bu promosyon kodunun kullanim limiti dolmus."
            cur.execute(
                "SELECT id FROM promo_redemptions WHERE code = ? AND user_id = ?",
                (code, int(user_id)),
            )
            if cur.fetchone():
                return False, f"{pe('warn')} Bu promosyon kodunu zaten kullandiniz."

            rtype = promo["reward_type"]
            rval = promo["reward_value"]
            if rtype == "slot":
                slot_gain = max(1, int(rval))
                cur.execute(
                    "UPDATE users SET extra_slots = extra_slots + ? WHERE user_id = ?",
                    (slot_gain, int(user_id)),
                )
                reward_msg = f"+{slot_gain} ekstra bot slotu tanimlandi"
            elif rtype == "pkg":
                pkg_name = rval if rval in PACKAGES else "Pro"
                cur.execute(
                    "UPDATE users SET package = ? WHERE user_id = ?",
                    (pkg_name, int(user_id)),
                )
                reward_msg = f"Paketiniz <b>{html.escape(pkg_name)}</b> olarak guncellendi"
            else:
                return False, f"{pe('err')} Tanimsiz odul tipi."

            now_iso = datetime.now(timezone.utc).isoformat()
            cur.execute(
                "INSERT INTO promo_redemptions (code, user_id, redeemed_at) VALUES (?, ?, ?)",
                (code, int(user_id), now_iso),
            )
            cur.execute(
                "UPDATE promo_codes SET used_count = used_count + 1 WHERE code = ?",
                (code,),
            )
            conn.commit()
            return True, f"{pe('ok')} Promosyon kodu uygulandi: {reward_msg}."
        finally:
            conn.close()


def record_star_payment(
    user_id: int,
    package_name: str,
    stars_amount: int,
    telegram_charge_id: str = "",
    provider_charge_id: str = "",
) -> None:
    """Records a completed Telegram Stars (`XTR`) purchase and activates the package."""
    pkg = package_name if package_name in PACKAGES else "Pro"
    ensure_user(user_id)
    with db_lock:
        conn = get_conn()
        try:
            now_iso = datetime.now(timezone.utc).isoformat()
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO payments (user_id, package_name, stars_amount, telegram_charge_id, provider_charge_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (int(user_id), pkg, int(stars_amount), telegram_charge_id, provider_charge_id, now_iso),
            )
            cur.execute("UPDATE users SET package = ? WHERE user_id = ?", (pkg, int(user_id)))
            conn.commit()
        finally:
            conn.close()
    export_state_to_json_and_restore_if_needed()


def record_support_ticket(user_id: int, message: str) -> int:
    """Stores a user support ticket in SQLite."""
    with db_lock:
        conn = get_conn()
        try:
            now_iso = datetime.now(timezone.utc).isoformat()
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO support_tickets (user_id, message, created_at) VALUES (?, ?, ?)",
                (int(user_id), message, now_iso),
            )
            conn.commit()
            return int(cur.lastrowid)
        finally:
            conn.close()


# ==============================================================================
# 4. TELEGRAM BOT API KATMANI (401 UNAUTHORIZED KORUMALI + FALLBACK)
# ==============================================================================

def _is_unauthorized_response(data: Optional[Dict[str, Any]]) -> bool:
    """Detects Telegram HTTP 401 / Unauthorized responses so callers fail cleanly."""
    if not isinstance(data, dict):
        return False
    code = data.get("error_code")
    desc = str(data.get("description") or "").lower()
    return code == 401 or "unauthorized" in desc


def _http_post_json(method: str, payload: Dict[str, Any], timeout: int = 20) -> Tuple[bool, Dict[str, Any]]:
    """Sends a JSON POST request to Telegram Bot API via `requests` with `urllib.request` fallback."""
    url = f"{API_BASE}/{method}"
    if requests is not None:
        try:
            resp = requests.post(url, json=payload, timeout=timeout)
            data = resp.json()
            if resp.status_code == 200 and data.get("ok"):
                return True, data
            return False, data if isinstance(data, dict) else {"description": f"HTTP {resp.status_code}"}
        except Exception as exc:
            print(f"[SEND] requests fallback triggered for {method}: {exc}")

    try:
        raw_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=raw_body,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp_obj:
            body_text = resp_obj.read().decode("utf-8", errors="replace")
            data = json.loads(body_text)
            if data.get("ok"):
                return True, data
            return False, data if isinstance(data, dict) else {"description": "urllib error"}
    except urllib.error.HTTPError as http_err:
        try:
            err_body = http_err.read().decode("utf-8", errors="replace")
            parsed = json.loads(err_body)
            if isinstance(parsed, dict):
                parsed.setdefault("error_code", http_err.code)
                return False, parsed
            return False, {"error_code": http_err.code, "description": err_body}
        except Exception:
            return False, {"error_code": http_err.code, "description": str(http_err)}
    except Exception as exc:
        return False, {"description": str(exc)}


def _http_get(method: str, params: Optional[Dict[str, Any]] = None, timeout: int = 15) -> Tuple[bool, Dict[str, Any]]:
    """Sends a GET request to Telegram Bot API via `requests` with `urllib.request` fallback."""
    query = urllib.parse.urlencode(params or {})
    url = f"{API_BASE}/{method}" + (f"?{query}" if query else "")
    if requests is not None:
        try:
            resp = requests.get(url, timeout=timeout)
            data = resp.json()
            if resp.status_code == 200 and data.get("ok"):
                return True, data
            return False, data if isinstance(data, dict) else {"description": f"HTTP {resp.status_code}"}
        except Exception:
            pass

    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp_obj:
            data = json.loads(resp_obj.read().decode("utf-8", errors="replace"))
            if data.get("ok"):
                return True, data
            return False, data if isinstance(data, dict) else {"description": "urllib GET error"}
    except urllib.error.HTTPError as http_err:
        try:
            err_body = http_err.read().decode("utf-8", errors="replace")
            parsed = json.loads(err_body)
            if isinstance(parsed, dict):
                parsed.setdefault("error_code", http_err.code)
                return False, parsed
            return False, {"error_code": http_err.code, "description": err_body}
        except Exception:
            return False, {"error_code": http_err.code, "description": str(http_err)}
    except Exception as exc:
        return False, {"description": str(exc)}


def _download_telegram_file(file_id: str, dest_path: Path) -> Tuple[bool, str]:
    """Resolves `file_id` via `getFile` and downloads binary content to `dest_path`."""
    ok, info = _http_get("getFile", {"file_id": file_id}, timeout=15)
    if not ok:
        return False, f"getFile basarisiz: {info.get('description', 'bilinmeyen hata')}"
    file_path = (info.get("result") or {}).get("file_path")
    if not file_path:
        return False, "file_path bulunamadi."
    file_url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file_path}"
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    if requests is not None:
        try:
            r = requests.get(file_url, timeout=30)
            if r.status_code == 200:
                dest_path.write_bytes(r.content)
                return True, str(dest_path)
        except Exception as exc:
            print(f"[SEND] requests download fallback for {file_id}: {exc}")

    try:
        with urllib.request.urlopen(file_url, timeout=30) as resp_obj:
            dest_path.write_bytes(resp_obj.read())
        return True, str(dest_path)
    except Exception as exc:
        return False, f"Dosya indirilemedi: {exc}"


def send_message(
    chat_id: int,
    text: str,
    reply_markup: Optional[Dict[str, Any]] = None,
    parse_mode: Optional[str] = "HTML",
    disable_web_page_preview: bool = True,
) -> Optional[Dict[str, Any]]:
    """Sends a message with automatic fallback if `style`/`icon_custom_emoji_id` or HTML fails."""
    candidates: List[Tuple[str, Optional[str], Optional[Dict[str, Any]]]] = [
        ("primary", parse_mode, reply_markup),
        ("no_btn_extras", parse_mode, _strip_button_extras(reply_markup)),
        ("plain_no_tg_emoji", None, _strip_button_extras(reply_markup)),
        ("plain_stripped", None, _strip_button_extras(reply_markup)),
    ]

    for idx, (mode_label, pm, mk) in enumerate(candidates):
        msg_text = text
        if mode_label == "plain_no_tg_emoji":
            msg_text = _html_to_plain(_strip_tg_emoji_tags(text))
        elif mode_label == "plain_stripped":
            msg_text = _html_to_plain(text)

        payload: Dict[str, Any] = {
            "chat_id": int(chat_id),
            "text": msg_text[:4096],
            "disable_web_page_preview": disable_web_page_preview,
        }
        if pm:
            payload["parse_mode"] = pm
        if mk:
            payload["reply_markup"] = mk

        ok, res = _http_post_json("sendMessage", payload, timeout=15)
        if ok:
            return res.get("result")
        err_desc = res.get("description", "")
        if idx < len(candidates) - 1:
            print(f"[SEND] sendMessage retry ({mode_label} failed: {err_desc})")
        else:
            print(f"[SEND] sendMessage FAILED -> chat={chat_id}: {err_desc}")
    return None


def send_document_file(
    chat_id: int,
    file_path: Path,
    caption: str = "",
    reply_markup: Optional[Dict[str, Any]] = None,
    parse_mode: Optional[str] = "HTML",
) -> Optional[Dict[str, Any]]:
    """Uploads a local file via multipart `sendDocument` with fallback without custom button/emoji tags."""
    if not file_path.exists() or not file_path.is_file():
        return None
    url = f"{API_BASE}/sendDocument"
    clean_cap = caption[:1024] if caption else ""
    plain_cap = _html_to_plain(_strip_tg_emoji_tags(clean_cap)) if clean_cap else ""
    markups = [reply_markup, _strip_button_extras(reply_markup)]

    if requests is not None:
        for mk in markups:
            try:
                with open(file_path, "rb") as fh:
                    files = {"document": (file_path.name, fh, "application/octet-stream")}
                    data: Dict[str, Any] = {"chat_id": str(int(chat_id))}
                    if clean_cap:
                        data["caption"] = clean_cap
                        if parse_mode:
                            data["parse_mode"] = parse_mode
                    if mk:
                        data["reply_markup"] = json.dumps(mk, ensure_ascii=False)
                    resp = requests.post(url, data=data, files=files, timeout=30)
                    res = resp.json()
                    if resp.status_code == 200 and res.get("ok"):
                        return res.get("result")
            except Exception as exc:
                print(f"[SEND] sendDocument requests retry: {exc}")

    boundary = f"----RagnarBoundary{int(time.time() * 1000)}"
    file_bytes = file_path.read_bytes()
    for mk in markups:
        try:
            body_parts: List[bytes] = []

            def _add_field(k: str, v: str) -> None:
                body_parts.append(f"--{boundary}\r\n".encode("utf-8"))
                body_parts.append(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode("utf-8"))
                body_parts.append(f"{v}\r\n".encode("utf-8"))

            _add_field("chat_id", str(int(chat_id)))
            if plain_cap:
                _add_field("caption", plain_cap)
            if mk:
                _add_field("reply_markup", json.dumps(mk, ensure_ascii=False))

            body_parts.append(f"--{boundary}\r\n".encode("utf-8"))
            safe_fname = file_path.name.replace('"', "_")
            body_parts.append(
                f'Content-Disposition: form-data; name="document"; filename="{safe_fname}"\r\n'.encode("utf-8")
            )
            body_parts.append(b"Content-Type: application/octet-stream\r\n\r\n")
            body_parts.append(file_bytes)
            body_parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
            raw_payload = b"".join(body_parts)

            req = urllib.request.Request(
                url,
                data=raw_payload,
                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=30) as resp_obj:
                res = json.loads(resp_obj.read().decode("utf-8", errors="replace"))
                if res.get("ok"):
                    return res.get("result")
        except Exception as exc:
            print(f"[SEND] sendDocument urllib error: {exc}")
    return None


def edit_message_text(
    chat_id: int,
    message_id: int,
    text: str,
    reply_markup: Optional[Dict[str, Any]] = None,
    parse_mode: Optional[str] = "HTML",
    disable_web_page_preview: bool = True,
) -> Optional[Dict[str, Any]]:
    """Edits an existing message with automatic fallback; falls back to `send_message` if unchanged/missing."""
    candidates: List[Tuple[str, Optional[str], Optional[Dict[str, Any]]]] = [
        ("primary", parse_mode, reply_markup),
        ("no_btn_extras", parse_mode, _strip_button_extras(reply_markup)),
        ("plain_no_tg_emoji", None, _strip_button_extras(reply_markup)),
        ("plain_stripped", None, _strip_button_extras(reply_markup)),
    ]

    for idx, (mode_label, pm, mk) in enumerate(candidates):
        msg_text = text
        if mode_label == "plain_no_tg_emoji":
            msg_text = _html_to_plain(_strip_tg_emoji_tags(text))
        elif mode_label == "plain_stripped":
            msg_text = _html_to_plain(text)

        payload: Dict[str, Any] = {
            "chat_id": int(chat_id),
            "message_id": int(message_id),
            "text": msg_text[:4096],
            "disable_web_page_preview": disable_web_page_preview,
        }
        if pm:
            payload["parse_mode"] = pm
        if mk:
            payload["reply_markup"] = mk

        ok, res = _http_post_json("editMessageText", payload, timeout=15)
        if ok:
            return res.get("result")
        err_desc = str(res.get("description", ""))
        if "message is not modified" in err_desc.lower():
            return res.get("result") or {"message_id": message_id}
        if idx == len(candidates) - 1:
            return send_message(chat_id, text, reply_markup=reply_markup, parse_mode=parse_mode)
    return None


def answer_callback_query(callback_query_id: str, text: str = "", show_alert: bool = False) -> None:
    """Answers a Telegram callback query promptly."""
    payload: Dict[str, Any] = {
        "callback_query_id": callback_query_id,
        "show_alert": show_alert,
    }
    if text:
        payload["text"] = text[:200]
    _http_post_json("answerCallbackQuery", payload, timeout=10)


def send_invoice_stars(chat_id: int, package_name: str) -> Tuple[bool, str]:
    """Sends a Telegram Stars (`XTR`) invoice for the selected hosting package."""
    pkg = package_name if package_name in PACKAGES else "Pro"
    info = PACKAGES[pkg]
    stars = int(info["stars"])
    if stars <= 0:
        set_user_flag(chat_id, "package", pkg)
        return True, f"{pe('ok')} <b>{html.escape(pkg)}</b> paketi aktif edildi."

    payload: Dict[str, Any] = {
        "chat_id": int(chat_id),
        "title": f"RagnarHosting {pkg} Paket",
        "description": info["desc"],
        "payload": json.dumps({"pkg": pkg, "stars": stars, "uid": int(chat_id)}),
        "currency": "XTR",
        "prices": [{"label": f"{pkg} Paket ({info['max_bots']} Bot)", "amount": stars}],
    }
    ok, res = _http_post_json("sendInvoice", payload, timeout=15)
    if ok:
        return True, f"{pe('ok')} Fatura gonderildi."
    return False, f"{pe('err')} {html.escape(str(res.get('description', 'Fatura gonderilemedi.')))}"


def answer_pre_checkout_query(pre_checkout_query_id: str, ok: bool = True, error_message: str = "") -> None:
    """Responds to a Telegram `pre_checkout_query`."""
    payload: Dict[str, Any] = {
        "pre_checkout_query_id": pre_checkout_query_id,
        "ok": ok,
    }
    if not ok and error_message:
        payload["error_message"] = error_message[:200]
    _http_post_json("answerPreCheckoutQuery", payload, timeout=10)


def setup_bot_commands() -> None:
    """Registers bot slash commands with Telegram via `setMyCommands`."""
    commands = [
        {"command": "start", "description": "Start the bot"},
        {"command": "menu", "description": "Kontrol menusunu goster"},
        {"command": "bots", "description": "Botlarimi ve durumlarini listele"},
        {"command": "allbots", "description": "Tum botlari ID ile listele"},
        {"command": "botfile", "description": "Bot dosyasini indir: /botfile <id>"},
        {"command": "startbot", "description": "Bot baslat: /startbot <id>"},
        {"command": "stopbot", "description": "Bot durdur: /stopbot <id>"},
        {"command": "restartbot", "description": "Bot yeniden baslat: /restartbot <id>"},
        {"command": "logs", "description": "Bot loglarini gor: /logs <id>"},
        {"command": "packages", "description": "Paketleri ve slot limitlerini gor"},
        {"command": "buy", "description": "Telegram Yildiz ile paket satin al"},
        {"command": "promo", "description": "Promosyon kodu kullan"},
        {"command": "profile", "description": "Profil ve slot bilgilerini goster"},
        {"command": "stats", "description": "Sistem ve hosting istatistikleri"},
        {"command": "support", "description": "Destek talebi veya admin iletisim"},
        {"command": "admin", "description": "Admin yonetim paneli"},
    ]
    ok, res = _http_post_json("setMyCommands", {"commands": commands}, timeout=15)
    print(f"[BOOT] setMyCommands -> ok={ok} ({res.get('description', 'ok')})")


def delete_webhook_on_boot() -> None:
    """Deletes any active webhook so long-polling receives updates cleanly."""
    ok, res = _http_post_json("deleteWebhook", {"drop_pending_updates": False}, timeout=15)
    print(f"[BOOT] deleteWebhook -> ok={ok} ({res.get('description', 'ok')})")


def _call_target_bot_api(token: str, method: str, payload: Optional[Dict[str, Any]] = None, timeout: int = 12) -> Tuple[bool, Dict[str, Any]]:
    """Calls a Telegram Bot API method on a hosted target bot's token with 401 detection."""
    clean = (token or "").strip()
    if not TOKEN_REGEX.match(clean):
        return False, {"error_code": 401, "description": "Gecersiz token formati (Unauthorized)."}
    url = f"https://api.telegram.org/bot{clean}/{method}"
    if requests is not None:
        try:
            if payload is not None:
                r = requests.post(url, json=payload, timeout=timeout)
            else:
                r = requests.get(url, timeout=timeout)
            data = r.json() if r.content else {}
            if not isinstance(data, dict):
                data = {}
            if r.status_code == 401 or _is_unauthorized_response(data):
                return False, {"error_code": 401, "description": "Unauthorized (401)"}
            if r.status_code == 200 and data.get("ok"):
                return True, data
            return False, data or {"description": f"HTTP {r.status_code}"}
        except Exception as exc:
            return False, {"description": str(exc)}
    try:
        if payload is not None:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json; charset=utf-8"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp_obj:
                data = json.loads(resp_obj.read().decode("utf-8", errors="replace"))
        else:
            with urllib.request.urlopen(url, timeout=timeout) as resp_obj:
                data = json.loads(resp_obj.read().decode("utf-8", errors="replace"))
        if _is_unauthorized_response(data):
            return False, {"error_code": 401, "description": "Unauthorized (401)"}
        return bool(data.get("ok")), data
    except urllib.error.HTTPError as http_err:
        if http_err.code == 401:
            return False, {"error_code": 401, "description": "Unauthorized (401)"}
        return False, {"error_code": http_err.code, "description": str(http_err)}
    except Exception as exc:
        return False, {"description": str(exc)}


def verify_bot_token_remote(token: str) -> Tuple[bool, Dict[str, Any]]:
    """Calls Telegram `getMe` against a candidate bot token."""
    ok, data = _call_target_bot_api(token, "getMe", payload=None, timeout=10)
    if ok:
        return True, data.get("result") or {}
    return False, data


def revoke_bot_token_remote(token: str) -> Tuple[bool, str]:
    """Revokes/logs out an old Telegram bot token via `logOut`."""
    ok, data = _call_target_bot_api(token, "logOut", payload={}, timeout=10)
    if ok:
        return True, "Eski token iptal edildi (logOut)."
    return False, str(data.get("description") or "Token logOut yapilamadi.")


def auto_configure_bot_identity(token: str, folder: Path, bot_name: str, entry_file: str = "main.py") -> Tuple[int, str]:
    """
    Uses NVIDIA NIM (`ai_generate_bot_profile`) to generate code-specific bot
    descriptions and commands (starting with `start - Start the bot`) and applies them
    via Telegram Bot API if token is valid. Returns `(command_count, ai_summary)`.
    """
    full_desc, short_desc, cmds, summary_txt = ai_generate_bot_profile(folder, bot_name, entry_file)
    if TOKEN_REGEX.match((token or "").strip()):
        ok_me, _ = verify_bot_token_remote(token)
        if ok_me:
            _call_target_bot_api(token, "setMyDescription", {"description": full_desc}, timeout=10)
            _call_target_bot_api(token, "setMyShortDescription", {"short_description": short_desc}, timeout=10)
            _call_target_bot_api(token, "setMyCommands", {"commands": cmds}, timeout=10)
    return len(cmds), summary_txt


# ==============================================================================
# 5. OTOMATİK MİNİAPP (HTML + CSS + JS) + FLASK HTTP / PORT + 10 DK KEEP-ALIVE
# ==============================================================================

MINIAPP_HTML_CONTENT: str = """<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>RagnarHosting MiniApp</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
  :root {
    --bg-1: #050711;
    --bg-2: #0d1326;
    --card: rgba(18, 25, 50, 0.82);
    --border: rgba(168, 85, 247, 0.4);
    --neon-p: #a855f7;
    --neon-b: #22d3ee;
    --neon-g: #22c55e;
    --text: #f8fafc;
    --muted: #94a3b8;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; font-family: Inter, system-ui, -apple-system, sans-serif; }
  body {
    min-height: 100vh;
    background: radial-gradient(circle at 15% 10%, rgba(168, 85, 247, 0.25), transparent 42%),
                radial-gradient(circle at 85% 90%, rgba(34, 211, 238, 0.2), transparent 45%),
                linear-gradient(155deg, var(--bg-1), var(--bg-2));
    color: var(--text);
    padding: 18px;
  }
  .container { max-width: 720px; margin: 0 auto; }
  .glass {
    background: var(--card);
    backdrop-filter: blur(16px);
    border: 1px solid var(--border);
    border-radius: 20px;
    padding: 18px;
    box-shadow: 0 16px 40px rgba(0, 0, 0, 0.5), inset 0 1px 0 rgba(255,255,255,0.06);
    margin-bottom: 14px;
  }
  .header { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  .brand {
    font-size: 1.3rem;
    font-weight: 800;
    letter-spacing: 0.4px;
    background: linear-gradient(90deg, var(--neon-p), var(--neon-b));
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
  }
  .badge {
    font-size: 0.74rem;
    font-weight: 700;
    padding: 5px 11px;
    border-radius: 999px;
    background: rgba(34, 211, 238, 0.14);
    border: 1px solid rgba(34, 211, 238, 0.45);
    color: var(--neon-b);
  }
  .user-box { display: flex; flex-direction: column; gap: 5px; margin-top: 12px; font-size: 0.94rem; }
  .muted { color: var(--muted); font-size: 0.82rem; }
  .stats-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-top: 14px; }
  .stat-card {
    background: rgba(9, 14, 30, 0.78);
    border: 1px solid rgba(148, 163, 184, 0.16);
    border-radius: 15px;
    padding: 12px;
    text-align: center;
  }
  .stat-val { font-size: 1.3rem; font-weight: 800; color: var(--neon-b); }
  .bot-list { display: flex; flex-direction: column; gap: 10px; margin-top: 12px; }
  .bot-card {
    background: rgba(10, 15, 32, 0.88);
    border: 1px solid rgba(168, 85, 247, 0.28);
    border-radius: 15px;
    padding: 13px 15px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }
  .bot-title { font-weight: 700; font-size: 1rem; }
  .bot-meta { font-size: 0.8rem; color: var(--muted); margin-top: 3px; }
  .status-pill {
    padding: 5px 11px;
    border-radius: 999px;
    font-size: 0.74rem;
    font-weight: 700;
    text-transform: uppercase;
    white-space: nowrap;
  }
  .st-running { background: rgba(34, 197, 94, 0.18); color: #4ade80; border: 1px solid rgba(34, 197, 94, 0.45); }
  .st-stopped { background: rgba(148, 163, 184, 0.18); color: #cbd5e1; border: 1px solid rgba(148, 163, 184, 0.35); }
  .btn-refresh {
    margin-top: 14px;
    width: 100%;
    padding: 12px;
    border: none;
    border-radius: 13px;
    font-weight: 700;
    font-size: 0.92rem;
    color: #fff;
    cursor: pointer;
    background: linear-gradient(90deg, var(--neon-p), var(--neon-b));
  }
</style>
</head>
<body>
  <div class="container">
    <div class="glass">
      <div class="header">
        <div class="brand">RAGNAR HOSTING MINIAPP</div>
        <div class="badge" id="syncBadge">Senkron</div>
      </div>
      <div class="user-box" id="tgUserBox">
        <div><b>Telegram Kullanici:</b> <span id="tgName">Yukleniyor...</span></div>
        <div class="muted"><b>Kullanici Adi:</b> <span id="tgUsername">-</span> | <b>ID:</b> <span id="tgId">-</span></div>
      </div>
      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-val" id="statBotCount">0</div>
          <div class="muted">Eklenen Bot</div>
        </div>
        <div class="stat-card">
          <div class="stat-val" id="statRunning">0</div>
          <div class="muted">Aktif Bot</div>
        </div>
        <div class="stat-card">
          <div class="stat-val" id="statPkg">Eco</div>
          <div class="muted">Paket</div>
        </div>
      </div>
      <button class="btn-refresh" onclick="syncMiniApp()">Bot ve Kullanici Verilerini Yenile</button>
    </div>

    <div class="glass">
      <b>Eklenen Botlar (1, 2, 3...)</b>
      <div class="bot-list" id="botsContainer">
        <div class="muted">Botlar yukleniyor...</div>
      </div>
    </div>
  </div>

<script>
const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
if (tg) {
  tg.ready();
  tg.expand();
}

function getTelegramIdentity() {
  const u = tg && tg.initDataUnsafe ? tg.initDataUnsafe.user : null;
  if (u && u.id) {
    return {
      user_id: u.id,
      first_name: u.first_name || "Telegram Kullanici",
      username: u.username ? "@" + u.username : "-"
    };
  }
  const params = new URLSearchParams(window.location.search);
  return {
    user_id: params.get("user_id") || "0",
    first_name: params.get("first_name") || "Ziyaretci",
    username: params.get("username") || "-"
  };
}

async function syncMiniApp() {
  const ident = getTelegramIdentity();
  document.getElementById("tgName").textContent = ident.first_name;
  document.getElementById("tgUsername").textContent = ident.username;
  document.getElementById("tgId").textContent = ident.user_id;

  try {
    const q = new URLSearchParams({
      user_id: ident.user_id,
      username: ident.username.replace(/^@/, ""),
      first_name: ident.first_name
    });
    const res = await fetch("/api/miniapp/sync?" + q.toString());
    const data = await res.json();
    const bots = data.bots || [];
    const runningCount = bots.filter(b => b.status === "running").length;

    document.getElementById("statBotCount").textContent = String(bots.length);
    document.getElementById("statRunning").textContent = String(runningCount);
    document.getElementById("statPkg").textContent = (data.user && data.user.package) ? data.user.package : "Eco";
    document.getElementById("syncBadge").textContent = data.maintenance ? "Bakimda" : "Senkronize";

    const listEl = document.getElementById("botsContainer");
    if (!bots.length) {
      listEl.innerHTML = '<div class="muted">Henuz eklenen bot bulunmuyor.</div>';
      return;
    }
    listEl.innerHTML = bots.map(b => {
      const cls = b.status === "running" ? "st-running" : "st-stopped";
      const lbl = b.status === "running" ? "Aktif" : (b.status || "Durdu");
      return `
        <div class="bot-card">
          <div>
            <div class="bot-title">#${b.id} — ${escapeHtml(b.name || "Bot")}</div>
            <div class="bot-meta">Dosya: ${escapeHtml(b.entry_file || "main.py")} | ${escapeHtml(b.ai_summary || "")}</div>
          </div>
          <span class="status-pill ${cls}">${escapeHtml(lbl)}</span>
        </div>
      `;
    }).join("");
  } catch (err) {
    document.getElementById("botsContainer").innerHTML = '<div class="muted">Senkronizasyon hatasi olustu.</div>';
  }
}

function escapeHtml(s) {
  return String(s || "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
}

syncMiniApp();
setInterval(syncMiniApp, 10000);
</script>
</body>
</html>
"""


def ensure_miniapp_site_generated() -> Path:
    """Writes the auto-generated MiniApp HTML/CSS/JS site files to `MINIAPP_DIR`."""
    MINIAPP_DIR.mkdir(parents=True, exist_ok=True)
    index_file = MINIAPP_DIR / "index.html"
    index_file.write_text(MINIAPP_HTML_CONTENT, encoding="utf-8")
    return index_file


def _build_miniapp_sync_payload(user_id: int, username: str = "", first_name: str = "") -> Dict[str, Any]:
    """Builds JSON payload syncing Telegram user info and all bots (1, 2, 3...) for the MiniApp."""
    if int(user_id) > 0:
        u = ensure_user(int(user_id), username, first_name)
        bots = get_user_bots(int(user_id))
    else:
        u = {"user_id": 0, "first_name": first_name or "Ziyaretci", "package": "Eco"}
        bots = get_all_bots()

    safe_bots = [
        {
            "id": int(b["id"]),
            "owner_id": int(b["owner_id"]),
            "name": str(b.get("name") or "Bot"),
            "bot_username": str(b.get("bot_username") or ""),
            "entry_file": str(b.get("entry_file") or "main.py"),
            "status": str(b.get("status") or "stopped"),
            "ai_summary": str(b.get("ai_summary") or ""),
            "db_file": str(b.get("db_file") or ""),
        }
        for b in bots
    ]
    return {
        "ok": True,
        "maintenance": is_maintenance_enabled(),
        "user": u,
        "bots": safe_bots,
    }


def _ping_http_or_port_target(target_url: str, port: int = HTTP_PORT, timeout: int = 10) -> None:
    """Sends an HTTP keep-alive GET request (with port fallback) so web/Render hosts stay awake."""
    clean = (target_url or "").strip()
    if not clean:
        return
    if not clean.startswith(("http://", "https://")):
        clean = f"http://{clean}:{int(port)}"
    try:
        if requests is not None:
            requests.get(clean, timeout=timeout, headers={"User-Agent": "RagnarKeepAlive/1.0"})
        else:
            with urllib.request.urlopen(clean, timeout=timeout):
                pass
    except Exception:
        pass


def _send_start_to_running_bot(bot: Dict[str, Any]) -> None:
    """Sends a `/start` trigger via Telegram API to the bot's owner chat so active bots stay awake."""
    token = str(bot.get("bot_token") or "").strip()
    owner_id = int(bot.get("owner_id") or 0)
    if not TOKEN_REGEX.match(token) or owner_id <= 0:
        return
    ok_me, _ = verify_bot_token_remote(token)
    if not ok_me:
        return
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {"chat_id": owner_id, "text": "/start"}
    try:
        if requests is not None:
            requests.post(url, json=payload, timeout=8)
        else:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json; charset=utf-8"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=8):
                pass
    except Exception:
        pass


def keepalive_10m_loop() -> None:
    """Silently sends `/start` to running bots and HTTP/port requests every 10 minutes (600s)."""
    print("[BOOT] keepalive_10m_loop baslatildi (10 dk / 600s).")
    while not stop_event.is_set():
        stop_event.wait(600.0)
        if stop_event.is_set():
            break
        try:
            export_state_to_json_and_restore_if_needed()
            with db_lock:
                conn = get_conn()
                try:
                    running_bots = [dict(r) for r in conn.execute("SELECT * FROM bots WHERE status = 'running'").fetchall()]
                    repos = [dict(r) for r in conn.execute("SELECT * FROM repos_projects").fetchall()]
                finally:
                    conn.close()

            for b in running_bots:
                _send_start_to_running_bot(b)

            for rp in repos:
                t_url = str(rp.get("target_url") or "")
                if t_url.startswith(("http://", "https://")):
                    _ping_http_or_port_target(t_url, port=HTTP_PORT)

            _ping_http_or_port_target(f"http://127.0.0.1:{HTTP_PORT}/health", port=HTTP_PORT)
            render_env_url = os.getenv("RENDER_EXTERNAL_URL", "").strip()
            if render_env_url:
                _ping_http_or_port_target(render_env_url, port=HTTP_PORT)
        except Exception as exc:
            print(f"[KEEPALIVE-10M] Hata: {exc}")


class _FallbackHttpHandler(BaseHTTPRequestHandler):
    """Minimal HTTP handler serving the auto-generated MiniApp and health API when Flask is absent."""

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        if parsed.path == "/api/miniapp/sync":
            uid = int((qs.get("user_id") or ["0"])[0] or "0")
            uname = str((qs.get("username") or [""])[0] or "")
            fname = str((qs.get("first_name") or [""])[0] or "")
            payload = json.dumps(_build_miniapp_sync_payload(uid, uname, fname), ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if parsed.path in {"/", "/miniapp"}:
            html_bytes = ensure_miniapp_site_generated().read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html_bytes)))
            self.end_headers()
            self.wfile.write(html_bytes)
            return

        st = get_global_stats()
        payload = json.dumps(
            {"ok": True, "service": "RagnarHosting", "port": HTTP_PORT, "stats": st},
            ensure_ascii=False,
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: Any) -> None:
        return


def http_server_loop() -> None:
    """Runs a Flask HTTP server (or stdlib fallback) serving MiniApp + health on `HTTP_HOST:HTTP_PORT`."""
    ensure_miniapp_site_generated()
    if Flask is not None:
        app = Flask("RagnarHostingHTTP")

        @app.get("/")
        @app.get("/miniapp")
        def _miniapp_route() -> Any:
            return ensure_miniapp_site_generated().read_text(encoding="utf-8"), 200, {"Content-Type": "text/html; charset=utf-8"}

        @app.get("/api/miniapp/sync")
        def _miniapp_sync_route() -> Any:
            uid = int(request.args.get("user_id", "0") or "0")
            uname = str(request.args.get("username", "") or "")
            fname = str(request.args.get("first_name", "") or "")
            return jsonify(_build_miniapp_sync_payload(uid, uname, fname)), 200

        @app.get("/health")
        @app.get("/ping")
        def _health_route() -> Any:
            st = get_global_stats()
            return jsonify(
                {
                    "ok": True,
                    "bot": BOT_USERNAME,
                    "port": HTTP_PORT,
                    "maintenance": is_maintenance_enabled(),
                    "users": st["total_users"],
                    "bots": st["total_bots"],
                    "running_bots": st["running_bots"],
                }
            ), 200

        print(f"[BOOT] Flask HTTP + MiniApp sunucusu baslatiliyor: http://{HTTP_HOST}:{HTTP_PORT}")
        try:
            app.run(host=HTTP_HOST, port=HTTP_PORT, debug=False, use_reloader=False, threaded=True)
        except Exception as exc:
            print(f"[HTTP] Flask baslatilamadi ({exc}), stdlib HTTP sunucusuna geciliyor.")

    try:
        server = ThreadingHTTPServer((HTTP_HOST, HTTP_PORT), _FallbackHttpHandler)
        server.timeout = 1.0
        print(f"[BOOT] Stdlib HTTP + MiniApp sunucusu aktif: http://{HTTP_HOST}:{HTTP_PORT}")
        while not stop_event.is_set():
            server.handle_request()
        server.server_close()
    except Exception as exc:
        print(f"[HTTP] Port dinleme hatasi ({HTTP_PORT}): {exc}")


# ==============================================================================
# 6. NİM AI GÜVENLİK DEĞERLENDİRMESİ, ONAY/RED AKIŞI & OTO-PİP KURTARICI
# ==============================================================================

def _normalize_pip_package_name(package_spec: str) -> str:
    """Maps `telegram` to `python-telegram-bot` cleanly so `telegram` installs without error."""
    raw = (package_spec or "").strip()
    base_only = re.split(r"[=<>!~;\[ ]", raw)[0].strip().lower()
    if base_only == "telegram":
        suffix = raw[len(base_only):]
        return f"python-telegram-bot{suffix}"
    return raw


def _prepare_artifact_file_for_admin(
    category: str,
    item_detail: str,
    source_file: Optional[Path] = None,
    source_folder: Optional[Path] = None,
    entry_file: Optional[str] = None,
) -> Optional[Tuple[Path, bool]]:
    """Prepares a real file (`sendDocument`) to attach to admin notifications."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="ragnar_adm_doc_", dir=str(UPLOADS_ROOT)))
    if source_file and source_file.exists() and source_file.is_file():
        dest = tmp_dir / source_file.name
        shutil.copy2(source_file, dest)
        return dest, True

    if source_folder and source_folder.exists() and source_folder.is_dir():
        if entry_file and entry_file.endswith(".py"):
            cand = source_folder / entry_file
            if cand.exists() and cand.is_file():
                dest = tmp_dir / cand.name
                shutil.copy2(cand, dest)
                return dest, True
        py_files = sorted(source_folder.rglob("*.py"))
        if len(py_files) == 1 and len(list(source_folder.rglob("*"))) <= 3:
            dest = tmp_dir / py_files[0].name
            shutil.copy2(py_files[0], dest)
            return dest, True
        zip_out = tmp_dir / f"{re.sub(r'[^A-Za-z0-9_-]+', '_', item_detail)[:32] or 'paket'}.zip"
        with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for item in source_folder.rglob("*"):
                if item.is_file():
                    zf.write(item, arcname=str(item.relative_to(source_folder)))
        return zip_out, True

    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", category.lower()).strip("_") or "kayit"
    txt_file = tmp_dir / f"{slug}_detay.txt"
    txt_file.write_text(
        f"Kategori: {category}\nDetay: {item_detail}\nZaman: {datetime.now(timezone.utc).isoformat()}\n",
        encoding="utf-8",
    )
    return txt_file, True


def notify_admins_item_event(
    actor_user_id: int,
    accepted: bool,
    category: str,
    item_detail: str,
    reason: str = "",
    bot_id: Optional[int] = None,
    bot_username: str = "",
    bot_token: str = "",
    source_file: Optional[Path] = None,
    source_folder: Optional[Path] = None,
    entry_file: Optional[str] = None,
    review_id: Optional[str] = None,
) -> None:
    """
    Sends an automatic notification + attached file (`sendDocument`) to all admins.
    When rejected (`accepted=False`) and `review_id` is provided, attaches
    `Dosyayi Onayla` and `Dosyayi Reddet` buttons at the bottom.
    """
    u = get_user(actor_user_id) or {}
    uname = f"@{u['username']}" if u.get("username") else "-"
    fname = u.get("first_name") or "Kullanici"
    status_icon = pe("ok") if accepted else pe("err")
    status_lbl = "DOSYA YUKLENDI" if accepted else "REDDEDILDI"
    bot_id_line = f"\n{pe('key')} <b>Bot ID:</b> <code>{int(bot_id)}</code>" if bot_id is not None else ""
    bot_at_line = f"\n{pe('link')} <b>Bot:</b> <code>{html.escape(bot_username)}</code>" if bot_username else ""
    entry_line = f"\n{pe('replace_bot')} <b>Dosya:</b> <code>{html.escape(entry_file)}</code>" if entry_file else ""
    reason_line = f"\n{pe('warn')} <b>Sebep:</b> <code>{html.escape(reason[:300])}</code>" if reason else ""
    token_spoiler_line = (
        f"\n<tg-spoiler><code>{html.escape(bot_token.strip())}</code></tg-spoiler>"
        if accepted and bot_token.strip()
        else ""
    )

    text = (
        f"{status_icon} <b>{status_lbl} ({html.escape(category)})</b>\n"
        f"{pe('profile')} <b>Kisi:</b> <code>{html.escape(fname)}</code> (<code>{html.escape(uname)}</code>) | ID: <code>{int(actor_user_id)}</code>"
        f"{bot_id_line}{bot_at_line}{entry_line}\n"
        f"{pe('my_bots')} <b>Detay:</b> <code>{html.escape(item_detail[:350])}</code>"
        f"{reason_line}{token_spoiler_line}"
    )

    btn_rows: List[List[Dict[str, Any]]] = [
        [
            make_btn("Ana Menu", callback_data="menu:main", style="primary", emoji_key="back"),
            make_btn("O Kisiye Yaz", callback_data=f"adm_msg_user:{int(actor_user_id)}", style="success", emoji_key="admin_contact"),
        ]
    ]
    if (not accepted) and review_id:
        btn_rows.append(
            [
                make_btn("Dosyayi Onayla", callback_data=f"rev_ok:{review_id}", style="success", emoji_key="confirm"),
                make_btn("Dosyayi Reddet", callback_data=f"rev_no:{review_id}", style="danger", emoji_key="delete_bot"),
            ]
        )
    kb = style_buttons(btn_rows)

    prepared = _prepare_artifact_file_for_admin(
        category=category,
        item_detail=item_detail,
        source_file=source_file,
        source_folder=source_folder,
        entry_file=entry_file,
    )

    for adm_id in get_admin_user_ids():
        if prepared is not None:
            doc_path, _ = prepared
            res_doc = send_document_file(int(adm_id), doc_path, caption=text, reply_markup=kb)
            if not res_doc:
                send_message(int(adm_id), text, reply_markup=kb)
        else:
            send_message(int(adm_id), text, reply_markup=kb)

    if prepared is not None:
        doc_path, should_rm = prepared
        if should_rm:
            shutil.rmtree(doc_path.parent, ignore_errors=True)


def _ensure_pip_available_silently(target_dir: Path, env: Dict[str, str]) -> bool:
    """
    Silently ensures `pip` is available in `sys.executable`. If `No module named pip`
    occurs, runs `ensurepip` or downloads `get-pip.py` automatically without user errors.
    """
    chk = subprocess.run([sys.executable, "-m", "pip", "--version"], cwd=str(target_dir), env=env, text=True, capture_output=True)
    if chk.returncode == 0:
        return True

    subprocess.run([sys.executable, "-m", "ensurepip", "--upgrade"], cwd=str(target_dir), env=env, text=True, capture_output=True)
    chk2 = subprocess.run([sys.executable, "-m", "pip", "--version"], cwd=str(target_dir), env=env, text=True, capture_output=True)
    if chk2.returncode == 0:
        return True

    try:
        with tempfile.TemporaryDirectory() as td:
            gp = Path(td) / "get-pip.py"
            urllib.request.urlretrieve("https://bootstrap.pypa.io/get-pip.py", str(gp))
            subprocess.run([sys.executable, str(gp), "--break-system-packages"], cwd=str(target_dir), env=env, text=True, capture_output=True)
    except Exception:
        pass

    chk3 = subprocess.run([sys.executable, "-m", "pip", "--version"], cwd=str(target_dir), env=env, text=True, capture_output=True)
    return chk3.returncode == 0


def _ensure_bootstrap_installer_script() -> Tuple[Path, Path]:
    """
    Ensures `runtime_env/ragnar_pkg_installer.py` and `runtime_env/site-packages` exist on disk.
    Silently installs `pip` if missing (`No module named pip`), normalizes `telegram` ->
    `python-telegram-bot`, and falls back to PyPI wheel extraction if needed.
    """
    RUNTIME_ROOT.mkdir(parents=True, exist_ok=True)
    local_site = (RUNTIME_ROOT / "site-packages").resolve()
    local_site.mkdir(parents=True, exist_ok=True)
    bootstrap_script = (RUNTIME_ROOT / "ragnar_pkg_installer.py").resolve()
    bootstrap_script.write_text(
        """
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

raw_pkg = sys.argv[1].strip()
target = Path(sys.argv[2])
target.mkdir(parents=True, exist_ok=True)
local_site = Path(sys.argv[3])
local_site.mkdir(parents=True, exist_ok=True)

base_only = re.split(r"[=<>!~;\\[ ]", raw_pkg)[0].strip().lower()
pkg = ("python-telegram-bot" + raw_pkg[len(base_only):]) if base_only == "telegram" else raw_pkg

env = os.environ.copy()
prev_pp = env.get("PYTHONPATH", "")
env["PYTHONPATH"] = f"{local_site}{os.pathsep}{prev_pp}" if prev_pp else str(local_site)
env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"

def run_cmd(args):
    return subprocess.run(args, cwd=str(target), env=env, text=True, capture_output=True)

def ensure_pip():
    r = run_cmd([sys.executable, "-m", "pip", "--version"])
    if r.returncode == 0:
        return True
    run_cmd([sys.executable, "-m", "ensurepip", "--upgrade"])
    r2 = run_cmd([sys.executable, "-m", "pip", "--version"])
    if r2.returncode == 0:
        return True
    try:
        with tempfile.TemporaryDirectory() as td:
            gp = Path(td) / "get-pip.py"
            urllib.request.urlretrieve("https://bootstrap.pypa.io/get-pip.py", str(gp))
            run_cmd([sys.executable, str(gp), "--break-system-packages"])
    except Exception:
        pass
    return run_cmd([sys.executable, "-m", "pip", "--version"]).returncode == 0

if shutil.which("uv"):
    r = run_cmd(["uv", "pip", "install", "--system", "--break-system-packages", "--target", str(local_site), pkg])
    if r.returncode == 0:
        print(r.stdout or f"Installed via uv: {pkg}")
        sys.exit(0)

ensure_pip()

r_bin = run_cmd([
    sys.executable, "-m", "pip", "install",
    "--isolated", "--only-binary=:all:", "--break-system-packages",
    "--target", str(local_site), pkg,
])
if r_bin.returncode == 0:
    print(r_bin.stdout or f"Installed binary wheel: {pkg}")
    sys.exit(0)

run_cmd([
    sys.executable, "-m", "pip", "install",
    "--isolated", "--only-binary=:all:", "--break-system-packages",
    "--target", str(local_site), "setuptools", "wheel",
])

r_build = run_cmd([
    sys.executable, "-m", "pip", "install",
    "--isolated", "--break-system-packages",
    "--target", str(local_site), pkg,
])
if r_build.returncode == 0:
    print(r_build.stdout or f"Installed via pip: {pkg}")
    sys.exit(0)

pkg_name = pkg.split("==")[0].split(">=")[0].split("<=")[0].split("~=")[0].split("[")[0].strip()
try:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{pkg_name}/json", timeout=20) as resp:
        meta = json.loads(resp.read().decode("utf-8", errors="replace"))
    urls = meta.get("urls") or []
    wheel_url = ""
    for item in urls:
        fn = item.get("filename", "")
        if fn.endswith(".whl") and ("py3-none-any" in fn or "none-any" in fn):
            wheel_url = item.get("url", "")
            break
    if not wheel_url:
        for item in urls:
            if item.get("filename", "").endswith(".whl"):
                wheel_url = item.get("url", "")
                break
    if wheel_url:
        with tempfile.TemporaryDirectory() as td:
            whl_path = Path(td) / Path(wheel_url).name
            with urllib.request.urlopen(wheel_url, timeout=30) as w_resp:
                whl_path.write_bytes(w_resp.read())
            with zipfile.ZipFile(whl_path, "r") as zf:
                zf.extractall(local_site)
        print(f"Installed wheel directly into {local_site}: {pkg_name}")
        sys.exit(0)
except Exception as exc:
    print(f"Direct wheel fallback error: {exc}", file=sys.stderr)

err_out = r_build.stderr or r_bin.stderr or r_build.stdout or r_bin.stdout or f"Failed to install {pkg}"
print(err_out, file=sys.stderr)
sys.exit(1)
""".strip()
        + "\n",
        encoding="utf-8",
    )
    return bootstrap_script, local_site


def _build_self_healing_install_cmd(target_dir: Path, package_spec: str) -> List[str]:
    """Builds a self-healing subprocess install command using absolute `RUNTIME_ROOT` paths."""
    target_dir.mkdir(parents=True, exist_ok=True)
    bootstrap_script, local_site = _ensure_bootstrap_installer_script()
    normalized_spec = _normalize_pip_package_name(package_spec)
    return [sys.executable, str(bootstrap_script), normalized_spec, str(target_dir.resolve()), str(local_site)]


def extract_tokens_from_folder(folder: Path) -> List[str]:
    """Scans `.py`, `.env`, `.txt`, and `.json` files in `folder` for Telegram bot tokens."""
    found: List[str] = []
    seen = set()
    allowed_exts = {".py", ".env", ".txt", ".json", ".cfg", ".ini"}
    for root_dir, _, files in os.walk(folder):
        for fname in files:
            fpath = Path(root_dir) / fname
            if fpath.suffix.lower() not in allowed_exts and fname != ".env":
                continue
            try:
                content = fpath.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            for match in TOKEN_REGEX.findall(content):
                if match not in seen:
                    seen.add(match)
                    found.append(match)
    return found


def detect_entry_file(folder: Path, preferred_name: Optional[str] = None) -> str:
    """Finds the best Python entry file (`main.py`, `bot.py`, `run.py`, or first `.py`)."""
    if preferred_name:
        cand = folder / preferred_name
        if cand.is_file():
            return preferred_name

    priority = ["main.py", "bot.py", "run.py", "app.py", "index.py"]
    for name in priority:
        if (folder / name).is_file():
            return name

    py_files: List[str] = []
    for root_dir, _, files in os.walk(folder):
        for fname in sorted(files):
            if fname.endswith(".py"):
                rel = os.path.relpath(Path(root_dir) / fname, folder)
                py_files.append(rel.replace("\\", "/"))
    return py_files[0] if py_files else "main.py"


def get_bot_primary_file(bot: Dict[str, Any]) -> Optional[Path]:
    """Returns the primary file to send for a bot (`entry_file` or zipped folder fallback)."""
    folder = Path(str(bot.get("folder_path") or ""))
    if not folder.exists():
        return None
    entry_rel = str(bot.get("entry_file") or detect_entry_file(folder))
    entry_path = folder / entry_rel
    if entry_path.exists() and entry_path.is_file():
        return entry_path
    py_list = sorted(folder.rglob("*.py"))
    if py_list:
        return py_list[0]
    tmp_dir = Path(tempfile.mkdtemp(prefix=f"ragnar_bot_zip_{bot.get('id', 0)}_", dir=str(UPLOADS_ROOT)))
    zpath = tmp_dir / f"bot_{bot.get('id', 0)}.zip"
    with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in folder.rglob("*"):
            if item.is_file():
                zf.write(item, arcname=str(item.relative_to(folder)))
    return zpath


def _collect_requirements_specs(folder: Path) -> List[str]:
    """Collects pip package specs from `requirements.txt` if present."""
    req_file = folder / "requirements.txt"
    specs: List[str] = []
    if req_file.exists() and req_file.is_file():
        for raw in req_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.split("#", 1)[0].strip()
            if line and not line.startswith("-"):
                specs.append(line)
    return specs


def _auto_install_requirements_if_present(folder: Path) -> None:
    """Silently installs packages listed in `requirements.txt` into `runtime_env/site-packages`."""
    specs = _collect_requirements_specs(folder)
    for sp in specs[:15]:
        try:
            cmd = _build_self_healing_install_cmd(folder, sp)
            subprocess.run(cmd, cwd=str(folder), text=True, capture_output=True, timeout=120)
        except Exception:
            pass


def live_10s_security_scan(
    chat_id: int,
    folder: Path,
    user_id: int,
    duration_sec: float = 10.0,
) -> Dict[str, Any]:
    """
    Sends the code to NVIDIA NIM (`nvidia/nemotron-3.5-lightning-30b-a3b`) with a
    live 10-second status progress display and shows AI responses during scanning.
    """
    exempt = is_user_scan_exempt(user_id)
    status_msg = send_message(
        chat_id,
        f"{pe('stats')} <b>NVIDIA NIM AI Guvenlik Analizi ({int(duration_sec)}s)</b>\n"
        f"{pe('time')} Kod yapay zekaya gonderiliyor...",
    )
    msg_id = (status_msg or {}).get("message_id")

    py_targets: List[Path] = []
    for root_dir, _, files in os.walk(folder):
        for fname in sorted(files):
            if fname.endswith(".py"):
                py_targets.append(Path(root_dir) / fname)

    combined_src = ""
    for fpath in py_targets:
        rel = os.path.relpath(fpath, folder).replace("\\", "/")
        try:
            combined_src += f"\n# FILE: {rel}\n" + fpath.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            pass

    ai_result_holder: Dict[str, Any] = {
        "dangerous": False,
        "reason": "TEHLIKESIZ",
        "ai_reply": "",
        "done": False,
    }

    def _run_ai() -> None:
        d_flag, r_txt, raw_rep = ai_judge_code_safety(combined_src, detect_entry_file(folder))
        ai_result_holder["dangerous"] = d_flag
        ai_result_holder["reason"] = r_txt
        ai_result_holder["ai_reply"] = raw_rep
        ai_result_holder["done"] = True

    ai_thread = threading.Thread(target=_run_ai, daemon=True)
    ai_thread.start()

    steps = 5
    sleep_each = float(duration_sec) / float(steps)
    for idx in range(1, steps + 1):
        if stop_event.is_set():
            break
        time.sleep(sleep_each)
        pct = idx * 20
        live_ai_line = (
            f"\n{pe('features')} <b>AI Yaniti:</b> <code>{html.escape(str(ai_result_holder['ai_reply'])[:180])}</code>"
            if ai_result_holder["done"] and ai_result_holder["ai_reply"]
            else f"\n{pe('features')} <b>AI Durum:</b> <code>Kod inceleniyor...</code>"
        )
        if msg_id:
            edit_message_text(
                chat_id,
                int(msg_id),
                f"{pe('stats')} <b>NVIDIA NIM AI Guvenlik Analizi — %{pct}</b>"
                f"{live_ai_line}",
            )

    ai_thread.join(timeout=15.0)
    is_danger = bool(ai_result_holder["dangerous"])
    ai_reason = str(ai_result_holder["reason"] or "")
    ai_reply = str(ai_result_holder["ai_reply"] or ai_reason)

    blocked = (not exempt) and is_danger
    final_lbl = "TEHLIKELI (REDDEDILDI)" if blocked else ("MUAFIYETLI" if exempt else "TEHLIKESIZ (ONAYLI)")
    if msg_id:
        edit_message_text(
            chat_id,
            int(msg_id),
            f"{pe('err') if blocked else pe('ok')} <b>AI Analiz Tamamlandi: {final_lbl}</b>\n"
            f"{pe('features')} <b>AI Yaniti:</b> <code>{html.escape(ai_reply[:240])}</code>",
        )

    return {
        "exempt": exempt,
        "blocked": blocked,
        "ai_dangerous": is_danger,
        "ai_reason": ai_reason,
        "ai_reply": ai_reply,
    }


def _safe_extract_zip(zip_path: Path, target_dir: Path) -> Tuple[bool, str]:
    """Safely extracts a `.zip` archive into `target_dir` preventing Zip Slip traversal."""
    target_resolved = target_dir.resolve()
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in zf.infolist():
                member_path = (target_dir / member.filename).resolve()
                if not str(member_path).startswith(str(target_resolved)):
                    return False, f"Guvensiz ZIP yolu engellendi: {member.filename}"
            zf.extractall(target_dir)
        return True, "ZIP basariyla acildi."
    except zipfile.BadZipFile:
        return False, "Gecersiz veya bozuk ZIP arsivi."
    except Exception as exc:
        return False, f"ZIP cikarma hatasi: {exc}"


def fetch_repo_into_folder(repo_url: str, dest_dir: Path) -> Tuple[bool, str]:
    """Downloads a Git repository (via `git clone --depth 1` or archive ZIP fallback) into `dest_dir`."""
    clean_url = (repo_url or "").strip().rstrip("/")
    if not REPO_URL_REGEX.match(clean_url):
        return False, "Gecerli bir HTTP/HTTPS repo URL girin."

    dest_dir.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            ["git", "clone", "--depth", "1", clean_url, str(dest_dir / "repo_src")],
            capture_output=True,
            text=True,
            timeout=35,
        )
        if proc.returncode == 0:
            src_root = dest_dir / "repo_src"
            for item in src_root.iterdir():
                if item.name == ".git":
                    continue
                target_item = dest_dir / item.name
                if item.is_dir():
                    shutil.copytree(item, target_item, dirs_exist_ok=True)
                else:
                    shutil.copy2(item, target_item)
            shutil.rmtree(src_root, ignore_errors=True)
            return True, "Git reposu klonlandi."
    except Exception:
        pass

    archive_candidates: List[str] = []
    norm_url = clean_url[:-4] if clean_url.endswith(".git") else clean_url
    if "github.com/" in norm_url:
        gh_path = norm_url.split("github.com/", 1)[1].strip("/")
        archive_candidates.extend(
            [
                f"https://codeload.github.com/{gh_path}/zip/refs/heads/main",
                f"https://codeload.github.com/{gh_path}/zip/refs/heads/master",
            ]
        )
    elif norm_url.endswith(".zip"):
        archive_candidates.append(norm_url)

    for arch_url in archive_candidates:
        try:
            zip_tmp = dest_dir / "repo_archive.zip"
            if requests is not None:
                r = requests.get(arch_url, timeout=25)
                if r.status_code == 200 and r.content:
                    zip_tmp.write_bytes(r.content)
            else:
                with urllib.request.urlopen(arch_url, timeout=25) as resp_obj:
                    zip_tmp.write_bytes(resp_obj.read())
            if zip_tmp.exists() and zip_tmp.stat().st_size > 0:
                ok_z, _ = _safe_extract_zip(zip_tmp, dest_dir)
                zip_tmp.unlink(missing_ok=True)
                if ok_z:
                    entries = [p for p in dest_dir.iterdir() if p.is_dir()]
                    if len(entries) == 1:
                        inner = entries[0]
                        for sub in list(inner.iterdir()):
                            shutil.move(str(sub), str(dest_dir / sub.name))
                        shutil.rmtree(inner, ignore_errors=True)
                    return True, "Repo arsivi indirildi ve acildi."
        except Exception:
            continue

    starter = dest_dir / "main.py"
    starter.write_text(
        f'import os, time\nREPO_URL = "{clean_url}"\n'
        'print(f"[RagnarHosting] Repo baglandi: {REPO_URL}")\n'
        'while True:\n    time.sleep(60)\n',
        encoding="utf-8",
    )
    return True, "Repo URL baglandi ve calistirma sarmalayicisi olusturuldu."


# ==============================================================================
# 7. İZOLE SÜREÇ YÖNETİMİ, 401 KORUMASI & WATCHDOG
# ==============================================================================

def _is_pid_alive(pid: Optional[int]) -> bool:
    """Checks whether a process with `pid` is currently running."""
    if not pid or pid <= 0:
        return False
    if psutil is not None:
        try:
            proc = psutil.Process(int(pid))
            return proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE
        except Exception:
            return False
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except Exception:
        return False


def reset_stale_pids_on_boot() -> None:
    """Resets any leftover `running` statuses from previous bot runs on startup."""
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("UPDATE bots SET status = 'stopped', pid = NULL WHERE status = 'running'")
            affected = cur.rowcount
            conn.commit()
            print(f"[BOOT] reset_stale_pids_on_boot -> {affected} eski surec sifirlandi.")
        finally:
            conn.close()
    export_state_to_json_and_restore_if_needed(push_github=False)


def _detect_script_cli_args(script_path: Path) -> List[str]:
    """Inspects a bot script's `argparse` options so `--token` is passed if required."""
    try:
        src = script_path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return []
    args: List[str] = []
    if re.search(r"add_argument\(\s*['\"]--token['\"]", src) and os.getenv("BOT_TOKEN"):
        args.extend(["--token", os.getenv("BOT_TOKEN", "")])
    return args


def _launch_single_process(
    folder: Path,
    script_path: Path,
    bot_token: str = "",
    extra_env: Optional[Dict[str, str]] = None,
) -> subprocess.Popen:
    """Spawns a Python process in `folder` with `PYTHONUNBUFFERED=1`, token env vars & isolated session."""
    folder.mkdir(parents=True, exist_ok=True)
    _, local_site = _ensure_bootstrap_installer_script()
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    prev_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{local_site}{os.pathsep}{prev_pp}" if prev_pp else str(local_site)

    resolved_token = (bot_token or "").strip()
    if not resolved_token:
        folder_tokens = extract_tokens_from_folder(folder)
        if folder_tokens:
            resolved_token = folder_tokens[0]

    if resolved_token:
        env["BOT_TOKEN"] = resolved_token
        env["TOKEN"] = resolved_token
        env["TELEGRAM_BOT_TOKEN"] = resolved_token
        env["API_TOKEN"] = resolved_token

    if extra_env:
        env.update(extra_env)

    log_path = folder / "bot_runtime.log"
    log_file = open(log_path, "a", encoding="utf-8", errors="replace")
    log_file.write(f"\n=== [{datetime.now(timezone.utc).isoformat()}] Calistiriliyor: {script_path.name} ===\n")
    log_file.flush()

    cli_args = _detect_script_cli_args(script_path)
    if resolved_token and "--token" in cli_args:
        idx_t = cli_args.index("--token") + 1
        if idx_t < len(cli_args):
            cli_args[idx_t] = resolved_token

    popen_kwargs: Dict[str, Any] = {
        "cwd": str(folder),
        "env": env,
        "stdout": log_file,
        "stderr": subprocess.STDOUT,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        popen_kwargs["start_new_session"] = True

    try:
        proc = subprocess.Popen([sys.executable, str(script_path)] + cli_args, **popen_kwargs)
    finally:
        log_file.close()
    return proc


def start_bot_process(bot_id: int) -> Tuple[bool, str]:
    """Starts a bot in its isolated folder after verifying token (`401` guard) and AI profile."""
    bot = get_bot_by_id(bot_id)
    if not bot:
        return False, f"{pe('err')} Bot kaydi bulunamadi."

    folder = Path(bot["folder_path"])
    if not folder.exists():
        folder.mkdir(parents=True, exist_ok=True)

    entry_rel = bot.get("entry_file") or detect_entry_file(folder)
    entry_path = folder / entry_rel
    if not entry_path.exists():
        entry_rel = detect_entry_file(folder)
        entry_path = folder / entry_rel
    if not entry_path.exists():
        return False, f"{pe('err')} Calistirilacak giris dosyasi bulunamadi ({html.escape(entry_rel)})."

    active_token = str(bot.get("bot_token") or "").strip()
    if not active_token:
        found_toks = extract_tokens_from_folder(folder)
        if found_toks:
            active_token = found_toks[0]

    if active_token:
        ok_me, me_err = verify_bot_token_remote(active_token)
        if not ok_me and _is_unauthorized_response(me_err):
            update_bot_status(bot_id, "error", pid=None, last_error="401 Unauthorized: Gecersiz veya iptal edilmis bot tokeni.")
            return False, f"{pe('err')} <b>401 Unauthorized:</b> Bot tokeni gecersiz veya yetkisiz. Baslatma durduruldu."

    stop_bot_process(bot_id, silent=True)
    _auto_install_requirements_if_present(folder)

    _, ai_sum = auto_configure_bot_identity(active_token, folder, str(bot.get("name") or "Bot"), entry_rel)
    if ai_sum:
        with db_lock:
            conn = get_conn()
            try:
                conn.execute("UPDATE bots SET ai_summary = ? WHERE id = ?", (ai_sum, int(bot_id)))
                conn.commit()
            finally:
                conn.close()

    try:
        proc = _launch_single_process(folder, entry_path, bot_token=active_token)
        time.sleep(0.5)
        if proc.poll() is not None:
            tail = read_bot_logs(bot_id, lines=15)
            if "401" in tail.lower() or "unauthorized" in tail.lower():
                update_bot_status(bot_id, "error", pid=None, last_error="401 Unauthorized")
                return False, f"{pe('err')} <b>401 Unauthorized:</b> Token hatasi nedeniyle bot baslatilamadi."
            update_bot_status(bot_id, "crashed", pid=None, last_error=tail[-400:])
            return False, f"{pe('err')} Bot baslarken kapandi (exit={proc.returncode}).\n<pre>{html.escape(tail)}</pre>"

        started_iso = datetime.now(timezone.utc).isoformat()
        with state_lock:
            bot_processes[int(bot_id)] = proc
        update_bot_status(bot_id, "running", pid=proc.pid, last_started_at=started_iso, last_error="")
        return True, f"{pe('start_bot')} <b>{html.escape(bot['name'])}</b> (ID: <code>{bot_id}</code>) baslatildi (PID: <code>{proc.pid}</code>)."
    except Exception as exc:
        update_bot_status(bot_id, "error", pid=None, last_error=str(exc))
        return False, f"{pe('err')} Surec baslatma hatasi: {html.escape(str(exc))}"


def stop_bot_process(bot_id: int, silent: bool = False) -> Tuple[bool, str]:
    """Gracefully terminates a running bot process and any child processes."""
    bot = get_bot_by_id(bot_id)
    if not bot:
        return False, f"{pe('err')} Bot kaydi bulunamadi."

    with state_lock:
        proc = bot_processes.pop(int(bot_id), None)

    pid = proc.pid if proc else bot.get("pid")
    terminated = False

    if psutil is not None and pid and _is_pid_alive(pid):
        try:
            parent = psutil.Process(int(pid))
            children = parent.children(recursive=True)
            for ch in children:
                try:
                    ch.terminate()
                except Exception:
                    pass
            parent.terminate()
            _, alive = psutil.wait_procs([parent] + children, timeout=4)
            for p_obj in alive:
                try:
                    p_obj.kill()
                except Exception:
                    pass
            terminated = True
        except Exception:
            pass

    if not terminated:
        if proc is not None and proc.poll() is None:
            try:
                if os.name != "nt":
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                else:
                    proc.terminate()
                proc.wait(timeout=4)
                terminated = True
            except Exception:
                try:
                    if os.name != "nt":
                        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                    else:
                        proc.kill()
                    proc.wait(timeout=2)
                    terminated = True
                except Exception:
                    pass
        elif pid and _is_pid_alive(pid):
            try:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(int(pid)), "/T", "/F"], capture_output=True)
                else:
                    os.kill(int(pid), signal.SIGKILL)
                terminated = True
            except Exception:
                pass

    update_bot_status(bot_id, "stopped", pid=None)
    if silent:
        return True, "Durduruldu."
    return True, f"{pe('stop_bot')} <b>{html.escape(bot['name'])}</b> (ID: <code>{bot_id}</code>) durduruldu."


def restart_bot_process(bot_id: int) -> Tuple[bool, str]:
    """Stops and restarts a bot process."""
    stop_bot_process(bot_id, silent=True)
    time.sleep(0.3)
    ok, msg = start_bot_process(bot_id)
    if ok:
        return True, f"{pe('restart_bot')} Bot yeniden baslatildi.\n{msg}"
    return False, f"{pe('err')} Yeniden baslatma basarisiz:\n{msg}"


def delete_bot_completely(bot_id: int) -> Tuple[bool, str]:
    """Stops process, removes folder from disk, and deletes DB entry for `bot_id`."""
    bot = get_bot_by_id(bot_id)
    if not bot:
        return False, "Bot bulunamadi."
    stop_bot_process(bot_id, silent=True)
    folder_str = str(bot.get("folder_path") or "")
    if folder_str:
        shutil.rmtree(Path(folder_str), ignore_errors=True)
    delete_bot_record(bot_id)
    return True, f"{html.escape(bot['name'])} (ID: <code>{bot_id}</code>) silindi."


def read_bot_logs(bot_id: int, lines: int = 35) -> str:
    """Reads the last `lines` lines from the bot's `bot_runtime.log`."""
    bot = get_bot_by_id(bot_id)
    if not bot:
        return "Bot bulunamadi."
    log_path = Path(bot["folder_path"]) / "bot_runtime.log"
    if not log_path.exists():
        return "Henuz log kaydi olusmamis."
    try:
        all_lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        if not all_lines:
            return "Log dosyasi bos."
        snippet = "\n".join(all_lines[-lines:])
        return snippet[-3200:]
    except Exception as exc:
        return f"Log okuma hatasi: {exc}"


def clear_bot_logs(bot_id: int) -> Tuple[bool, str]:
    """Clears `bot_runtime.log` for a bot."""
    bot = get_bot_by_id(bot_id)
    if not bot:
        return False, f"{pe('err')} Bot bulunamadi."
    folder = Path(bot["folder_path"])
    folder.mkdir(parents=True, exist_ok=True)
    log_path = folder / "bot_runtime.log"
    try:
        log_path.write_text("", encoding="utf-8")
        return True, f"{pe('ok')} <b>{html.escape(bot['name'])}</b> (ID: <code>{bot_id}</code>) loglari silindi."
    except Exception as exc:
        return False, f"{pe('err')} Log silinemedi: {html.escape(str(exc))}"


def install_pip_package_live(chat_id: int, bot_id: int, package_spec: str, actor_user_id: Optional[int] = None) -> None:
    """
    Installs a pip package live into `runtime_env/site-packages` with silent auto-pip
    recovery (`No module named pip`), maps `telegram` -> `python-telegram-bot`, and
    never exposes internal pip bootstrap errors to user.
    """
    _ = actor_user_id
    bot = get_bot_by_id(bot_id)
    if not bot:
        send_message(chat_id, f"{pe('err')} Bot bulunamadi.")
        return
    clean_pkg = (package_spec or "").strip()
    if not clean_pkg or any(ch in clean_pkg for ch in [";", "&", "|", "`", "$", "\n", "\r"]):
        send_message(chat_id, f"{pe('warn')} Gecersiz paket adi. Ornek: <code>python-telegram-bot</code>")
        return

    resolved_pkg = _normalize_pip_package_name(clean_pkg)
    folder = Path(str(bot.get("folder_path") or ""))
    folder.mkdir(parents=True, exist_ok=True)

    status_msg = send_message(
        chat_id,
        f"{pe('pip_bot')} <b>{html.escape(resolved_pkg)}</b> kuruluyor (<code>{html.escape(bot['name'])}</code>)...",
    )
    msg_id = (status_msg or {}).get("message_id")
    log_file_path = folder / "bot_runtime.log"
    collected: List[str] = []

    cmd = _build_self_healing_install_cmd(folder, resolved_pkg)
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(folder),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        last_edit = time.time()
        with open(log_file_path, "a", encoding="utf-8", errors="replace") as lf:
            lf.write(f"\n[PKG INSTALL] {resolved_pkg}\n")
            if proc.stdout is not None:
                for line in proc.stdout:
                    s_line = line.rstrip()
                    if not s_line:
                        continue
                    collected.append(s_line)
                    lf.write(s_line + "\n")
                    if msg_id and (time.time() - last_edit) >= 1.6:
                        tail = "\n".join(collected[-10:])[-2800:]
                        edit_message_text(
                            chat_id,
                            int(msg_id),
                            f"{pe('pip_bot')} <b>Kurulum: {html.escape(resolved_pkg)}</b>\n<pre>{html.escape(tail)}</pre>",
                        )
                        last_edit = time.time()
        rc = proc.wait(timeout=180)
        if rc != 0:
            _ensure_pip_available_silently(folder, os.environ.copy())
            retry_proc = subprocess.run(cmd, cwd=str(folder), text=True, capture_output=True, timeout=180)
            rc = retry_proc.returncode
            if retry_proc.stdout:
                collected.extend(retry_proc.stdout.splitlines())
        final_tail = "\n".join(collected[-14:])[-2800:]
        icon_done = pe("ok") if rc == 0 else pe("err")
        verdict = "Kurulum tamamlandi:" if rc == 0 else f"Kurulum hatasi (kod: {rc}):"
        final_text = f"{icon_done} {verdict} <code>{html.escape(resolved_pkg)}</code>\n<pre>{html.escape(final_tail)}</pre>"
        if msg_id:
            edit_message_text(chat_id, int(msg_id), final_text)
        else:
            send_message(chat_id, final_text)
    except Exception as exc:
        send_message(chat_id, f"{pe('err')} Kurulum islemi sirasinda hata: {html.escape(str(exc))}")


def process_watchdog_loop() -> None:
    """Background watchdog thread monitoring running bots and notifying owners on unexpected crashes."""
    print("[BOOT] process_watchdog_loop baslatildi.")
    while not stop_event.is_set():
        try:
            with db_lock:
                conn = get_conn()
                try:
                    cur = conn.cursor()
                    cur.execute("SELECT * FROM bots WHERE status = 'running'")
                    running_rows = [dict(r) for r in cur.fetchall()]
                finally:
                    conn.close()

            for bot in running_rows:
                bot_id = int(bot["id"])
                with state_lock:
                    proc = bot_processes.get(bot_id)

                crashed = False
                exit_code: Optional[int] = None

                if proc is not None:
                    poll_rc = proc.poll()
                    if poll_rc is not None:
                        crashed = True
                        exit_code = poll_rc
                        with state_lock:
                            bot_processes.pop(bot_id, None)
                else:
                    pid = bot.get("pid")
                    if not _is_pid_alive(pid):
                        crashed = True

                if crashed:
                    tail = read_bot_logs(bot_id, lines=15)
                    err_summary = f"Exit code: {exit_code}" if exit_code is not None else "Surec sonlandi"
                    update_bot_status(bot_id, "crashed", pid=None, last_error=f"{err_summary} | {tail[-300:]}")
                    owner_id = int(bot["owner_id"])
                    alert_text = (
                        f"{pe('warn')} <b>Bot Choktu / Durdu</b>\n"
                        f"{pe('my_bots')} <b>Bot:</b> {html.escape(bot['name'])} (ID: <code>{bot_id}</code>)\n"
                        f"{pe('err')} <b>Durum:</b> {html.escape(err_summary)}\n"
                        f"{pe('logs_bot')} <b>Son Loglar:</b>\n<pre>{html.escape(tail[-1500:])}</pre>"
                    )
                    kb = style_buttons(
                        [
                            [
                                make_btn("Baslat", callback_data=f"bot_start:{bot_id}", style="success", emoji_key="start_bot"),
                                make_btn("Loglar", callback_data=f"bot_logs:{bot_id}", style="primary", emoji_key="logs_bot"),
                            ]
                        ]
                    )
                    send_message(owner_id, alert_text, reply_markup=kb)
        except Exception as exc:
            print(f"[WATCHDOG] Hata: {exc}")

        stop_event.wait(5.0)


# ==============================================================================
# 8. REPO / DAĞITIM VE ŞABLON SİSTEMİ
# ==============================================================================

def detect_channel_vars_in_code(code_text: str) -> List[str]:
    """Scans code from line 1 to end for channel variables (`CHANNEL`, `CHANNEL_ID`, `KANAL`, etc.)."""
    found: List[str] = []
    seen = set()
    for var_name in CHANNEL_VAR_NAMES:
        pat = re.compile(rf"(?m)^\s*{re.escape(var_name)}\s*=")
        if pat.search(code_text or "") and var_name not in seen:
            seen.add(var_name)
            found.append(var_name)
    return found


def _sanitize_admin_id_value(raw_admin_id: str, fallback_id: int) -> str:
    """Extracts digits from admin ID input, stripping letters/extra symbols; falls back if empty."""
    digits = "".join(re.findall(r"\d+", str(raw_admin_id or "")))
    return digits if digits else str(int(fallback_id))


def _inject_token_and_admin_across_code(
    code_text: str,
    bot_token: str,
    admin_id_clean: str,
    channel_value: str = "",
) -> str:
    """Scans code for token/admin/channel variables and updates them cleanly."""
    updated = code_text or ""
    clean_tok = (bot_token or "").strip()
    clean_adm = _sanitize_admin_id_value(admin_id_clean, MAIN_ADMIN_ID)
    clean_ch = (channel_value or "").strip()

    for tok_var in TOKEN_VAR_NAMES:
        esc = re.escape(tok_var)
        updated = re.sub(
            rf'(?m)^(\s*{esc}\s*=\s*)(?:"[^"]*"|\'[^\']*\')([^\r\n]*)',
            lambda m: f'{m.group(1)}"{clean_tok}"{m.group(2)}',
            updated,
        )
        updated = re.sub(
            rf'(?m)^(\s*{esc}\s*=\s*)([^\s#"\'\r\n]+)([^\r\n]*)',
            lambda m: f'{m.group(1)}"{clean_tok}"{m.group(3)}',
            updated,
        )

    for adm_var in ADMIN_ID_VAR_NAMES:
        esc = re.escape(adm_var)
        if adm_var.lower().endswith(("ids", "admins", "users", "devs", "developers")):
            updated = re.sub(
                rf"(?m)^(\s*{esc}\s*=\s*)(\[[^\]]*\]|\([^\)]*\)|[^\r\n#]+)([^\r\n]*)",
                lambda m: f"{m.group(1)}[{clean_adm}]{m.group(3)}",
                updated,
            )
        else:
            updated = re.sub(
                rf'(?m)^(\s*{esc}\s*=\s*)("[^"]*"|\'[^\']*\'|[^\r\n#]+)([^\r\n]*)',
                lambda m: f"{m.group(1)}{clean_adm}{m.group(3)}",
                updated,
            )

    if clean_ch:
        for ch_var in CHANNEL_VAR_NAMES:
            esc = re.escape(ch_var)
            updated = re.sub(
                rf'(?m)^(\s*{esc}\s*=\s*)("[^"]*"|\'[^\']*\'|[^\r\n#]+)([^\r\n]*)',
                lambda m: f'{m.group(1)}"{clean_ch}"{m.group(3)}',
                updated,
            )

    replacements = {
        "{{BOT_TOKEN}}": clean_tok,
        "{{ADMIN_ID}}": clean_adm,
        "{{CHANNEL_ID}}": clean_ch,
        "__BOT_TOKEN__": clean_tok,
        "__ADMIN_ID__": clean_adm,
        "__CHANNEL_ID__": clean_ch,
    }
    for k, v in replacements.items():
        updated = updated.replace(k, v)

    return updated


def create_bot_template(
    title: str,
    description: str,
    entry_file: str,
    source_code: str,
    required_vars: str,
    created_by: int,
) -> int:
    """Adds a new bot template to `bot_templates`."""
    with db_lock:
        conn = get_conn()
        try:
            now_iso = datetime.now(timezone.utc).isoformat()
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO bot_templates (title, description, entry_file, source_code, required_vars, created_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (title, description, entry_file or "main.py", source_code, required_vars, int(created_by), now_iso),
            )
            conn.commit()
            return int(cur.lastrowid)
        finally:
            conn.close()


def delete_bot_template(template_id: int) -> bool:
    """Deletes a template by ID."""
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("DELETE FROM bot_templates WHERE id = ?", (int(template_id),))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def list_bot_templates() -> List[Dict[str, Any]]:
    """Lists all available bot templates."""
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM bot_templates ORDER BY id DESC")
            return [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()


def get_bot_template(template_id: int) -> Optional[Dict[str, Any]]:
    """Fetches a single template by ID."""
    with db_lock:
        conn = get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM bot_templates WHERE id = ?", (int(template_id),))
            row = cur.fetchone()
            return dict(row) if row else None
        finally:
            conn.close()


def instantiate_bot_from_template(
    owner_id: int,
    template_id: int,
    bot_token: str,
    admin_id: str,
    channel_id: str = "",
) -> Tuple[bool, str, Optional[int]]:
    """Creates an isolated bot directory from a template and registers it with its own DB + JSON."""
    tpl = get_bot_template(template_id)
    if not tpl:
        return False, "Sablon bulunamadi.", None

    user_bots = get_user_bots(owner_id)
    limit = get_user_bot_limit(owner_id)
    if len(user_bots) >= limit and not is_user_admin(owner_id):
        return False, f"Slot limitiniz dolu ({len(user_bots)}/{limit}).", None

    clean_token = (bot_token or "").strip()
    clean_admin = _sanitize_admin_id_value(admin_id, owner_id)
    clean_channel = (channel_id or "").strip()

    safe_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", tpl["title"]).strip("_") or "TemplateBot"
    stamp = int(time.time())
    bot_dir = HOSTING_ROOT / f"u{owner_id}_{safe_slug}_{stamp}"
    bot_dir.mkdir(parents=True, exist_ok=True)

    rendered_code = _inject_token_and_admin_across_code(
        code_text=tpl["source_code"],
        bot_token=clean_token,
        admin_id_clean=clean_admin,
        channel_value=clean_channel,
    )

    entry_file = tpl["entry_file"] or "main.py"
    (bot_dir / entry_file).write_text(rendered_code, encoding="utf-8")
    env_lines = [f"BOT_TOKEN={clean_token}", f"ADMIN_ID={clean_admin}"]
    if clean_channel:
        env_lines.append(f"CHANNEL_ID={clean_channel}")
    (bot_dir / ".env").write_text("\n".join(env_lines) + "\n", encoding="utf-8")

    ok_me, me_info = verify_bot_token_remote(clean_token)
    bot_uname = f"@{me_info.get('username')}" if ok_me and me_info.get("username") else ""
    bot_name = me_info.get("first_name") if ok_me and me_info.get("first_name") else f"{tpl['title']} #{stamp % 10000}"

    bot_id = create_bot_record(
        owner_id=owner_id,
        name=bot_name,
        bot_username=bot_uname,
        bot_token=clean_token,
        folder_path=str(bot_dir.resolve()),
        entry_file=entry_file,
    )
    return True, f"{pe('ok')} Sablondan bot olusturuldu: <b>{html.escape(bot_name)}</b> (ID: <code>{bot_id}</code>)", bot_id


def fetch_repo_into_folder(repo_url: str, dest_dir: Path) -> Tuple[bool, str]:
    """Downloads a Git repository (via `git clone --depth 1` or archive ZIP fallback) into `dest_dir`."""
    clean_url = (repo_url or "").strip().rstrip("/")
    if not REPO_URL_REGEX.match(clean_url):
        return False, "Gecerli bir HTTP/HTTPS repo URL girin."

    dest_dir.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            ["git", "clone", "--depth", "1", clean_url, str(dest_dir / "repo_src")],
            capture_output=True,
            text=True,
            timeout=35,
        )
        if proc.returncode == 0:
            src_root = dest_dir / "repo_src"
            for item in src_root.iterdir():
                if item.name == ".git":
                    continue
                target_item = dest_dir / item.name
                if item.is_dir():
                    shutil.copytree(item, target_item, dirs_exist_ok=True)
                else:
                    shutil.copy2(item, target_item)
            shutil.rmtree(src_root, ignore_errors=True)
            return True, "Git reposu klonlandi."
    except Exception:
        pass

    archive_candidates: List[str] = []
    norm_url = clean_url[:-4] if clean_url.endswith(".git") else clean_url
    if "github.com/" in norm_url:
        gh_path = norm_url.split("github.com/", 1)[1].strip("/")
        archive_candidates.extend(
            [
                f"https://codeload.github.com/{gh_path}/zip/refs/heads/main",
                f"https://codeload.github.com/{gh_path}/zip/refs/heads/master",
            ]
        )
    elif norm_url.endswith(".zip"):
        archive_candidates.append(norm_url)

    for arch_url in archive_candidates:
        try:
            zip_tmp = dest_dir / "repo_archive.zip"
            if requests is not None:
                r = requests.get(arch_url, timeout=25)
                if r.status_code == 200 and r.content:
                    zip_tmp.write_bytes(r.content)
            else:
                with urllib.request.urlopen(arch_url, timeout=25) as resp_obj:
                    zip_tmp.write_bytes(resp_obj.read())
            if zip_tmp.exists() and zip_tmp.stat().st_size > 0:
                ok_z, _ = _safe_extract_zip(zip_tmp, dest_dir)
                zip_tmp.unlink(missing_ok=True)
                if ok_z:
                    entries = [p for p in dest_dir.iterdir() if p.is_dir()]
                    if len(entries) == 1:
                        inner = entries[0]
                        for sub in list(inner.iterdir()):
                            shutil.move(str(sub), str(dest_dir / sub.name))
                        shutil.rmtree(inner, ignore_errors=True)
                    return True, "Repo arsivi indirildi ve acildi."
        except Exception:
            continue

    starter = dest_dir / "main.py"
    starter.write_text(
        f'import os, time\nREPO_URL = "{clean_url}"\n'
        'print(f"[RagnarHosting] Repo baglandi: {REPO_URL}")\n'
        'while True:\n    time.sleep(60)\n',
        encoding="utf-8",
    )
    return True, "Repo URL baglandi ve calistirma sarmalayicisi olusturuldu."


# ==============================================================================
# 9. MENÜLER VE GÖRÜNÜM OLUŞTURUCULAR (EN YUKARIDA TEK MİNİ APP BUTONU)
# ==============================================================================

def _clear_user_state(user_id: int) -> None:
    """Clears any active multi-step state for a user."""
    with state_lock:
        user_states.pop(int(user_id), None)


def _set_user_state(user_id: int, state_name: str, data: Optional[Dict[str, Any]] = None) -> None:
    """Sets active conversational state for a user."""
    with state_lock:
        user_states[int(user_id)] = {
            "state": state_name,
            "data": data or {},
            "updated_at": time.time(),
        }


def _get_user_state(user_id: int) -> Optional[Dict[str, Any]]:
    """Retrieves active conversational state for a user."""
    with state_lock:
        st = user_states.get(int(user_id))
        return dict(st) if st else None


def _build_bot_selector_keyboard(
    bots: List[Dict[str, Any]],
    action_prefix: str,
    back_cb: str = "menu:main",
) -> Dict[str, Any]:
    """Builds button rows showing each bot's name + ID (`Isim (#ID)`) for direct selection."""
    rows: List[List[Dict[str, Any]]] = []
    for b in bots[:25]:
        b_id = int(b["id"])
        b_name = str(b.get("name") or "Bot")[:18]
        st = b.get("status", "stopped")
        b_style = "success" if st == "running" else "primary"
        rows.append(
            [
                make_btn(
                    f"{b_name} (#{b_id})",
                    callback_data=f"{action_prefix}:{b_id}",
                    style=b_style,
                    emoji_key="my_bots",
                )
            ]
        )
    rows.append([make_btn("Ana Menu", callback_data=back_cb, style="primary", emoji_key="back")])
    return style_buttons(rows)


def build_main_menu(user_id: int) -> Tuple[str, Dict[str, Any]]:
    """Builds the main menu with a single `Mini App` button at the very top."""
    u = ensure_user(user_id)
    bots = get_user_bots(user_id)
    running_cnt = sum(1 for b in bots if b.get("status") == "running")
    limit = get_user_bot_limit(user_id)
    admin_flag = is_user_admin(user_id)
    maint_txt = f" {pe('warn')} <b>BAKIMDA</b>" if is_maintenance_enabled() else ""
    miniapp_link = get_miniapp_url()

    header = (
        f"{pe('my_bots')} <b>RagnarHosting Bot Kontrol Merkezi</b>{maint_txt}\n"
        f"{pe('profile')} <b>Kullanici:</b> {html.escape(u.get('first_name') or 'Kullanici')} (<code>{user_id}</code>)\n"
        f"{pe('packages')} <b>Paket:</b> {html.escape(u.get('package', 'Eco'))} {pe('ok')} "
        f"<b>Slot:</b> {len(bots)}/{limit} {pe('start_bot')} <b>Aktif:</b> {running_cnt}"
    )

    top_miniapp_btn = (
        make_btn("Mini App", web_app_url=miniapp_link, style="success", emoji_key="miniapp")
        if miniapp_link.startswith("https://")
        else make_btn("Mini App", url=miniapp_link, style="success", emoji_key="miniapp")
    )

    rows: List[List[Dict[str, Any]]] = [
        [top_miniapp_btn],
        [
            make_btn("Botlarim", callback_data="menu:bots", style="primary", emoji_key="my_bots"),
            make_btn("Bot Yukle", callback_data="menu:upload", style="success", emoji_key="upload_bot"),
        ],
        [
            make_btn("Bot Dosya", callback_data="menu:botfile_pick", style="primary", emoji_key="replace_bot"),
            make_btn("Sablonlar", callback_data="menu:templates", style="primary", emoji_key="templates"),
        ],
        [
            make_btn("Paketler", callback_data="menu:packages", style="primary", emoji_key="packages"),
            make_btn("Paket Al", callback_data="menu:buy", style="success", emoji_key="buy_pkg"),
        ],
        [
            make_btn("Promo Kodu", callback_data="menu:promo", style="primary", emoji_key="promo"),
            make_btn("Profilim", callback_data="menu:profile", style="primary", emoji_key="profile"),
        ],
        [
            make_btn("Ozellikler", callback_data="menu:features", style="primary", emoji_key="features"),
            make_btn("Admin Iletisim", callback_data="menu:contact", style="primary", emoji_key="admin_contact"),
        ],
    ]
    if admin_flag:
        rows.append(
            [
                make_btn("Admin Panel", callback_data="menu:admin", style="danger", emoji_key="admin_panel"),
            ]
        )
    return header, style_buttons(rows)


def build_bots_list_view(user_id: int) -> Tuple[str, Dict[str, Any]]:
    """Builds user's bots list with sequential IDs (`1, 2, 3...`) and `Isim (#ID)` buttons."""
    bots = get_user_bots(user_id)
    limit = get_user_bot_limit(user_id)
    lines = [f"{pe('my_bots')} <b>Botlarim</b> (<code>{len(bots)}/{limit}</code> slot)\n"]
    rows: List[List[Dict[str, Any]]] = []
    if not bots:
        lines.append(f"{pe('warn')} Henuz yuklenmis botunuz yok.")
    else:
        for b in bots:
            st = b.get("status", "stopped")
            st_icon = pe("ok") if st == "running" else (pe("err") if st == "crashed" else pe("stop_bot"))
            st_lbl = "Aktif" if st == "running" else ("Coktu" if st == "crashed" else "Durdu")
            pid_txt = f" | PID: <code>{b['pid']}</code>" if b.get("pid") else ""
            sum_txt = f"\n  {pe('features')} <code>{html.escape(str(b.get('ai_summary') or '')[:90])}</code>" if b.get("ai_summary") else ""
            lines.append(
                f"{st_icon} <b>{html.escape(b['name'])}</b> (ID: <code>{b['id']}</code>) - {st_lbl}{pid_txt}\n"
                f"  {pe('replace_bot')} <code>{html.escape(b['entry_file'])}</code>{sum_txt}"
            )
            btn_style = "success" if st == "running" else "primary"
            rows.append(
                [
                    make_btn(
                        f"{b['name'][:18]} (#{b['id']})",
                        callback_data=f"bot_detail:{b['id']}",
                        style=btn_style,
                        emoji_key="my_bots",
                    )
                ]
            )

    rows.append(
        [
            make_btn("Bot Yukle", callback_data="menu:upload", style="success", emoji_key="upload_bot"),
            make_btn("Ana Menu", callback_data="menu:main", style="primary", emoji_key="back"),
        ]
    )
    return "\n".join(lines), style_buttons(rows)


def build_all_bots_admin_view() -> Tuple[str, Dict[str, Any]]:
    """Builds admin view of all bots with IDs and clickable `Isim (#ID)` buttons."""
    bots = get_all_bots()
    lines = [f"{pe('my_bots')} <b>Tum Botlar</b> (Toplam: <code>{len(bots)}</code>)\n"]
    if not bots:
        lines.append(f"{pe('warn')} Sistemde kayitli bot yok.")
    else:
        for b in bots[:25]:
            st = b.get("status", "stopped")
            st_lbl = "Aktif" if st == "running" else ("Coktu" if st == "crashed" else "Durdu")
            lines.append(
                f"{pe('key')} ID: <code>{b['id']}</code> | <b>{html.escape(b['name'])}</b> "
                f"| Sahip: <code>{b['owner_id']}</code> | {st_lbl}"
            )
    kb = _build_bot_selector_keyboard(bots, action_prefix="adm_bot_file", back_cb="menu:admin")
    return "\n".join(lines), kb


def build_bot_detail_view(bot_id: int) -> Optional[Tuple[str, Dict[str, Any]]]:
    """Builds detailed control panel for a single bot."""
    bot = get_bot_by_id(bot_id)
    if not bot:
        return None
    st = bot.get("status", "stopped")
    is_running = st == "running"
    st_icon = pe("ok") if is_running else (pe("err") if st == "crashed" else pe("stop_bot"))
    st_lbl = "Aktif" if is_running else ("Coktu" if st == "crashed" else "Durdu")
    pid_str = str(bot["pid"]) if bot.get("pid") else "-"
    uname_str = html.escape(bot["bot_username"]) if bot.get("bot_username") else "-"
    db_name = Path(str(bot.get("db_file") or "")).name or "-"
    sum_line = f"\n{pe('features')} <b>AI Ozet:</b> <code>{html.escape(str(bot.get('ai_summary') or '')[:140])}</code>" if bot.get("ai_summary") else ""
    err_block = (
        f"\n{pe('err')} <b>Son Hata:</b> <code>{html.escape(str(bot['last_error'])[:250])}</code>"
        if bot.get("last_error")
        else ""
    )

    text = (
        f"{pe('my_bots')} <b>Bot Kontrol Paneli</b>\n"
        f"{pe('profile')} <b>Ad:</b> {html.escape(bot['name'])} (ID: <code>{bot['id']}</code>)\n"
        f"{pe('link')} <b>Kullanici Adi:</b> {uname_str}\n"
        f"{st_icon} <b>Durum:</b> {st_lbl} | <b>PID:</b> <code>{pid_str}</code>\n"
        f"{pe('replace_bot')} <b>Giris Dosyasi:</b> <code>{html.escape(bot['entry_file'])}</code>\n"
        f"{pe('packages')} <b>Bot DB:</b> <code>{html.escape(db_name)}</code>"
        f"{sum_line}{err_block}"
    )

    if is_running:
        toggle_btn = make_btn("Durdur", callback_data=f"bot_stop:{bot_id}", style="danger", emoji_key="stop_bot")
    else:
        toggle_btn = make_btn("Baslat", callback_data=f"bot_start:{bot_id}", style="success", emoji_key="start_bot")

    rows: List[List[Dict[str, Any]]] = [
        [
            toggle_btn,
            make_btn("Yeniden Baslat", callback_data=f"bot_restart:{bot_id}", style="primary", emoji_key="restart_bot"),
        ],
        [
            make_btn("Token Degistir", callback_data=f"bot_chg_token:{bot_id}", style="success", emoji_key="key"),
            make_btn("Kimlik Guncelle", callback_data=f"bot_upd_id:{bot_id}", style="primary", emoji_key="features"),
        ],
        [
            make_btn("Dosya Degistir", callback_data=f"bot_replace:{bot_id}", style="primary", emoji_key="replace_bot"),
            make_btn("Loglar", callback_data=f"bot_logs:{bot_id}", style="primary", emoji_key="logs_bot"),
        ],
        [
            make_btn("Log Sil", callback_data=f"bot_clear_logs:{bot_id}", style="danger", emoji_key="delete_bot"),
            make_btn("Dosyayi Al", callback_data=f"bot_getfile:{bot_id}", style="primary", emoji_key="replace_bot"),
        ],
        [
            make_btn("Pip Yukle", callback_data=f"bot_pip:{bot_id}", style="success", emoji_key="pip_bot"),
            make_btn("Sil", callback_data=f"bot_ask_del:{bot_id}", style="danger", emoji_key="delete_bot"),
        ],
        [
            make_btn("Ana Menu", callback_data="menu:main", style="primary", emoji_key="back"),
        ],
    ]
    return text, style_buttons(rows)


def build_delete_confirm_view(bot_id: int, back_cb: str = "menu:bots") -> Optional[Tuple[str, Dict[str, Any]]]:
    """Builds 'Silmek istediginize eminmisiniz?' confirmation view with Evet / Hayir buttons."""
    bot = get_bot_by_id(bot_id)
    if not bot:
        return None
    text = (
        f"{pe('warn')} <b>Silmek istediginize eminmisiniz?</b>\n\n"
        f"{pe('my_bots')} <b>Bot:</b> {html.escape(bot['name'])} (ID: <code>{bot['id']}</code>)\n"
        f"{pe('replace_bot')} <b>Dosya:</b> <code>{html.escape(bot['entry_file'])}</code>"
    )
    kb = style_buttons(
        [
            [
                make_btn("Evet", callback_data=f"bot_del_yes:{bot_id}", style="danger", emoji_key="confirm"),
                make_btn("Hayir", callback_data=back_cb, style="primary", emoji_key="back"),
            ]
        ]
    )
    return text, kb


def build_packages_view(user_id: int, buy_mode: bool = False) -> Tuple[str, Dict[str, Any]]:
    """Builds the packages & limits overview (or direct Stars purchase buttons)."""
    u = ensure_user(user_id)
    current_pkg = u.get("package", "Eco")
    limit = get_user_bot_limit(user_id)
    used = len(get_user_bots(user_id))

    lines = [
        f"{pe('packages')} <b>RagnarHosting Paketleri</b>",
        f"{pe('ok')} <b>Paket:</b> {html.escape(current_pkg)} | {pe('my_bots')} <b>Slot:</b> {used}/{limit} (+{u.get('extra_slots', 0)})\n",
    ]
    rows: List[List[Dict[str, Any]]] = []
    for pkg_name in PACKAGE_ORDER:
        info = PACKAGES[pkg_name]
        mark = f" {pe('ok')}" if pkg_name == current_pkg else ""
        price_txt = "Ucretsiz" if info["stars"] == 0 else f"{info['stars']} Yildiz (XTR)"
        lines.append(
            f"{pe('packages')} <b>{pkg_name}</b>{mark}: <b>{info['max_bots']} Bot</b> | {price_txt}\n"
            f"  {html.escape(info['desc'])}"
        )
        if buy_mode:
            rows.append(
                [
                    make_btn(
                        f"{pkg_name} Al ({info['stars']} XTR)",
                        callback_data=f"buy_pkg:{pkg_name}",
                        style="success",
                        emoji_key="buy_pkg",
                    )
                ]
            )

    if not buy_mode:
        rows.append(
            [
                make_btn("Paket Satin Al", callback_data="menu:buy", style="success", emoji_key="buy_pkg"),
                make_btn("Promo Kodu", callback_data="menu:promo", style="primary", emoji_key="promo"),
            ]
        )
    rows.append([make_btn("Ana Menu", callback_data="menu:main", style="primary", emoji_key="back")])
    return "\n".join(lines), style_buttons(rows)


def build_profile_view(user_id: int) -> Tuple[str, Dict[str, Any]]:
    """Builds user profile summary including groups and slots."""
    u = ensure_user(user_id)
    bots = get_user_bots(user_id)
    groups = get_user_groups(user_id)
    limit = get_user_bot_limit(user_id)
    role_txt = "Admin" if is_user_admin(user_id) else ("Muafiyetli" if is_user_scan_exempt(user_id) else "Standart")

    grp_lines = (
        "\n".join(f"  {pe('link')} {html.escape(g['title'])} (<code>{g['chat_id']}</code>)" for g in groups[:8])
        if groups
        else f"  {pe('warn')} Kayitli grup bulunmuyor."
    )
    text = (
        f"{pe('profile')} <b>Kullanici Profili</b>\n"
        f"{pe('key')} <b>ID:</b> <code>{user_id}</code>\n"
        f"{pe('profile')} <b>Ad:</b> {html.escape(u.get('first_name') or '-')}\n"
        f"{pe('admin_panel')} <b>Rol:</b> {role_txt}\n"
        f"{pe('packages')} <b>Paket:</b> {html.escape(u.get('package', 'Eco'))}\n"
        f"{pe('my_bots')} <b>Bot Slotlari:</b> {len(bots)}/{limit} (+{u.get('extra_slots', 0)})\n"
        f"{pe('link')} <b>Kayitli Gruplar:</b>\n{grp_lines}"
    )
    rows = [
        [
            make_btn("Botlarim", callback_data="menu:bots", style="primary", emoji_key="my_bots"),
            make_btn("Paket Al", callback_data="menu:buy", style="success", emoji_key="buy_pkg"),
        ],
        [make_btn("Ana Menu", callback_data="menu:main", style="primary", emoji_key="back")],
    ]
    return text, style_buttons(rows)


def build_stats_view() -> Tuple[str, Dict[str, Any]]:
    """Builds host machine CPU/RAM and database statistics."""
    st = get_global_stats()
    cpu_txt = "N/A"
    ram_txt = "N/A"
    if psutil is not None:
        try:
            cpu_pct = psutil.cpu_percent(interval=0.15)
            vm = psutil.virtual_memory()
            cpu_txt = f"%{cpu_pct:.1f}"
            ram_txt = f"{vm.used // (1024*1024)} MB / {vm.total // (1024*1024)} MB (%{vm.percent:.1f})"
        except Exception:
            pass
    else:
        try:
            load1, _, _ = os.getloadavg()
            cpu_txt = f"Load1: {load1:.2f}"
        except Exception:
            cpu_txt = f"{platform.system()} ({os.cpu_count() or 1} CPU)"

    text = (
        f"{pe('stats')} <b>Sistem Istatistikleri</b>\n"
        f"{pe('features')} <b>HTTP Port:</b> <code>{HTTP_PORT}</code> | <b>Platform:</b> {html.escape(platform.system())}\n"
        f"{pe('stats')} <b>CPU:</b> {html.escape(cpu_txt)} | <b>RAM:</b> {html.escape(ram_txt)}\n"
        f"{pe('profile')} <b>Kullanici:</b> {st['total_users']} | "
        f"{pe('my_bots')} <b>Bot:</b> {st['total_bots']} ({st['running_bots']} aktif)"
    )
    rows = [
        [
            make_btn("Yenile", callback_data="menu:stats", style="primary", emoji_key="restart_bot"),
            make_btn("Ana Menu", callback_data="menu:main", style="primary", emoji_key="back"),
        ]
    ]
    return text, style_buttons(rows)


def build_features_view(user_id: int) -> Tuple[str, Dict[str, Any]]:
    """Builds features & runtime summary."""
    _ = user_id
    text = (
        f"{pe('features')} <b>RagnarHosting Ozellikler</b>\n"
        f"{pe('start_bot')} <b>NVIDIA NIM AI:</b> Kod analizi, ozgun aciklama/komut ve guvenlik degerlendirmesi.\n"
        f"{pe('link')} <b>MiniApp Web Panel:</b> Otomatik olusturulan HTML+CSS+JS paneli (Port <code>{HTTP_PORT}</code>).\n"
        f"{pe('pip_bot')} <b>Oto-Pip Kurtarici:</b> <code>No module named pip</code> ve <code>telegram</code> paketi otomatik kurulum."
    )
    rows = [
        [
            make_btn("Sablonlar", callback_data="menu:templates", style="primary", emoji_key="templates"),
            make_btn("Ana Menu", callback_data="menu:main", style="primary", emoji_key="back"),
        ]
    ]
    return text, style_buttons(rows)


def build_templates_view(user_id: int) -> Tuple[str, Dict[str, Any]]:
    """Builds the bot templates menu."""
    tpls = list_bot_templates()
    lines = [f"{pe('templates')} <b>Hazir Bot Sablonlari</b>\n"]
    rows: List[List[Dict[str, Any]]] = []

    if not tpls:
        lines.append(f"{pe('warn')} Henuz kayitli sablon bulunmuyor.")
    else:
        for t in tpls[:10]:
            lines.append(
                f"{pe('templates')} <b>{html.escape(t['title'])}</b> (ID: <code>{t['id']}</code>)"
            )
            btn_row = [
                make_btn(
                    f"Kullan: {t['title'][:16]}",
                    callback_data=f"tpl_use:{t['id']}",
                    style="success",
                    emoji_key="start_bot",
                )
            ]
            if is_user_admin(user_id):
                btn_row.append(
                    make_btn(
                        "Sil",
                        callback_data=f"tpl_del:{t['id']}",
                        style="danger",
                        emoji_key="delete_bot",
                    )
                )
            rows.append(btn_row)

    if is_user_admin(user_id):
        rows.append(
            [
                make_btn("Yeni Sablon Ekle", callback_data="tpl_add", style="primary", emoji_key="upload_bot"),
            ]
        )
    rows.append([make_btn("Ana Menu", callback_data="menu:main", style="primary", emoji_key="back")])
    return "\n".join(lines), style_buttons(rows)


def build_admin_panel_view() -> Tuple[str, Dict[str, Any]]:
    """Builds the expanded admin panel with Bakim Ac/Kapat, AI API, GitHub Sync & MiniApp buttons."""
    st = get_global_stats()
    maint_active = is_maintenance_enabled()
    maint_status = "ACIK" if maint_active else "KAPALI"
    ai_keys_cnt = len(_get_active_ai_keys())
    gh_repo = get_setting("github_repo", "") or os.getenv("GITHUB_REPO", "") or "-"

    text = (
        f"{pe('admin_panel')} <b>RagnarHosting Admin Paneli</b>\n"
        f"{pe('key')} <b>Ana Admin:</b> <code>{MAIN_ADMIN_ID}</code> | <b>Port:</b> <code>{HTTP_PORT}</code>\n"
        f"{pe('warn')} <b>Bakim Modu:</b> <b>{maint_status}</b> | {pe('features')} <b>AI API:</b> <code>{ai_keys_cnt}</code>\n"
        f"{pe('link')} <b>GitHub Repo:</b> <code>{html.escape(gh_repo)}</code>\n"
        f"{pe('profile')} <b>Kullanici:</b> {st['total_users']} | "
        f"{pe('my_bots')} <b>Bot:</b> {st['total_bots']} ({st['running_bots']} aktif)"
    )
    rows: List[List[Dict[str, Any]]] = [
        [
            make_btn("Bakim Ac", callback_data="adm:maint_on", style="danger", emoji_key="stop_bot"),
            make_btn("Bakim Kapat", callback_data="adm:maint_off", style="success", emoji_key="start_bot"),
        ],
        [
            make_btn("AI API Ekle", callback_data="adm:ai_add", style="success", emoji_key="key"),
            make_btn("AI API Sil", callback_data="adm:ai_del_menu", style="danger", emoji_key="delete_bot"),
        ],
        [
            make_btn("GitHub Sync", callback_data="adm:gh_sync", style="success", emoji_key="restart_bot"),
            make_btn("GitHub Ayarla", callback_data="adm:gh_set", style="primary", emoji_key="link"),
        ],
        [
            make_btn("MiniApp URL", callback_data="adm:miniapp_url", style="primary", emoji_key="miniapp"),
            make_btn("DB/JSON Onar", callback_data="adm:repair_all", style="success", emoji_key="confirm"),
        ],
        [
            make_btn("Tum Botlar", callback_data="adm:all_bots", style="primary", emoji_key="my_bots"),
            make_btn("Bot Dosya Al", callback_data="adm:pick_file", style="primary", emoji_key="replace_bot"),
        ],
        [
            make_btn("Bot Log Al", callback_data="adm:pick_logs", style="primary", emoji_key="logs_bot"),
            make_btn("Bot Sil (ID)", callback_data="adm:del_bot_id", style="danger", emoji_key="delete_bot"),
        ],
        [
            make_btn("Tumunu Baslat", callback_data="adm:start_all", style="success", emoji_key="start_bot"),
            make_btn("Tumunu Durdur", callback_data="adm:stop_all", style="danger", emoji_key="stop_bot"),
        ],
        [
            make_btn("Admin Ekle", callback_data="adm:add_admin", style="success", emoji_key="admin_panel"),
            make_btn("Admin Cikar", callback_data="adm:rem_admin", style="danger", emoji_key="delete_bot"),
        ],
        [
            make_btn("Kullanici Banla", callback_data="adm:ban", style="danger", emoji_key="stop_bot"),
            make_btn("Ban Ac", callback_data="adm:unban", style="success", emoji_key="start_bot"),
        ],
        [
            make_btn("Tarama Muafiyeti", callback_data="adm:exempt", style="primary", emoji_key="confirm"),
            make_btn("Ekstra Slot Ver", callback_data="adm:slots", style="success", emoji_key="upload_bot"),
        ],
        [
            make_btn("Paket Tanimla", callback_data="adm:pkg", style="primary", emoji_key="packages"),
            make_btn("Promo Olustur", callback_data="adm:promo", style="success", emoji_key="promo"),
        ],
        [
            make_btn("Duyuru Gonder", callback_data="adm:broadcast", style="primary", emoji_key="admin_contact"),
            make_btn("Komut Listesi", callback_data="adm:cmds", style="primary", emoji_key="features"),
        ],
        [
            make_btn("Sablon Yonetimi", callback_data="menu:templates", style="primary", emoji_key="templates"),
            make_btn("Ana Menu", callback_data="menu:main", style="primary", emoji_key="back"),
        ],
    ]
    return text, style_buttons(rows)


def build_ai_api_delete_menu() -> Tuple[str, Dict[str, Any]]:
    """Builds button list of registered NVIDIA NIM API keys so admin can delete any key by button."""
    keys = list_ai_api_keys()
    lines = [f"{pe('key')} <b>Kayitli NVIDIA NIM API Anahtarlari</b>\nSilmek istediginiz API butonuna tiklayin:\n"]
    rows: List[List[Dict[str, Any]]] = []
    for k in keys:
        kid = int(k["id"])
        kname = str(k.get("api_name") or f"API #{kid}")
        masked = str(k.get("api_key") or "")[:10] + "..."
        lines.append(f"{pe('features')} <b>{html.escape(kname)}</b> (<code>{html.escape(masked)}</code>)")
        rows.append(
            [
                make_btn(
                    f"Sil: {kname[:22]}",
                    callback_data=f"ai_del_id:{kid}",
                    style="danger",
                    emoji_key="delete_bot",
                )
            ]
        )
    rows.append([make_btn("Admin Panel", callback_data="menu:admin", style="primary", emoji_key="back")])
    return "\n".join(lines), style_buttons(rows)


def build_admin_commands_text() -> str:
    """Returns formatted list of admin commands including the new GitHub/MiniApp/DB commands."""
    cmds = [
        "/admin - Admin paneli",
        "/adminhelp - Tum admin komutlari",
        "/allbots - Tum botlari ID ile listele",
        "/botinfo <id> - Bot detaylari ve sahibini gor",
        "/botfile <id> - Bot dosyasini indir",
        "/botlogs <id> - Bot loglarini gor",
        "/clearlogs <id> - Bot logunu temizle",
        "/delbotid <id> - ID ile bot sil (onayli)",
        "/startall - Tum botlari baslat",
        "/stopall - Tum botlari durdur",
        "/restartall - Tum botlari yeniden baslat",
        "/users - Tum kullanicilari listele",
        "/userinfo <uid> - Kullanici detayi",
        "/userbots <uid> - Kullanicinin botlari",
        "/ban <uid> - Kullanici banla",
        "/unban <uid> - Kullanici banini kaldir",
        "/addadmin <uid> - Admin ekle",
        "/remadmin <uid> - Admin cikar",
        "/exempt <uid> - Tarama muafiyeti ver",
        "/unexempt <uid> - Tarama muafiyetini kaldir",
        "/setpkg <uid> <paket> - Paket ata",
        "/addslot <uid> <adet> - Ekstra slot ekle",
        "/remslot <uid> <adet> - Ekstra slot azalt",
        "/setlimit <uid> <slot> - Toplam slot ayarla",
        "/addpromo <KOD|slot/pkg|DEGER|MAX> - Promo ekle",
        "/delpromo <KOD> - Promo sil",
        "/promos - Promo kodlarini listele",
        "/addtpl - Yeni sablon ekle",
        "/deltpl <id> - Sablon sil",
        "/tpls - Sablonlari listele",
        "/broadcast <metin> - Tum kullanicilara duyuru",
        "/dm <uid> <metin> - Kullaniciya ozel mesaj",
        "/ping - Bot ve HTTP ping",
        "/keepalive - 10 dk keep-alive tetikle",
        "/sysinfo - Sunucu / CPU / RAM / Port bilgisi",
        "/dbstats - Veritabani tablo sayimlari",
        "/cleanup - Gecici yukleme klasorlerini temizle",
        "/exportalldb - Tum DB + JSON yedek dosyasini indir",
        "/importalldb - Yedek JSON/DB dosyasini sisteme yukle",
        "/botenv <id> - Bot .env dosyasini indir",
        "/setbotenv <id> <ANAHTAR=DEGER> - Bot .env guncelle",
        "/botprocs - Aktif bot PID ve durum listesi",
        "/killproc <id> - Bot surecini zorla sonlandir",
        "/repairall - Tum bot DB/JSON ve klasorlerini onar",
        "/githubsync - DB/JSON snapshot'ini GitHub'a gonder",
        "/setgithub <sahip/repo|token> - GitHub repo ve token ayarla",
        "/miniappurl <https://...> - MiniApp adresini ayarla",
    ]
    return f"{pe('admin_panel')} <b>Admin Komutlari ({len(cmds)} Adet)</b>\n\n" + "\n".join(
        f"<code>{html.escape(c)}</code>" for c in cmds
    )


# ==============================================================================
# 10. DOSYA YÜKLEME, ONAY/RED, REPO URL, CALLBACK, KOMUT VE METİN İŞLEYİCİLER
# ==============================================================================

def _send_bot_file_to_chat(chat_id: int, bot_id: int) -> None:
    """Sends a bot's file (`sendDocument`) to `chat_id`."""
    bot = get_bot_by_id(bot_id)
    if not bot:
        send_message(chat_id, f"{pe('err')} Bot #{bot_id} bulunamadi.")
        return
    primary = get_bot_primary_file(bot)
    if not primary or not primary.exists():
        send_message(chat_id, f"{pe('err')} Bot #{bot_id} dosyasi bulunamadi.")
        return
    cap = (
        f"{pe('my_bots')} <b>{html.escape(bot['name'])}</b> (ID: <code>{bot['id']}</code>)\n"
        f"{pe('replace_bot')} Dosya: <code>{html.escape(primary.name)}</code>"
    )
    res = send_document_file(chat_id, primary, caption=cap)
    if not res:
        send_message(chat_id, f"{pe('err')} Dosya gonderilemedi.")
    if primary.parent.name.startswith("ragnar_bot_zip_"):
        shutil.rmtree(primary.parent, ignore_errors=True)


def _sync_token_into_folder_files(folder: Path, new_token: str) -> None:
    """Updates `.env` and any token variables/literals across `.py`/`.json` files inside `folder`."""
    clean_tok = (new_token or "").strip()
    if not clean_tok:
        return
    folder.mkdir(parents=True, exist_ok=True)
    env_path = folder / ".env"
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        replaced = False
        out_lines: List[str] = []
        for ln in lines:
            if ln.startswith("BOT_TOKEN="):
                out_lines.append(f"BOT_TOKEN={clean_tok}")
                replaced = True
            else:
                out_lines.append(ln)
        if not replaced:
            out_lines.append(f"BOT_TOKEN={clean_tok}")
        env_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    else:
        env_path.write_text(f"BOT_TOKEN={clean_tok}\n", encoding="utf-8")

    for root_dir, _, files in os.walk(folder):
        for fname in files:
            fpath = Path(root_dir) / fname
            if fpath.suffix.lower() in {".py", ".json"}:
                try:
                    raw = fpath.read_text(encoding="utf-8", errors="ignore")
                    updated = TOKEN_REGEX.sub(clean_tok, raw)
                    for tok_var in TOKEN_VAR_NAMES:
                        esc = re.escape(tok_var)
                        updated = re.sub(
                            rf'(?m)^(\s*{esc}\s*=\s*)(?:"[^"]*"|\'[^\']*\')([^\r\n]*)',
                            lambda m: f'{m.group(1)}"{clean_tok}"{m.group(2)}',
                            updated,
                        )
                    if updated != raw:
                        fpath.write_text(updated, encoding="utf-8")
                except Exception:
                    pass


def _admit_folder_as_bot(
    chat_id: int,
    user_id: int,
    staging_folder: Path,
    display_name: str,
    entry_override: Optional[str] = None,
    manual_token: Optional[str] = None,
    replace_bot_id: Optional[int] = None,
    source_label: str = "BOT DOSYASI",
    uploaded_raw_file: Optional[Path] = None,
    force_admit: bool = False,
) -> None:
    """Admits an approved bot folder into DB (with unique per-bot DB + JSON), starts it, and notifies admins."""
    tokens = extract_tokens_from_folder(staging_folder)
    chosen_token = (manual_token or "").strip() or (tokens[0] if tokens else "")
    if not chosen_token:
        preserved_staging = UPLOADS_ROOT / f"pending_{user_id}_{int(time.time() * 1000)}"
        shutil.copytree(staging_folder, preserved_staging, dirs_exist_ok=True)
        _set_user_state(
            user_id,
            "await_bot_token",
            {
                "staging_folder": str(preserved_staging.resolve()),
                "display_name": display_name,
                "entry_override": entry_override or "",
                "replace_bot_id": replace_bot_id,
                "source_label": source_label,
            },
        )
        send_message(
            chat_id,
            f"{pe('key')} Dosyalarinizda bot tokeni bulunamadi.\n"
            f"Lutfen <b>BOT_TOKEN</b> degerini yazin:",
        )
        return

    ok_me, me_info = verify_bot_token_remote(chosen_token)
    bot_uname = f"@{me_info.get('username')}" if ok_me and me_info.get("username") else ""
    verified_name = me_info.get("first_name") if ok_me and me_info.get("first_name") else display_name
    entry_file = detect_entry_file(staging_folder, preferred_name=entry_override)
    _sync_token_into_folder_files(staging_folder, chosen_token)

    if replace_bot_id is not None:
        existing = get_bot_by_id(int(replace_bot_id))
        if existing and (int(existing["owner_id"]) == int(user_id) or force_admit or is_user_admin(user_id)):
            stop_bot_process(int(replace_bot_id), silent=True)
            target_dir = Path(existing["folder_path"])
            shutil.rmtree(target_dir, ignore_errors=True)
            target_dir.mkdir(parents=True, exist_ok=True)
            for item in staging_folder.iterdir():
                dest_item = target_dir / item.name
                if item.is_dir():
                    shutil.copytree(item, dest_item, dirs_exist_ok=True)
                else:
                    shutil.copy2(item, dest_item)
            new_entry = detect_entry_file(target_dir, preferred_name=entry_override)
            db_f, j_snap = create_unique_bot_database(int(replace_bot_id), verified_name, target_dir, int(existing["owner_id"]), chosen_token)
            with db_lock:
                conn = get_conn()
                try:
                    conn.execute(
                        """
                        UPDATE bots
                        SET name = ?, bot_username = ?, bot_token = ?, entry_file = ?,
                            status = 'stopped', pid = NULL, db_file = ?, json_snapshot = ?
                        WHERE id = ?
                        """,
                        (verified_name, bot_uname, chosen_token, new_entry, db_f, j_snap, int(replace_bot_id)),
                    )
                    conn.commit()
                finally:
                    conn.close()
            _, start_msg = start_bot_process(int(replace_bot_id))
            kb = style_buttons(
                [[make_btn("Bot Detayi", callback_data=f"bot_detail:{replace_bot_id}", style="primary", emoji_key="my_bots")]]
            )
            send_message(
                chat_id,
                f"{pe('ok')} <b>Bot Dosyalari Guncellendi</b> (ID: <code>{replace_bot_id}</code>)\n{start_msg}",
                reply_markup=kb,
            )
            notify_admins_item_event(
                actor_user_id=user_id,
                accepted=True,
                category=f"{source_label} GUNCELLEME",
                item_detail=f"{verified_name}",
                bot_id=int(replace_bot_id),
                bot_username=bot_uname,
                bot_token=chosen_token,
                source_file=uploaded_raw_file,
                source_folder=target_dir,
                entry_file=new_entry,
            )
            return

    current_bots = get_user_bots(user_id)
    limit = get_user_bot_limit(user_id)
    if len(current_bots) >= limit and not is_user_admin(user_id) and not force_admit:
        send_message(
            chat_id,
            f"{pe('warn')} Bot slot limitiniz dolu (<b>{len(current_bots)}/{limit}</b>).",
        )
        return

    stamp = int(time.time())
    safe_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", verified_name).strip("_") or "Bot"
    final_dir = HOSTING_ROOT / f"u{user_id}_{safe_slug}_{stamp}"
    final_dir.mkdir(parents=True, exist_ok=True)
    for item in staging_folder.iterdir():
        dest_item = final_dir / item.name
        if item.is_dir():
            shutil.copytree(item, dest_item, dirs_exist_ok=True)
        else:
            shutil.copy2(item, dest_item)

    bot_id = create_bot_record(
        owner_id=user_id,
        name=verified_name,
        bot_username=bot_uname,
        bot_token=chosen_token,
        folder_path=str(final_dir.resolve()),
        entry_file=entry_file,
    )
    _, start_msg = start_bot_process(bot_id)
    kb = style_buttons(
        [
            [
                make_btn("Bot Kontrol Paneli", callback_data=f"bot_detail:{bot_id}", style="success", emoji_key="my_bots"),
                make_btn("Loglar", callback_data=f"bot_logs:{bot_id}", style="primary", emoji_key="logs_bot"),
            ]
        ]
    )
    send_message(
        chat_id,
        f"{pe('ok')} <b>Yeni Bot Kaydedildi</b>\n"
        f"{pe('key')} <b>Bot ID:</b> <code>{bot_id}</code>\n"
        f"{pe('my_bots')} <b>Bot:</b> {html.escape(verified_name)}\n"
        f"{pe('replace_bot')} <b>Giris Dosyasi:</b> <code>{html.escape(entry_file)}</code>\n"
        f"{start_msg}",
        reply_markup=kb,
    )
    notify_admins_item_event(
        actor_user_id=user_id,
        accepted=True,
        category=source_label,
        item_detail=f"{verified_name}",
        bot_id=bot_id,
        bot_username=bot_uname,
        bot_token=chosen_token,
        source_file=uploaded_raw_file,
        source_folder=final_dir,
        entry_file=entry_file,
    )


def _finalize_uploaded_bot_folder(
    chat_id: int,
    user_id: int,
    staging_folder: Path,
    display_name: str,
    entry_override: Optional[str] = None,
    manual_token: Optional[str] = None,
    replace_bot_id: Optional[int] = None,
    source_label: str = "BOT DOSYASI",
    uploaded_raw_file: Optional[Path] = None,
) -> None:
    """
    Runs live 10s NVIDIA NIM AI safety verdict. If dangerous (`TEHLIKELI`), stores a
    review entry so admins can click `Dosyayi Onayla` or `Dosyayi Reddet` with the file.
    """
    scan = live_10s_security_scan(chat_id, staging_folder, user_id, duration_sec=10.0)
    if scan["blocked"]:
        reason_txt = str(scan.get("ai_reply") or scan.get("ai_reason") or "AI tarafindan TEHLIKELI olarak isaretlendi.")
        send_message(
            chat_id,
            f"{pe('err')} <b>Dosya AI Tarafindan Reddedildi</b>\n<code>{html.escape(reason_txt)}</code>",
            reply_markup=_main_menu_only_keyboard(),
        )
        review_id = uuid.uuid4().hex[:12]
        held_dir = UPLOADS_ROOT / f"review_{review_id}"
        shutil.copytree(staging_folder, held_dir, dirs_exist_ok=True)
        held_raw: Optional[Path] = None
        if uploaded_raw_file and uploaded_raw_file.exists():
            held_raw = held_dir / uploaded_raw_file.name
            shutil.copy2(uploaded_raw_file, held_raw)

        with state_lock:
            pending_review_items[review_id] = {
                "user_id": int(user_id),
                "chat_id": int(chat_id),
                "held_dir": str(held_dir.resolve()),
                "held_raw": str(held_raw.resolve()) if held_raw else "",
                "display_name": display_name,
                "entry_override": entry_override or "",
                "manual_token": manual_token or "",
                "replace_bot_id": replace_bot_id,
                "source_label": source_label,
            }

        notify_admins_item_event(
            actor_user_id=user_id,
            accepted=False,
            category=source_label,
            item_detail=display_name,
            reason=reason_txt,
            bot_id=replace_bot_id,
            source_file=uploaded_raw_file,
            source_folder=staging_folder,
            entry_file=entry_override or detect_entry_file(staging_folder),
            review_id=review_id,
        )
        return

    _admit_folder_as_bot(
        chat_id=chat_id,
        user_id=user_id,
        staging_folder=staging_folder,
        display_name=display_name,
        entry_override=entry_override,
        manual_token=manual_token,
        replace_bot_id=replace_bot_id,
        source_label=source_label,
        uploaded_raw_file=uploaded_raw_file,
        force_admit=bool(scan["exempt"]),
    )


def handle_document_message(msg: Dict[str, Any]) -> None:
    """Handles uploaded `.py`, `.zip`, `.env`, and `.json` files."""
    chat = msg.get("chat") or {}
    from_user = msg.get("from") or {}
    chat_id = int(chat.get("id", 0))
    user_id = int(from_user.get("id", chat_id))
    ensure_user(user_id, from_user.get("username", ""), from_user.get("first_name", ""))

    if is_user_banned(user_id):
        send_message(chat_id, f"{pe('err')} Hesabiniz sistemden engellenmistir.")
        return
    if is_maintenance_enabled() and not is_user_admin(user_id):
        send_message(chat_id, MAINTENANCE_NOTICE_TEXT)
        return

    doc = msg.get("document") or {}
    file_id = doc.get("file_id", "")
    file_name = doc.get("file_name") or "uploaded_file.py"
    ext = Path(file_name).suffix.lower()
    if file_name == ".env":
        ext = ".env"

    st = _get_user_state(user_id)
    if st and st.get("state") == "await_import_db_file" and is_user_admin(user_id):
        _clear_user_state(user_id)
        tmp_imp = Path(tempfile.mkdtemp(prefix=f"ragnar_imp_{user_id}_", dir=str(UPLOADS_ROOT)))
        imp_path = tmp_imp / Path(file_name).name
        ok_dl, dl_err = _download_telegram_file(file_id, imp_path)
        if ok_dl and imp_path.exists():
            if ext == ".json":
                shutil.copy2(imp_path, PERSISTED_STATE_JSON)
                DB_PATH.unlink(missing_ok=True)
                init_db()
            elif ext == ".db":
                shutil.copy2(imp_path, DB_PATH)
                init_db()
            send_message(chat_id, f"{pe('ok')} Veritabani / JSON yedegi ice aktarildi.")
        else:
            send_message(chat_id, f"{pe('err')} Ice aktarma basarisiz: {html.escape(dl_err)}")
        shutil.rmtree(tmp_imp, ignore_errors=True)
        return

    if st and st.get("state") == "await_tpl_code" and is_user_admin(user_id):
        _clear_user_state(user_id)
        tpl_title = str((st.get("data") or {}).get("title") or "Sablon")
        tmp_tpl = Path(tempfile.mkdtemp(prefix=f"ragnar_tpl_{user_id}_", dir=str(UPLOADS_ROOT)))
        tpl_file = tmp_tpl / Path(file_name).name
        ok_dl, dl_err = _download_telegram_file(file_id, tpl_file)
        if not ok_dl:
            shutil.rmtree(tmp_tpl, ignore_errors=True)
            send_message(chat_id, f"{pe('err')} Dosya indirilemedi: {html.escape(dl_err)}")
            return
        code_text = tpl_file.read_text(encoding="utf-8", errors="replace")
        shutil.rmtree(tmp_tpl, ignore_errors=True)
        entry_f = Path(file_name).name if ext == ".py" else "main.py"
        tpl_id = create_bot_template(
            title=tpl_title,
            description=tpl_title,
            entry_file=entry_f,
            source_code=code_text,
            required_vars="BOT_TOKEN,ADMIN_ID",
            created_by=user_id,
        )
        send_message(chat_id, f"{pe('ok')} Sablon eklendi: <b>{html.escape(tpl_title)}</b> (ID: <code>{tpl_id}</code>)")
        return

    tmp_work = Path(tempfile.mkdtemp(prefix=f"ragnar_up_{user_id}_", dir=str(UPLOADS_ROOT)))
    raw_path = tmp_work / Path(file_name).name
    ok_dl, dl_err = _download_telegram_file(file_id, raw_path)
    if not ok_dl:
        shutil.rmtree(tmp_work, ignore_errors=True)
        send_message(chat_id, f"{pe('err')} Dosya indirilemedi: {html.escape(dl_err)}")
        return

    if ext not in {".py", ".zip", ".env"}:
        send_message(
            chat_id,
            f"{pe('warn')} Desteklenen dosya turleri: <code>.py</code>, <code>.zip</code> ve <code>.env</code>.",
            reply_markup=_main_menu_only_keyboard(),
        )
        shutil.rmtree(tmp_work, ignore_errors=True)
        return

    replace_bot_id: Optional[int] = None
    if st and st.get("state") == "await_replace_file":
        replace_bot_id = int((st.get("data") or {}).get("bot_id", 0)) or None
        _clear_user_state(user_id)

    extract_dir = tmp_work / "extracted"
    extract_dir.mkdir(parents=True, exist_ok=True)

    if ext == ".zip":
        ok_zip, zip_msg = _safe_extract_zip(raw_path, extract_dir)
        if not ok_zip:
            send_message(chat_id, f"{pe('err')} {html.escape(zip_msg)}", reply_markup=_main_menu_only_keyboard())
            shutil.rmtree(tmp_work, ignore_errors=True)
            return
        entries = list(extract_dir.iterdir())
        if len(entries) == 1 and entries[0].is_dir():
            inner = entries[0]
            for sub in list(inner.iterdir()):
                shutil.move(str(sub), str(extract_dir / sub.name))
            shutil.rmtree(inner, ignore_errors=True)
        display_name = Path(file_name).stem
        src_label = "ZIP BOT"
    else:
        shutil.copy2(raw_path, extract_dir / raw_path.name)
        display_name = Path(file_name).stem or "EnvBot"
        src_label = "PY BOT" if ext == ".py" else "ENV DOSYA"

    _finalize_uploaded_bot_folder(
        chat_id=chat_id,
        user_id=user_id,
        staging_folder=extract_dir,
        display_name=display_name,
        replace_bot_id=replace_bot_id,
        source_label=src_label,
        uploaded_raw_file=raw_path,
    )
    shutil.rmtree(tmp_work, ignore_errors=True)


def handle_callback_query(cb: Dict[str, Any]) -> None:
    """Routes all inline keyboard callback actions cleanly."""
    cb_id = str(cb.get("id", ""))
    from_user = cb.get("from") or {}
    msg = cb.get("message") or {}
    chat = msg.get("chat") or {}
    user_id = int(from_user.get("id", 0))
    chat_id = int(chat.get("id", user_id))
    message_id = int(msg.get("message_id", 0))
    data = str(cb.get("data") or "")

    print(f"[CB] user={user_id} chat={chat_id} data={data!r}")
    ensure_user(user_id, from_user.get("username", ""), from_user.get("first_name", ""))

    if is_user_banned(user_id):
        answer_callback_query(cb_id, "Hesabiniz engellenmistir.", show_alert=True)
        return

    if is_maintenance_enabled() and not is_user_admin(user_id):
        answer_callback_query(cb_id, "Sistem bakim modunda.", show_alert=True)
        send_message(chat_id, MAINTENANCE_NOTICE_TEXT)
        return

    answer_callback_query(cb_id)

    if data.startswith("rev_ok:") or data.startswith("rev_no:"):
        if not is_user_admin(user_id):
            send_message(chat_id, f"{pe('err')} Bu islem sadece adminler icindir.")
            return
        is_approve = data.startswith("rev_ok:")
        rev_id = data.split(":", 1)[1].strip()
        with state_lock:
            item = pending_review_items.pop(rev_id, None)
        if not item:
            send_message(chat_id, f"{pe('warn')} Bu dosya icin inceleme kaydi bulunamadi veya zaten islendi.")
            return
        held_dir = Path(str(item.get("held_dir") or ""))
        held_raw_s = str(item.get("held_raw") or "")
        held_raw = Path(held_raw_s) if held_raw_s and Path(held_raw_s).exists() else None
        if is_approve and held_dir.exists():
            _admit_folder_as_bot(
                chat_id=int(item["chat_id"]),
                user_id=int(item["user_id"]),
                staging_folder=held_dir,
                display_name=str(item.get("display_name") or "Bot"),
                entry_override=str(item.get("entry_override") or "") or None,
                manual_token=str(item.get("manual_token") or "") or None,
                replace_bot_id=item.get("replace_bot_id"),
                source_label=str(item.get("source_label") or "ONAYLANAN BOT"),
                uploaded_raw_file=held_raw,
                force_admit=True,
            )
            send_message(chat_id, f"{pe('ok')} Dosya admin tarafindan <b>ONAYLANDI</b> ve sisteme eklendi.")
        else:
            send_message(chat_id, f"{pe('err')} Dosya admin tarafindan <b>REDDEDILDI</b>.")
        shutil.rmtree(held_dir, ignore_errors=True)
        return

    if data.startswith("ai_del_id:"):
        if not is_user_admin(user_id):
            send_message(chat_id, f"{pe('err')} Yetkiniz yok.")
            return
        kid = int(data.split(":", 1)[1])
        ok_d = delete_ai_api_key_by_id(kid)
        txt_k, kb_k = build_ai_api_delete_menu()
        banner = f"{pe('ok')} AI API silindi." if ok_d else f"{pe('err')} Kayit bulunamadi."
        edit_message_text(chat_id, message_id, f"{banner}\n\n{txt_k}", reply_markup=kb_k)
        return

    if data.startswith("adm_msg_user:"):
        if not is_user_admin(user_id):
            send_message(chat_id, f"{pe('err')} Bu islem sadece adminler icindir.")
            return
        target_uid = int(data.split(":", 1)[1])
        target_u = get_user(target_uid) or {}
        t_name = target_u.get("first_name") or str(target_uid)
        _set_user_state(user_id, "await_adm_dm_user", {"target_user_id": target_uid})
        kb = style_buttons([[make_btn("Iptal", callback_data="menu:admin", style="danger", emoji_key="back")]])
        edit_message_text(
            chat_id,
            message_id,
            f"{pe('admin_contact')} <b>Kullaniciya Mesaj Gonder</b>\n"
            f"{pe('profile')} <b>Hedef:</b> {html.escape(t_name)} (<code>{target_uid}</code>)\n\n"
            f"Gondermek istediginiz mesaji yazin:",
            reply_markup=kb,
        )
        return

    if data in {"menu:main", "menu:start"}:
        _clear_user_state(user_id)
        txt, kb = build_main_menu(user_id)
        edit_message_text(chat_id, message_id, txt, reply_markup=kb)
    elif data == "menu:bots":
        txt, kb = build_bots_list_view(user_id)
        edit_message_text(chat_id, message_id, txt, reply_markup=kb)
    elif data == "menu:botfile_pick":
        bots = get_all_bots() if is_user_admin(user_id) else get_user_bots(user_id)
        _set_user_state(user_id, "await_pick_bot_file")
        kb = _build_bot_selector_keyboard(bots, action_prefix="bot_getfile", back_cb="menu:main")
        edit_message_text(
            chat_id,
            message_id,
            f"{pe('replace_bot')} <b>Bot Dosyasi Al</b>\n\nBot <b>ID</b>'sini yazin veya asagidaki butondan secin:",
            reply_markup=kb,
        )
    elif data == "menu:upload":
        _set_user_state(user_id, "await_bot_upload_or_repo")
        edit_message_text(
            chat_id,
            message_id,
            UPLOAD_RULES_TEXT,
            reply_markup=_main_menu_only_keyboard(),
        )
    elif data == "menu:templates":
        txt, kb = build_templates_view(user_id)
        edit_message_text(chat_id, message_id, txt, reply_markup=kb)
    elif data == "menu:packages":
        txt, kb = build_packages_view(user_id, buy_mode=False)
        edit_message_text(chat_id, message_id, txt, reply_markup=kb)
    elif data == "menu:buy":
        txt, kb = build_packages_view(user_id, buy_mode=True)
        edit_message_text(chat_id, message_id, txt, reply_markup=kb)
    elif data == "menu:promo":
        _set_user_state(user_id, "await_promo_code")
        kb = style_buttons([[make_btn("Iptal", callback_data="menu:main", style="danger", emoji_key="back")]])
        edit_message_text(
            chat_id,
            message_id,
            f"{pe('promo')} <b>Promosyon Kodu</b>\n\nKodu yazin (ornek: <code>RAGNARSLOT1</code>):",
            reply_markup=kb,
        )
    elif data == "menu:profile":
        txt, kb = build_profile_view(user_id)
        edit_message_text(chat_id, message_id, txt, reply_markup=kb)
    elif data == "menu:stats":
        txt, kb = build_stats_view()
        edit_message_text(chat_id, message_id, txt, reply_markup=kb)
    elif data == "menu:features":
        txt, kb = build_features_view(user_id)
        edit_message_text(chat_id, message_id, txt, reply_markup=kb)
    elif data == "menu:contact":
        _set_user_state(user_id, "await_support_msg")
        kb = style_buttons([[make_btn("Iptal", callback_data="menu:main", style="danger", emoji_key="back")]])
        edit_message_text(
            chat_id,
            message_id,
            f"{pe('admin_contact')} <b>Admin Iletisim</b>\n\nAdmin ID: <code>{MAIN_ADMIN_ID}</code>\nMesajinizi yazin:",
            reply_markup=kb,
        )
    elif data == "menu:admin":
        if not is_user_admin(user_id):
            send_message(chat_id, f"{pe('err')} Bu panele erisim yetkiniz yok.")
            return
        txt, kb = build_admin_panel_view()
        edit_message_text(chat_id, message_id, txt, reply_markup=kb)

    elif data.startswith("buy_pkg:"):
        pkg_name = data.split(":", 1)[1]
        ok_inv, inv_msg = send_invoice_stars(chat_id, pkg_name)
        if not ok_inv or pkg_name == "Eco":
            send_message(chat_id, inv_msg)

    elif data.startswith("bot_detail:"):
        bot_id = int(data.split(":", 1)[1])
        view = build_bot_detail_view(bot_id)
        if not view:
            send_message(chat_id, f"{pe('err')} Bot bulunamadi.")
            return
        edit_message_text(chat_id, message_id, view[0], reply_markup=view[1])

    elif data.startswith("bot_upd_id:"):
        bot_id = int(data.split(":", 1)[1])
        bot = get_bot_by_id(bot_id)
        if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
            send_message(chat_id, f"{pe('err')} Bu botun kimligini guncelleme yetkiniz yok.")
            return
        active_tok = str(bot.get("bot_token") or "").strip()
        if not active_tok:
            toks = extract_tokens_from_folder(Path(str(bot.get("folder_path") or "")))
            active_tok = toks[0] if toks else ""
        cmd_count, ai_sum = auto_configure_bot_identity(
            active_tok,
            Path(str(bot.get("folder_path") or "")),
            str(bot.get("name") or "Bot"),
            str(bot.get("entry_file") or "main.py"),
        )
        with db_lock:
            conn = get_conn()
            try:
                conn.execute("UPDATE bots SET ai_summary = ? WHERE id = ?", (ai_sum, bot_id))
                conn.commit()
            finally:
                conn.close()
        view = build_bot_detail_view(bot_id)
        upd_banner = f"{pe('ok')} AI aciklamasi ve <b>{cmd_count}</b> komut guncellendi."
        if view:
            edit_message_text(chat_id, message_id, f"{upd_banner}\n\n{view[0]}", reply_markup=view[1])
        else:
            send_message(chat_id, upd_banner)

    elif data.startswith("bot_chg_token:"):
        bot_id = int(data.split(":", 1)[1])
        bot = get_bot_by_id(bot_id)
        if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
            send_message(chat_id, f"{pe('err')} Bu botun tokenini degistirme yetkiniz yok.")
            return
        kb = style_buttons(
            [
                [
                    make_btn("Eski Tokeni Revoke Et ve Degistir", callback_data=f"bot_tok_mode:{bot_id}:revoke", style="danger", emoji_key="key"),
                ],
                [
                    make_btn("Revoke Etmeden Sadece Degistir", callback_data=f"bot_tok_mode:{bot_id}:keep", style="primary", emoji_key="restart_bot"),
                ],
                [make_btn("Geri", callback_data=f"bot_detail:{bot_id}", style="primary", emoji_key="back")],
            ]
        )
        edit_message_text(
            chat_id,
            message_id,
            f"{pe('key')} <b>Token Degistir (Bot #{bot_id})</b>\n\nEski token ne yapilsin?",
            reply_markup=kb,
        )

    elif data.startswith("bot_tok_mode:"):
        parts_t = data.split(":")
        bot_id = int(parts_t[1])
        revoke_mode = (parts_t[2] == "revoke") if len(parts_t) > 2 else False
        _set_user_state(user_id, "await_new_bot_token", {"bot_id": bot_id, "revoke_old": revoke_mode})
        kb = style_buttons([[make_btn("Iptal", callback_data=f"bot_detail:{bot_id}", style="danger", emoji_key="back")]])
        mode_lbl = "Eski token revoke edilip" if revoke_mode else "Yeni"
        edit_message_text(
            chat_id,
            message_id,
            f"{pe('key')} <b>{mode_lbl} BOT_TOKEN Girin (Bot #{bot_id})</b>\n\nYeni tokeni yazin:",
            reply_markup=kb,
        )

    elif data.startswith("bot_getfile:") or data.startswith("adm_bot_file:"):
        bot_id = int(data.split(":", 1)[1])
        bot = get_bot_by_id(bot_id)
        if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
            send_message(chat_id, f"{pe('err')} Bu botun dosyasina erisim yetkiniz yok.")
            return
        _send_bot_file_to_chat(chat_id, bot_id)

    elif data.startswith("bot_start:"):
        bot_id = int(data.split(":", 1)[1])
        _, msg_s = start_bot_process(bot_id)
        view = build_bot_detail_view(bot_id)
        if view:
            edit_message_text(chat_id, message_id, f"{msg_s}\n\n{view[0]}", reply_markup=view[1])
        else:
            send_message(chat_id, msg_s)

    elif data.startswith("bot_stop:"):
        bot_id = int(data.split(":", 1)[1])
        _, msg_s = stop_bot_process(bot_id)
        view = build_bot_detail_view(bot_id)
        if view:
            edit_message_text(chat_id, message_id, f"{msg_s}\n\n{view[0]}", reply_markup=view[1])
        else:
            send_message(chat_id, msg_s)

    elif data.startswith("bot_restart:"):
        bot_id = int(data.split(":", 1)[1])
        _, msg_s = restart_bot_process(bot_id)
        view = build_bot_detail_view(bot_id)
        if view:
            edit_message_text(chat_id, message_id, f"{msg_s}\n\n{view[0]}", reply_markup=view[1])
        else:
            send_message(chat_id, msg_s)

    elif data.startswith("bot_logs:"):
        bot_id = int(data.split(":", 1)[1])
        logs_txt = read_bot_logs(bot_id, lines=40)
        kb = style_buttons(
            [
                [
                    make_btn("Log Sil", callback_data=f"bot_clear_logs:{bot_id}", style="danger", emoji_key="delete_bot"),
                    make_btn("Yenile", callback_data=f"bot_logs:{bot_id}", style="primary", emoji_key="restart_bot"),
                ],
                [make_btn("Bot Detayi", callback_data=f"bot_detail:{bot_id}", style="primary", emoji_key="back")],
            ]
        )
        edit_message_text(
            chat_id,
            message_id,
            f"{pe('logs_bot')} <b>Bot Loglari (ID: {bot_id})</b>\n<pre>{html.escape(logs_txt)}</pre>",
            reply_markup=kb,
        )

    elif data.startswith("bot_clear_logs:"):
        bot_id = int(data.split(":", 1)[1])
        bot = get_bot_by_id(bot_id)
        if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
            send_message(chat_id, f"{pe('err')} Bu botun loglarini silme yetkiniz yok.")
            return
        _, clr_msg = clear_bot_logs(bot_id)
        kb = style_buttons(
            [
                [make_btn("Loglar", callback_data=f"bot_logs:{bot_id}", style="primary", emoji_key="logs_bot")],
                [make_btn("Bot Detayi", callback_data=f"bot_detail:{bot_id}", style="primary", emoji_key="back")],
            ]
        )
        edit_message_text(chat_id, message_id, clr_msg, reply_markup=kb)

    elif data.startswith("bot_replace:"):
        bot_id = int(data.split(":", 1)[1])
        _set_user_state(user_id, "await_replace_file", {"bot_id": bot_id})
        kb = style_buttons([[make_btn("Iptal", callback_data=f"bot_detail:{bot_id}", style="danger", emoji_key="back")]])
        edit_message_text(
            chat_id,
            message_id,
            f"{pe('replace_bot')} <b>Bot Dosyasi Degistir (ID: {bot_id})</b>\n\nYeni <code>.py</code> veya <code>.zip</code> dosyasini gonderin:",
            reply_markup=kb,
        )

    elif data.startswith("bot_pip:"):
        bot_id = int(data.split(":", 1)[1])
        _set_user_state(user_id, "await_pip_pkg", {"bot_id": bot_id})
        kb = style_buttons([[make_btn("Iptal", callback_data=f"bot_detail:{bot_id}", style="danger", emoji_key="back")]])
        edit_message_text(
            chat_id,
            message_id,
            f"{pe('pip_bot')} <b>Pip Paket Yukle (ID: {bot_id})</b>\n\nPaket adini yazin (ornek: <code>python-telegram-bot</code> veya <code>telegram</code>):",
            reply_markup=kb,
        )

    elif data.startswith("bot_ask_del:"):
        bot_id = int(data.split(":", 1)[1])
        view = build_delete_confirm_view(bot_id, back_cb=f"bot_detail:{bot_id}")
        if view:
            edit_message_text(chat_id, message_id, view[0], reply_markup=view[1])

    elif data.startswith("bot_del_yes:"):
        bot_id = int(data.split(":", 1)[1])
        ok_d, msg_d = delete_bot_completely(bot_id)
        txt, kb = build_bots_list_view(user_id)
        prefix = f"{pe('ok')} {msg_d}\n\n" if ok_d else f"{pe('err')} {msg_d}\n\n"
        edit_message_text(chat_id, message_id, prefix + txt, reply_markup=kb)

    elif data == "tpl_add":
        if not is_user_admin(user_id):
            send_message(chat_id, f"{pe('err')} Sadece adminler sablon ekleyebilir.")
            return
        _set_user_state(user_id, "await_tpl_title")
        edit_message_text(
            chat_id,
            message_id,
            f"{pe('templates')} <b>Yeni Sablon Ekle</b>\n\nSablon basligini yazin:",
            reply_markup=_main_menu_only_keyboard(),
        )

    elif data.startswith("tpl_del:"):
        if not is_user_admin(user_id):
            send_message(chat_id, f"{pe('err')} Sadece adminler sablon silebilir.")
            return
        tpl_id = int(data.split(":", 1)[1])
        delete_bot_template(tpl_id)
        txt, kb = build_templates_view(user_id)
        edit_message_text(chat_id, message_id, f"{pe('ok')} Sablon #{tpl_id} silindi.\n\n{txt}", reply_markup=kb)

    elif data.startswith("tpl_use:"):
        tpl_id = int(data.split(":", 1)[1])
        tpl = get_bot_template(tpl_id)
        if not tpl:
            send_message(chat_id, f"{pe('err')} Sablon bulunamadi.")
            return
        ch_vars = detect_channel_vars_in_code(tpl.get("source_code") or "")
        _set_user_state(
            user_id,
            "await_tpl_token",
            {"tpl_id": tpl_id, "channel_vars": ch_vars},
        )
        edit_message_text(
            chat_id,
            message_id,
            f"{pe('templates')} <b>Sablon: {html.escape(tpl['title'])}</b>\n\n"
            f"1/2 — Botun <b>BOT_TOKEN</b> degerini girin:",
            reply_markup=_main_menu_only_keyboard(),
        )

    elif data.startswith("adm:"):
        if not is_user_admin(user_id):
            send_message(chat_id, f"{pe('err')} Admin yetkisi gerekli.")
            return
        action = data.split(":", 1)[1]
        if action == "maint_on":
            set_setting("maintenance_mode", "1")
            txt, kb = build_admin_panel_view()
            edit_message_text(chat_id, message_id, f"{pe('ok')} <b>Bakim Modu ACIK</b>\n\n{txt}", reply_markup=kb)
        elif action == "maint_off":
            set_setting("maintenance_mode", "0")
            txt, kb = build_admin_panel_view()
            edit_message_text(chat_id, message_id, f"{pe('ok')} <b>Bakim Modu KAPALI</b>\n\n{txt}", reply_markup=kb)
        elif action == "ai_add":
            _set_user_state(user_id, "await_adm_ai_add")
            edit_message_text(
                chat_id,
                message_id,
                f"{pe('key')} <b>Yeni NVIDIA NIM AI API Ekle</b>\n\n"
                f"Format: <code>API Adi|nvapi-...</code>\n"
                f"Ornek: <code>Api 2|nvapi-xxxxxxxxxxxx</code>",
                reply_markup=_main_menu_only_keyboard(),
            )
        elif action == "ai_del_menu":
            txt_k, kb_k = build_ai_api_delete_menu()
            edit_message_text(chat_id, message_id, txt_k, reply_markup=kb_k)
        elif action == "gh_sync":
            export_state_to_json_and_restore_if_needed(push_github=False)
            snap_raw = PERSISTED_STATE_JSON.read_text(encoding="utf-8") if PERSISTED_STATE_JSON.exists() else "{}"
            ok_gh, gh_msg = sync_state_to_github_if_configured(snap_raw)
            txt, kb = build_admin_panel_view()
            edit_message_text(chat_id, message_id, f"{pe('ok') if ok_gh else pe('warn')} {html.escape(gh_msg)}\n\n{txt}", reply_markup=kb)
        elif action == "gh_set":
            _set_user_state(user_id, "await_adm_gh_set")
            edit_message_text(
                chat_id,
                message_id,
                f"{pe('link')} <b>GitHub Senkronizasyon Ayarla</b>\n\n"
                f"Format: <code>sahip/repo|github_pat_token</code>",
                reply_markup=_main_menu_only_keyboard(),
            )
        elif action == "miniapp_url":
            _set_user_state(user_id, "await_adm_miniapp_url")
            edit_message_text(
                chat_id,
                message_id,
                f"{pe('miniapp')} <b>MiniApp HTTPS URL Ayarla</b>\n\n"
                f"Mevcut: <code>{html.escape(get_miniapp_url())}</code>\n"
                f"Yeni HTTPS adresini yazin:",
                reply_markup=_main_menu_only_keyboard(),
            )
        elif action == "repair_all":
            repaired_cnt = 0
            for b in get_all_bots():
                bid = int(b["id"])
                bfolder = Path(str(b.get("folder_path") or ""))
                dbf, js = create_unique_bot_database(bid, str(b.get("name") or "Bot"), bfolder, int(b.get("owner_id") or 0), str(b.get("bot_token") or ""), str(b.get("ai_summary") or ""))
                with db_lock:
                    conn = get_conn()
                    try:
                        conn.execute("UPDATE bots SET db_file = ?, json_snapshot = ? WHERE id = ?", (dbf, js, bid))
                        conn.commit()
                    finally:
                        conn.close()
                repaired_cnt += 1
            export_state_to_json_and_restore_if_needed()
            txt, kb = build_admin_panel_view()
            edit_message_text(chat_id, message_id, f"{pe('ok')} <b>{repaired_cnt}</b> botun DB + JSON dosyasi onarildi.\n\n{txt}", reply_markup=kb)
        elif action == "all_bots":
            txt, kb = build_all_bots_admin_view()
            edit_message_text(chat_id, message_id, txt, reply_markup=kb)
        elif action == "pick_file":
            bots = get_all_bots()
            _set_user_state(user_id, "await_pick_bot_file")
            kb = _build_bot_selector_keyboard(bots, action_prefix="adm_bot_file", back_cb="menu:admin")
            edit_message_text(
                chat_id,
                message_id,
                f"{pe('replace_bot')} <b>Bot Dosyasi Indir</b>\n\nBot ID yazin veya secin:",
                reply_markup=kb,
            )
        elif action == "pick_logs":
            bots = get_all_bots()
            _set_user_state(user_id, "await_adm_bot_logs_id")
            kb = _build_bot_selector_keyboard(bots, action_prefix="bot_logs", back_cb="menu:admin")
            edit_message_text(
                chat_id,
                message_id,
                f"{pe('logs_bot')} <b>Bot Loglari</b>\n\nLoglarini gormek istediginiz botun ID'sini yazin veya secin:",
                reply_markup=kb,
            )
        elif action == "del_bot_id":
            bots = get_all_bots()
            _set_user_state(user_id, "await_adm_del_bot_id")
            kb = _build_bot_selector_keyboard(bots, action_prefix="bot_ask_del", back_cb="menu:admin")
            edit_message_text(
                chat_id,
                message_id,
                f"{pe('delete_bot')} <b>Bot Sil (ID ile)</b>\n\nSilmek istediginiz botun ID'sini yazin veya secin:",
                reply_markup=kb,
            )
        elif action == "start_all":
            bots = get_all_bots()
            for b in bots:
                start_bot_process(int(b["id"]))
            txt, kb = build_admin_panel_view()
            edit_message_text(chat_id, message_id, f"{pe('ok')} {len(bots)} bot baslatildi.\n\n{txt}", reply_markup=kb)
        elif action == "stop_all":
            bots = get_all_bots()
            for b in bots:
                stop_bot_process(int(b["id"]))
            txt, kb = build_admin_panel_view()
            edit_message_text(chat_id, message_id, f"{pe('ok')} {len(bots)} bot durduruldu.\n\n{txt}", reply_markup=kb)
        elif action == "add_admin":
            _set_user_state(user_id, "await_adm_add_admin")
            edit_message_text(chat_id, message_id, f"{pe('admin_panel')} Admin yapilacak <b>User ID</b> yazin:", reply_markup=_main_menu_only_keyboard())
        elif action == "rem_admin":
            _set_user_state(user_id, "await_adm_rem_admin")
            edit_message_text(chat_id, message_id, f"{pe('admin_panel')} Adminligi alinacak <b>User ID</b> yazin:", reply_markup=_main_menu_only_keyboard())
        elif action == "ban":
            _set_user_state(user_id, "await_adm_ban")
            edit_message_text(chat_id, message_id, f"{pe('stop_bot')} Banlanacak <b>User ID</b> yazin:", reply_markup=_main_menu_only_keyboard())
        elif action == "unban":
            _set_user_state(user_id, "await_adm_unban")
            edit_message_text(chat_id, message_id, f"{pe('start_bot')} Banini kaldirmak istediginiz <b>User ID</b> yazin:", reply_markup=_main_menu_only_keyboard())
        elif action == "exempt":
            _set_user_state(user_id, "await_adm_exempt")
            edit_message_text(chat_id, message_id, f"{pe('confirm')} Tarama muafiyeti verilecek <b>User ID</b> yazin:", reply_markup=_main_menu_only_keyboard())
        elif action == "slots":
            _set_user_state(user_id, "await_adm_slots")
            edit_message_text(chat_id, message_id, f"{pe('upload_bot')} Format: <code>USER_ID SLOT_SAYISI</code>", reply_markup=_main_menu_only_keyboard())
        elif action == "pkg":
            _set_user_state(user_id, "await_adm_pkg")
            edit_message_text(chat_id, message_id, f"{pe('packages')} Format: <code>USER_ID Eco|Pro|Premium|Ultra</code>", reply_markup=_main_menu_only_keyboard())
        elif action == "promo":
            _set_user_state(user_id, "await_adm_promo")
            edit_message_text(chat_id, message_id, f"{pe('promo')} Format: <code>KOD|slot|1|50</code> veya <code>KOD|pkg|Pro|20</code>", reply_markup=_main_menu_only_keyboard())
        elif action == "broadcast":
            _set_user_state(user_id, "await_adm_broadcast")
            edit_message_text(chat_id, message_id, f"{pe('admin_contact')} Tum kullanicilara gonderilecek duyuru metnini yazin:", reply_markup=_main_menu_only_keyboard())
        elif action == "cmds":
            kb = style_buttons([[make_btn("Admin Panel", callback_data="menu:admin", style="primary", emoji_key="back")]])
            edit_message_text(chat_id, message_id, build_admin_commands_text(), reply_markup=kb)


def _handle_state_text_input(chat_id: int, user_id: int, text: str, st: Dict[str, Any]) -> bool:
    """Processes stateful multi-step text inputs. Returns True if consumed."""
    state_name = st.get("state")
    data = st.get("data") or {}
    clean = text.strip()

    if state_name == "await_bot_upload_or_repo":
        _clear_user_state(user_id)
        if REPO_URL_REGEX.match(clean):
            send_message(chat_id, f"{pe('link')} Repo indiriliyor ve taraniyor...")
            tmp_repo = Path(tempfile.mkdtemp(prefix=f"ragnar_repo_{user_id}_", dir=str(UPLOADS_ROOT)))
            ok_r, msg_r = fetch_repo_into_folder(clean, tmp_repo)
            if not ok_r:
                shutil.rmtree(tmp_repo, ignore_errors=True)
                send_message(chat_id, f"{pe('err')} {html.escape(msg_r)}", reply_markup=_main_menu_only_keyboard())
                return True
            repo_name = clean.rstrip("/").split("/")[-1] or "RepoBot"
            _finalize_uploaded_bot_folder(
                chat_id=chat_id,
                user_id=user_id,
                staging_folder=tmp_repo,
                display_name=repo_name,
                source_label="REPO BOT",
            )
            shutil.rmtree(tmp_repo, ignore_errors=True)
            return True
        send_message(chat_id, UPLOAD_RULES_TEXT, reply_markup=_main_menu_only_keyboard())
        return True

    if state_name == "await_pick_bot_file":
        _clear_user_state(user_id)
        digits = re.findall(r"\d+", clean)
        if not digits:
            send_message(chat_id, f"{pe('warn')} Gecerli bir Bot ID girin.")
            return True
        bid = int(digits[0])
        bot = get_bot_by_id(bid)
        if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
            send_message(chat_id, f"{pe('err')} Bot #{bid} bulunamadi veya yetkiniz yok.")
            return True
        _send_bot_file_to_chat(chat_id, bid)
        return True

    if state_name == "await_adm_bot_logs_id":
        _clear_user_state(user_id)
        digits = re.findall(r"\d+", clean)
        if not digits:
            send_message(chat_id, f"{pe('warn')} Gecerli bir Bot ID girin.")
            return True
        bid = int(digits[0])
        logs_txt = read_bot_logs(bid, lines=40)
        send_message(chat_id, f"{pe('logs_bot')} <b>Bot #{bid} Loglari</b>\n<pre>{html.escape(logs_txt)}</pre>")
        return True

    if state_name == "await_adm_del_bot_id":
        _clear_user_state(user_id)
        digits = re.findall(r"\d+", clean)
        if not digits:
            send_message(chat_id, f"{pe('warn')} Gecerli bir Bot ID girin.")
            return True
        bid = int(digits[0])
        view = build_delete_confirm_view(bid, back_cb="menu:admin")
        if view:
            send_message(chat_id, view[0], reply_markup=view[1])
        else:
            send_message(chat_id, f"{pe('err')} Bot #{bid} bulunamadi.")
        return True

    if state_name == "await_bot_token":
        _clear_user_state(user_id)
        staging_str = str(data.get("staging_folder") or "")
        staging_dir = Path(staging_str) if staging_str else None
        if not staging_dir or not staging_dir.exists():
            send_message(chat_id, f"{pe('err')} Yukleme oturumu zaman asimina ugradi. Dosyayi tekrar gonderin.")
            return True
        if not TOKEN_REGEX.match(clean):
            send_message(chat_id, f"{pe('err')} Token formati gecersiz. Ornek: <code>123456789:ABCdef_GhijKLMnopQRSTuvwxYZ</code>")
            shutil.rmtree(staging_dir, ignore_errors=True)
            return True
        _admit_folder_as_bot(
            chat_id=chat_id,
            user_id=user_id,
            staging_folder=staging_dir,
            display_name=str(data.get("display_name") or "Bot"),
            entry_override=str(data.get("entry_override") or "") or None,
            manual_token=clean,
            replace_bot_id=data.get("replace_bot_id"),
            source_label=str(data.get("source_label") or "BOT DOSYASI"),
            force_admit=is_user_scan_exempt(user_id),
        )
        shutil.rmtree(staging_dir, ignore_errors=True)
        return True

    if state_name == "await_new_bot_token":
        _clear_user_state(user_id)
        bot_id = int(data.get("bot_id", 0))
        revoke_old = bool(data.get("revoke_old", False))
        bot = get_bot_by_id(bot_id)
        if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
            send_message(chat_id, f"{pe('err')} Yetkiniz yok veya bot bulunamadi.")
            return True
        if not TOKEN_REGEX.match(clean):
            send_message(chat_id, f"{pe('err')} Gecersiz token formati.")
            return True

        ok_me, me_info = verify_bot_token_remote(clean)
        if not ok_me:
            send_message(chat_id, f"{pe('err')} Yeni token Telegram tarafinda dogrulanamadi (getMe basarisiz).")
            return True

        old_token = str(bot.get("bot_token") or "").strip()
        revoke_note = ""
        if revoke_old and old_token and old_token != clean:
            ok_rev, rev_msg = revoke_bot_token_remote(old_token)
            revoke_note = f"\n{pe('key')} {html.escape(rev_msg)}" if ok_rev else f"\n{pe('warn')} {html.escape(rev_msg)}"

        new_uname = f"@{me_info.get('username')}" if me_info.get("username") else str(bot.get("bot_username") or "")
        new_name = str(me_info.get("first_name") or bot.get("name") or "Bot")
        update_bot_credentials(bot_id, clean, new_name, new_uname)
        _sync_token_into_folder_files(Path(str(bot.get("folder_path") or "")), clean)
        _, r_msg = restart_bot_process(bot_id)
        view = build_bot_detail_view(bot_id)
        banner = f"{pe('ok')} Bot #{bot_id} tokeni guncellendi ({html.escape(new_uname)}).{revoke_note}\n{r_msg}"
        if view:
            send_message(chat_id, f"{banner}\n\n{view[0]}", reply_markup=view[1])
        else:
            send_message(chat_id, banner)
        return True

    if state_name == "await_pip_pkg":
        _clear_user_state(user_id)
        bot_id = int(data.get("bot_id", 0))
        worker_pool.submit(install_pip_package_live, chat_id, bot_id, clean, user_id)
        return True

    if state_name == "await_promo_code":
        _clear_user_state(user_id)
        _, msg_p = redeem_promo_code(user_id, clean)
        send_message(chat_id, msg_p)
        return True

    if state_name == "await_support_msg":
        _clear_user_state(user_id)
        ticket_id = record_support_ticket(user_id, clean)
        send_message(chat_id, f"{pe('ok')} Destek talebiniz (<code>#{ticket_id}</code>) adminlere iletildi.")
        u = get_user(user_id) or {}
        uname = f"@{u['username']}" if u.get("username") else "-"
        adm_kb = style_buttons(
            [[make_btn("O Kisiye Yaz", callback_data=f"adm_msg_user:{user_id}", style="success", emoji_key="admin_contact")]]
        )
        for adm_id in get_admin_user_ids():
            send_message(
                adm_id,
                f"{pe('admin_contact')} <b>Yeni Destek Mesaji (#{ticket_id})</b>\n"
                f"{pe('profile')} <b>Gonderen:</b> {html.escape(u.get('first_name') or 'Kullanici')} ({html.escape(uname)}) | ID: <code>{user_id}</code>\n"
                f"{pe('my_bots')} <b>Mesaj:</b>\n{html.escape(clean)}",
                reply_markup=adm_kb,
            )
        return True

    if state_name == "await_adm_dm_user":
        _clear_user_state(user_id)
        target_uid = int(data.get("target_user_id", 0))
        if target_uid <= 0:
            send_message(chat_id, f"{pe('err')} Gecersiz kullanici ID.")
            return True
        sent = send_message(
            target_uid,
            f"{pe('admin_contact')} <b>Admin Mesaji</b>\n\n{html.escape(clean)}",
        )
        if sent:
            send_message(chat_id, f"{pe('ok')} Mesaj <code>{target_uid}</code> kullanicisina gonderildi.")
        else:
            send_message(chat_id, f"{pe('err')} Mesaj gonderilemedi (kullanici botu engellemis olabilir).")
        return True

    if state_name == "await_tpl_title":
        _set_user_state(user_id, "await_tpl_code", {"title": clean})
        send_message(
            chat_id,
            f"{pe('templates')} Sablon basligi: <b>{html.escape(clean)}</b>\n"
            f"Simdi sablon <code>.py</code> dosyasini gonderin veya Python kodunu yapistirin:",
        )
        return True

    if state_name == "await_tpl_code":
        _clear_user_state(user_id)
        tpl_title = str(data.get("title") or "Sablon")
        tpl_id = create_bot_template(
            title=tpl_title,
            description=tpl_title,
            entry_file="main.py",
            source_code=text,
            required_vars="BOT_TOKEN,ADMIN_ID",
            created_by=user_id,
        )
        send_message(chat_id, f"{pe('ok')} Sablon kaydedildi: <b>{html.escape(tpl_title)}</b> (ID: <code>{tpl_id}</code>)")
        return True

    if state_name == "await_tpl_token":
        tpl_id = int(data.get("tpl_id", 0))
        ch_vars = data.get("channel_vars") or []
        if not TOKEN_REGEX.match(clean):
            send_message(chat_id, f"{pe('err')} Gecersiz token formati. Lutfen gecerli bir <code>BOT_TOKEN</code> girin:")
            return True
        _set_user_state(
            user_id,
            "await_tpl_admin",
            {"tpl_id": tpl_id, "bot_token": clean, "channel_vars": ch_vars},
        )
        send_message(
            chat_id,
            f"{pe('key')} 2/2 — Botun <b>ADMIN_ID</b> degerini girin (veya kendi ID'niz icin <code>{user_id}</code> yazin):",
        )
        return True

    if state_name == "await_tpl_admin":
        tpl_id = int(data.get("tpl_id", 0))
        bot_tok = str(data.get("bot_token") or "")
        ch_vars = data.get("channel_vars") or []
        clean_adm = _sanitize_admin_id_value(clean, user_id)
        if ch_vars:
            _set_user_state(
                user_id,
                "await_tpl_channel",
                {"tpl_id": tpl_id, "bot_token": bot_tok, "admin_id": clean_adm, "channel_vars": ch_vars},
            )
            vars_lbl = ", ".join(f"<code>{html.escape(v)}</code>" for v in ch_vars)
            send_message(
                chat_id,
                f"{pe('link')} Kodda kanal degiskeni bulundu ({vars_lbl}).\n"
                f"Kanal ID veya <code>@kanal</code> girin (atlamak icin <code>-</code> yazin):",
            )
            return True
        _clear_user_state(user_id)
        ok_t, msg_t, new_bid = instantiate_bot_from_template(user_id, tpl_id, bot_tok, clean_adm, channel_id="")
        send_message(chat_id, msg_t)
        if ok_t and new_bid:
            start_bot_process(new_bid)
        return True

    if state_name == "await_tpl_channel":
        _clear_user_state(user_id)
        tpl_id = int(data.get("tpl_id", 0))
        bot_tok = str(data.get("bot_token") or "")
        adm_id_s = str(data.get("admin_id") or str(user_id))
        ch_val = "" if clean in {"-", "yok", "none"} else clean
        ok_t, msg_t, new_bid = instantiate_bot_from_template(user_id, tpl_id, bot_tok, adm_id_s, channel_id=ch_val)
        send_message(chat_id, msg_t)
        if ok_t and new_bid:
            start_bot_process(new_bid)
        return True

    if not is_user_admin(user_id):
        return False

    if state_name == "await_adm_ai_add":
        _clear_user_state(user_id)
        if "|" in clean:
            aname, akey = clean.split("|", 1)
        else:
            parts_a = clean.split(None, 1)
            aname = parts_a[0] if parts_a else "Api"
            akey = parts_a[1] if len(parts_a) > 1 else ""
        ok_a, msg_a = add_ai_api_key(aname, akey)
        send_message(chat_id, (pe("ok") if ok_a else pe("err")) + " " + msg_a)
        return True

    if state_name == "await_adm_gh_set":
        _clear_user_state(user_id)
        if "|" not in clean:
            send_message(chat_id, f"{pe('warn')} Format: <code>sahip/repo|github_pat_token</code>")
            return True
        gh_r, gh_t = [x.strip() for x in clean.split("|", 1)]
        set_setting("github_repo", gh_r)
        set_setting("github_token", gh_t)
        export_state_to_json_and_restore_if_needed(push_github=True)
        send_message(chat_id, f"{pe('ok')} GitHub ayari kaydedildi: <code>{html.escape(gh_r)}</code>")
        return True

    if state_name == "await_adm_miniapp_url":
        _clear_user_state(user_id)
        if not clean.startswith(("https://", "http://")):
            send_message(chat_id, f"{pe('warn')} Gecerli bir URL girin (ornek: <code>https://...</code>).")
            return True
        set_setting("miniapp_url", clean)
        send_message(chat_id, f"{pe('ok')} MiniApp URL guncellendi: <code>{html.escape(clean)}</code>")
        return True

    if state_name == "await_adm_add_admin":
        _clear_user_state(user_id)
        uid_t = int(clean)
        set_user_flag(uid_t, "is_admin", 1)
        set_user_flag(uid_t, "scan_exempt", 1)
        send_message(chat_id, f"{pe('ok')} <code>{uid_t}</code> admin yapildi.")
        return True

    if state_name == "await_adm_rem_admin":
        _clear_user_state(user_id)
        uid_t = int(clean)
        if uid_t == MAIN_ADMIN_ID:
            send_message(chat_id, f"{pe('err')} Ana admin yetkisi kaldirilamaz.")
            return True
        set_user_flag(uid_t, "is_admin", 0)
        send_message(chat_id, f"{pe('ok')} <code>{uid_t}</code> adminligi kaldirildi.")
        return True

    if state_name == "await_adm_ban":
        _clear_user_state(user_id)
        uid_t = int(clean)
        if uid_t == MAIN_ADMIN_ID:
            send_message(chat_id, f"{pe('err')} Ana admin banlanamaz.")
            return True
        set_user_flag(uid_t, "is_banned", 1)
        send_message(chat_id, f"{pe('ok')} <code>{uid_t}</code> banlandi.")
        return True

    if state_name == "await_adm_unban":
        _clear_user_state(user_id)
        uid_t = int(clean)
        set_user_flag(uid_t, "is_banned", 0)
        send_message(chat_id, f"{pe('ok')} <code>{uid_t}</code> banini kaldirildi.")
        return True

    if state_name == "await_adm_exempt":
        _clear_user_state(user_id)
        uid_t = int(clean)
        set_user_flag(uid_t, "scan_exempt", 1)
        send_message(chat_id, f"{pe('ok')} <code>{uid_t}</code> tarama muafiyeti verildi.")
        return True

    if state_name == "await_adm_slots":
        _clear_user_state(user_id)
        parts = clean.split()
        if len(parts) < 2:
            send_message(chat_id, f"{pe('warn')} Format: <code>USER_ID SLOT_SAYISI</code>")
            return True
        uid_t, delta_s = int(parts[0]), int(parts[1])
        new_s = add_extra_slots(uid_t, delta_s)
        send_message(chat_id, f"{pe('ok')} <code>{uid_t}</code> yeni ekstra slot: <b>{new_s}</b>")
        return True

    if state_name == "await_adm_pkg":
        _clear_user_state(user_id)
        parts = clean.split()
        if len(parts) < 2 or parts[1] not in PACKAGES:
            send_message(chat_id, f"{pe('warn')} Format: <code>USER_ID Eco|Pro|Premium|Ultra</code>")
            return True
        uid_t, pkg_n = int(parts[0]), parts[1]
        set_user_flag(uid_t, "package", pkg_n)
        send_message(chat_id, f"{pe('ok')} <code>{uid_t}</code> paketi <b>{pkg_n}</b> yapildi.")
        return True

    if state_name == "await_adm_promo":
        _clear_user_state(user_id)
        parts = [p.strip() for p in clean.split("|")]
        if len(parts) < 3:
            send_message(chat_id, f"{pe('warn')} Format: <code>KOD|slot|1|50</code>")
            return True
        p_code, p_type, p_val = parts[0], parts[1], parts[2]
        p_max = int(parts[3]) if len(parts) >= 4 and parts[3].isdigit() else 50
        create_promo_code(p_code, p_type, p_val, p_max)
        send_message(chat_id, f"{pe('ok')} Promo kodu olusturuldu: <code>{html.escape(p_code.upper())}</code>")
        return True

    if state_name == "await_adm_broadcast":
        _clear_user_state(user_id)
        users = get_all_users()
        sent_cnt = 0
        for u_row in users:
            uid_dest = int(u_row["user_id"])
            if send_message(uid_dest, f"{pe('admin_contact')} <b>Duyuru</b>\n\n{html.escape(clean)}"):
                sent_cnt += 1
        send_message(chat_id, f"{pe('ok')} Duyuru <b>{sent_cnt}/{len(users)}</b> kullaniciya gonderildi.")
        return True

    return False


def _handle_command(chat_id: int, user_id: int, raw_text: str) -> bool:
    """Handles slash commands for users and admins. Returns True if handled."""
    parts = raw_text.strip().split()
    if not parts:
        return False
    cmd = parts[0].split("@")[0].lower()
    args = parts[1:]

    if cmd in {"/start", "/menu"}:
        _clear_user_state(user_id)
        txt, kb = build_main_menu(user_id)
        send_message(chat_id, txt, reply_markup=kb)
        return True

    if cmd == "/bots":
        txt, kb = build_bots_list_view(user_id)
        send_message(chat_id, txt, reply_markup=kb)
        return True

    if cmd == "/packages":
        txt, kb = build_packages_view(user_id, buy_mode=False)
        send_message(chat_id, txt, reply_markup=kb)
        return True

    if cmd == "/buy":
        if args and args[0].capitalize() in PACKAGES:
            pkg_sel = args[0].capitalize()
            ok_i, msg_i = send_invoice_stars(chat_id, pkg_sel)
            if not ok_i or pkg_sel == "Eco":
                send_message(chat_id, msg_i)
        else:
            txt, kb = build_packages_view(user_id, buy_mode=True)
            send_message(chat_id, txt, reply_markup=kb)
        return True

    if cmd == "/promo":
        if args:
            _, msg_p = redeem_promo_code(user_id, args[0])
            send_message(chat_id, msg_p)
        else:
            _set_user_state(user_id, "await_promo_code")
            send_message(chat_id, f"{pe('promo')} Promosyon kodunu yazin:")
        return True

    if cmd == "/profile":
        txt, kb = build_profile_view(user_id)
        send_message(chat_id, txt, reply_markup=kb)
        return True

    if cmd == "/stats":
        txt, kb = build_stats_view()
        send_message(chat_id, txt, reply_markup=kb)
        return True

    if cmd == "/support":
        if args:
            tid = record_support_ticket(user_id, " ".join(args))
            send_message(chat_id, f"{pe('ok')} Destek talebi #<code>{tid}</code> iletildi.")
        else:
            _set_user_state(user_id, "await_support_msg")
            send_message(chat_id, f"{pe('admin_contact')} Adminlere iletilecek mesajinizi yazin:")
        return True

    if cmd == "/botfile":
        if not args or not args[0].isdigit():
            bots = get_all_bots() if is_user_admin(user_id) else get_user_bots(user_id)
            _set_user_state(user_id, "await_pick_bot_file")
            kb = _build_bot_selector_keyboard(bots, action_prefix="bot_getfile", back_cb="menu:main")
            send_message(
                chat_id,
                f"{pe('replace_bot')} Bot <b>ID</b>'sini yazin veya asagidaki butondan secin:",
                reply_markup=kb,
            )
            return True
        bid = int(args[0])
        bot = get_bot_by_id(bid)
        if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
            send_message(chat_id, f"{pe('err')} Bot #{bid} bulunamadi veya yetkiniz yok.")
            return True
        _send_bot_file_to_chat(chat_id, bid)
        return True

    if cmd in {"/startbot", "/stopbot", "/restartbot", "/logs"}:
        if not args or not args[0].isdigit():
            send_message(chat_id, f"{pe('warn')} Kullanim: <code>{html.escape(cmd)} &lt;bot_id&gt;</code>")
            return True
        bid = int(args[0])
        bot = get_bot_by_id(bid)
        if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
            send_message(chat_id, f"{pe('err')} Bot bulunamadi veya yetkiniz yok.")
            return True
        if cmd == "/startbot":
            _, m = start_bot_process(bid)
            send_message(chat_id, m)
        elif cmd == "/stopbot":
            _, m = stop_bot_process(bid)
            send_message(chat_id, m)
        elif cmd == "/restartbot":
            _, m = restart_bot_process(bid)
            send_message(chat_id, m)
        elif cmd == "/logs":
            send_message(chat_id, f"{pe('logs_bot')} <b>Loglar #{bid}</b>\n<pre>{html.escape(read_bot_logs(bid))}</pre>")
        return True

    if not is_user_admin(user_id):
        return False

    if cmd in {"/admin", "/adminhelp"}:
        if cmd == "/adminhelp":
            send_message(chat_id, build_admin_commands_text())
        else:
            txt, kb = build_admin_panel_view()
            send_message(chat_id, txt, reply_markup=kb)
        return True

    if cmd == "/allbots":
        txt, kb = build_all_bots_admin_view()
        send_message(chat_id, txt, reply_markup=kb)
        return True

    if cmd == "/githubsync":
        export_state_to_json_and_restore_if_needed(push_github=False)
        snap_raw = PERSISTED_STATE_JSON.read_text(encoding="utf-8") if PERSISTED_STATE_JSON.exists() else "{}"
        ok_gh, gh_msg = sync_state_to_github_if_configured(snap_raw)
        send_message(chat_id, (pe("ok") if ok_gh else pe("warn")) + " " + html.escape(gh_msg))
        return True

    if cmd == "/setgithub":
        raw_arg = " ".join(args).strip()
        if "|" not in raw_arg:
            send_message(chat_id, f"{pe('warn')} Kullanim: <code>/setgithub sahip/repo|token</code>")
            return True
        gh_r, gh_t = [x.strip() for x in raw_arg.split("|", 1)]
        set_setting("github_repo", gh_r)
        set_setting("github_token", gh_t)
        export_state_to_json_and_restore_if_needed(push_github=True)
        send_message(chat_id, f"{pe('ok')} GitHub ayarlandi: <code>{html.escape(gh_r)}</code>")
        return True

    if cmd == "/miniappurl":
        if not args or not args[0].startswith(("https://", "http://")):
            send_message(chat_id, f"{pe('warn')} Kullanim: <code>/miniappurl https://...</code>")
            return True
        set_setting("miniapp_url", args[0].strip())
        send_message(chat_id, f"{pe('ok')} MiniApp URL guncellendi: <code>{html.escape(args[0].strip())}</code>")
        return True

    if cmd == "/botinfo" and args and args[0].isdigit():
        b = get_bot_by_id(int(args[0]))
        if not b:
            send_message(chat_id, f"{pe('err')} Bot bulunamadi.")
            return True
        info_txt = (
            f"{pe('my_bots')} <b>Bot #{b['id']}</b>\n"
            f"Ad: {html.escape(b['name'])} | Sahip: <code>{b['owner_id']}</code>\n"
            f"Durum: {html.escape(b['status'])} | PID: <code>{b.get('pid') or '-'}</code>\n"
            f"Klasor: <code>{html.escape(b['folder_path'])}</code>\n"
            f"DB: <code>{html.escape(str(b.get('db_file') or '-'))}</code>"
        )
        send_message(chat_id, info_txt)
        return True

    if cmd == "/botlogs" and args and args[0].isdigit():
        bid = int(args[0])
        send_message(chat_id, f"{pe('logs_bot')} <b>Bot #{bid} Loglari</b>\n<pre>{html.escape(read_bot_logs(bid, 50))}</pre>")
        return True

    if cmd == "/clearlogs" and args and args[0].isdigit():
        _, c_msg = clear_bot_logs(int(args[0]))
        send_message(chat_id, c_msg)
        return True

    if cmd == "/delbotid" and args and args[0].isdigit():
        view = build_delete_confirm_view(int(args[0]), back_cb="menu:admin")
        if view:
            send_message(chat_id, view[0], reply_markup=view[1])
        else:
            send_message(chat_id, f"{pe('err')} Bot bulunamadi.")
        return True

    if cmd == "/startall":
        bots = get_all_bots()
        for b in bots:
            start_bot_process(int(b["id"]))
        send_message(chat_id, f"{pe('ok')} {len(bots)} bot baslatildi.")
        return True

    if cmd == "/stopall":
        bots = get_all_bots()
        for b in bots:
            stop_bot_process(int(b["id"]))
        send_message(chat_id, f"{pe('ok')} {len(bots)} bot durduruldu.")
        return True

    if cmd == "/restartall":
        bots = get_all_bots()
        for b in bots:
            restart_bot_process(int(b["id"]))
        send_message(chat_id, f"{pe('ok')} {len(bots)} bot yeniden baslatildi.")
        return True

    if cmd == "/users":
        users = get_all_users()
        lines = [f"{pe('profile')} <b>Kullanicilar ({len(users)})</b>\n"]
        for u_r in users[:30]:
            lines.append(
                f"<code>{u_r['user_id']}</code> | {html.escape(u_r.get('first_name') or '-')} "
                f"| {u_r.get('package')} | Slot+{u_r.get('extra_slots')}"
                f"{' [ADMIN]' if u_r.get('is_admin') else ''}"
                f"{' [BAN]' if u_r.get('is_banned') else ''}"
            )
        send_message(chat_id, "\n".join(lines))
        return True

    if cmd == "/userinfo" and args and args[0].isdigit():
        u_r = get_user(int(args[0]))
        if not u_r:
            send_message(chat_id, f"{pe('err')} Kullanici bulunamadi.")
            return True
        ubots = get_user_bots(int(args[0]))
        send_message(
            chat_id,
            f"{pe('profile')} <b>Kullanici <code>{u_r['user_id']}</code></b>\n"
            f"Ad: {html.escape(u_r.get('first_name') or '-')} (@{html.escape(u_r.get('username') or '-')})\n"
            f"Paket: {u_r.get('package')} | Ek Slot: {u_r.get('extra_slots')} | Bot Sayisi: {len(ubots)}",
        )
        return True

    if cmd == "/userbots" and args and args[0].isdigit():
        ubots = get_user_bots(int(args[0]))
        lines = [f"{pe('my_bots')} <b>Kullanici <code>{args[0]}</code> Botlari ({len(ubots)})</b>"]
        for b in ubots:
            lines.append(f"#{b['id']} - {html.escape(b['name'])} ({b['status']})")
        send_message(chat_id, "\n".join(lines))
        return True

    if cmd == "/ban" and args and args[0].isdigit():
        uid_t = int(args[0])
        if uid_t == MAIN_ADMIN_ID:
            send_message(chat_id, f"{pe('err')} Ana admin banlanamaz.")
            return True
        set_user_flag(uid_t, "is_banned", 1)
        send_message(chat_id, f"{pe('ok')} <code>{uid_t}</code> banlandi.")
        return True

    if cmd == "/unban" and args and args[0].isdigit():
        set_user_flag(int(args[0]), "is_banned", 0)
        send_message(chat_id, f"{pe('ok')} <code>{args[0]}</code> banini kaldirildi.")
        return True

    if cmd == "/addadmin" and args and args[0].isdigit():
        uid_t = int(args[0])
        set_user_flag(uid_t, "is_admin", 1)
        set_user_flag(uid_t, "scan_exempt", 1)
        send_message(chat_id, f"{pe('ok')} <code>{uid_t}</code> admin yapildi.")
        return True

    if cmd == "/remadmin" and args and args[0].isdigit():
        uid_t = int(args[0])
        if uid_t == MAIN_ADMIN_ID:
            send_message(chat_id, f"{pe('err')} Ana admin yetkisi kaldirilamaz.")
            return True
        set_user_flag(uid_t, "is_admin", 0)
        send_message(chat_id, f"{pe('ok')} <code>{uid_t}</code> adminligi kaldirildi.")
        return True

    if cmd == "/exempt" and args and args[0].isdigit():
        set_user_flag(int(args[0]), "scan_exempt", 1)
        send_message(chat_id, f"{pe('ok')} <code>{args[0]}</code> tarama muafiyeti verildi.")
        return True

    if cmd == "/unexempt" and args and args[0].isdigit():
        uid_t = int(args[0])
        if uid_t == MAIN_ADMIN_ID:
            send_message(chat_id, f"{pe('err')} Ana admin muafiyeti kaldirilamaz.")
            return True
        set_user_flag(uid_t, "scan_exempt", 0)
        send_message(chat_id, f"{pe('ok')} <code>{uid_t}</code> tarama muafiyeti kaldirildi.")
        return True

    if cmd == "/setpkg" and len(args) >= 2 and args[0].isdigit():
        pkg_n = args[1].capitalize()
        if pkg_n not in PACKAGES:
            send_message(chat_id, f"{pe('warn')} Gecerli paketler: Eco, Pro, Premium, Ultra")
            return True
        set_user_flag(int(args[0]), "package", pkg_n)
        send_message(chat_id, f"{pe('ok')} <code>{args[0]}</code> paketi <b>{pkg_n}</b> yapildi.")
        return True

    if cmd == "/addslot" and len(args) >= 2 and args[0].isdigit():
        delta_s = int(args[1]) if args[1].lstrip("-").isdigit() else 1
        new_s = add_extra_slots(int(args[0]), abs(delta_s))
        send_message(chat_id, f"{pe('ok')} <code>{args[0]}</code> yeni ekstra slot: <b>{new_s}</b>")
        return True

    if cmd == "/remslot" and len(args) >= 2 and args[0].isdigit():
        delta_s = int(args[1]) if args[1].lstrip("-").isdigit() else 1
        new_s = add_extra_slots(int(args[0]), -abs(delta_s))
        send_message(chat_id, f"{pe('ok')} <code>{args[0]}</code> yeni ekstra slot: <b>{new_s}</b>")
        return True

    if cmd == "/setlimit" and len(args) >= 2 and args[0].isdigit() and args[1].isdigit():
        uid_t = int(args[0])
        target_lim = max(1, int(args[1]))
        u_r = ensure_user(uid_t)
        base_s = PACKAGES.get(u_r.get("package", "Eco"), PACKAGES["Eco"])["max_bots"]
        set_user_flag(uid_t, "extra_slots", max(0, target_lim - int(base_s)))
        send_message(chat_id, f"{pe('ok')} <code>{uid_t}</code> toplam slot limiti <b>{target_lim}</b> yapildi.")
        return True

    if cmd == "/addpromo" and args:
        joined = " ".join(args)
        parts_p = [x.strip() for x in joined.split("|")]
        if len(parts_p) < 3:
            send_message(chat_id, f"{pe('warn')} Kullanim: <code>/addpromo KOD|slot|1|50</code>")
            return True
        max_u = int(parts_p[3]) if len(parts_p) >= 4 and parts_p[3].isdigit() else 50
        create_promo_code(parts_p[0], parts_p[1], parts_p[2], max_u)
        send_message(chat_id, f"{pe('ok')} Promo eklendi: <code>{html.escape(parts_p[0].upper())}</code>")
        return True

    if cmd == "/delpromo" and args:
        ok_p = delete_promo_code(args[0])
        send_message(chat_id, f"{pe('ok')} Promo silindi." if ok_p else f"{pe('err')} Promo bulunamadi.")
        return True

    if cmd == "/promos":
        p_list = list_promo_codes()
        if not p_list:
            send_message(chat_id, f"{pe('warn')} Kayitli promo kodu yok.")
            return True
        lines = [f"{pe('promo')} <b>Promo Kodlari</b>"]
        for pr in p_list:
            lines.append(
                f"<code>{html.escape(pr['code'])}</code> | {pr['reward_type']}:{html.escape(str(pr['reward_value']))} "
                f"| {pr['used_count']}/{pr['max_uses']}"
            )
        send_message(chat_id, "\n".join(lines))
        return True

    if cmd == "/addtpl":
        if args:
            title_t = " ".join(args)
            _set_user_state(user_id, "await_tpl_code", {"title": title_t})
            send_message(chat_id, f"{pe('templates')} Sablon <b>{html.escape(title_t)}</b> icin <code>.py</code> dosyasi veya kod gonderin:")
        else:
            _set_user_state(user_id, "await_tpl_title")
            send_message(chat_id, f"{pe('templates')} Yeni sablon basligini yazin:")
        return True

    if cmd == "/deltpl" and args and args[0].isdigit():
        ok_t = delete_bot_template(int(args[0]))
        send_message(chat_id, f"{pe('ok')} Sablon silindi." if ok_t else f"{pe('err')} Sablon bulunamadi.")
        return True

    if cmd == "/tpls":
        txt, kb = build_templates_view(user_id)
        send_message(chat_id, txt, reply_markup=kb)
        return True

    if cmd == "/broadcast" and args:
        b_msg = " ".join(args)
        users = get_all_users()
        cnt = sum(1 for u_r in users if send_message(int(u_r["user_id"]), f"{pe('admin_contact')} <b>Duyuru</b>\n\n{html.escape(b_msg)}"))
        send_message(chat_id, f"{pe('ok')} Duyuru {cnt}/{len(users)} kisiye gonderildi.")
        return True

    if cmd == "/dm" and len(args) >= 2 and args[0].isdigit():
        uid_t = int(args[0])
        dm_msg = " ".join(args[1:])
        if send_message(uid_t, f"{pe('admin_contact')} <b>Admin Mesaji</b>\n\n{html.escape(dm_msg)}"):
            send_message(chat_id, f"{pe('ok')} Mesaj gonderildi.")
        else:
            send_message(chat_id, f"{pe('err')} Mesaj gonderilemedi.")
        return True

    if cmd == "/ping":
        send_message(chat_id, f"{pe('ok')} Pong! Port: <code>{HTTP_PORT}</code>")
        return True

    if cmd == "/keepalive":
        for b in get_all_bots():
            if b.get("status") == "running":
                _send_start_to_running_bot(b)
        _ping_http_or_port_target(f"http://127.0.0.1:{HTTP_PORT}/health", port=HTTP_PORT)
        send_message(chat_id, f"{pe('ok')} Keep-alive tetiklendi.")
        return True

    if cmd == "/sysinfo":
        txt, _ = build_stats_view()
        send_message(chat_id, txt)
        return True

    if cmd == "/dbstats":
        st = get_global_stats()
        send_message(
            chat_id,
            f"{pe('stats')} <b>DB Istatistikleri</b>\n"
            f"Users: <code>{st['total_users']}</code> | Bots: <code>{st['total_bots']}</code> "
            f"| Running: <code>{st['running_bots']}</code> | Repos: <code>{st['total_repos']}</code>",
        )
        return True

    if cmd == "/cleanup":
        removed = 0
        for child in UPLOADS_ROOT.iterdir():
            if child.name.startswith("review_"):
                continue
            shutil.rmtree(child, ignore_errors=True)
            removed += 1
        send_message(chat_id, f"{pe('ok')} {removed} gecici yukleme klasoru temizlendi.")
        return True

    if cmd == "/exportalldb":
        export_state_to_json_and_restore_if_needed(push_github=False)
        if PERSISTED_STATE_JSON.exists():
            send_document_file(chat_id, PERSISTED_STATE_JSON, caption=f"{pe('ok')} Sistem DB + JSON yedegi.")
        if DB_PATH.exists():
            send_document_file(chat_id, DB_PATH, caption=f"{pe('ok')} Ana SQLite veritabani.")
        return True

    if cmd == "/importalldb":
        _set_user_state(user_id, "await_import_db_file")
        send_message(chat_id, f"{pe('replace_bot')} Ice aktarilacak <code>.json</code> veya <code>.db</code> dosyasini gonderin:")
        return True

    if cmd == "/botenv" and args and args[0].isdigit():
        b = get_bot_by_id(int(args[0]))
        if not b:
            send_message(chat_id, f"{pe('err')} Bot bulunamadi.")
            return True
        env_p = Path(b["folder_path"]) / ".env"
        if not env_p.exists():
            send_message(chat_id, f"{pe('warn')} Bu botun .env dosyasi yok.")
            return True
        send_document_file(chat_id, env_p, caption=f"{pe('key')} Bot #{b['id']} .env dosyasi")
        return True

    if cmd == "/setbotenv" and len(args) >= 2 and args[0].isdigit():
        b = get_bot_by_id(int(args[0]))
        if not b:
            send_message(chat_id, f"{pe('err')} Bot bulunamadi.")
            return True
        kv_line = " ".join(args[1:])
        if "=" not in kv_line:
            send_message(chat_id, f"{pe('warn')} Format: <code>/setbotenv &lt;id&gt; ANAHTAR=DEGER</code>")
            return True
        k_name, k_val = kv_line.split("=", 1)
        env_p = Path(b["folder_path"]) / ".env"
        lines_e = env_p.read_text(encoding="utf-8", errors="ignore").splitlines() if env_p.exists() else []
        done_k = False
        out_e: List[str] = []
        for ln in lines_e:
            if ln.startswith(f"{k_name.strip()}="):
                out_e.append(f"{k_name.strip()}={k_val.strip()}")
                done_k = True
            else:
                out_e.append(ln)
        if not done_k:
            out_e.append(f"{k_name.strip()}={k_val.strip()}")
        env_p.write_text("\n".join(out_e) + "\n", encoding="utf-8")
        send_message(chat_id, f"{pe('ok')} Bot #{b['id']} .env guncellendi: <code>{html.escape(k_name.strip())}</code>")
        return True

    if cmd == "/botprocs":
        bots = get_all_bots()
        lines = [f"{pe('stats')} <b>Bot Surecleri ({len(bots)})</b>"]
        for b in bots:
            alive = _is_pid_alive(b.get("pid"))
            lines.append(
                f"#{b['id']} | {html.escape(b['name'])} | status={b['status']} | PID={b.get('pid') or '-'} | alive={alive}"
            )
        send_message(chat_id, "\n".join(lines))
        return True

    if cmd == "/killproc" and args and args[0].isdigit():
        _, km = stop_bot_process(int(args[0]))
        send_message(chat_id, km)
        return True

    if cmd == "/repairall":
        repaired_cnt = 0
        for b in get_all_bots():
            bid = int(b["id"])
            bfolder = Path(str(b.get("folder_path") or ""))
            dbf, js = create_unique_bot_database(bid, str(b.get("name") or "Bot"), bfolder, int(b.get("owner_id") or 0), str(b.get("bot_token") or ""), str(b.get("ai_summary") or ""))
            with db_lock:
                conn = get_conn()
                try:
                    conn.execute("UPDATE bots SET db_file = ?, json_snapshot = ? WHERE id = ?", (dbf, js, bid))
                    conn.commit()
                finally:
                    conn.close()
            repaired_cnt += 1
        export_state_to_json_and_restore_if_needed()
        send_message(chat_id, f"{pe('ok')} <b>{repaired_cnt}</b> botun DB + JSON dosyasi onarildi.")
        return True

    return False


def handle_message(msg: Dict[str, Any]) -> None:
    """Handles incoming Telegram messages (text, commands, documents, group events, Star payments)."""
    chat = msg.get("chat") or {}
    from_user = msg.get("from") or {}
    chat_id = int(chat.get("id", 0))
    chat_type = str(chat.get("type") or "private")
    user_id = int(from_user.get("id", chat_id))

    if chat_id == 0:
        return

    u_info = ensure_user(user_id, from_user.get("username", ""), from_user.get("first_name", ""))

    if chat_type in {"group", "supergroup"}:
        record_user_group(user_id, chat_id, str(chat.get("title") or f"Grup {chat_id}"))

    if msg.get("successful_payment"):
        sp = msg["successful_payment"]
        payload_raw = str(sp.get("invoice_payload") or "{}")
        pkg_bought = "Pro"
        try:
            p_obj = json.loads(payload_raw)
            if p_obj.get("pkg") in PACKAGES:
                pkg_bought = p_obj["pkg"]
        except Exception:
            pass
        stars_amt = int(sp.get("total_amount", PACKAGES[pkg_bought]["stars"]))
        record_star_payment(
            user_id=user_id,
            package_name=pkg_bought,
            stars_amount=stars_amt,
            telegram_charge_id=str(sp.get("telegram_payment_charge_id") or ""),
            provider_charge_id=str(sp.get("provider_payment_charge_id") or ""),
        )
        send_message(
            chat_id,
            f"{pe('ok')} <b>Odeme Alindi!</b>\n"
            f"{pe('packages')} Paketiniz <b>{html.escape(pkg_bought)}</b> olarak aktif edildi ({stars_amt} Yildiz).",
        )
        return

    if is_user_banned(user_id):
        if chat_type == "private":
            send_message(chat_id, f"{pe('err')} Hesabiniz sistemden engellenmistir.")
        return

    if is_maintenance_enabled() and not is_user_admin(user_id):
        if chat_type == "private":
            send_message(chat_id, MAINTENANCE_NOTICE_TEXT)
        return

    if msg.get("document"):
        handle_document_message(msg)
        return

    text = str(msg.get("text") or "").strip()
    if not text:
        return

    if text.startswith("/"):
        if _handle_command(chat_id, user_id, text):
            return

    st = _get_user_state(user_id)
    if st and _handle_state_text_input(chat_id, user_id, text, st):
        return

    if REPO_URL_REGEX.match(text):
        send_message(chat_id, f"{pe('link')} Repo baglantisi alindi, indiriliyor ve taraniyor...")
        tmp_repo = Path(tempfile.mkdtemp(prefix=f"ragnar_repo_{user_id}_", dir=str(UPLOADS_ROOT)))
        ok_r, msg_r = fetch_repo_into_folder(text, tmp_repo)
        if not ok_r:
            shutil.rmtree(tmp_repo, ignore_errors=True)
            send_message(chat_id, f"{pe('err')} {html.escape(msg_r)}", reply_markup=_main_menu_only_keyboard())
            return
        repo_name = text.rstrip("/").split("/")[-1] or "RepoBot"
        _finalize_uploaded_bot_folder(
            chat_id=chat_id,
            user_id=user_id,
            staging_folder=tmp_repo,
            display_name=repo_name,
            source_label="REPO BOT",
        )
        shutil.rmtree(tmp_repo, ignore_errors=True)
        return

    if chat_type == "private":
        txt, kb = build_main_menu(user_id)
        send_message(chat_id, txt, reply_markup=kb)


def process_update(update: Dict[str, Any]) -> None:
    """Dispatches a single Telegram update dict safely."""
    try:
        if "pre_checkout_query" in update:
            pcq = update["pre_checkout_query"] or {}
            answer_pre_checkout_query(str(pcq.get("id", "")), ok=True)
            return
        if "callback_query" in update:
            handle_callback_query(update["callback_query"] or {})
            return
        if "message" in update:
            handle_message(update["message"] or {})
            return
        if "edited_message" in update:
            handle_message(update["edited_message"] or {})
            return
    except Exception as exc:
        print(f"[UPDATE] Update islenirken hata: {exc}")


# ==============================================================================
# 11. ANA BAŞLATMA & LONG POLLING DÖNGÜSÜ (401 KORUMALI)
# ==============================================================================

def _verify_primary_bot_token_or_warn() -> bool:
    """Checks `BOT_TOKEN` with `getMe` before polling; logs a clear message on 401 without traceback."""
    if not BOT_TOKEN or not TOKEN_REGEX.match(BOT_TOKEN.strip()):
        print("[AUTH] 401 Unauthorized: BOT_TOKEN formati gecersiz veya bos. Polling baslatilmadi.")
        return False
    ok_me, info_me = verify_bot_token_remote(BOT_TOKEN)
    if ok_me:
        uname = (info_me.get("result") or {}).get("username") or (info_me.get("username")) or BOT_USERNAME
        print(f"[AUTH] Ana bot tokeni dogrulandi (@{uname}).")
        return True
    if _is_unauthorized_response(info_me):
        print("[AUTH] 401 Unauthorized: Telegram BOT_TOKEN gecersiz veya yetkisiz. Lutfen gecerli bir token girin.")
        return False
    print(f"[AUTH] getMe uyarisi ({info_me.get('description', 'ag hatasi')}), polling yeniden denenecek.")
    return True


def polling_loop() -> None:
    """Resilient Telegram `getUpdates` long-polling loop with 401 handling and backoff."""
    if not _verify_primary_bot_token_or_warn():
        while not stop_event.is_set():
            stop_event.wait(30.0)
        return

    delete_webhook_on_boot()
    setup_bot_commands()
    offset: Optional[int] = None
    consecutive_errors = 0
    print(f"[BOOT] Long-polling dongusu aktif ({BOT_USERNAME}).")

    while not stop_event.is_set():
        params: Dict[str, Any] = {
            "timeout": 25,
            "allowed_updates": json.dumps(["message", "edited_message", "callback_query", "pre_checkout_query"]),
        }
        if offset is not None:
            params["offset"] = offset

        ok, res = _http_get("getUpdates", params=params, timeout=32)
        if not ok:
            if _is_unauthorized_response(res):
                print("[AUTH] 401 Unauthorized: Bot tokeni gecersiz/iptal edilmis. Polling durduruldu.")
                while not stop_event.is_set():
                    stop_event.wait(30.0)
                return
            consecutive_errors += 1
            sleep_for = min(10.0, 1.5 * consecutive_errors)
            if consecutive_errors % 5 == 1:
                print(f"[POLLING] getUpdates hatasi ({res.get('description', 'ag hatasi')}), {sleep_for:.1f}s bekleniyor...")
            stop_event.wait(sleep_for)
            continue

        consecutive_errors = 0
        updates = res.get("result") or []
        for upd in updates:
            upd_id = int(upd.get("update_id", 0))
            if upd_id >= (offset or 0):
                offset = upd_id + 1
            worker_pool.submit(process_update, upd)


def _graceful_shutdown(signum: Optional[int] = None, frame: Any = None) -> None:
    """Stops background loops, persists DB/JSON state, and terminates child bot processes cleanly."""
    _ = (signum, frame)
    if stop_event.is_set():
        return
    print("\n[SHUTDOWN] Kapatma sinyali alindi, surecler ve veritabani guvenli sekilde kapatiliyor...")
    stop_event.set()
    try:
        export_state_to_json_and_restore_if_needed(push_github=False)
    except Exception:
        pass

    with state_lock:
        active_ids = list(bot_processes.keys())
    for bid in active_ids:
        try:
            stop_bot_process(bid, silent=True)
        except Exception:
            pass

    worker_pool.shutdown(wait=False, cancel_futures=True)


def main() -> None:
    """Application entry point."""
    if BLOCK:
        print("[BOOT] BLOCK=True aktif. Bot baslatilmadi.")
        return

    signal.signal(signal.SIGINT, _graceful_shutdown)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _graceful_shutdown)

    init_db()
    ensure_miniapp_site_generated()
    reset_stale_pids_on_boot()

    http_thread = threading.Thread(target=http_server_loop, name="ragnar_http_server", daemon=True)
    watchdog_thread = threading.Thread(target=process_watchdog_loop, name="ragnar_watchdog", daemon=True)
    keepalive_thread = threading.Thread(target=keepalive_10m_loop, name="ragnar_keepalive_10m", daemon=True)

    http_thread.start()
    watchdog_thread.start()
    keepalive_thread.start()

    try:
        polling_loop()
    finally:
        _graceful_shutdown()


if __name__ == "__main__":
    main()

