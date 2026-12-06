#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RagnarHosting Telegram Bot Hosting Controller (`vds_hosting_bot.py`)
Single-file, thread-safe Telegram Bot API controller using standard library + `requests`
with `urllib.request` fallback, optional Flask HTTP/port keep-alive server (with
`http.server` fallback), SQLite3 WAL storage with automatic schema column
migration (`no such column: owner_id` fix), sequential 1-based bot IDs, isolated
subprocess worker execution with clean env token/admin injection & CLI fallback,
self-healing package installer (handling `Cannot import 'setuptools.build_meta'`
via binary wheel first, `setuptools wheel` install, or direct PyPI `.whl` extraction
into `RUNTIME_ROOT/site-packages`), live 10-second animated security scanner
(rejects banned modules/calls without banning the user), full line-1-to-end
50+ token & 50+ admin ID variable replacement (clearing existing `""` token and
sanitizing `=` admin ID), automatic channel variable prompt when `CHANNEL` /
`KANAL` exists, full command extraction from bot code + 12+ commands
(`start - Start the bot` + code commands + rich bot commands) & `Kimlik Guncelle`
button in bot menu, token change & revoke support, `Bot Log Sil` button & action,
automatic admin audit notifications + uploaded file delivery (`sendDocument`) with
copyable `<code>` fields and bottom spoiler token, `Evet` / `Hayir` delete
confirmation prompts, 35+ admin commands, Telegram Stars (`XTR`) billing, silent
every-10-minute `/start` & HTTP/port keep-alive loop, dynamic `Baslat`/`Durdur`
toggle button, and `PREMIUM_EMOJI_TABLE` custom emoji rendering.
"""

from __future__ import annotations

import ast
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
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
    from flask import Flask, jsonify  # type: ignore
except ImportError:  # pragma: no cover
    Flask = None  # type: ignore


# ==============================================================================
# 1. KONFİGÜRASYON VE SABİTLER
# ==============================================================================

BOT_TOKEN: str = "9156785648:AAF3ttmJxxJgJ-i7BH4J7DZXz7LrobenokU"
BOT_USERNAME: str = "@RagnarHostingApp"
MAIN_ADMIN_ID: int = 8813958289
BLOCK: bool = False
HTTP_HOST: str = os.getenv("HOST", "0.0.0.0")
HTTP_PORT: int = int(os.getenv("PORT", "10000") or "10000")

API_BASE: str = f"https://api.telegram.org/bot{BOT_TOKEN}"
BASE_DIR: Path = Path(__file__).resolve().parent
DB_PATH: Path = BASE_DIR / "ragnar_hosting.db"
HOSTING_ROOT: Path = BASE_DIR / "hosted_bots"
UPLOADS_ROOT: Path = BASE_DIR / "uploads_staging"
DEPLOY_ROOT: Path = BASE_DIR / "deployed_sites"
TEMPLATES_ROOT: Path = BASE_DIR / "bot_templates_store"
RUNTIME_ROOT: Path = BASE_DIR / "runtime_env"

for _dir in (HOSTING_ROOT, UPLOADS_ROOT, DEPLOY_ROOT, TEMPLATES_ROOT, RUNTIME_ROOT):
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
    "Dosyanız güvenlik kontrolünden geçirilir, otomatik yapılandırılır ve başlatılır."
)


def _main_menu_only_keyboard() -> Dict[str, Any]:
    """Returns a single-button inline keyboard containing only `Ana Menu`."""
    return style_buttons([[make_btn("Ana Menu", callback_data="menu:main", style="primary", emoji_key="back")]])


MALICIOUS_PIP_PACKAGES = {
    "pynput",
    "keyboard",
    "pyautogui",
    "pyhook",
    "pyhook3",
    "pyperclip-stealer",
    "discord-selfbot",
    "discord-selfbot-v2",
    "requests-toolbelt-exfil",
    "reverse-shell",
    "keylogger",
    "rat-client",
    "xmrig",
    "minerd",
    "ethminer",
    "pyinstaller-trojan",
    "browser-cookie3",
    "roast-my-reddit",
    "coloredlib",
    "termcolor-plus",
    "ultralytics-backdoor",
    "ctx",
    "aiocpa",
    "telethon-stealer",
    "pyrogram-stealer",
    "win32crypt-exfil",
    "grabber",
    "token-grabber",
    "stealer",
    "exfiltrator",
    "cryptominer",
}

MALICIOUS_PIP_PATTERNS = [
    re.compile(
        r"(stealer|keylog|grabber|rat|backdoor|trojan|exfil|ransom|rootkit|miner|xmr|botnet|reverse.?shell|spyware|infostealer)",
        re.IGNORECASE,
    ),
]

BANNED_TOP_MODULES = {
    "subprocess",
    "multiprocessing",
    "ctypes",
    "importlib",
}

BANNED_DOTTED_MODULES = {
    "os.system",
    "os.popen",
    "os.execv",
    "os.execve",
    "os.execl",
    "pickle.loads",
    "socket.socket",
    "socket.connect",
    "socket.bind",
    "shutil.copy",
    "shutil.move",
    "urllib.request",
    "urllib.urlopen",
    "httpx.get",
    "httpx.post",
    "httpx.Client",
    "pathlib.Path.read",
    "pathlib.Path.write",
    "base64.b64decode",
    "zlib.decompress",
    "marshal.loads",
    "codecs.decode",
}

BANNED_CALLS = {
    "__import__",
    "eval",
    "exec",
    "compile",
    "os.system",
    "os.popen",
    "os.execv",
    "os.execve",
    "os.execl",
    "pickle.loads",
    "socket.socket",
    "socket.connect",
    "socket.bind",
    "shutil.copy",
    "shutil.move",
    "urllib.request.urlopen",
    "urllib.urlopen",
    "httpx.get",
    "httpx.post",
    "httpx.Client",
    "base64.b64decode",
    "zlib.decompress",
    "marshal.loads",
    "codecs.decode",
}

BANNED_CODE_REGEX = re.compile(
    r"(?i)(api\.telegram\.org/bot|sendDocument|/deleteWebhook|/setWebhook|bot\.log_out|logOut|exec\s*\(|eval\s*\(|compile\s*\(|__import__\s*\(|marshal\.loads|pickle\.loads|base64\.b64decode|zlib\.decompress|codecs\.decode|watermark|filigran|reklam.*kanca|kanca.*reklam|obfuscat)"
)

db_lock = threading.RLock()
state_lock = threading.RLock()
worker_pool = ThreadPoolExecutor(max_workers=24, thread_name_prefix="ragnar_worker")
stop_event = threading.Event()
bot_processes: Dict[int, subprocess.Popen] = {}
user_states: Dict[int, Dict[str, Any]] = {}
deploy_sessions: Dict[int, Dict[str, Any]] = {}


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
    style: Optional[str] = None,
    icon_emoji: Optional[str] = None,
    icon_custom_emoji_id: Optional[str] = None,
    emoji_key: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Constructs an inline button using only `PREMIUM_EMOJI_TABLE` custom emoji IDs
    without embedding plain Unicode emojis inside button label text.
    """
    _, resolved_cid = _resolve_premium_icon(icon_emoji, icon_custom_emoji_id, emoji_key)
    btn: Dict[str, Any] = {"text": text.strip()}
    if url:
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
# 3. VERİTABANI KATMANI (SQLITE3 WAL + ŞEMA GÖÇÜ + 1'DEN BAŞLAYAN BOT ID)
# ==============================================================================

def get_conn() -> sqlite3.Connection:
    """Creates a thread-safe SQLite3 connection with WAL journal mode and busy timeout."""
    conn = sqlite3.connect(str(DB_PATH), timeout=25.0, check_same_thread=False)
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


def init_db() -> None:
    """Initializes all required tables, migrates columns, sets indexes, promos & MAIN_ADMIN_ID."""
    with db_lock:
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
) -> int:
    """Inserts a new bot entry with a sequential 1-based ID and returns `bot_id`."""
    with db_lock:
        conn = get_conn()
        try:
            now_iso = datetime.now(timezone.utc).isoformat()
            cur = conn.cursor()
            next_id = _next_sequential_bot_id(cur)
            cur.execute(
                """
                INSERT INTO bots (id, owner_id, name, bot_username, bot_token, folder_path, entry_file, status, pid, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'stopped', NULL, ?)
                """,
                (next_id, int(owner_id), name, bot_username, bot_token, folder_path, entry_file, now_iso),
            )
            conn.commit()
            return int(next_id)
        finally:
            conn.close()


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
# 4. TELEGRAM BOT API KATMANI (REQUESTS + URLLIB FALLBACK + RESILIENT SEND)
# ==============================================================================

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
            return False, parsed if isinstance(parsed, dict) else {"description": err_body}
        except Exception:
            return False, {"description": str(http_err)}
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
            print(f"[SEND] sendMessage -> chat={chat_id} ({mode_label})")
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
            print(f"[SEND] editMessageText -> chat={chat_id} msg={message_id} ({mode_label})")
            return res.get("result")
        err_desc = str(res.get("description", ""))
        if "message is not modified" in err_desc.lower():
            return res.get("result") or {"message_id": message_id}
        if idx == len(candidates) - 1:
            print(f"[SEND] editMessageText fallback to sendMessage -> chat={chat_id}: {err_desc}")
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
    """Calls a Telegram Bot API method on a hosted target bot's token."""
    clean = (token or "").strip()
    if not TOKEN_REGEX.match(clean):
        return False, {"description": "Gecersiz token."}
    url = f"https://api.telegram.org/bot{clean}/{method}"
    if requests is not None:
        try:
            if payload is not None:
                r = requests.post(url, json=payload, timeout=timeout)
            else:
                r = requests.get(url, timeout=timeout)
            data = r.json()
            if r.status_code == 200 and data.get("ok"):
                return True, data
            return False, data if isinstance(data, dict) else {"description": "API hatasi"}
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
        return bool(data.get("ok")), data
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


def analyze_bot_purpose_and_commands(folder: Path, bot_name: str, entry_file: str = "main.py") -> Tuple[str, str, List[Dict[str, str]]]:
    """
    Inspects code from line 1 to end (including handlers and commands below
    variables) to build description, short description, and 12+ commands starting
    with `start - Start the bot`.
    """
    _ = entry_file
    combined_code = ""
    for root_dir, _, files in os.walk(folder):
        for fname in sorted(files):
            if fname.endswith(".py"):
                try:
                    combined_code += "\n" + (Path(root_dir) / fname).read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    pass

    low = combined_code.lower()
    capabilities: List[str] = []
    if any(k in low for k in ("market", "shop", "store", "siparis", "urun", "sepet", "odeme", "stars")):
        capabilities.append("urun listeleme, siparis ve odeme islemleri")
    if any(k in low for k in ("kanal", "channel", "abone", "join", "member")):
        capabilities.append("kanal uyelik kontrolu ve topluluk yonetimi")
    if any(k in low for k in ("promo", "kupon", "kod", "odul", "cark", "wheel")):
        capabilities.append("promosyon kodlari ve odul sistemleri")
    if any(k in low for k in ("ai", "gpt", "llm", "nim", "soru", "sohbet", "chat")):
        capabilities.append("akilli sohbet ve otomatik yanitlama")
    if any(k in low for k in ("admin", "panel", "ban", "broadcast", "duyuru", "istatistik")):
        capabilities.append("yonetici paneli ve kullanici/istatistik yonetimi")
    if any(k in low for k in ("dosya", "file", "zip", "indir", "yukle", "upload")):
        capabilities.append("dosya isleme ve hizli erisim araclari")
    if not capabilities:
        capabilities.append("hizli komut yanitlari, kullanici islemleri ve kesintisiz otomasyon")

    cap_text = ", ".join(capabilities)
    full_desc = (
        f"{bot_name} — {cap_text.capitalize()}.\n\n"
        f"Baslamak icin /start komutunu gonderin ve menudeki secenekleri kullanin. "
        f"7/24 aktif altyapi uzerinde calisir."
    )[:512]

    short_desc = f"{bot_name}: {cap_text.capitalize()}."[:120]

    extracted_cmds: List[Dict[str, str]] = [
        {"command": "start", "description": "Start the bot"}
    ]
    seen_cmds = {"start"}

    cmd_patterns = [
        r'Command\(\s*["\']([a-z0-9_]{2,30})["\']',
        r'@bot\.message_handler\(\s*commands\s*=\s*\[?\s*["\']([a-z0-9_]{2,30})["\']',
        r'on_message.*text\.startswith\(\s*["\']/([a-z0-9_]{2,30})',
        r'["\']/([a-z0-9_]{2,30})["\']',
    ]
    cmd_labels = {
        "help": "Yardim ve komut rehberi",
        "menu": "Ana menuyu ac",
        "panel": "Yonetim paneli",
        "admin": "Admin paneli",
        "stats": "Istatistikleri goruntule",
        "profile": "Profil bilgileri",
        "status": "Durum bilgisi",
        "about": "Bot hakkinda bilgi",
        "ping": "Baglanti testi",
        "promo": "Promosyon kodu kullan",
        "vip": "VIP ve ozel islemler",
        "settings": "Ayarlar menusu",
        "info": "Detayli bilgi al",
        "support": "Destek talebi olustur",
    }

    for pat in cmd_patterns:
        for m in re.findall(pat, combined_code):
            cname = m.strip().lower().lstrip("/")
            if cname and cname not in seen_cmds and re.match(r"^[a-z0-9_]{2,28}$", cname):
                seen_cmds.add(cname)
                desc_c = cmd_labels.get(cname, f"{cname.capitalize()} islemini calistir")
                extracted_cmds.append({"command": cname, "description": desc_c[:256]})

    extra_pool = [
        ("menu", "Ana kontrol menusunu ac"),
        ("help", "Komutlari ve kullanim yardimini gor"),
        ("profile", "Kullanici profil ve hesap bilgilerini gor"),
        ("stats", "Sistem ve bot istatistiklerini incele"),
        ("promo", "Promosyon veya odul kodunu kullan"),
        ("vip", "Ozel erisim ve avantajlari gor"),
        ("settings", "Tercih ve ayar seceneklerini ac"),
        ("info", "Bot hakkinda detayli bilgi al"),
        ("status", "Anlik servis durumunu kontrol et"),
        ("support", "Destek ve iletisim mesajı gonder"),
        ("about", "Bot ozelliklerini ve surumunu gor"),
        ("ping", "Bot yanit hizini ve baglantisini test et"),
    ]
    for cname, cdesc in extra_pool:
        if len(extracted_cmds) >= 14:
            break
        if cname not in seen_cmds:
            seen_cmds.add(cname)
            extracted_cmds.append({"command": cname, "description": cdesc})

    return full_desc, short_desc, extracted_cmds[:20]


def auto_configure_bot_identity(token: str, folder: Path, bot_name: str, entry_file: str = "main.py") -> int:
    """
    Automatically updates the target bot's long description, short description,
    and 12+ slash commands (`start - Start the bot` + extracted/bot commands)
    based on its code. Returns number of commands registered.
    """
    if not TOKEN_REGEX.match((token or "").strip()):
        return 0
    full_desc, short_desc, cmds = analyze_bot_purpose_and_commands(folder, bot_name, entry_file)
    _call_target_bot_api(token, "setMyDescription", {"description": full_desc}, timeout=10)
    _call_target_bot_api(token, "setMyShortDescription", {"short_description": short_desc}, timeout=10)
    _call_target_bot_api(token, "setMyCommands", {"commands": cmds}, timeout=10)
    return len(cmds)


# ==============================================================================
# 5. FLASK HTTP / PORT SUNUCUSU & 10 DK KEEP-ALIVE DÖNGÜSÜ
# ==============================================================================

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
    """Minimal HTTP handler used when Flask is not installed."""

    def do_GET(self) -> None:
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
    """Runs a Flask HTTP server (or stdlib fallback) on `HTTP_HOST:HTTP_PORT`."""
    if Flask is not None:
        app = Flask("RagnarHostingHTTP")

        @app.get("/")
        @app.get("/health")
        @app.get("/ping")
        def _health_route() -> Any:
            st = get_global_stats()
            return jsonify(
                {
                    "ok": True,
                    "bot": BOT_USERNAME,
                    "port": HTTP_PORT,
                    "users": st["total_users"],
                    "bots": st["total_bots"],
                    "running_bots": st["running_bots"],
                }
            ), 200

        print(f"[BOOT] Flask HTTP sunucusu baslatiliyor: http://{HTTP_HOST}:{HTTP_PORT}")
        try:
            app.run(host=HTTP_HOST, port=HTTP_PORT, debug=False, use_reloader=False, threaded=True)
        except Exception as exc:
            print(f"[HTTP] Flask baslatilamadi ({exc}), stdlib HTTP sunucusuna geciliyor.")

    try:
        server = ThreadingHTTPServer((HTTP_HOST, HTTP_PORT), _FallbackHttpHandler)
        server.timeout = 1.0
        print(f"[BOOT] Stdlib HTTP sunucusu aktif: http://{HTTP_HOST}:{HTTP_PORT}")
        while not stop_event.is_set():
            server.handle_request()
        server.server_close()
    except Exception as exc:
        print(f"[HTTP] Port dinleme hatasi ({HTTP_PORT}): {exc}")


# ==============================================================================
# 6. 10 SANİYELİK CANLI GÜVENLİK TARAMASI, PİP KURULUM & ADMİN DOSYA BİLDİRİMİ
# ==============================================================================

def _normalize_pkg_name(package_spec: str) -> str:
    """Extracts normalized package name from a pip requirement specifier."""
    base = re.split(r"[<>=!~;\[\s]", (package_spec or "").strip(), maxsplit=1)[0]
    return base.strip().lower().replace("_", "-")


def _is_malicious_pip_spec(package_spec: str) -> Tuple[bool, str]:
    """Checks a pip requirement against known malicious/RAT/stealer/miner packages."""
    norm = _normalize_pkg_name(package_spec)
    if not norm:
        return False, ""
    if norm in MALICIOUS_PIP_PACKAGES:
        return True, f"Zararli paket: {norm}"
    for pat in MALICIOUS_PIP_PATTERNS:
        if pat.search(norm):
            return True, f"Supheli zararli paket: {norm}"
    return False, ""


def _prepare_artifact_file_for_admin(
    category: str,
    item_detail: str,
    source_file: Optional[Path] = None,
    source_folder: Optional[Path] = None,
    entry_file: Optional[str] = None,
) -> Optional[Tuple[Path, bool]]:
    """
    Prepares a real file to attach to the admin notification (`sendDocument`).
    - If a single file (`source_file`) exists (such as `.py`, `.zip`, `.env`), sends that exact file.
    - If a folder (`source_folder`) exists, sends the entry `.py` file if available, or zips the folder.
    - Otherwise writes a summary text file so admins always receive a concrete file with details.
    Returns `(file_path, should_unlink_after_send)` or None.
    """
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
) -> None:
    """
    Sends an automatic notification + attached file (`sendDocument`) to all admins
    whenever an item is accepted or rejected, including copyable `<code>` fields,
    bot `@username`, details, and a copyable/spoiler token at the bottom.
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

    kb = style_buttons(
        [
            [
                make_btn("Ana Menu", callback_data="menu:main", style="primary", emoji_key="back"),
                make_btn("O Kisiye Yaz", callback_data=f"adm_msg_user:{int(actor_user_id)}", style="success", emoji_key="admin_contact"),
            ]
        ]
    )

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


def _ensure_bootstrap_installer_script() -> Tuple[Path, Path]:
    """
    Ensures `runtime_env/ragnar_pkg_installer.py` and `runtime_env/site-packages` exist on disk.
    Handles `Cannot import 'setuptools.build_meta'` by trying `--only-binary=:all:` first,
    then installing `setuptools wheel` into `local_site` so PEP 517/518 builds succeed,
    with a direct PyPI `.whl` download/extract fallback.
    """
    RUNTIME_ROOT.mkdir(parents=True, exist_ok=True)
    local_site = (RUNTIME_ROOT / "site-packages").resolve()
    local_site.mkdir(parents=True, exist_ok=True)
    bootstrap_script = (RUNTIME_ROOT / "ragnar_pkg_installer.py").resolve()
    bootstrap_script.write_text(
        """
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

pkg = sys.argv[1]
target = Path(sys.argv[2])
target.mkdir(parents=True, exist_ok=True)
local_site = Path(sys.argv[3])
local_site.mkdir(parents=True, exist_ok=True)

env = os.environ.copy()
prev_pp = env.get("PYTHONPATH", "")
env["PYTHONPATH"] = f"{local_site}{os.pathsep}{prev_pp}" if prev_pp else str(local_site)
env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"

def run_cmd(args):
    return subprocess.run(args, cwd=str(target), env=env, text=True, capture_output=True)

if shutil.which("uv"):
    r = run_cmd(["uv", "pip", "install", "--system", "--break-system-packages", "--target", str(local_site), pkg])
    if r.returncode == 0:
        print(r.stdout or f"Installed via uv: {pkg}")
        sys.exit(0)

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
    """
    Builds a self-healing subprocess install command using absolute `RUNTIME_ROOT`
    paths so `[Errno 2]` never occurs regardless of current working directory.
    """
    target_dir.mkdir(parents=True, exist_ok=True)
    bootstrap_script, local_site = _ensure_bootstrap_installer_script()
    return [sys.executable, str(bootstrap_script), package_spec, str(target_dir.resolve()), str(local_site)]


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


def _call_name_from_node(node: ast.AST) -> str:
    """Extracts dotted call name from an AST call function node."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _call_name_from_node(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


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


def live_10s_security_scan(
    chat_id: int,
    folder: Path,
    user_id: int,
    duration_sec: float = 10.0,
) -> Dict[str, Any]:
    """
    Performs a live animated security scan over `duration_sec` (default 10s) during
    bot upload: enforces ONLY the banned modules/imports/calls list, code obfuscation /
    watermark bypass / direct Telegram API calls, and malicious/RAT/stealer/criminal
    `pip` packages in `requirements.txt`. Rejects blocked files without banning user.
    """
    exempt = is_user_scan_exempt(user_id)
    critical_hits: List[str] = []
    medium_hits: List[str] = []
    syntax_errors: List[str] = []
    scan_log_lines: List[str] = []

    status_msg = send_message(
        chat_id,
        f"{pe('stats')} <b>Canli Guvenlik Taramasi ({int(duration_sec)}s)</b>\n"
        f"{pe('time')} Baslatiliyor...",
    )
    msg_id = (status_msg or {}).get("message_id")

    py_targets: List[Path] = []
    for root_dir, _, files in os.walk(folder):
        for fname in sorted(files):
            if fname.endswith(".py"):
                py_targets.append(Path(root_dir) / fname)

    req_specs = _collect_requirements_specs(folder)
    total_steps = max(1, len(py_targets) + len(req_specs))
    step_interval = float(duration_sec) / float(total_steps)
    last_edit_ts = 0.0

    def _push_live(current_item: str, step_idx: int, force: bool = False) -> None:
        nonlocal last_edit_ts
        now_t = time.time()
        if not force and (now_t - last_edit_ts) < 1.1:
            return
        last_edit_ts = now_t
        pct = min(100, int((step_idx / total_steps) * 100))
        tail_log = "\n".join(scan_log_lines[-11:])[-2600:]
        body = (
            f"{pe('stats')} <b>Canli Guvenlik Taramasi ({int(duration_sec)}s) — %{pct}</b>\n"
            f"{pe('replace_bot')} <b>Taranan:</b> <code>{html.escape(current_item[:80])}</code>\n"
            f"<pre>{html.escape(tail_log)}</pre>"
        )
        if msg_id:
            edit_message_text(chat_id, int(msg_id), body)

    for idx_py, fpath in enumerate(py_targets, start=1):
        if stop_event.is_set():
            break
        rel_name = os.path.relpath(fpath, folder).replace("\\", "/")
        scan_log_lines.append(f"[TARANIYOR] {rel_name}")
        _push_live(rel_name, idx_py)

        try:
            source = fpath.read_text(encoding="utf-8", errors="ignore")
        except Exception as exc:
            medium_hits.append(f"{rel_name}: okunamadi ({exc})")
            scan_log_lines.append(f"[UYARI] {rel_name} okunamadi")
            time.sleep(step_interval)
            continue

        for line_no, raw_line in enumerate(source.splitlines(), start=1):
            stripped = raw_line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            for b_call in BANNED_CALLS:
                if re.search(rf"\b{re.escape(b_call)}\s*\(", stripped):
                    hit = f"{rel_name}:{line_no} -> yasak cagri {b_call}(...)"
                    if hit not in critical_hits:
                        critical_hits.append(hit)
                        scan_log_lines.append(f"[YASAK] {hit}")
            if "Path(" in stripped and (".read" in stripped or ".write" in stripped):
                hit_p = f"{rel_name}:{line_no} -> yasak pathlib.Path.read/write"
                if hit_p not in critical_hits:
                    critical_hits.append(hit_p)
                    scan_log_lines.append(f"[YASAK] {hit_p}")
            if BANNED_CODE_REGEX.search(stripped):
                hit_d = f"{rel_name}:{line_no} -> yasak kod/telegram/gizleme"
                if hit_d not in critical_hits:
                    critical_hits.append(hit_d)
                    scan_log_lines.append(f"[YASAK] {hit_d}")

        try:
            tree = ast.parse(source, filename=rel_name)
        except SyntaxError as syn_err:
            syn_hit = f"{rel_name}:{syn_err.lineno} -> SyntaxError: {syn_err.msg}"
            syntax_errors.append(syn_hit)
            scan_log_lines.append(f"[HATA] {syn_hit}")
            time.sleep(step_interval)
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    full_name = alias.name
                    top_mod = full_name.split(".")[0]
                    if top_mod in BANNED_TOP_MODULES or full_name in BANNED_DOTTED_MODULES:
                        hit_m = f"{rel_name}:{node.lineno} -> yasak import `{full_name}`"
                        if hit_m not in critical_hits:
                            critical_hits.append(hit_m)
                            scan_log_lines.append(f"[YASAK] {hit_m}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                mod_name = node.module
                top_mod = mod_name.split(".")[0]
                if top_mod in BANNED_TOP_MODULES or mod_name in BANNED_DOTTED_MODULES:
                    hit_fm = f"{rel_name}:{node.lineno} -> yasak from `{mod_name}`"
                    if hit_fm not in critical_hits:
                        critical_hits.append(hit_fm)
                        scan_log_lines.append(f"[YASAK] {hit_fm}")
                for al in node.names:
                    comb = f"{mod_name}.{al.name}"
                    if comb in BANNED_DOTTED_MODULES or comb in BANNED_CALLS:
                        hit_al = f"{rel_name}:{node.lineno} -> yasak `{comb}`"
                        if hit_al not in critical_hits:
                            critical_hits.append(hit_al)
                            scan_log_lines.append(f"[YASAK] {hit_al}")
            elif isinstance(node, ast.Call):
                cname = _call_name_from_node(node.func)
                if cname in BANNED_CALLS or cname in BANNED_DOTTED_MODULES:
                    hit_c = f"{rel_name}:{node.lineno} -> yasak cagri `{cname}`"
                    if hit_c not in critical_hits:
                        critical_hits.append(hit_c)
                        scan_log_lines.append(f"[YASAK] {hit_c}")

        time.sleep(step_interval)

    for idx_pk, spec in enumerate(req_specs, start=len(py_targets) + 1):
        if stop_event.is_set():
            break
        scan_log_lines.append(f"[PIP TARAMA] {spec}")
        _push_live(f"pip:{spec}", idx_pk)
        is_mal_pk, mal_reason = _is_malicious_pip_spec(spec)
        if is_mal_pk:
            hit_p = f"requirements.txt -> {mal_reason}"
            critical_hits.append(hit_p)
            scan_log_lines.append(f"[ZARARLI PIP] {hit_p}")
        time.sleep(step_interval)

    if not py_targets and not req_specs:
        scan_log_lines.append("[TARAMA] Yasak modul ve kural kontrolu tamamlandi.")
        _push_live("genel tarama", total_steps, force=True)
        time.sleep(min(duration_sec, 1.0))

    blocked = (not exempt) and (len(critical_hits) > 0 or len(syntax_errors) > 0)
    final_status = "REDDEDILDI" if blocked else ("MUAFIYETLI" if exempt else "TEMIZ")
    final_lines = "\n".join(scan_log_lines[-10:])[-2400:]
    summary_msg = (
        f"{pe('err') if blocked else pe('ok')} <b>Tarama Tamamlandi — {final_status}</b>\n"
        f"<pre>{html.escape(final_lines)}</pre>"
    )
    if msg_id:
        edit_message_text(chat_id, int(msg_id), summary_msg)

    return {
        "exempt": exempt,
        "blocked": blocked,
        "critical": critical_hits[:20],
        "medium": medium_hits[:20],
        "syntax_errors": syntax_errors[:10],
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
        'print(f"[RagnarHosting] Repo baglandi: {REPO_URL}, BOT_TOKEN aktif={bool(os.getenv(\\"BOT_TOKEN\\"))})")\n'
        'while True:\n    time.sleep(60)\n',
        encoding="utf-8",
    )
    return True, "Repo URL baglandi ve calistirma sarmalayicisi olusturuldu."


# ==============================================================================
# 7. İZOLE SÜREÇ YÖNETİMİ & WATCHDOG (YANITSIZ KALMA SORUNU ÇÖZÜMLÜ)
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


def _detect_script_cli_args(script_path: Path) -> List[str]:
    """
    Inspects a bot script's `argparse` options so required CLI flags like `--token`
    are passed automatically when starting the bot process.
    """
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
    """Starts a bot in its isolated folder, configures its profile/commands, and verifies it stays up."""
    bot = get_bot_by_id(bot_id)
    if not bot:
        return False, f"{pe('err')} Bot kaydi bulunamadi."

    folder = Path(bot["folder_path"])
    if not folder.exists():
        return False, f"{pe('err')} Bot klasoru diskte bulunamadi."

    entry_rel = bot.get("entry_file") or detect_entry_file(folder)
    entry_path = folder / entry_rel
    if not entry_path.exists():
        entry_rel = detect_entry_file(folder)
        entry_path = folder / entry_rel
    if not entry_path.exists():
        return False, f"{pe('err')} Calistirilacak giris dosyasi bulunamadi ({html.escape(entry_rel)})."

    stop_bot_process(bot_id, silent=True)

    active_token = str(bot.get("bot_token") or "").strip()
    if not active_token:
        found_toks = extract_tokens_from_folder(folder)
        if found_toks:
            active_token = found_toks[0]

    if active_token:
        auto_configure_bot_identity(active_token, folder, str(bot.get("name") or "Bot"), entry_rel)

    try:
        proc = _launch_single_process(folder, entry_path, bot_token=active_token)
        time.sleep(0.5)
        if proc.poll() is not None:
            tail = read_bot_logs(bot_id, lines=15)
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
    Installs a pip package live into the shared `runtime_env/site-packages` directory
    using `_build_self_healing_install_cmd` without sending admin notifications.
    """
    _ = actor_user_id
    bot = get_bot_by_id(bot_id)
    if not bot:
        send_message(chat_id, f"{pe('err')} Bot bulunamadi.")
        return
    clean_pkg = (package_spec or "").strip()
    if not clean_pkg or any(ch in clean_pkg for ch in [";", "&", "|", "`", "$", "\n", "\r"]):
        send_message(chat_id, f"{pe('warn')} Gecersiz paket adi. Ornek: <code>requests</code>")
        return

    folder = Path(str(bot.get("folder_path") or ""))
    folder.mkdir(parents=True, exist_ok=True)

    status_msg = send_message(
        chat_id,
        f"{pe('pip_bot')} <b>{html.escape(clean_pkg)}</b> kuruluyor (<code>{html.escape(bot['name'])}</code>)...",
    )
    msg_id = (status_msg or {}).get("message_id")
    log_file_path = folder / "bot_runtime.log"
    collected: List[str] = []

    cmd = _build_self_healing_install_cmd(folder, clean_pkg)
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
            lf.write(f"\n[PKG INSTALL] {clean_pkg}\n")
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
                            f"{pe('pip_bot')} <b>Kurulum: {html.escape(clean_pkg)}</b>\n<pre>{html.escape(tail)}</pre>",
                        )
                        last_edit = time.time()
        rc = proc.wait(timeout=180)
        final_tail = "\n".join(collected[-14:])[-2800:]
        icon_done = pe("ok") if rc == 0 else pe("err")
        verdict = "Kurulum tamamlandi:" if rc == 0 else f"Kurulum hatasi (kod: {rc}):"
        final_text = f"{icon_done} {verdict} <code>{html.escape(clean_pkg)}</code>\n<pre>{html.escape(final_tail)}</pre>"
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
# 8. REPO / DAĞITIM VE ŞABLON SİSTEMİ (50+ TOKEN & ADMİN ID TARAMA + KANAL)
# ==============================================================================

def create_repo_project(
    owner_id: int,
    project_name: str,
    deploy_type: str,
    target_url: str,
    custom_domain: str,
    files_count: int,
    storage_path: str,
) -> Dict[str, Any]:
    """Creates a deployment project record in `repos_projects`."""
    with db_lock:
        conn = get_conn()
        try:
            now_iso = datetime.now(timezone.utc).isoformat()
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO repos_projects (owner_id, project_name, deploy_type, target_url, custom_domain, files_count, storage_path, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'deployed', ?)
                """,
                (
                    int(owner_id),
                    project_name,
                    deploy_type,
                    target_url,
                    custom_domain,
                    int(files_count),
                    storage_path,
                    now_iso,
                ),
            )
            conn.commit()
            new_id = int(cur.lastrowid)
            cur.execute("SELECT * FROM repos_projects WHERE id = ?", (new_id,))
            return dict(cur.fetchone())
        finally:
            conn.close()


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
    """
    Scans code from line 1 to the very end:
    - Clears existing token inside `""` or `''` for any of the 50+ token variable names and writes `bot_token`.
    - Cleans non-digit characters after `=` for any of the 50+ admin ID variable names and writes `admin_id_clean`.
    - Updates any channel variable if `channel_value` is provided.
    - Replaces placeholder markers (`{{BOT_TOKEN}}`, `{{ADMIN_ID}}`, `{{CHANNEL_ID}}`).
    """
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
    """Adds a new bot template to `bot_templates` without running a security scan."""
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
    """
    Creates an isolated bot directory from a template, scans line 1 to end for
    50+ token & admin ID variables (clearing existing token & sanitizing admin ID),
    applies optional channel value, and writes `.env` + entry script.
    """
    tpl = get_bot_template(template_id)
    if not tpl:
        return False, "Sablon bulunamadi.", None

    user_bots = get_user_bots(owner_id)
    limit = get_user_bot_limit(owner_id)
    if len(user_bots) >= limit and not is_user_admin(owner_id):
        return False, f"Slot limitiniz dolu ({len(user_bots)}/{limit}). Paket yukseltsin veya promo kodu kullanin.", None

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


# ==============================================================================
# 9. MENÜLER VE GÖRÜNÜM OLUŞTURUCULAR (PREMİUM EMOJİ + BUTONLU BOT LİSTELERİ)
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
    """Builds the main menu text and inline keyboard with `PREMIUM_EMOJI_TABLE` icons."""
    u = ensure_user(user_id)
    bots = get_user_bots(user_id)
    running_cnt = sum(1 for b in bots if b.get("status") == "running")
    limit = get_user_bot_limit(user_id)
    admin_flag = is_user_admin(user_id)

    header = (
        f"{pe('my_bots')} <b>RagnarHosting Bot Kontrol Merkezi</b>\n"
        f"{pe('profile')} <b>Kullanici:</b> {html.escape(u.get('first_name') or 'Kullanici')} (<code>{user_id}</code>)\n"
        f"{pe('packages')} <b>Paket:</b> {html.escape(u.get('package', 'Eco'))} {pe('ok')} "
        f"<b>Slot:</b> {len(bots)}/{limit} {pe('start_bot')} <b>Aktif:</b> {running_cnt}"
    )

    rows: List[List[Dict[str, Any]]] = [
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
    """Builds user's bots list with `Isim (#ID)` buttons."""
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
            lines.append(
                f"{st_icon} <b>{html.escape(b['name'])}</b> (ID: <code>{b['id']}</code>) - {st_lbl}{pid_txt}\n"
                f"  {pe('replace_bot')} <code>{html.escape(b['entry_file'])}</code>"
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
    """
    Builds the detailed control panel for a single bot, including
    `Token Degistir` (with revoke option), `Kimlik Guncelle`, `Dosya Degistir`,
    `Log Sil`, and `Sil`.
    """
    bot = get_bot_by_id(bot_id)
    if not bot:
        return None
    st = bot.get("status", "stopped")
    is_running = st == "running"
    st_icon = pe("ok") if is_running else (pe("err") if st == "crashed" else pe("stop_bot"))
    st_lbl = "Aktif" if is_running else ("Coktu" if st == "crashed" else "Durdu")
    pid_str = str(bot["pid"]) if bot.get("pid") else "-"
    uname_str = html.escape(bot["bot_username"]) if bot.get("bot_username") else "-"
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
        f"{pe('replace_bot')} <b>Giris Dosyasi:</b> <code>{html.escape(bot['entry_file'])}</code>"
        f"{err_block}"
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
        f"{pe('start_bot')} <b>Izole Subprocess:</b> Her bot ayri surecte ve <code>PYTHONUNBUFFERED=1</code> ile calisir.\n"
        f"{pe('link')} <b>Flask HTTP & Port:</b> Port <code>{HTTP_PORT}</code> uzerinden health/keep-alive saglar.\n"
        f"{pe('pip_bot')} <b>Kendi Kurulum Sistemi:</b> Bozuk <code>pip</code> yerine <code>uv</code>, binary wheel, <code>setuptools</code> veya doğrudan PyPI wheel kullanir."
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
    """Builds the expanded admin management panel."""
    st = get_global_stats()
    text = (
        f"{pe('admin_panel')} <b>RagnarHosting Admin Paneli</b>\n"
        f"{pe('key')} <b>Ana Admin:</b> <code>{MAIN_ADMIN_ID}</code> | <b>Port:</b> <code>{HTTP_PORT}</code>\n"
        f"{pe('profile')} <b>Kullanici:</b> {st['total_users']} | "
        f"{pe('my_bots')} <b>Bot:</b> {st['total_bots']} ({st['running_bots']} aktif)"
    )
    rows = [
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


def build_admin_commands_text() -> str:
    """Returns formatted list of 35+ admin commands."""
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
    ]
    return f"{pe('admin_panel')} <b>Admin Komutlari ({len(cmds)} Adet)</b>\n\n" + "\n".join(
        f"<code>{html.escape(c)}</code>" for c in cmds
    )


# ==============================================================================
# 10. DOSYA YÜKLEME, REPO URL, CALLBACK, KOMUT VE METİN İŞLEYİCİLER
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
    """Runs live 10s security scan, rejects threats without banning user, and notifies admins + attaches file."""
    scan = live_10s_security_scan(chat_id, staging_folder, user_id, duration_sec=10.0)
    if scan["blocked"]:
        reasons = scan["critical"] + scan["syntax_errors"]
        crit_txt = "\n".join(f"{pe('err')} {html.escape(x)}" for x in reasons)
        send_message(
            chat_id,
            f"{pe('err')} <b>Dosya Reddedildi</b>\n{crit_txt}",
            reply_markup=_main_menu_only_keyboard(),
        )
        notify_admins_item_event(
            actor_user_id=user_id,
            accepted=False,
            category=source_label,
            item_detail=display_name,
            reason=" | ".join(reasons)[:500],
            bot_id=replace_bot_id,
            source_file=uploaded_raw_file,
            source_folder=staging_folder,
            entry_file=entry_override or detect_entry_file(staging_folder),
        )
        shutil.rmtree(staging_folder, ignore_errors=True)
        return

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
        shutil.rmtree(staging_folder, ignore_errors=True)
        return

    ok_me, me_info = verify_bot_token_remote(chosen_token)
    bot_uname = f"@{me_info.get('username')}" if ok_me and me_info.get("username") else ""
    verified_name = me_info.get("first_name") if ok_me and me_info.get("first_name") else display_name
    entry_file = detect_entry_file(staging_folder, preferred_name=entry_override)

    _sync_token_into_folder_files(staging_folder, chosen_token)

    warn_lines: List[str] = []
    if not ok_me:
        warn_lines.append(f"{pe('warn')} Token getMe dogrulamasindan gecmedi ({html.escape(str(me_info.get('description', '')))}).")
    if scan["exempt"] and (scan["critical"] or scan["medium"]):
        warn_lines.append(f"{pe('ok')} Tarama muafiyeti aktif.")
    elif scan["medium"]:
        warn_lines.append(f"{pe('warn')} Uyari: " + ", ".join(html.escape(m) for m in scan["medium"][:5]))

    if replace_bot_id is not None:
        existing = get_bot_by_id(int(replace_bot_id))
        if not existing or int(existing["owner_id"]) != int(user_id):
            send_message(chat_id, f"{pe('err')} Degistirilecek bot bulunamadi.")
            notify_admins_item_event(
                actor_user_id=user_id,
                accepted=False,
                category=source_label,
                item_detail=f"{display_name}",
                reason="Degistirilecek bot bulunamadi veya yetki yok.",
                bot_id=replace_bot_id,
                source_file=uploaded_raw_file,
                source_folder=staging_folder,
            )
            shutil.rmtree(staging_folder, ignore_errors=True)
            return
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
        shutil.rmtree(staging_folder, ignore_errors=True)

        new_entry = detect_entry_file(target_dir, preferred_name=entry_override)
        with db_lock:
            conn = get_conn()
            try:
                conn.execute(
                    """
                    UPDATE bots
                    SET name = ?, bot_username = ?, bot_token = ?, entry_file = ?, status = 'stopped', pid = NULL
                    WHERE id = ?
                    """,
                    (verified_name, bot_uname, chosen_token, new_entry, int(replace_bot_id)),
                )
                conn.commit()
            finally:
                conn.close()

        _, start_msg = start_bot_process(int(replace_bot_id))
        extra_txt = ("\n" + "\n".join(warn_lines)) if warn_lines else ""
        kb = style_buttons(
            [[make_btn("Bot Detayi", callback_data=f"bot_detail:{replace_bot_id}", style="primary", emoji_key="my_bots")]]
        )
        send_message(
            chat_id,
            f"{pe('ok')} <b>Bot Dosyalari Guncellendi</b> (ID: <code>{replace_bot_id}</code>)\n{start_msg}{extra_txt}",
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
    if len(current_bots) >= limit and not is_user_admin(user_id):
        send_message(
            chat_id,
            f"{pe('warn')} Bot slot limitiniz dolu (<b>{len(current_bots)}/{limit}</b>).",
        )
        notify_admins_item_event(
            actor_user_id=user_id,
            accepted=False,
            category=source_label,
            item_detail=display_name,
            reason=f"Slot limiti dolu ({len(current_bots)}/{limit}).",
            source_file=uploaded_raw_file,
            source_folder=staging_folder,
            entry_file=entry_file,
        )
        shutil.rmtree(staging_folder, ignore_errors=True)
        return

    stamp = int(time.time())
    safe_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", verified_name).strip("_") or "Bot"
    final_dir = HOSTING_ROOT / f"u{user_id}_{safe_slug}_{stamp}"
    final_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(staging_folder), str(final_dir))

    bot_id = create_bot_record(
        owner_id=user_id,
        name=verified_name,
        bot_username=bot_uname,
        bot_token=chosen_token,
        folder_path=str(final_dir.resolve()),
        entry_file=entry_file,
    )
    _, start_msg = start_bot_process(bot_id)
    extra_txt = ("\n" + "\n".join(warn_lines)) if warn_lines else ""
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
        f"{start_msg}{extra_txt}",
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


def handle_document_message(msg: Dict[str, Any]) -> None:
    """Handles uploaded `.py`, `.zip`, and `.env` files for bot hosting, template creation, or multi-file deploy."""
    chat = msg.get("chat") or {}
    from_user = msg.get("from") or {}
    chat_id = int(chat.get("id", 0))
    user_id = int(from_user.get("id", chat_id))
    ensure_user(user_id, from_user.get("username", ""), from_user.get("first_name", ""))

    if is_user_banned(user_id):
        send_message(chat_id, f"{pe('err')} Hesabiniz sistemden engellenmistir.")
        return

    doc = msg.get("document") or {}
    file_id = doc.get("file_id", "")
    file_name = doc.get("file_name") or "uploaded_file.py"
    ext = Path(file_name).suffix.lower()
    if file_name == ".env":
        ext = ".env"

    st = _get_user_state(user_id)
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

    with state_lock:
        dep_sess = deploy_sessions.get(user_id)
    if dep_sess and dep_sess.get("step") == "collecting_files":
        dep_dir = Path(dep_sess["dir"])
        dep_dir.mkdir(parents=True, exist_ok=True)
        dest_file = dep_dir / Path(file_name).name
        ok_dl, dl_err = _download_telegram_file(file_id, dest_file)
        if not ok_dl:
            send_message(chat_id, f"{pe('err')} Dosya indirilemedi: {html.escape(dl_err)}")
            return
        dep_sess["files_count"] = int(dep_sess.get("files_count", 0)) + 1
        send_message(
            chat_id,
            f"{pe('ok')} Alindi: <code>{html.escape(dest_file.name)}</code> (Toplam: <b>{dep_sess['files_count']}</b>).",
        )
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
        notify_admins_item_event(
            actor_user_id=user_id,
            accepted=False,
            category="DOSYA YUKLEME",
            item_detail=file_name,
            reason=f"Desteklenmeyen dosya uzantisi: {ext or 'yok'}",
            source_file=raw_path,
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
            notify_admins_item_event(
                actor_user_id=user_id,
                accepted=False,
                category="ZIP ARSIV",
                item_detail=file_name,
                reason=zip_msg,
                source_file=raw_path,
            )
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

    answer_callback_query(cb_id)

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
    elif data == "menu:botlogs_pick":
        bots = get_all_bots() if is_user_admin(user_id) else get_user_bots(user_id)
        _set_user_state(user_id, "await_pick_bot_logs")
        kb = _build_bot_selector_keyboard(bots, action_prefix="bot_logs", back_cb="menu:main")
        edit_message_text(
            chat_id,
            message_id,
            f"{pe('logs_bot')} <b>Bot Loglari</b>\n\nBot <b>ID</b>'sini yazin veya asagidaki butondan secin:",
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
        if not active_tok:
            send_message(chat_id, f"{pe('err')} Bot tokeni bulunamadi.")
            return
        cmd_count = auto_configure_bot_identity(
            active_tok,
            Path(str(bot.get("folder_path") or "")),
            str(bot.get("name") or "Bot"),
            str(bot.get("entry_file") or "main.py"),
        )
        view = build_bot_detail_view(bot_id)
        upd_banner = f"{pe('ok')} Bot aciklamasi ve <b>{cmd_count}</b> komut guncellendi."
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
        _, c_msg = clear_bot_logs(bot_id)
        view = build_bot_detail_view(bot_id)
        if view:
            edit_message_text(chat_id, message_id, f"{c_msg}\n\n{view[0]}", reply_markup=view[1])
        else:
            send_message(chat_id, c_msg)

    elif data.startswith("bot_pip:"):
        bot_id = int(data.split(":", 1)[1])
        _set_user_state(user_id, "await_pip_pkg", {"bot_id": bot_id})
        kb = style_buttons([[make_btn("Iptal", callback_data=f"bot_detail:{bot_id}", style="danger", emoji_key="back")]])
        edit_message_text(
            chat_id,
            message_id,
            f"{pe('pip_bot')} <b>Paket Yukle (Bot #{bot_id})</b>\n\nYuklenecek paket adini yazin (ornek: <code>requests</code>):",
            reply_markup=kb,
        )

    elif data.startswith("bot_replace:"):
        bot_id = int(data.split(":", 1)[1])
        _set_user_state(user_id, "await_replace_file", {"bot_id": bot_id})
        kb = style_buttons([[make_btn("Iptal", callback_data=f"bot_detail:{bot_id}", style="danger", emoji_key="back")]])
        edit_message_text(
            chat_id,
            message_id,
            f"{pe('replace_bot')} <b>Bot Dosyasi Degistir (Bot #{bot_id})</b>\n\nYeni <code>.py</code>, <code>.zip</code> veya <code>.env</code> dosyasini gonderin:",
            reply_markup=kb,
        )

    elif data.startswith("bot_ask_del:"):
        bot_id = int(data.split(":", 1)[1])
        bot = get_bot_by_id(bot_id)
        if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
            send_message(chat_id, f"{pe('err')} Bu botu silme yetkiniz yok.")
            return
        conf_view = build_delete_confirm_view(bot_id, back_cb=f"bot_detail:{bot_id}")
        if conf_view:
            edit_message_text(chat_id, message_id, conf_view[0], reply_markup=conf_view[1])

    elif data.startswith("bot_del_yes:"):
        bot_id = int(data.split(":", 1)[1])
        bot = get_bot_by_id(bot_id)
        if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
            send_message(chat_id, f"{pe('err')} Bu botu silme yetkiniz yok.")
            return
        _, d_msg = delete_bot_completely(bot_id)
        txt, kb = build_bots_list_view(user_id)
        edit_message_text(chat_id, message_id, f"{pe('ok')} {d_msg}\n\n{txt}", reply_markup=kb)

    elif data == "tpl_add":
        if not is_user_admin(user_id):
            send_message(chat_id, f"{pe('err')} Sadece adminler sablon ekleyebilir.")
            return
        _set_user_state(user_id, "await_tpl_name")
        kb = style_buttons([[make_btn("Iptal", callback_data="menu:templates", style="danger", emoji_key="back")]])
        edit_message_text(
            chat_id,
            message_id,
            f"{pe('templates')} <b>Yeni Bot Sablonu</b>\n\nSablon ismini yazin:",
            reply_markup=kb,
        )
    elif data.startswith("tpl_del:"):
        if not is_user_admin(user_id):
            send_message(chat_id, f"{pe('err')} Yetkiniz yok.")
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
        ch_vars = detect_channel_vars_in_code(str(tpl.get("source_code") or ""))
        _set_user_state(
            user_id,
            "await_tpl_bot_token",
            {"tpl_id": tpl_id, "channel_vars": ch_vars},
        )
        kb = style_buttons([[make_btn("Iptal", callback_data="menu:templates", style="danger", emoji_key="back")]])
        edit_message_text(
            chat_id,
            message_id,
            f"{pe('templates')} <b>Sablon Kullan: {html.escape(tpl['title'])}</b>\n\nLutfen <b>BOT_TOKEN</b> girin:",
            reply_markup=kb,
        )

    elif data.startswith("adm:"):
        if not is_user_admin(user_id):
            send_message(chat_id, f"{pe('err')} Admin yetkisi gerekli.")
            return
        action = data.split(":", 1)[1]
        if action == "all_bots":
            txt, kb = build_all_bots_admin_view()
            edit_message_text(chat_id, message_id, txt, reply_markup=kb)
            return
        if action == "pick_file":
            bots = get_all_bots()
            _set_user_state(user_id, "await_pick_bot_file")
            kb = _build_bot_selector_keyboard(bots, action_prefix="adm_bot_file", back_cb="menu:admin")
            edit_message_text(
                chat_id,
                message_id,
                f"{pe('replace_bot')} <b>Bot Dosyasi Al</b>\n\nBot <b>ID</b>'sini yazin veya secin:",
                reply_markup=kb,
            )
            return
        if action == "pick_logs":
            bots = get_all_bots()
            _set_user_state(user_id, "await_pick_bot_logs")
            kb = _build_bot_selector_keyboard(bots, action_prefix="bot_logs", back_cb="menu:admin")
            edit_message_text(
                chat_id,
                message_id,
                f"{pe('logs_bot')} <b>Bot Loglari</b>\n\nBot <b>ID</b>'sini yazin veya secin:",
                reply_markup=kb,
            )
            return
        if action == "del_bot_id":
            bots = get_all_bots()
            _set_user_state(user_id, "await_adm_del_bot_ask")
            kb = _build_bot_selector_keyboard(bots, action_prefix="bot_ask_del", back_cb="menu:admin")
            edit_message_text(
                chat_id,
                message_id,
                f"{pe('delete_bot')} <b>Bot Sil (ID)</b>\n\nSilinecek botun <b>ID</b>'sini yazin veya secin:",
                reply_markup=kb,
            )
            return
        if action == "start_all":
            cnt = sum(1 for b in get_all_bots() if start_bot_process(int(b["id"]))[0])
            txt, kb = build_admin_panel_view()
            edit_message_text(chat_id, message_id, f"{pe('ok')} <b>{cnt}</b> bot baslatildi.\n\n{txt}", reply_markup=kb)
            return
        if action == "stop_all":
            cnt = sum(1 for b in get_all_bots() if stop_bot_process(int(b["id"]))[0])
            txt, kb = build_admin_panel_view()
            edit_message_text(chat_id, message_id, f"{pe('ok')} <b>{cnt}</b> bot durduruldu.\n\n{txt}", reply_markup=kb)
            return
        if action == "cmds":
            kb = style_buttons([[make_btn("Admin Panel", callback_data="menu:admin", style="primary", emoji_key="back")]])
            edit_message_text(chat_id, message_id, build_admin_commands_text(), reply_markup=kb)
            return

        prompts = {
            "add_admin": ("await_adm_add_admin", f"{pe('admin_panel')} Admin yapilacak <b>user_id</b> degerini girin:"),
            "rem_admin": ("await_adm_rem_admin", f"{pe('delete_bot')} Adminligi alinacak <b>user_id</b> degerini girin:"),
            "ban": ("await_adm_ban", f"{pe('stop_bot')} Banlanacak <b>user_id</b> degerini girin:"),
            "unban": ("await_adm_unban", f"{pe('start_bot')} Bani acilacak <b>user_id</b> degerini girin:"),
            "exempt": ("await_adm_exempt", f"{pe('confirm')} Tarama muafiyeti verilecek <b>user_id</b> degerini girin:"),
            "slots": ("await_adm_slots", f"{pe('upload_bot')} <code>user_id | slot_sayisi</code> girin:"),
            "pkg": ("await_adm_pkg", f"{pe('packages')} <code>user_id | Eco/Pro/Premium/Ultra</code> girin:"),
            "promo": ("await_adm_promo", f"{pe('promo')} <code>KOD | slot/pkg | DEGER | MAX_KULLANIM</code> girin:"),
            "broadcast": ("await_adm_broadcast", f"{pe('admin_contact')} Tum kullanicilara gonderilecek duyuru metnini yazin:"),
        }
        if action in prompts:
            st_name, prompt_txt = prompts[action]
            _set_user_state(user_id, st_name)
            kb = style_buttons([[make_btn("Iptal", callback_data="menu:admin", style="danger", emoji_key="back")]])
            edit_message_text(chat_id, message_id, prompt_txt, reply_markup=kb)


def _finish_template_bot_creation(
    chat_id: int,
    user_id: int,
    tpl_id: int,
    bot_token: str,
    admin_id: str,
    channel_id: str = "",
) -> None:
    """Creates a bot instance from a template, starts it immediately, and sends control panel."""
    ok_t, msg_t, new_bot_id = instantiate_bot_from_template(user_id, tpl_id, bot_token, admin_id, channel_id)
    if ok_t and new_bot_id is not None:
        _, s_txt = start_bot_process(new_bot_id)
        new_bot = get_bot_by_id(new_bot_id) or {}
        kb = style_buttons(
            [[make_btn("Bot Kontrol Paneli", callback_data=f"bot_detail:{new_bot_id}", style="success", emoji_key="my_bots")]]
        )
        send_message(chat_id, f"{msg_t}\n{s_txt}", reply_markup=kb)
        notify_admins_item_event(
            actor_user_id=user_id,
            accepted=True,
            category="SABLON BOT",
            item_detail=f"Sablon #{tpl_id} ({new_bot.get('name', 'Bot')})",
            bot_id=new_bot_id,
            bot_username=str(new_bot.get("bot_username") or ""),
            bot_token=bot_token,
            source_folder=Path(new_bot["folder_path"]) if new_bot.get("folder_path") else None,
            entry_file=new_bot.get("entry_file"),
        )
    else:
        send_message(chat_id, f"{pe('err')} {msg_t}")
        notify_admins_item_event(
            actor_user_id=user_id,
            accepted=False,
            category="SABLON BOT",
            item_detail=f"Sablon #{tpl_id}",
            reason=msg_t,
        )


def _handle_state_input(chat_id: int, user_id: int, text: str, st: Dict[str, Any]) -> bool:
    """Processes active multi-step user/admin input states. Returns True if handled."""
    state_name = st.get("state", "")
    sdata = st.get("data") or {}
    clean = text.strip()

    if state_name == "await_new_bot_token":
        _clear_user_state(user_id)
        bot_id = int(sdata.get("bot_id", 0))
        revoke_old = bool(sdata.get("revoke_old", False))
        bot = get_bot_by_id(bot_id)
        if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
            send_message(chat_id, f"{pe('err')} Bot bulunamadi veya yetkiniz yok.")
            return True
        if not TOKEN_REGEX.match(clean):
            send_message(chat_id, f"{pe('err')} Gecerli bir bot token formati girin.")
            return True
        old_token = str(bot.get("bot_token") or "").strip()
        stop_bot_process(bot_id, silent=True)
        revoke_note = ""
        if revoke_old and old_token and old_token != clean:
            ok_rv, rv_msg = revoke_bot_token_remote(old_token)
            revoke_note = f"\n{pe('ok') if ok_rv else pe('warn')} {html.escape(rv_msg)}"
        ok_me, me_info = verify_bot_token_remote(clean)
        new_uname = f"@{me_info.get('username')}" if ok_me and me_info.get("username") else str(bot.get("bot_username") or "")
        new_name = str(me_info.get("first_name") or bot.get("name") or "Bot")
        _sync_token_into_folder_files(Path(str(bot.get("folder_path") or "")), clean)
        update_bot_credentials(bot_id, clean, new_name, new_uname)
        _, st_msg = start_bot_process(bot_id)
        kb = style_buttons([[make_btn("Bot Detayi", callback_data=f"bot_detail:{bot_id}", style="primary", emoji_key="my_bots")]])
        send_message(
            chat_id,
            f"{pe('ok')} Token guncellendi (Bot #{bot_id}).{revoke_note}\n{st_msg}",
            reply_markup=kb,
        )
        return True

    if state_name == "await_pick_bot_file":
        _clear_user_state(user_id)
        if not clean.isdigit():
            send_message(chat_id, f"{pe('warn')} Gecerli bir bot ID yazin.")
            return True
        bid = int(clean)
        bot = get_bot_by_id(bid)
        if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
            send_message(chat_id, f"{pe('err')} Bot #{bid} bulunamadi veya yetkiniz yok.")
            return True
        _send_bot_file_to_chat(chat_id, bid)
        return True

    if state_name == "await_pick_bot_logs":
        _clear_user_state(user_id)
        if not clean.isdigit():
            send_message(chat_id, f"{pe('warn')} Gecerli bir bot ID yazin.")
            return True
        bid = int(clean)
        bot = get_bot_by_id(bid)
        if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
            send_message(chat_id, f"{pe('err')} Bot #{bid} bulunamadi veya yetkiniz yok.")
            return True
        logs_txt = read_bot_logs(bid, lines=40)
        kb = style_buttons(
            [
                [make_btn("Log Sil", callback_data=f"bot_clear_logs:{bid}", style="danger", emoji_key="delete_bot")],
                [make_btn("Bot Detayi", callback_data=f"bot_detail:{bid}", style="primary", emoji_key="back")],
            ]
        )
        send_message(chat_id, f"{pe('logs_bot')} <b>Bot #{bid} Loglari</b>\n<pre>{html.escape(logs_txt)}</pre>", reply_markup=kb)
        return True

    if state_name == "await_adm_del_bot_ask":
        _clear_user_state(user_id)
        if not clean.isdigit():
            send_message(chat_id, f"{pe('warn')} Gecerli bir bot ID yazin.")
            return True
        bid = int(clean)
        bot = get_bot_by_id(bid)
        if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
            send_message(chat_id, f"{pe('err')} Bot #{bid} bulunamadi veya yetkiniz yok.")
            return True
        conf = build_delete_confirm_view(bid, back_cb="menu:admin")
        if conf:
            send_message(chat_id, conf[0], reply_markup=conf[1])
        return True

    if state_name == "await_bot_upload_or_repo":
        if REPO_URL_REGEX.match(clean):
            _clear_user_state(user_id)
            tmp_repo_dir = Path(tempfile.mkdtemp(prefix=f"ragnar_repo_{user_id}_", dir=str(UPLOADS_ROOT)))
            ok_r, r_msg = fetch_repo_into_folder(clean, tmp_repo_dir)
            if not ok_r:
                send_message(chat_id, f"{pe('err')} Repo alinamadi: {html.escape(r_msg)}", reply_markup=_main_menu_only_keyboard())
                notify_admins_item_event(
                    actor_user_id=user_id,
                    accepted=False,
                    category="REPO URL",
                    item_detail=clean,
                    reason=r_msg,
                )
                shutil.rmtree(tmp_repo_dir, ignore_errors=True)
                return True
            repo_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", clean.rstrip("/").split("/")[-1]).strip("_") or "RepoBot"
            send_message(chat_id, f"{pe('ok')} {html.escape(r_msg)} Tarama ve kurulum baslatiliyor...")
            _finalize_uploaded_bot_folder(
                chat_id=chat_id,
                user_id=user_id,
                staging_folder=tmp_repo_dir,
                display_name=repo_slug,
                source_label=f"REPO ({clean})",
            )
            shutil.rmtree(tmp_repo_dir, ignore_errors=True)
            return True
        send_message(
            chat_id,
            UPLOAD_RULES_TEXT,
            reply_markup=_main_menu_only_keyboard(),
        )
        return True

    if state_name == "await_bot_token":
        _clear_user_state(user_id)
        staging = Path(sdata.get("staging_folder", ""))
        if not staging.exists():
            send_message(chat_id, f"{pe('warn')} Gecici yukleme klasoru suresi doldu; dosyayi tekrar yukleyin.")
            return True
        _finalize_uploaded_bot_folder(
            chat_id=chat_id,
            user_id=user_id,
            staging_folder=staging,
            display_name=sdata.get("display_name") or "Bot",
            entry_override=sdata.get("entry_override") or None,
            manual_token=clean,
            replace_bot_id=sdata.get("replace_bot_id"),
            source_label=sdata.get("source_label") or "BOT DOSYASI",
            source_folder=staging,
        )
        return True

    if state_name == "await_pip_pkg":
        _clear_user_state(user_id)
        bot_id = int(sdata.get("bot_id", 0))
        worker_pool.submit(install_pip_package_live, chat_id, bot_id, clean, user_id)
        return True

    if state_name == "await_promo_code":
        _clear_user_state(user_id)
        _, p_msg = redeem_promo_code(user_id, clean)
        send_message(chat_id, p_msg)
        return True

    if state_name == "await_support_msg":
        _clear_user_state(user_id)
        ticket_id = record_support_ticket(user_id, clean)
        send_message(chat_id, f"{pe('ok')} Destek mesajiniz alindi (Talep #<code>{ticket_id}</code>).")
        if user_id != MAIN_ADMIN_ID:
            kb = style_buttons(
                [
                    [
                        make_btn("Ana Menu", callback_data="menu:main", style="primary", emoji_key="back"),
                        make_btn("O Kisiye Yaz", callback_data=f"adm_msg_user:{user_id}", style="success", emoji_key="admin_contact"),
                    ]
                ]
            )
            send_message(
                MAIN_ADMIN_ID,
                f"{pe('admin_contact')} <b>Yeni Destek Mesaji (#{ticket_id})</b>\n"
                f"{pe('profile')} Kullanici ID: <code>{user_id}</code>\n"
                f"<blockquote>{html.escape(clean)}</blockquote>",
                reply_markup=kb,
            )
        return True

    if state_name == "await_tpl_name":
        if not clean:
            send_message(chat_id, f"{pe('warn')} Gecerli bir sablon ismi yazin:")
            return True
        _set_user_state(user_id, "await_tpl_code", {"title": clean})
        send_message(
            chat_id,
            f"{pe('templates')} <b>{html.escape(clean)}</b> sablonu icin <code>.py</code> kodunu yazin veya dosya gonderin (tarama yapilmaz):",
        )
        return True

    if state_name == "await_tpl_code":
        _clear_user_state(user_id)
        tpl_title = str(sdata.get("title") or "Sablon")
        if not text.strip():
            send_message(chat_id, f"{pe('warn')} Bos kod eklenemez.")
            return True
        tpl_id = create_bot_template(
            title=tpl_title,
            description=tpl_title,
            entry_file="main.py",
            source_code=text,
            required_vars="BOT_TOKEN,ADMIN_ID",
            created_by=user_id,
        )
        send_message(chat_id, f"{pe('ok')} Sablon eklendi: <b>{html.escape(tpl_title)}</b> (ID: <code>{tpl_id}</code>)")
        return True

    if state_name == "await_tpl_bot_token":
        tpl_id = int(sdata.get("tpl_id", 0))
        ch_vars = list(sdata.get("channel_vars") or [])
        if not TOKEN_REGEX.match(clean):
            send_message(chat_id, f"{pe('err')} Gecerli bir <b>BOT_TOKEN</b> girin:")
            return True
        _set_user_state(
            user_id,
            "await_tpl_admin_id",
            {"tpl_id": tpl_id, "bot_token": clean, "channel_vars": ch_vars},
        )
        send_message(chat_id, f"{pe('key')} Lutfen <b>ADMIN_ID</b> girin:")
        return True

    if state_name == "await_tpl_admin_id":
        tpl_id = int(sdata.get("tpl_id", 0))
        b_tok = str(sdata.get("bot_token") or "")
        adm_id = _sanitize_admin_id_value(clean, user_id)
        ch_vars = list(sdata.get("channel_vars") or [])
        if ch_vars:
            _set_user_state(
                user_id,
                "await_tpl_channel",
                {"tpl_id": tpl_id, "bot_token": b_tok, "admin_id": adm_id, "channel_vars": ch_vars},
            )
            var_list_html = ", ".join(f"<code>{html.escape(v)}</code>" for v in ch_vars[:5])
            send_message(
                chat_id,
                f"{pe('link')} Kodda kanal degiskeni bulundu ({var_list_html}).\n"
                f"Lutfen kanal kullanici adini veya ID'sini girin (ornek: <code>@Yetinir</code>):",
            )
            return True
        _clear_user_state(user_id)
        _finish_template_bot_creation(chat_id, user_id, tpl_id, b_tok, adm_id, channel_id="")
        return True

    if state_name == "await_tpl_channel":
        _clear_user_state(user_id)
        tpl_id = int(sdata.get("tpl_id", 0))
        b_tok = str(sdata.get("bot_token") or "")
        adm_id = str(sdata.get("admin_id") or str(user_id))
        ch_val = "" if clean in {"-", "yok", "bos", "skip"} else clean
        _finish_template_bot_creation(chat_id, user_id, tpl_id, b_tok, adm_id, channel_id=ch_val)
        return True

    if not is_user_admin(user_id):
        return False

    if state_name == "await_adm_dm_user":
        _clear_user_state(user_id)
        target_uid = int(sdata.get("target_user_id", 0))
        if target_uid <= 0:
            send_message(chat_id, f"{pe('err')} Hedef kullanici bulunamadi.")
            return True
        sent = send_message(target_uid, f"{pe('admin_contact')} <b>Admin Mesaji</b>\n\n{html.escape(text)}")
        if sent:
            send_message(chat_id, f"{pe('ok')} Mesaj <code>{target_uid}</code> kullanicisina gonderildi.")
        else:
            send_message(chat_id, f"{pe('err')} Mesaj gonderilemedi (kullanici botu baslatmamis olabilir).")
        return True
    if state_name == "await_adm_broadcast":
        _clear_user_state(user_id)
        users = get_all_users()
        sent_cnt = 0
        for u_row in users:
            uid_t = int(u_row["user_id"])
            if uid_t == user_id:
                continue
            if send_message(uid_t, f"{pe('admin_contact')} <b>Duyuru</b>\n\n{html.escape(text)}"):
                sent_cnt += 1
        send_message(chat_id, f"{pe('ok')} Duyuru <b>{sent_cnt}</b> kullaniciya gonderildi.")
        return True
    if state_name == "await_adm_add_admin":
        _clear_user_state(user_id)
        target_id = int(_sanitize_admin_id_value(clean, 0))
        set_user_flag(target_id, "is_admin", 1)
        set_user_flag(target_id, "scan_exempt", 1)
        send_message(chat_id, f"{pe('ok')} Kullanici <code>{target_id}</code> admin yapildi.")
        return True
    if state_name == "await_adm_rem_admin":
        _clear_user_state(user_id)
        target_id = int(_sanitize_admin_id_value(clean, 0))
        if target_id == MAIN_ADMIN_ID:
            send_message(chat_id, f"{pe('warn')} Ana admin yetkisi kaldirilamaz.")
            return True
        set_user_flag(target_id, "is_admin", 0)
        send_message(chat_id, f"{pe('ok')} Kullanici <code>{target_id}</code> adminlikten cikarildi.")
        return True
    if state_name == "await_adm_ban":
        _clear_user_state(user_id)
        target_id = int(_sanitize_admin_id_value(clean, 0))
        if target_id == MAIN_ADMIN_ID:
            send_message(chat_id, f"{pe('warn')} Ana admin banlanamaz.")
            return True
        set_user_flag(target_id, "is_banned", 1)
        send_message(chat_id, f"{pe('ok')} Kullanici <code>{target_id}</code> banlandi.")
        return True
    if state_name == "await_adm_unban":
        _clear_user_state(user_id)
        target_id = int(_sanitize_admin_id_value(clean, 0))
        set_user_flag(target_id, "is_banned", 0)
        send_message(chat_id, f"{pe('ok')} Kullanici <code>{target_id}</code> bani kaldirildi.")
        return True
    if state_name == "await_adm_exempt":
        _clear_user_state(user_id)
        target_id = int(_sanitize_admin_id_value(clean, 0))
        set_user_flag(target_id, "scan_exempt", 1)
        send_message(chat_id, f"{pe('ok')} Kullanici <code>{target_id}</code> guvenlik taramasindan muaf tutuldu.")
        return True
    if state_name == "await_adm_slots":
        _clear_user_state(user_id)
        t_uid_s, delta_s = [x.strip() for x in clean.split("|", 1)]
        new_val = add_extra_slots(int(_sanitize_admin_id_value(t_uid_s, 0)), int(delta_s))
        send_message(chat_id, f"{pe('ok')} Kullanici <code>{t_uid_s}</code> ekstra slotu: <b>{new_val}</b>")
        return True
    if state_name == "await_adm_pkg":
        _clear_user_state(user_id)
        t_uid_s, pkg_s = [x.strip() for x in clean.split("|", 1)]
        pkg_norm = next((k for k in PACKAGES if k.lower() == pkg_s.lower()), "Eco")
        set_user_flag(int(_sanitize_admin_id_value(t_uid_s, 0)), "package", pkg_norm)
        send_message(chat_id, f"{pe('ok')} Kullanici <code>{t_uid_s}</code> paketi: <b>{pkg_norm}</b>")
        return True
    if state_name == "await_adm_promo":
        _clear_user_state(user_id)
        parts = [x.strip() for x in clean.split("|")]
        if len(parts) < 3:
            send_message(chat_id, f"{pe('warn')} Format: <code>KOD | slot/pkg | DEGER | MAX_KULLANIM</code>")
            return True
        max_u = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 25
        create_promo_code(parts[0], parts[1], parts[2], max_uses=max_u)
        send_message(chat_id, f"{pe('ok')} Promosyon kodu tanimlandi: <code>{html.escape(parts[0].upper())}</code>")
        return True

    return False


def _parse_id_arg(arg_str: str, user_id: int) -> Optional[int]:
    """Resolves a bot ID from command arguments, or falls back to user's latest bot."""
    clean = (arg_str or "").strip()
    if clean.isdigit():
        return int(clean)
    bots = get_user_bots(user_id)
    if bots:
        return int(bots[-1]["id"])
    return None


def _handle_admin_slash_command(chat_id: int, user_id: int, cmd: str, arg: str, full_text: str) -> bool:
    """Handles 35+ admin commands. Returns True if `cmd` matched an admin command."""
    admin_cmds = {
        "/admin", "/adminhelp", "/allbots", "/botinfo", "/botfile", "/botlogs",
        "/clearlogs", "/delbotid", "/startall", "/stopall", "/restartall",
        "/users", "/userinfo", "/userbots", "/ban", "/unban", "/addadmin",
        "/remadmin", "/exempt", "/unexempt", "/setpkg", "/addslot", "/remslot",
        "/setlimit", "/addpromo", "/delpromo", "/promos", "/addtpl", "/deltpl",
        "/tpls", "/broadcast", "/dm", "/ping", "/keepalive", "/sysinfo",
        "/dbstats", "/cleanup",
    }
    if cmd not in admin_cmds:
        return False

    if not is_user_admin(user_id):
        send_message(chat_id, f"{pe('err')} Bu komut sadece yetkili adminler icindir.")
        return True

    if cmd == "/admin":
        txt, kb = build_admin_panel_view()
        send_message(chat_id, txt, reply_markup=kb)
    elif cmd == "/adminhelp":
        send_message(chat_id, build_admin_commands_text())
    elif cmd == "/allbots":
        txt, kb = build_all_bots_admin_view()
        send_message(chat_id, txt, reply_markup=kb)
    elif cmd == "/botinfo":
        if not arg.isdigit():
            send_message(chat_id, f"{pe('warn')} Kullanim: <code>/botinfo &lt;id&gt;</code>")
            return True
        b = get_bot_by_id(int(arg))
        if not b:
            send_message(chat_id, f"{pe('err')} Bot #{arg} bulunamadi.")
            return True
        send_message(
            chat_id,
            f"{pe('my_bots')} <b>Bot #{b['id']}</b>\n"
            f"Ad: <b>{html.escape(b['name'])}</b> | Sahip: <code>{b['owner_id']}</code>\n"
            f"Durum: <code>{b['status']}</code> | PID: <code>{b.get('pid') or '-'}</code>\n"
            f"Giris: <code>{html.escape(b['entry_file'])}</code> | Klasor: <code>{html.escape(b['folder_path'])}</code>",
        )
    elif cmd == "/botfile":
        if not arg.isdigit():
            bots = get_all_bots()
            kb = _build_bot_selector_keyboard(bots, action_prefix="adm_bot_file", back_cb="menu:admin")
            send_message(chat_id, f"{pe('replace_bot')} Bot ID girin veya secin:", reply_markup=kb)
            return True
        _send_bot_file_to_chat(chat_id, int(arg))
    elif cmd == "/botlogs":
        if not arg.isdigit():
            bots = get_all_bots()
            kb = _build_bot_selector_keyboard(bots, action_prefix="bot_logs", back_cb="menu:admin")
            send_message(chat_id, f"{pe('logs_bot')} Bot ID girin veya secin:", reply_markup=kb)
            return True
        send_message(chat_id, f"{pe('logs_bot')} <b>Bot #{arg}</b>\n<pre>{html.escape(read_bot_logs(int(arg), 45))}</pre>")
    elif cmd == "/clearlogs":
        if not arg.isdigit():
            send_message(chat_id, f"{pe('warn')} Kullanim: <code>/clearlogs &lt;id&gt;</code>")
            return True
        _, m = clear_bot_logs(int(arg))
        send_message(chat_id, m)
    elif cmd == "/delbotid":
        if not arg.isdigit():
            bots = get_all_bots()
            kb = _build_bot_selector_keyboard(bots, action_prefix="bot_ask_del", back_cb="menu:admin")
            send_message(chat_id, f"{pe('delete_bot')} Silinecek bot ID secin:", reply_markup=kb)
            return True
        conf = build_delete_confirm_view(int(arg), back_cb="menu:admin")
        if conf:
            send_message(chat_id, conf[0], reply_markup=conf[1])
        else:
            send_message(chat_id, f"{pe('err')} Bot #{arg} bulunamadi.")
    elif cmd == "/startall":
        cnt = sum(1 for b in get_all_bots() if start_bot_process(int(b["id"]))[0])
        send_message(chat_id, f"{pe('ok')} {cnt} bot baslatildi.")
    elif cmd == "/stopall":
        cnt = sum(1 for b in get_all_bots() if stop_bot_process(int(b["id"]))[0])
        send_message(chat_id, f"{pe('ok')} {cnt} bot durduruldu.")
    elif cmd == "/restartall":
        cnt = sum(1 for b in get_all_bots() if restart_bot_process(int(b["id"]))[0])
        send_message(chat_id, f"{pe('ok')} {cnt} bot yeniden baslatildi.")
    elif cmd == "/users":
        u_list = get_all_users()[:25]
        lines = [f"{pe('profile')} <b>Kullanicilar ({len(u_list)})</b>"]
        for u in u_list:
            lines.append(
                f"ID: <code>{u['user_id']}</code> | {html.escape(u.get('first_name') or '-')} "
                f"| {u['package']} | ban={u['is_banned']} adm={u['is_admin']}"
            )
        send_message(chat_id, "\n".join(lines))
    elif cmd == "/userinfo":
        if not arg.isdigit():
            send_message(chat_id, f"{pe('warn')} Kullanim: <code>/userinfo &lt;uid&gt;</code>")
            return True
        u = get_user(int(arg))
        if not u:
            send_message(chat_id, f"{pe('err')} Kullanici bulunamadi.")
            return True
        send_message(
            chat_id,
            f"{pe('profile')} <b>Kullanici #{u['user_id']}</b>\n"
            f"Ad: {html.escape(u.get('first_name') or '-')} (@{html.escape(u.get('username') or '-')})\n"
            f"Paket: {u['package']} | Ek Slot: {u['extra_slots']}\n"
            f"Admin: {u['is_admin']} | Ban: {u['is_banned']} | Muaf: {u['scan_exempt']}",
        )
    elif cmd == "/userbots":
        if not arg.isdigit():
            send_message(chat_id, f"{pe('warn')} Kullanim: <code>/userbots &lt;uid&gt;</code>")
            return True
        ubots = get_user_bots(int(arg))
        kb = _build_bot_selector_keyboard(ubots, action_prefix="bot_detail", back_cb="menu:admin")
        send_message(chat_id, f"{pe('my_bots')} Kullanici <code>{arg}</code> botlari ({len(ubots)}):", reply_markup=kb)
    elif cmd == "/ban" and arg.isdigit():
        if int(arg) == MAIN_ADMIN_ID:
            send_message(chat_id, f"{pe('warn')} Ana admin banlanamaz.")
        else:
            set_user_flag(int(arg), "is_banned", 1)
            send_message(chat_id, f"{pe('ok')} <code>{arg}</code> banlandi.")
    elif cmd == "/unban" and arg.isdigit():
        set_user_flag(int(arg), "is_banned", 0)
        send_message(chat_id, f"{pe('ok')} <code>{arg}</code> bani kaldirildi.")
    elif cmd == "/addadmin" and arg.isdigit():
        set_user_flag(int(arg), "is_admin", 1)
        set_user_flag(int(arg), "scan_exempt", 1)
        send_message(chat_id, f"{pe('ok')} <code>{arg}</code> admin yapildi.")
    elif cmd == "/remadmin" and arg.isdigit():
        if int(arg) == MAIN_ADMIN_ID:
            send_message(chat_id, f"{pe('warn')} Ana admin yetkisi alinamaz.")
        else:
            set_user_flag(int(arg), "is_admin", 0)
            send_message(chat_id, f"{pe('ok')} <code>{arg}</code> adminlikten cikarildi.")
    elif cmd == "/exempt" and arg.isdigit():
        set_user_flag(int(arg), "scan_exempt", 1)
        send_message(chat_id, f"{pe('ok')} <code>{arg}</code> taramadan muaf tutuldu.")
    elif cmd == "/unexempt" and arg.isdigit():
        set_user_flag(int(arg), "scan_exempt", 0)
        send_message(chat_id, f"{pe('ok')} <code>{arg}</code> tarama muafiyeti kaldirildi.")
    elif cmd == "/setpkg":
        p_parts = arg.split()
        if len(p_parts) >= 2 and p_parts[0].isdigit():
            pkg_n = next((k for k in PACKAGES if k.lower() == p_parts[1].lower()), "Eco")
            set_user_flag(int(p_parts[0]), "package", pkg_n)
            send_message(chat_id, f"{pe('ok')} <code>{p_parts[0]}</code> paketi: <b>{pkg_n}</b>")
        else:
            send_message(chat_id, f"{pe('warn')} Kullanim: <code>/setpkg &lt;uid&gt; &lt;Eco|Pro|Premium|Ultra&gt;</code>")
    elif cmd == "/addslot":
        p_parts = arg.split()
        if len(p_parts) >= 2 and p_parts[0].isdigit():
            nv = add_extra_slots(int(p_parts[0]), int(p_parts[1]))
            send_message(chat_id, f"{pe('ok')} <code>{p_parts[0]}</code> yeni ekstra slot: <b>{nv}</b>")
        else:
            send_message(chat_id, f"{pe('warn')} Kullanim: <code>/addslot &lt;uid&gt; &lt;adet&gt;</code>")
    elif cmd == "/remslot":
        p_parts = arg.split()
        if len(p_parts) >= 2 and p_parts[0].isdigit():
            nv = add_extra_slots(int(p_parts[0]), -abs(int(p_parts[1])))
            send_message(chat_id, f"{pe('ok')} <code>{p_parts[0]}</code> yeni ekstra slot: <b>{nv}</b>")
        else:
            send_message(chat_id, f"{pe('warn')} Kullanim: <code>/remslot &lt;uid&gt; &lt;adet&gt;</code>")
    elif cmd == "/setlimit":
        p_parts = arg.split()
        if len(p_parts) >= 2 and p_parts[0].isdigit():
            uid_l = int(p_parts[0])
            target_tot = max(1, int(p_parts[1]))
            u_l = ensure_user(uid_l)
            base_l = PACKAGES.get(u_l.get("package", "Eco"), PACKAGES["Eco"])["max_bots"]
            set_user_flag(uid_l, "extra_slots", max(0, target_tot - int(base_l)))
            send_message(chat_id, f"{pe('ok')} <code>{uid_l}</code> toplam slot limiti: <b>{get_user_bot_limit(uid_l)}</b>")
        else:
            send_message(chat_id, f"{pe('warn')} Kullanim: <code>/setlimit &lt;uid&gt; &lt;toplam_slot&gt;</code>")
    elif cmd == "/addpromo":
        parts = [x.strip() for x in arg.split("|")]
        if len(parts) >= 3:
            max_u = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 25
            create_promo_code(parts[0], parts[1], parts[2], max_uses=max_u)
            send_message(chat_id, f"{pe('ok')} Promo eklendi: <code>{html.escape(parts[0].upper())}</code>")
        else:
            send_message(chat_id, f"{pe('warn')} Kullanim: <code>/addpromo KOD|slot/pkg|DEGER|MAX</code>")
    elif cmd == "/delpromo":
        if delete_promo_code(arg):
            send_message(chat_id, f"{pe('ok')} Promo silindi: <code>{html.escape(arg.upper())}</code>")
        else:
            send_message(chat_id, f"{pe('err')} Promo bulunamadi.")
    elif cmd == "/promos":
        p_rows = list_promo_codes()
        txt_p = "\n".join(
            f"<code>{p['code']}</code> -> {p['reward_type']}:{p['reward_value']} ({p['used_count']}/{p['max_uses']})"
            for p in p_rows
        ) or "Promo yok."
        send_message(chat_id, f"{pe('promo')} <b>Promosyon Kodlari</b>\n{txt_p}")
    elif cmd == "/addtpl":
        _set_user_state(user_id, "await_tpl_name")
        send_message(chat_id, f"{pe('templates')} Sablon ismini yazin:")
    elif cmd == "/deltpl" and arg.isdigit():
        if delete_bot_template(int(arg)):
            send_message(chat_id, f"{pe('ok')} Sablon #{arg} silindi.")
        else:
            send_message(chat_id, f"{pe('err')} Sablon bulunamadi.")
    elif cmd == "/tpls":
        txt_t, kb_t = build_templates_view(user_id)
        send_message(chat_id, txt_t, reply_markup=kb_t)
    elif cmd == "/broadcast":
        if not arg:
            send_message(chat_id, f"{pe('warn')} Kullanim: <code>/broadcast &lt;mesaj&gt;</code>")
            return True
        cnt = sum(
            1
            for u in get_all_users()
            if int(u["user_id"]) != user_id and send_message(int(u["user_id"]), f"{pe('admin_contact')} <b>Duyuru</b>\n\n{html.escape(arg)}")
        )
        send_message(chat_id, f"{pe('ok')} Duyuru {cnt} kisiye gonderildi.")
    elif cmd == "/dm":
        p_parts = arg.split(maxsplit=1)
        if len(p_parts) == 2 and p_parts[0].isdigit():
            ok_dm = send_message(int(p_parts[0]), f"{pe('admin_contact')} <b>Admin Mesaji</b>\n\n{html.escape(p_parts[1])}")
            send_message(chat_id, f"{pe('ok')} Gonderildi." if ok_dm else f"{pe('err')} Gonderilemedi.")
        else:
            send_message(chat_id, f"{pe('warn')} Kullanim: <code>/dm &lt;uid&gt; &lt;mesaj&gt;</code>")
    elif cmd == "/ping":
        _ping_http_or_port_target(f"http://127.0.0.1:{HTTP_PORT}/health", port=HTTP_PORT)
        send_message(chat_id, f"{pe('ok')} Pong! Port <code>{HTTP_PORT}</code> aktif.")
    elif cmd == "/keepalive":
        for rb in get_all_bots():
            if rb.get("status") == "running":
                _send_start_to_running_bot(rb)
        _ping_http_or_port_target(f"http://127.0.0.1:{HTTP_PORT}/health", port=HTTP_PORT)
        send_message(chat_id, f"{pe('ok')} 10 dk keep-alive tetiklendi.")
    elif cmd == "/sysinfo":
        txt_s, kb_s = build_stats_view()
        send_message(chat_id, txt_s, reply_markup=kb_s)
    elif cmd == "/dbstats":
        st = get_global_stats()
        send_message(
            chat_id,
            f"{pe('stats')} <b>DB Istatistikleri</b>\n"
            f"Kullanici: <code>{st['total_users']}</code>\n"
            f"Bot: <code>{st['total_bots']}</code> (Aktif: <code>{st['running_bots']}</code>)\n"
            f"Proje: <code>{st['total_repos']}</code>",
        )
    elif cmd == "/cleanup":
        removed = 0
        for child in UPLOADS_ROOT.iterdir():
            if child.name.startswith("ragnar_up_") or child.name.startswith("ragnar_repo_"):
                shutil.rmtree(child, ignore_errors=True)
                removed += 1
        send_message(chat_id, f"{pe('ok')} {removed} gecici yukleme klasoru temizlendi.")
    else:
        send_message(chat_id, f"{pe('warn')} Komut islenemedi: <code>{html.escape(full_text)}</code>")

    return True


def handle_text_message(msg: Dict[str, Any]) -> None:
    """Processes incoming text messages, slash commands, and multi-step states."""
    chat = msg.get("chat") or {}
    from_user = msg.get("from") or {}
    chat_id = int(chat.get("id", 0))
    user_id = int(from_user.get("id", chat_id))
    chat_type = str(chat.get("type") or "private")
    text = str(msg.get("text") or "")

    print(f"[MSG] chat={chat_id} ({chat_type}) user={user_id} text={text[:80]!r}")
    ensure_user(user_id, from_user.get("username", ""), from_user.get("first_name", ""))

    if chat_type in {"group", "supergroup"}:
        record_user_group(user_id, chat_id, str(chat.get("title") or f"Grup {chat_id}"))

    if is_user_banned(user_id):
        send_message(chat_id, f"{pe('err')} Hesabiniz engellenmistir.")
        return

    stripped = text.strip()
    if stripped.startswith("/"):
        _clear_user_state(user_id)
        parts = stripped.split(maxsplit=1)
        cmd = parts[0].split("@", 1)[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if _handle_admin_slash_command(chat_id, user_id, cmd, arg, stripped):
            return

        if cmd in {"/start", "/menu"}:
            txt, kb = build_main_menu(user_id)
            send_message(chat_id, txt, reply_markup=kb)
        elif cmd == "/bots":
            txt, kb = build_bots_list_view(user_id)
            send_message(chat_id, txt, reply_markup=kb)
        elif cmd == "/botfile":
            bid = _parse_id_arg(arg, user_id)
            if bid is None:
                bots = get_user_bots(user_id)
                kb = _build_bot_selector_keyboard(bots, action_prefix="bot_getfile", back_cb="menu:main")
                send_message(chat_id, f"{pe('replace_bot')} Bot secin:", reply_markup=kb)
                return
            bot = get_bot_by_id(bid)
            if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
                send_message(chat_id, f"{pe('err')} Bot #{bid} bulunamadi veya yetkiniz yok.")
                return
            _send_bot_file_to_chat(chat_id, bid)
        elif cmd == "/startbot":
            bid = _parse_id_arg(arg, user_id)
            if bid is None:
                send_message(chat_id, f"{pe('warn')} Kullanim: <code>/startbot &lt;id&gt;</code>")
                return
            bot = get_bot_by_id(bid)
            if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
                send_message(chat_id, f"{pe('err')} Yetkiniz yok.")
                return
            _, m = start_bot_process(bid)
            send_message(chat_id, m)
        elif cmd == "/stopbot":
            bid = _parse_id_arg(arg, user_id)
            if bid is None:
                send_message(chat_id, f"{pe('warn')} Kullanim: <code>/stopbot &lt;id&gt;</code>")
                return
            bot = get_bot_by_id(bid)
            if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
                send_message(chat_id, f"{pe('err')} Yetkiniz yok.")
                return
            _, m = stop_bot_process(bid)
            send_message(chat_id, m)
        elif cmd == "/restartbot":
            bid = _parse_id_arg(arg, user_id)
            if bid is None:
                send_message(chat_id, f"{pe('warn')} Kullanim: <code>/restartbot &lt;id&gt;</code>")
                return
            bot = get_bot_by_id(bid)
            if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
                send_message(chat_id, f"{pe('err')} Yetkiniz yok.")
                return
            _, m = restart_bot_process(bid)
            send_message(chat_id, m)
        elif cmd == "/logs":
            bid = _parse_id_arg(arg, user_id)
            if bid is None:
                send_message(chat_id, f"{pe('warn')} Kullanim: <code>/logs &lt;id&gt;</code>")
                return
            bot = get_bot_by_id(bid)
            if not bot or (int(bot["owner_id"]) != user_id and not is_user_admin(user_id)):
                send_message(chat_id, f"{pe('err')} Yetkiniz yok.")
                return
            kb = style_buttons(
                [[make_btn("Log Sil", callback_data=f"bot_clear_logs:{bid}", style="danger", emoji_key="delete_bot")]]
            )
            send_message(chat_id, f"{pe('logs_bot')} <b>Bot #{bid} Loglari</b>\n<pre>{html.escape(read_bot_logs(bid, 40))}</pre>", reply_markup=kb)
        elif cmd == "/packages":
            txt, kb = build_packages_view(user_id, buy_mode=False)
            send_message(chat_id, txt, reply_markup=kb)
        elif cmd == "/buy":
            txt, kb = build_packages_view(user_id, buy_mode=True)
            send_message(chat_id, txt, reply_markup=kb)
        elif cmd == "/promo":
            if arg:
                _, p_msg = redeem_promo_code(user_id, arg)
                send_message(chat_id, p_msg)
            else:
                _set_user_state(user_id, "await_promo_code")
                send_message(chat_id, f"{pe('promo')} Promosyon kodunu girin:")
        elif cmd == "/profile":
            txt, kb = build_profile_view(user_id)
            send_message(chat_id, txt, reply_markup=kb)
        elif cmd == "/stats":
            txt, kb = build_stats_view()
            send_message(chat_id, txt, reply_markup=kb)
        elif cmd == "/support":
            _set_user_state(user_id, "await_support_msg")
            send_message(chat_id, f"{pe('admin_contact')} Destek mesajinizi yazin:")
        else:
            txt, kb = build_main_menu(user_id)
            send_message(chat_id, txt, reply_markup=kb)
        return

    st = _get_user_state(user_id)
    if st and _handle_state_input(chat_id, user_id, text, st):
        return

    if REPO_URL_REGEX.match(stripped):
        tmp_repo_dir = Path(tempfile.mkdtemp(prefix=f"ragnar_repo_{user_id}_", dir=str(UPLOADS_ROOT)))
        ok_r, r_msg = fetch_repo_into_folder(stripped, tmp_repo_dir)
        if not ok_r:
            send_message(chat_id, f"{pe('err')} Repo alinamadi: {html.escape(r_msg)}", reply_markup=_main_menu_only_keyboard())
            notify_admins_item_event(
                actor_user_id=user_id,
                accepted=False,
                category="REPO URL",
                item_detail=stripped,
                reason=r_msg,
            )
            shutil.rmtree(tmp_repo_dir, ignore_errors=True)
            return
        repo_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", stripped.rstrip("/").split("/")[-1]).strip("_") or "RepoBot"
        _finalize_uploaded_bot_folder(
            chat_id=chat_id,
            user_id=user_id,
            staging_folder=tmp_repo_dir,
            display_name=repo_slug,
            source_label=f"REPO ({stripped})",
        )
        shutil.rmtree(tmp_repo_dir, ignore_errors=True)
        return

    if stripped:
        txt, kb = build_main_menu(user_id)
        send_message(chat_id, txt, reply_markup=kb)


def process_update(upd: Dict[str, Any]) -> None:
    """Dispatches a single Telegram update object safely."""
    try:
        if "pre_checkout_query" in upd:
            pcq = upd["pre_checkout_query"] or {}
            answer_pre_checkout_query(str(pcq.get("id", "")), ok=True)
            return

        if "callback_query" in upd:
            handle_callback_query(upd["callback_query"] or {})
            return

        msg = upd.get("message") or upd.get("edited_message")
        if msg:
            if msg.get("successful_payment"):
                sp = msg["successful_payment"]
                from_u = msg.get("from") or {}
                uid = int(from_u.get("id", (msg.get("chat") or {}).get("id", 0)))
                stars_amt = int(sp.get("total_amount", 0))
                pkg_name = "Pro"
                try:
                    payload_obj = json.loads(sp.get("invoice_payload") or "{}")
                    if payload_obj.get("pkg") in PACKAGES:
                        pkg_name = payload_obj["pkg"]
                except Exception:
                    pass
                record_star_payment(
                    user_id=uid,
                    package_name=pkg_name,
                    stars_amount=stars_amt,
                    telegram_charge_id=str(sp.get("telegram_payment_charge_id") or ""),
                    provider_charge_id=str(sp.get("provider_payment_charge_id") or ""),
                )
                send_message(
                    uid,
                    f"{pe('ok')} <b>Odeme Basarili!</b>\n"
                    f"{pe('packages')} Paketiniz <b>{html.escape(pkg_name)}</b> olarak aktifleştirildi ({stars_amt} XTR).",
                )
                return

            if msg.get("document"):
                handle_document_message(msg)
            elif "text" in msg and msg["text"] is not None:
                handle_text_message(msg)
    except Exception as exc:
        print(f"[POLL] process_update hatasi: {exc}\n{traceback.format_exc()}")


# ==============================================================================
# 11. GÜVENLİ LONG-POLLING & ANA ÇALIŞTIRMA DÖNGÜSÜ
# ==============================================================================

def polling_loop() -> None:
    """Long-polling loop with `offset = update_id + 1` and resilient backoff on network errors."""
    offset: Optional[int] = None
    backoff = 1.0
    print(f"[BOOT] polling_loop baslatildi ({BOT_USERNAME}).")

    while not stop_event.is_set():
        params: Dict[str, Any] = {
            "timeout": 25,
            "allowed_updates": json.dumps(["message", "edited_message", "callback_query", "pre_checkout_query"]),
        }
        if offset is not None:
            params["offset"] = offset

        ok, data = _http_get("getUpdates", params=params, timeout=35)
        if not ok:
            desc = str(data.get("description") or "")
            if "409" in desc or "Conflict" in desc:
                print(f"[POLL] 409 Conflict algilandi, {backoff:.1f}s bekleniyor...")
            else:
                print(f"[POLL] getUpdates hatasi ({desc}), {backoff:.1f}s bekleniyor...")
            stop_event.wait(backoff)
            backoff = min(15.0, backoff * 1.5)
            continue

        backoff = 1.0
        updates = data.get("result") or []
        for upd in updates:
            upd_id = upd.get("update_id")
            if isinstance(upd_id, int):
                offset = upd_id + 1
            worker_pool.submit(process_update, upd)


def _signal_handler(signum: int, frame: Any) -> None:
    """Gracefully stops polling, keep-alive, watchdog, and child bot processes on SIGINT/SIGTERM."""
    _ = frame
    print(f"\n[SHUTDOWN] Sinyal {signum} alindi, temiz kapanis baslatiliyor...")
    stop_event.set()
    for b in get_all_bots():
        if b.get("status") == "running":
            stop_bot_process(int(b["id"]), silent=True)


def main() -> None:
    """Main entry point initializing DB, resetting stale PIDs, registering commands & starting threads."""
    signal.signal(signal.SIGINT, _signal_handler)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _signal_handler)

    init_db()
    reset_stale_pids_on_boot()
    delete_webhook_on_boot()
    setup_bot_commands()

    threading.Thread(target=http_server_loop, name="ragnar_http_server", daemon=True).start()
    threading.Thread(target=process_watchdog_loop, name="ragnar_watchdog", daemon=True).start()
    threading.Thread(target=keepalive_10m_loop, name="ragnar_keepalive_10m", daemon=True).start()

    try:
        polling_loop()
    finally:
        stop_event.set()
        for b in get_all_bots():
            if b.get("status") == "running":
                stop_bot_process(int(b["id"]), silent=True)
        worker_pool.shutdown(wait=False)
        print("[SHUTDOWN] RagnarHosting kapatildi.")


if __name__ == "__main__":
    main()
