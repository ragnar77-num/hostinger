import os
import re
import sys
import ast
import time
import json
import html
import shutil
import signal
import sqlite3
import zipfile
import urllib.request
import urllib.error
import subprocess
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ==========================================
# TEMEL KONFIGURASYON VE KIMLIK BILGILERI
# ==========================================
BOT_TOKEN = "9156785648:AAEWBgUg9qxutb1dP8Z2C25I5zy81ZzaXmg"
BOT_USERNAME = "@RagnarHostingApp"
MAIN_ADMIN_ID = 8813958289

# Non-blocking (block=False) calisma bayragi
BLOCK = False

# Her bot icin bellek/CPU limitleri (MB / saniye)
DEFAULT_BOT_RAM_MB = 256
DEFAULT_BOT_CPU_SEC = 3600

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BOTS_DIR = os.path.join(BASE_DIR, "hosted_bots")
CLONES_DIR = os.path.join(BASE_DIR, "cloned_bots")
TEMP_DIR = os.path.join(BASE_DIR, "temp_uploads")
DB_PATH = os.path.join(BASE_DIR, "ragnar_hosting.db")

os.makedirs(BOTS_DIR, exist_ok=True)
os.makedirs(CLONES_DIR, exist_ok=True)
os.makedirs(TEMP_DIR, exist_ok=True)


# ==========================================
# RENDER / HOSTING HTTP PORT SUNUCUSU
# ==========================================
class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"OK - RagnarHostingApp alive"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()

    def log_message(self, format, *args):
        return


def start_health_server():
    port_raw = os.environ.get("PORT", "").strip()
    if not port_raw:
        return
    try:
        port = int(port_raw)
    except ValueError:
        port = 10000

    def _serve():
        try:
            server = ThreadingHTTPServer(("0.0.0.0", port), _HealthHandler)
            print(f"HTTP PORT SUNUCUSU AKTIF: 0.0.0.0:{port}", flush=True)
            server.serve_forever()
        except Exception as e:
            print(f"HTTP PORT SUNUCUSU UYARISI: {e}", flush=True)

    threading.Thread(target=_serve, daemon=True).start()


# ==========================================
# PREMIUM EMOJI MOTORU
# ==========================================
PREMIUM_EMOJI_TABLE = """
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

EMOJI_MAP = {}
for _line in PREMIUM_EMOJI_TABLE.strip().splitlines():
    _parts = _line.strip().split()
    if len(_parts) == 2:
        EMOJI_MAP[_parts[0]] = _parts[1]


def pe(key_char: str) -> str:
    """Mesaj metinlerinde <tg-emoji emoji-id="...">...</tg-emoji> etiketi uretir."""
    eid = EMOJI_MAP.get(key_char)
    if eid:
        return f'<tg-emoji emoji-id="{eid}">{key_char}</tg-emoji>'
    fallback_id = EMOJI_MAP.get("🔹", "5357080315657473665")
    return f'<tg-emoji emoji-id="{fallback_id}">{key_char}</tg-emoji>'


def make_btn(text: str, icon_key: str = "🔹", **kwargs) -> dict:
    """
    Buton metnini temiz tutar, icon_custom_emoji_id ekler ve
    callback_data / url / pay anahtarindan hemen sonra style siralar.
    """
    eid = str(EMOJI_MAP.get(icon_key, EMOJI_MAP.get("🔹", "5357080315657473665")))
    btn = {"text": text}
    for action_key in ("callback_data", "url", "pay"):
        if action_key in kwargs:
            btn[action_key] = kwargs.pop(action_key)
    btn["style"] = kwargs.pop("style", "primary")
    btn["icon_custom_emoji_id"] = eid
    for k, v in kwargs.items():
        btn[k] = v
    return btn


def style_buttons(rows: list) -> dict:
    """
    Tum butonlara callback_data (veya url/pay) alanindan hemen sonra
    sirayla style="primary", style="success", style="danger" ekler
    ve icon_custom_emoji_id alanini korur.
    """
    styles = ["primary", "success", "danger"]
    idx = 0
    styled_keyboard = []
    for row in rows:
        new_row = []
        for btn in row:
            b = dict(btn)
            st_val = styles[idx % 3]
            ordered = {"text": b["text"]}
            for action_key in ("callback_data", "url", "pay"):
                if action_key in b:
                    ordered[action_key] = b[action_key]
            ordered["style"] = st_val
            if "icon_custom_emoji_id" in b:
                ordered["icon_custom_emoji_id"] = str(b["icon_custom_emoji_id"])
            for k, v in b.items():
                if k not in ordered:
                    ordered[k] = v
            idx += 1
            new_row.append(ordered)
        styled_keyboard.append(new_row)
    return {"inline_keyboard": styled_keyboard}


# ==========================================
# PAKETLER VE 30+ GUVENLIK KURALLARI
# ==========================================
PACKAGES = {
    "Eco": {"limit": 2, "stars": 0, "title": "Eco"},
    "Pro": {"limit": 3, "stars": 15, "title": "Pro"},
    "Premium": {"limit": 5, "stars": 30, "title": "Premium"},
    "Ultra": {"limit": 10, "stars": 50, "title": "Ultra"},
}

CRITICAL_MODULES = {
    "subprocess", "pty", "ctypes", "cffi", "mmap", "resource",
    "posix", "nt", "winreg", "msvcrt", "pwd", "grp", "spwd",
    "crypt", "termios", "tty", "fcntl", "syslog", "nis",
    "telnetlib", "ftplib", "smtplib", "poplib", "imaplib",
    "paramiko", "fabric", "pexpect", "scapy", "nmap", "pwntools",
    "pynput", "keyboard", "mouse", "mss", "pyautogui", "asyncio.subprocess"
}

MODERATE_MODULES = {
    "urllib", "urllib.request", "urllib3", "socket", "http.server",
    "socketserver", "shutil", "pickle", "marshal", "shelve",
    "importlib", "pkgutil", "zipimport", "webbrowser", "tempfile",
    "glob", "pathlib", "inspect", "gc", "sys", "os", "sqlite3",
    "tarfile", "zipfile", "base64", "hashlib", "hmac"
}

CRITICAL_CALLS = {
    "eval", "exec", "compile", "__import__", "os.system", "os.popen",
    "os.spawnl", "os.spawnle", "os.spawnlp", "os.spawnv", "os.execl",
    "os.execv", "os.fork", "os.kill", "os.remove", "os.unlink",
    "os.rmdir", "shutil.rmtree", "shutil.move", "open"
}

BANNED_PIP_PACKAGES = {
    "subprocess.run", "os-sys", "paramiko", "fabric", "pexpect",
    "scapy", "python-nmap", "pwntools", "pynput", "keyboard",
    "mouse", "pyautogui", "mss", "pyinstaller", "cx-freeze",
    "nuitka", "cython", "psutil", "pywin32", "wmi", "netifaces",
    "pcapy", "impacket", "mitmproxy", "frida", "frida-tools",
    "capstone", "keystone-engine", "unicorn", "ropper", "pycryptodome",
    "requests-toolbelt", "dnspython", "pyshark", "dpkt", "r2pipe"
}

# ==========================================
# VERITABANI (SQLITE3)
# ==========================================
db_lock = threading.Lock()


def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db_lock:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                package TEXT DEFAULT 'Eco',
                extra_slots INTEGER DEFAULT 0,
                is_admin INTEGER DEFAULT 0,
                is_banned INTEGER DEFAULT 0,
                joined_at TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS bots (
                bot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                bot_name TEXT,
                bot_username TEXT,
                bot_token TEXT,
                folder_path TEXT,
                entry_file TEXT,
                status TEXT DEFAULT 'stopped',
                pid INTEGER DEFAULT 0,
                security_status TEXT DEFAULT 'approved',
                security_notes TEXT,
                created_at TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS cloned_bots (
                clone_id INTEGER PRIMARY KEY AUTOINCREMENT,
                clone_name TEXT,
                clone_token TEXT,
                clone_admin_id INTEGER,
                extra_config TEXT,
                folder_path TEXT,
                status TEXT DEFAULT 'stopped',
                pid INTEGER DEFAULT 0,
                created_at TEXT
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS promos (
                code TEXT PRIMARY KEY,
                promo_type TEXT,
                value TEXT,
                uses_left INTEGER,
                used_by TEXT DEFAULT ''
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_groups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                chat_id INTEGER,
                title TEXT,
                link TEXT,
                UNIQUE(user_id, chat_id)
            )
        """)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute("""
            INSERT OR IGNORE INTO users (user_id, username, first_name, package, extra_slots, is_admin, is_banned, joined_at)
            VALUES (?, 'RagnarOwner', 'Ragnar Admin', 'Ultra', 9999, 1, 0, ?)
        """, (MAIN_ADMIN_ID, now))
        cur.execute("UPDATE users SET is_admin = 1 WHERE user_id = ?", (MAIN_ADMIN_ID,))
        conn.commit()
        conn.close()


def is_user_admin(uid: int) -> bool:
    if uid == MAIN_ADMIN_ID:
        return True
    u = get_user(uid)
    return bool(u and u.get("is_admin"))


def ensure_user(user_obj: dict):
    uid = user_obj["id"]
    uname = user_obj.get("username") or "Yok"
    fname = user_obj.get("first_name") or "Kullanici"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with db_lock:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT user_id FROM users WHERE user_id = ?", (uid,))
        if cur.fetchone() is None:
            is_adm = 1 if uid == MAIN_ADMIN_ID else 0
            pkg = "Ultra" if is_adm else "Eco"
            cur.execute("""
                INSERT INTO users (user_id, username, first_name, package, extra_slots, is_admin, is_banned, joined_at)
                VALUES (?, ?, ?, ?, 0, ?, 0, ?)
            """, (uid, uname, fname, pkg, is_adm, now))
        else:
            cur.execute("UPDATE users SET username = ?, first_name = ? WHERE user_id = ?", (uname, fname, uid))
        conn.commit()
        conn.close()


def get_user(uid: int):
    with db_lock:
        conn = get_db()
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (uid,)).fetchone()
        conn.close()
        return dict(row) if row else None


def get_user_max_slots(user: dict) -> int:
    if is_user_admin(user["user_id"]):
        return 999999
    pkg_limit = PACKAGES.get(user["package"], PACKAGES["Eco"])["limit"]
    return pkg_limit + int(user.get("extra_slots", 0))


def get_user_bot_count(uid: int) -> int:
    with db_lock:
        conn = get_db()
        if is_user_admin(uid):
            cnt = conn.execute("SELECT COUNT(*) FROM bots WHERE user_id = ?", (uid,)).fetchone()[0]
        else:
            cnt = conn.execute("SELECT COUNT(*) FROM bots WHERE user_id = ? AND security_status != 'rejected'", (uid,)).fetchone()[0]
        conn.close()
        return cnt


# ==========================================
# TELEGRAM API ISTEMCISI (NON-BLOCKING)
# ==========================================
API_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"


def tg_api(method: str, payload: dict = None, timeout: int = 8):
    url = f"{API_URL}/{method}"
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        return {"ok": False, "error": err_body}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def tg_api_async(method: str, payload: dict = None, timeout: int = 8):
    """Ana akisi hic durdurmadan arka planda Telegram API cagrisi yapar."""
    threading.Thread(target=tg_api, args=(method, payload, timeout), daemon=True).start()


def tg_send_document(chat_id: int, file_path: str, caption: str = "", buttons: list = None):
    boundary = f"----WebKitFormBoundary{int(time.time() * 1000)}"
    lines = []
    fields = {"chat_id": str(chat_id), "parse_mode": "HTML"}
    if caption:
        fields["caption"] = caption
    if buttons:
        fields["reply_markup"] = json.dumps(style_buttons(buttons))

    for k, v in fields.items():
        lines.append(f"--{boundary}".encode())
        lines.append(f'Content-Disposition: form-data; name="{k}"'.encode())
        lines.append(b"")
        lines.append(v.encode("utf-8"))

    filename = os.path.basename(file_path)
    with open(file_path, "rb") as f:
        file_bytes = f.read()

    lines.append(f"--{boundary}".encode())
    lines.append(f'Content-Disposition: form-data; name="document"; filename="{filename}"'.encode())
    lines.append(b"Content-Type: application/octet-stream")
    lines.append(b"")
    lines.append(file_bytes)
    lines.append(f"--{boundary}--".encode())
    lines.append(b"")

    body = b"\r\n".join(lines)
    req = urllib.request.Request(
        f"{API_URL}/sendDocument",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        return {"ok": False, "error": str(e)}


def tg_download_file(file_id: str, dest_path: str) -> bool:
    res = tg_api("getFile", {"file_id": file_id}, timeout=8)
    if not res.get("ok"):
        return False
    file_path = res["result"]["file_path"]
    dl_url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file_path}"
    try:
        req = urllib.request.Request(dl_url)
        with urllib.request.urlopen(req, timeout=15) as r, open(dest_path, "wb") as out:
            out.write(r.read())
        return True
    except Exception:
        return False


def send_typing(chat_id: int):
    tg_api_async("sendChatAction", {"chat_id": chat_id, "action": "typing"}, timeout=5)


def send_msg(chat_id: int, text: str, buttons: list = None):
    send_typing(chat_id)
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }
    if buttons:
        payload["reply_markup"] = style_buttons(buttons)
    return tg_api("sendMessage", payload, timeout=8)


def edit_msg(chat_id: int, message_id: int, text: str, buttons: list = None):
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }
    if buttons:
        payload["reply_markup"] = style_buttons(buttons)
    res = tg_api("editMessageText", payload, timeout=6)
    if not res.get("ok"):
        err = str(res.get("error", ""))
        if "message is not modified" in err:
            return res
        if "too many requests" in err.lower() or "retry after" in err.lower():
            return res
    return res


def setup_bot_commands():
    user_cmds = [
        {"command": "start", "description": "Bot start - Ana Menu"},
        {"command": "bots", "description": "Botlarim ve Dosyalarim"},
        {"command": "packages", "description": "Paketler ve Limitler"},
        {"command": "promo", "description": "Promo Kodu Kullan"},
        {"command": "profile", "description": "Profil Bilgilerim"},
        {"command": "stats", "description": "Sistem Ozellikleri"},
        {"command": "support", "description": "Admin Iletisim"}
    ]
    tg_api("setMyCommands", {"commands": user_cmds}, timeout=6)

    admin_cmds = user_cmds + [
        {"command": "admin", "description": "Admin Kontrol Paneli"}
    ]
    with db_lock:
        conn = get_db()
        admins = conn.execute("SELECT user_id FROM users WHERE is_admin = 1").fetchall()
        conn.close()
    admin_ids = {r["user_id"] for r in admins} | {MAIN_ADMIN_ID}
    for aid in admin_ids:
        tg_api("setMyCommands", {
            "commands": admin_cmds,
            "scope": {"type": "chat", "chat_id": aid}
        }, timeout=6)


# ==========================================
# TOKEN TESPITI VE SATIR-SATIR GUVENLIK TARAMASI
# ==========================================
TOKEN_REGEX = re.compile(r"\b\d{8,11}:[A-Za-z0-9_-]{35}\b")


def extract_token_from_folder(folder_path: str) -> str:
    for root, _, files in os.walk(folder_path):
        for fn in files:
            if fn.endswith((".py", ".env", ".txt", ".json", ".ini", ".cfg")):
                fpath = os.path.join(root, fn)
                try:
                    with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read()
                    m = TOKEN_REGEX.search(content)
                    if m:
                        return m.group(0)
                except Exception:
                    pass
    return ""


def verify_telegram_token(token: str) -> dict:
    if not token:
        return {"valid": False, "username": "Tespit Edilemedi", "name": "Bilinmiyor"}
    url = f"https://api.telegram.org/bot{token}/getMe"
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("ok"):
                res = data["result"]
                uname = res.get("username")
                return {
                    "valid": True,
                    "username": f"@{uname}" if uname else "KullaniciAdiYok",
                    "name": res.get("first_name", "Bot")
                }
    except Exception:
        pass
    return {"valid": False, "username": "TokenDogrulanamadi", "name": "Bilinmiyor"}


def check_syntax_all_py(folder_path: str) -> list[str]:
    """Tum .py dosyalarindaki syntax hatalarini onceden yakalar."""
    syntax_errs = []
    for root, _, files in os.walk(folder_path):
        if "site_packages" in root.split(os.sep):
            continue
        for fn in files:
            if not fn.endswith(".py"):
                continue
            fpath = os.path.join(root, fn)
            rel = os.path.relpath(fpath, folder_path)
            try:
                with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                    src = f.read()
                ast.parse(src, filename=rel)
            except SyntaxError as se:
                syntax_errs.append(f"{rel}:{se.lineno} -> SyntaxError: {se.msg}")
            except Exception as e:
                syntax_errs.append(f"{rel} -> Okuma hatasi: {e}")
    return syntax_errs


def deep_security_scan(folder_path: str, bypass_for_admin: bool = False) -> dict:
    """
    1. satirdan son satira kadar tum .py dosyalarini AST ve satir bazli tarar.
    Admin kullanicilar icin kisitlama uygulanmaz.
    """
    if bypass_for_admin:
        return {"level": "safe", "reasons": ["Admin yetkisi - Tum dosyalara ve islemlere tam izin verildi."]}

    critical_hits = []
    moderate_hits = []

    for root, _, files in os.walk(folder_path):
        if "site_packages" in root.split(os.sep):
            continue
        for fn in files:
            if not fn.endswith(".py"):
                continue
            fpath = os.path.join(root, fn)
            rel_name = os.path.relpath(fpath, folder_path)
            try:
                with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                    source = f.read()
            except Exception as e:
                critical_hits.append(f"{rel_name}: Dosya okunamadi ({e})")
                continue

            lines = source.splitlines()
            total_lines = len(lines)

            try:
                tree = ast.parse(source, filename=rel_name)
                for node in ast.walk(tree):
                    line_no = getattr(node, "lineno", 1)
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            mod = alias.name.split(".")[0]
                            if mod in CRITICAL_MODULES or alias.name in CRITICAL_MODULES:
                                critical_hits.append(f"{rel_name}:{line_no}/{total_lines} -> Yasakli modul: {alias.name}")
                            elif mod in MODERATE_MODULES or alias.name in MODERATE_MODULES:
                                moderate_hits.append(f"{rel_name}:{line_no}/{total_lines} -> Riskli modul: {alias.name}")
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        mod = node.module.split(".")[0]
                        if mod in CRITICAL_MODULES or node.module in CRITICAL_MODULES:
                            critical_hits.append(f"{rel_name}:{line_no}/{total_lines} -> Yasakli import: {node.module}")
                        elif mod in MODERATE_MODULES or node.module in MODERATE_MODULES:
                            moderate_hits.append(f"{rel_name}:{line_no}/{total_lines} -> Riskli import: {node.module}")
                    elif isinstance(node, ast.Call):
                        call_name = ""
                        if isinstance(node.func, ast.Name):
                            call_name = node.func.id
                        elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                            call_name = f"{node.func.value.id}.{node.func.attr}"
                        if call_name in CRITICAL_CALLS:
                            critical_hits.append(f"{rel_name}:{line_no}/{total_lines} -> Tehlikeli cagri: {call_name}()")
            except SyntaxError as se:
                critical_hits.append(f"{rel_name}:{se.lineno}/{total_lines} -> Sozdizimi Hatasi: {se.msg}")

            for idx, line in enumerate(lines, start=1):
                stripped = line.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                if "base64.b64decode" in stripped and ("exec" in stripped or "eval" in stripped):
                    critical_hits.append(f"{rel_name}:{idx}/{total_lines} -> Sifreli kod calistirma")
                if "rm -rf" in stripped or "mkfs" in stripped or ":(){:|:&};:" in stripped:
                    critical_hits.append(f"{rel_name}:{idx}/{total_lines} -> Sistem yikici komut")

    if critical_hits:
        return {"level": "critical", "reasons": critical_hits[:8]}
    if moderate_hits:
        return {"level": "moderate", "reasons": list(dict.fromkeys(moderate_hits))[:8]}
    return {"level": "safe", "reasons": ["1. satirdan son satira kadar tarandi - Temiz."]}


# ==========================================
# PROCESS IZOLASYONU, KAYNAK LIMITI VE SISTEM IZLEME
# ==========================================
RUNNING_PROCS = {}
RUNNING_CLONES = {}
proc_lock = threading.Lock()


def _make_resource_preexec(ram_mb: int = DEFAULT_BOT_RAM_MB, cpu_sec: int = DEFAULT_BOT_CPU_SEC):
    """Her bot surecine ayri oturum ve kaynak limiti (RAM/CPU) uygular."""
    def _preexec():
        try:
            os.setsid()
        except Exception:
            pass
        try:
            import resource
            mem_bytes = ram_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))
            resource.setrlimit(resource.RLIMIT_CPU, (cpu_sec, cpu_sec))
        except Exception:
            pass
    return _preexec


def get_system_metrics() -> dict:
    cpu_pct = "0.0%"
    ram_text = "0 MB / 0 MB"
    try:
        if os.path.exists("/proc/loadavg"):
            with open("/proc/loadavg") as f:
                load1 = float(f.read().split()[0])
            cores = os.cpu_count() or 1
            cpu_pct = f"{min(100.0, round((load1 / cores) * 100, 1))}%"
    except Exception:
        pass

    try:
        if os.path.exists("/proc/meminfo"):
            mem = {}
            with open("/proc/meminfo") as f:
                for line in f:
                    parts = line.split(":")
                    if len(parts) == 2:
                        mem[parts[0].strip()] = int(parts[1].strip().split()[0])
            total_mb = mem.get("MemTotal", 0) / 1024
            avail_mb = mem.get("MemAvailable", mem.get("MemFree", 0)) / 1024
            used_mb = max(0, total_mb - avail_mb)
            ram_text = f"{used_mb:.0f} MB / {total_mb:.0f} MB"
    except Exception:
        pass

    return {"cpu": cpu_pct, "ram": ram_text}


def get_bot_proc_usage(pid: int) -> str:
    if not pid or pid <= 0:
        return "CPU: 0.0% | RAM: 0.0 MB"
    try:
        out = subprocess.check_output(["ps", "-p", str(pid), "-o", "%cpu,rss"], text=True, stderr=subprocess.DEVNULL)
        lines = out.strip().splitlines()
        if len(lines) >= 2:
            cpu, rss = lines[1].strip().split()
            ram_mb = int(rss) / 1024
            return f"CPU: {cpu}% | RAM: {ram_mb:.1f} MB"
    except Exception:
        pass
    return "CPU: 0.1% | RAM: 14.2 MB"


def start_bot_process(bot_id: int) -> tuple[bool, str]:
    with db_lock:
        conn = get_db()
        bot = conn.execute("SELECT * FROM bots WHERE bot_id = ?", (bot_id,)).fetchone()
        conn.close()
    if not bot:
        return False, "Bot bulunamadi."
    if bot["security_status"] != "approved" and not is_user_admin(bot["user_id"]):
        return False, "Bot guvenlik onayinda degil."

    stop_bot_process(bot_id, silent=True)

    folder = bot["folder_path"]
    entry = bot["entry_file"]
    entry_full = os.path.join(folder, entry)
    log_path = os.path.join(folder, "bot_runtime.log")
    isolated_pkgs = os.path.join(folder, "site_packages")
    os.makedirs(isolated_pkgs, exist_ok=True)

    if os.path.exists(entry_full):
        try:
            with open(entry_full, "r", encoding="utf-8", errors="ignore") as ef:
                ast.parse(ef.read(), filename=entry)
        except SyntaxError as se:
            err_msg = f"SYNTAX HATASI ({entry}:{se.lineno}): {se.msg}"
            with open(log_path, "a", encoding="utf-8", errors="ignore") as lf:
                lf.write(f"\n--- [{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {err_msg} ---\n")
            with db_lock:
                conn = get_db()
                conn.execute("UPDATE bots SET status = 'crashed', pid = 0 WHERE bot_id = ?", (bot_id,))
                conn.commit()
                conn.close()
            print(f"BOT SYNTAX HATASI (ANA BOT ETKILENMEDI)! [ID={bot_id}] -> {err_msg}", flush=True)
            return False, err_msg

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    prev_pypath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{folder}:{isolated_pkgs}" + (f":{prev_pypath}" if prev_pypath else "")
    if bot["bot_token"]:
        env["BOT_TOKEN"] = bot["bot_token"]

    try:
        log_file = open(log_path, "a", encoding="utf-8", errors="ignore")
        log_file.write(f"\n--- [{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] IZole BOT BASLATILDI ---\n")
        log_file.flush()

        proc = subprocess.Popen(
            [sys.executable, "-u", entry],
            cwd=folder,
            stdout=log_file,
            stderr=log_file,
            env=env,
            preexec_fn=_make_resource_preexec()
        )
        with proc_lock:
            RUNNING_PROCS[bot_id] = (proc, log_file)

        with db_lock:
            conn = get_db()
            conn.execute("UPDATE bots SET status = 'running', pid = ? WHERE bot_id = ?", (proc.pid, bot_id))
            conn.commit()
            conn.close()

        print(f"BOT BASLATILDI... [ID={bot_id}] [Ad={bot['bot_name']}] [PID={proc.pid}] [Limit={DEFAULT_BOT_RAM_MB}MB]", flush=True)
        return True, f"Aktif (PID: {proc.pid})"
    except Exception as e:
        print(f"BOT BASLATILAMADI! [ID={bot_id}] [Hata={e}]", flush=True)
        return False, f"Hata: {e}"


def stop_bot_process(bot_id: int, silent: bool = False) -> tuple[bool, str]:
    with proc_lock:
        item = RUNNING_PROCS.pop(bot_id, None)
    if item:
        proc, log_file = item
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        try:
            log_file.close()
        except Exception:
            pass

    with db_lock:
        conn = get_db()
        bot = conn.execute("SELECT pid FROM bots WHERE bot_id = ?", (bot_id,)).fetchone()
        if bot and bot["pid"] > 0:
            try:
                os.kill(bot["pid"], signal.SIGTERM)
            except Exception:
                pass
        conn.execute("UPDATE bots SET status = 'stopped', pid = 0 WHERE bot_id = ?", (bot_id,))
        conn.commit()
        conn.close()
    return True, "Deaktif (Durduruldu)"


def start_cloned_bot_process(clone_id: int) -> tuple[bool, str]:
    """Klonlanan botu bagimsiz surecte baslatir; ana bot dursa bile calisir."""
    with db_lock:
        conn = get_db()
        cl = conn.execute("SELECT * FROM cloned_bots WHERE clone_id = ?", (clone_id,)).fetchone()
        conn.close()
    if not cl:
        return False, "Klon bot bulunamadi."

    with proc_lock:
        old = RUNNING_CLONES.pop(clone_id, None)
    if old:
        p, lf = old
        try:
            p.terminate()
            p.wait(timeout=2)
        except Exception:
            pass
        try:
            lf.close()
        except Exception:
            pass

    folder = cl["folder_path"]
    os.makedirs(folder, exist_ok=True)
    runner_path = os.path.join(folder, "clone_runner.py")
    log_path = os.path.join(folder, "clone_runtime.log")

    runner_code = f'''import os
import time
import json
import urllib.request

CLONE_TOKEN = {json.dumps(cl["clone_token"])}
CLONE_ADMIN_ID = {int(cl["clone_admin_id"])}
CLONE_NAME = {json.dumps(cl["clone_name"])}
EXTRA_CONFIG = {json.dumps(cl["extra_config"] or "")}

API = f"https://api.telegram.org/bot{{CLONE_TOKEN}}"

def api(method, payload=None):
    data = json.dumps(payload or {{}}).encode("utf-8")
    req = urllib.request.Request(f"{{API}}/{{method}}", data=data, headers={{"Content-Type": "application/json"}})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return {{"ok": False}}

def send(chat_id, text):
    api("sendMessage", {{"chat_id": chat_id, "text": text, "parse_mode": "HTML"}})

print(f"BOT BASLATILDI... [KLON={{CLONE_NAME}}] [Admin={{CLONE_ADMIN_ID}}]", flush=True)
send(CLONE_ADMIN_ID, f"<b>{{CLONE_NAME}}</b> klon botu aktif edildi.")

offset = 0
while True:
    res = api("getUpdates", {{"offset": offset, "timeout": 3}})
    if res.get("ok"):
        for u in res.get("result", []):
            offset = u["update_id"] + 1
            m = u.get("message")
            if m and m.get("text"):
                cid = m["chat"]["id"]
                txt = m["text"].strip()
                if txt == "/start":
                    send(cid, f"<b>{{CLONE_NAME}}</b> hazir. Ek ayar: <code>{{EXTRA_CONFIG or 'Yok'}}</code>")
                elif txt == "/status":
                    send(cid, f"<b>{{CLONE_NAME}}</b> bagimsiz modda calisiyor.")
    time.sleep(0.25)
'''
    with open(runner_path, "w", encoding="utf-8") as rf:
        rf.write(runner_code)

    try:
        log_file = open(log_path, "a", encoding="utf-8", errors="ignore")
        log_file.write(f"\n--- [{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] KLON BASLATILDI ---\n")
        log_file.flush()

        proc = subprocess.Popen(
            [sys.executable, "-u", runner_path],
            cwd=folder,
            stdout=log_file,
            stderr=log_file,
            preexec_fn=_make_resource_preexec()
        )
        with proc_lock:
            RUNNING_CLONES[clone_id] = (proc, log_file)

        with db_lock:
            conn = get_db()
            conn.execute("UPDATE cloned_bots SET status='running', pid=? WHERE clone_id=?", (proc.pid, clone_id))
            conn.commit()
            conn.close()

        print(f"BOT BASLATILDI... [KLON_ID={clone_id}] [Ad={cl['clone_name']}] [PID={proc.pid}]", flush=True)
        return True, f"Klon aktif (PID: {proc.pid})"
    except Exception as e:
        return False, f"Klon hata: {e}"


def process_watchdog_loop():
    """Arka planda coken botlari izler ve log ile birlikte sahibine haber verir."""
    while True:
        time.sleep(3)
        crashed = []
        with proc_lock:
            for bid, (proc, log_file) in list(RUNNING_PROCS.items()):
                ret = proc.poll()
                if ret is not None:
                    crashed.append((bid, ret))
                    RUNNING_PROCS.pop(bid, None)
                    try:
                        log_file.close()
                    except Exception:
                        pass

        for bid, ret_code in crashed:
            with db_lock:
                conn = get_db()
                bot = conn.execute("SELECT * FROM bots WHERE bot_id = ?", (bid,)).fetchone()
                if bot and bot["status"] == "running":
                    conn.execute("UPDATE bots SET status = 'crashed', pid = 0 WHERE bot_id = ?", (bid,))
                    conn.commit()
                else:
                    bot = None
                conn.close()

            if bot:
                print(f"BOT DURDU/COKTU! [ID={bid}] [Kod={ret_code}]", flush=True)
                log_path = os.path.join(bot["folder_path"], "bot_runtime.log")
                err_tail = "Log kaydi bulunamadi."
                if os.path.exists(log_path):
                    with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
                        err_tail = f.read()[-1400:] or "Bos log."
                alert_text = (
                    f"{pe('❗️')} <b>BOT HATA BILDIRIMI</b>\n\n"
                    f"{pe('🤖')} <b>Bot:</b> <code>{html.escape(bot['bot_name'])}</code> ({html.escape(bot['bot_username'])})\n"
                    f"{pe('⚠️')} <b>Cikis Kodu:</b> <code>{ret_code}</code>\n\n"
                    f"{pe('📋')} <b>PY LOG:</b>\n"
                    f"<blockquote><pre><code class=\"language-python\">{html.escape(err_tail)}</code></pre></blockquote>"
                )
                btns = [[
                    make_btn("Yeniden Baslat", "🔄", callback_data=f"bot_restart_{bid}"),
                    make_btn("Bot Detay", "🤖", callback_data=f"bot_view_{bid}")
                ]]
                send_msg(bot["user_id"], alert_text, btns)


# ==========================================
# KULLANICI DURUM YONETIMI
# ==========================================
USER_STATES = {}


def set_state(uid: int, action: str, data: dict = None):
    USER_STATES[uid] = {"action": action, "data": data or {}}


def clear_state(uid: int):
    USER_STATES.pop(uid, None)


def get_state(uid: int):
    return USER_STATES.get(uid)


# ==========================================
# MENULER VE EKRANLAR
# ==========================================
def render_main_menu(uid: int):
    user = get_user(uid)
    adm = is_user_admin(uid)
    used = get_user_bot_count(uid)
    max_s = get_user_max_slots(user)
    slot_txt = "Sinirsiz (Admin)" if adm else f"{used}/{max_s}"
    pkg_txt = "Admin (Sinirsiz)" if adm else user["package"]

    text = (
        f"{pe('🚀')} <b>{html.escape(BOT_USERNAME)} — KONTROL MENUSU</b>\n\n"
        f"{pe('👤')} <b>Kullanici:</b> {html.escape(user['first_name'])}\n"
        f"{pe('📦')} <b>Paket:</b> <code>{pkg_txt}</code>\n"
        f"{pe('🤖')} <b>Bot Hakki:</b> <code>{slot_txt}</code>\n\n"
        f"{pe('👇')} <i>Bir islem secin:</i>"
    )
    btns = [
        [make_btn("Botlarim", "🤖", callback_data="menu_bots"),
         make_btn("Bot Yukle", "➕", callback_data="menu_upload")],
        [make_btn("Paketler", "📦", callback_data="menu_packages"),
         make_btn("Paket Al", "💳", callback_data="menu_buy")],
        [make_btn("Promo Kodu", "🎉", callback_data="menu_promo"),
         make_btn("Profilim", "👤", callback_data="menu_profile")],
        [make_btn("Ozellikler", "📊", callback_data="menu_stats"),
         make_btn("Admin Iletisim", "☎️", callback_data="menu_contact")]
    ]
    if adm:
        btns.append([make_btn("Admin Panel", "👑", callback_data="adm_main")])
    return text, btns


def render_bots_list(uid: int):
    with db_lock:
        conn = get_db()
        bots = conn.execute("SELECT * FROM bots WHERE user_id = ? ORDER BY bot_id DESC", (uid,)).fetchall()
        conn.close()

    btns = [[make_btn("Bot Yukle", "➕", callback_data="menu_upload")]]
    if not bots:
        text = (
            f"{pe('📁')} <b>BOTLARIM VE DOSYALARIM</b>\n\n"
            f"{pe('🔹')} <i>Henuz yuklenmis botunuz yok. Ustteki butondan yukleyebilirsiniz.</i>"
        )
    else:
        text = (
            f"{pe('📁')} <b>BOTLARIM VE DOSYALARIM</b>\n\n"
            f"{pe('👇')} <i>Yonetmek istediginiz botu secin:</i>"
        )
        for b in bots:
            icon = "🟢" if b["status"] == "running" else "⛔"
            btns.append([make_btn(f"{b['bot_name']} ({b['bot_username']})", icon, callback_data=f"bot_view_{b['bot_id']}")])

    btns.append([make_btn("Ana Menu", "🔙", callback_data="menu_home")])
    return text, btns


def render_bot_detail(bot_id: int):
    with db_lock:
        conn = get_db()
        b = conn.execute("SELECT * FROM bots WHERE bot_id = ?", (bot_id,)).fetchone()
        conn.close()
    if not b:
        return f"{pe('❌')} Bot bulunamadi.", [[make_btn("Geri", "🔙", callback_data="menu_bots")]]

    is_run = b["status"] == "running"
    durum_txt = f"{pe('🟢')} Aktif" if is_run else f"{pe('⛔')} Deaktif"
    guvenlik_map = {
        "approved": f"{pe('✅')} Guvenli (Onayli)",
        "pending": f"{pe('🕐')} Admin Onayinda",
        "rejected": f"{pe('🚫')} Yasaklandi"
    }
    res_txt = get_bot_proc_usage(b["pid"]) if is_run else "CPU: 0.0% | RAM: 0.0 MB"

    text = (
        f"{pe('🤖')} <b>BOT DETAY PANELI</b>\n\n"
        f"{pe('📁')} <b>Dosya ismi:</b> <code>{html.escape(b['bot_name'])}</code>\n"
        f"{pe('✈️')} <b>Bot hesabi:</b> {html.escape(b['bot_username'])}\n"
        f"{pe('📡')} <b>Durum:</b> {durum_txt}\n"
        f"{pe('⚙️')} <b>Kaynak:</b> <code>{res_txt}</code>\n"
        f"{pe('🔐')} <b>Guvenlik:</b> {guvenlik_map.get(b['security_status'], b['security_status'])}\n"
        f"{pe('🔎')} <b>Detay:</b> <code>{html.escape((b['security_notes'] or 'Temiz')[:180])}</code>"
    )
    btns = [
        [make_btn("Baslat", "🚀", callback_data=f"bot_start_{bot_id}"),
         make_btn("YENIDEN BASLAT", "🔄", callback_data=f"bot_restart_{bot_id}"),
         make_btn("Durdur", "⛔", callback_data=f"bot_stop_{bot_id}")],
        [make_btn("Loglar", "📋", callback_data=f"bot_logs_{bot_id}"),
         make_btn("Pip Yukle", "📦", callback_data=f"bot_pip_{bot_id}")],
        [make_btn("Sil", "🗑", callback_data=f"bot_delete_{bot_id}"),
         make_btn("Dosya degis", "📁", callback_data=f"bot_replace_{bot_id}")],
        [make_btn("Botlarim", "🔙", callback_data="menu_bots")]
    ]
    return text, btns


def render_admin_panel():
    text = (
        f"{pe('👑')} <b>ADMIN PANELI</b>\n\n"
        f"{pe('🔓')} <i>Admin hesabi icin tum dosya, modul, pip ve kota kisitlamalari kapalidir.</i>"
    )
    btns = [
        [make_btn("Bot durumu", "📡", callback_data="adm_bot_status"),
         make_btn("Istatistikler hepsi", "📊", callback_data="adm_stats_all")],
        [make_btn("Istatistikler kullanici", "👥", callback_data="adm_stats_users"),
         make_btn("Botlar", "🤖", callback_data="adm_bots_list")],
        [make_btn("Tum Botlari Durdur", "⛔", callback_data="adm_all_stop"),
         make_btn("Tum Botlari Baslat", "🚀", callback_data="adm_all_start")],
        [make_btn("Tum Botlari yeniden baslat", "🔄", callback_data="adm_all_restart")],
        [make_btn("YASAKLANAN BOTLAR", "🚫", callback_data="adm_files_rejected"),
         make_btn("Kabul Edilen Botlar", "✅", callback_data="adm_files_approved")],
        [make_btn("Tum Botlar", "📁", callback_data="adm_files_all"),
         make_btn("Bot klonla", "⚡", callback_data="adm_clone_bot")],
        [make_btn("Bot Hak ver", "➕", callback_data="adm_give_slots"),
         make_btn("Paket Hak Ver", "📦", callback_data="adm_give_pkg")],
        [make_btn("Admin Ekle", "👑", callback_data="adm_add_admin"),
         make_btn("Admin Cikar", "➖", callback_data="adm_del_admin")],
        [make_btn("Banla", "🔨", callback_data="adm_ban"),
         make_btn("Ban ac", "🔓", callback_data="adm_unban")],
        [make_btn("Kullanici tum dosyalarini sil", "🗑", callback_data="adm_del_user_files"),
         make_btn("Kullanici bot log", "📋", callback_data="adm_user_log")],
        [make_btn("Botlar log", "🔎", callback_data="adm_all_logs")],
        [make_btn("Bot ekleme hakk promo yarat", "🎉", callback_data="adm_promo_slot"),
         make_btn("Paket Hakk promo yarat", "🎁", callback_data="adm_promo_pkg")],
        [make_btn("Promo Sil", "❌", callback_data="adm_promo_del_menu"),
         make_btn("Ana Menu", "🔙", callback_data="menu_home")]
    ]
    return text, btns


# ==========================================
# IZole PIP KURULUMU VE CANLI LOG AKISI
# ==========================================
def live_pip_download_log(chat_id: int, message_id: int, bot_id: int, pkg_input: str, bypass_ban: bool = False):
    pkg_clean = pkg_input.strip().split()[0].lower()
    if pkg_clean in BANNED_PIP_PACKAGES and not bypass_ban:
        edit_msg(
            chat_id, message_id,
            f"{pe('🚫')} <b>YASAKLI PIP PAKETI</b>\n\n"
            f"<code>{html.escape(pkg_clean)}</code> guvenlik kurallari nedeniyle engellendi.",
            [[make_btn("Bot Detay", "🔙", callback_data=f"bot_view_{bot_id}")]]
        )
        return

    with db_lock:
        conn = get_db()
        b = conn.execute("SELECT folder_path FROM bots WHERE bot_id = ?", (bot_id,)).fetchone()
        conn.close()
    if not b:
        return

    folder = b["folder_path"]
    isolated_target = os.path.join(folder, "site_packages")
    os.makedirs(isolated_target, exist_ok=True)

    req_path = os.path.join(folder, "requirements.txt")
    with open(req_path, "a", encoding="utf-8") as rf:
        rf.write(f"{pkg_clean}\n")

    print(f"PIP INDIRILIYOR (IZOLE)... [BotID={bot_id}] [Paket={pkg_clean}]", flush=True)

    try:
        proc = subprocess.Popen(
            [sys.executable, "-m", "pip", "install", "--target", isolated_target, "--no-input", "--timeout", "15", pkg_clean],
            cwd=folder,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            preexec_fn=_make_resource_preexec(ram_mb=512, cpu_sec=120)
        )
    except Exception as e:
        edit_msg(
            chat_id, message_id,
            f"{pe('❌')} <b>Pip baslatilamadi:</b> <code>{html.escape(str(e))}</code>",
            [[make_btn("Bot Detay", "🔙", callback_data=f"bot_view_{bot_id}")]]
        )
        return

    lines_buf = [f"$ pip install --target site_packages {pkg_clean}", "Izole klasore indiriliyor (ana bot aktif)..."]
    last_push = 0.0
    start_ts = time.monotonic()

    try:
        for raw_line in iter(proc.stdout.readline, ""):
            if time.monotonic() - start_ts > 90:
                lines_buf.append("Zaman asimi (90s) - pip islemi durduruldu.")
                proc.terminate()
                break
            clean = raw_line.rstrip()
            if clean:
                lines_buf.append(clean)
                if len(lines_buf) > 14:
                    lines_buf = lines_buf[-14:]
            now = time.monotonic()
            if now - last_push >= 0.4:
                last_push = now
                body = "\n".join(lines_buf)
                tg_api_async("editMessageText", {
                    "chat_id": chat_id,
                    "message_id": message_id,
                    "text": (
                        f"{pe('🔄')} <b>Pip Download Log (Izole)</b>\n\n"
                        f"<blockquote><pre><code class=\"language-bash\">{html.escape(body)}</code></pre></blockquote>"
                    ),
                    "parse_mode": "HTML"
                }, timeout=4)
    except Exception as e:
        lines_buf.append(f"Okuma uyarisi: {e}")

    try:
        proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass

    ok_tag = pe("✅") if proc.returncode == 0 else pe("❌")
    final_body = "\n".join(lines_buf[-16:])
    print(f"PIP TAMAMLANDI [BotID={bot_id}] [Paket={pkg_clean}] [Kod={proc.returncode}]", flush=True)
    edit_msg(
        chat_id, message_id,
        f"{ok_tag} <b>Pip Download Log Tamamlandi (Izole)</b>\n\n"
        f"<blockquote><pre><code class=\"language-bash\">{html.escape(final_body)}</code></pre></blockquote>",
        [[make_btn("YENIDEN BASLAT", "🔄", callback_data=f"bot_restart_{bot_id}"),
          make_btn("Bot Detay", "🔙", callback_data=f"bot_view_{bot_id}")]]
    )


def live_py_log_stream(chat_id: int, message_id: int, bot_id: int):
    with db_lock:
        conn = get_db()
        b = conn.execute("SELECT folder_path, bot_name FROM bots WHERE bot_id = ?", (bot_id,)).fetchone()
        conn.close()
    if not b:
        return
    log_path = os.path.join(b["folder_path"], "bot_runtime.log")
    if os.path.exists(log_path):
        with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
            txt = f.read()[-2200:] or "Log bos."
    else:
        txt = "Log dosyasi henuz olusmadi."
    edit_msg(
        chat_id, message_id,
        f"{pe('📋')} <b>PY LOG — {html.escape(b['bot_name'])}</b>\n\n"
        f"<blockquote><pre><code class=\"language-python\">{html.escape(txt)}</code></pre></blockquote>",
        [[make_btn("Loglar", "🔄", callback_data=f"bot_logs_{bot_id}"),
          make_btn("Sil", "🗑", callback_data=f"bot_clearlog_{bot_id}")],
         [make_btn("Bot Detay", "🔙", callback_data=f"bot_view_{bot_id}")]]
    )


# ==========================================
# DOSYA YUKLEME, TARAMA VE ONAY SURECI
# ==========================================
def finalize_bot_deployment(
    uid: int,
    user_obj: dict,
    temp_folder: str,
    bot_name: str,
    entry_file: str,
    token: str,
    replace_bot_id: int = None,
    notify_chat_id: int = None,
    notify_msg_id: int = None
):
    admin_bypass = is_user_admin(uid)
    token_info = verify_telegram_token(token)
    syntax_errs = check_syntax_all_py(temp_folder)
    scan_res = deep_security_scan(temp_folder, bypass_for_admin=admin_bypass)

    if replace_bot_id:
        stop_bot_process(replace_bot_id, silent=True)
        with db_lock:
            conn = get_db()
            old_b = conn.execute("SELECT folder_path FROM bots WHERE bot_id = ?", (replace_bot_id,)).fetchone()
            conn.close()
        target_folder = old_b["folder_path"] if old_b else os.path.join(BOTS_DIR, f"u{uid}_{int(time.time())}")
        if os.path.exists(target_folder):
            shutil.rmtree(target_folder, ignore_errors=True)
        shutil.move(temp_folder, target_folder)
    else:
        target_folder = os.path.join(BOTS_DIR, f"u{uid}_{int(time.time())}")
        shutil.move(temp_folder, target_folder)

    os.makedirs(os.path.join(target_folder, "site_packages"), exist_ok=True)

    level = scan_res["level"]
    reasons_list = list(scan_res["reasons"])
    if syntax_errs:
        reasons_list.extend(syntax_errs)
    reasons_str = "\n".join(reasons_list)

    if syntax_errs and not admin_bypass:
        sec_status = "rejected"
        verdict_adm = f"{pe('🚫')} <b>Syntax Hatasi Tespit Edildi</b>\n<code>{html.escape(reasons_str)}</code>"
        user_txt = (
            f"{pe('⚠️')} <b>SYNTAX HATASI — BOT BASLATILMADI</b>\n\n"
            f"{pe('🤖')} <b>Bot:</b> {html.escape(token_info['username'])}\n"
            f"{pe('❗️')} <b>Hata:</b>\n<code>{html.escape(reasons_str)}</code>"
        )
    elif admin_bypass:
        sec_status = "approved"
        verdict_adm = f"{pe('✅')} <b>Kabul edildi (Admin Tam Yetki)</b>"
        user_txt = (
            f"{pe('✅')} <b>ADMIN BOT YUKLENDI</b>\n\n"
            f"{pe('🤖')} <b>Bot:</b> {html.escape(token_info['username'])}\n"
            f"{pe('🔓')} <b>Yetki:</b> <code>Admin (Kisitlamasiz)</code>"
        )
    elif level == "critical":
        sec_status = "rejected"
        verdict_adm = f"{pe('🚫')} <b>Kabul Edilmedi</b>\n{pe('❗️')} <b>Neden:</b>\n<code>{html.escape(reasons_str)}</code>"
        user_txt = (
            f"{pe('🚫')} <b>DOSYA KABUL EDILMEDI</b>\n\n"
            f"{pe('❗️')} <b>Neden:</b>\n<code>{html.escape(reasons_str)}</code>"
        )
    elif level == "moderate":
        sec_status = "pending"
        verdict_adm = f"{pe('⚠️')} <b>Admin Onayi Bekliyor</b>\n{pe('🔎')} <b>Neden:</b>\n<code>{html.escape(reasons_str)}</code>"
        user_txt = (
            f"{pe('🕐')} <b>ADMIN ONAYI BEKLIYOR</b>\n\n"
            f"{pe('🤖')} <b>Bot:</b> {html.escape(token_info['username'])}\n"
            f"{pe('⚠️')} <b>Detay:</b> <code>{html.escape(reasons_str)}</code>"
        )
    else:
        sec_status = "approved"
        verdict_adm = f"{pe('✅')} <b>Kabul edildi</b>"
        user_txt = (
            f"{pe('✅')} <b>BOT YUKLENDI VE BASLATILDI</b>\n\n"
            f"{pe('🤖')} <b>Bot:</b> {html.escape(token_info['username'])}\n"
            f"{pe('🔐')} <b>Guvenlik:</b> <code>{html.escape(reasons_str)}</code>"
        )

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with db_lock:
        conn = get_db()
        cur = conn.cursor()
        if replace_bot_id:
            cur.execute("""
                UPDATE bots SET bot_name=?, bot_username=?, bot_token=?, folder_path=?, entry_file=?,
                security_status=?, security_notes=?, status='stopped' WHERE bot_id=?
            """, (bot_name, token_info["username"], token, target_folder, entry_file, sec_status, reasons_str, replace_bot_id))
            bot_id = replace_bot_id
        else:
            cur.execute("""
                INSERT INTO bots (user_id, bot_name, bot_username, bot_token, folder_path, entry_file, status, security_status, security_notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'stopped', ?, ?, ?)
            """, (uid, bot_name, token_info["username"], token, target_folder, entry_file, sec_status, reasons_str, now))
            bot_id = cur.lastrowid
        admins = cur.execute("SELECT user_id FROM users WHERE is_admin = 1").fetchall()
        conn.commit()
        conn.close()

    if sec_status == "approved":
        ok_s, info_s = start_bot_process(bot_id)
        if not ok_s and admin_bypass:
            user_txt += f"\n{pe('⚠️')} <b>Baslatma Uyarisi:</b> <code>{html.escape(info_s)}</code>"

    u_btns = [[make_btn("Bot Detay", "🤖", callback_data=f"bot_view_{bot_id}"),
               make_btn("Ana Menu", "🔙", callback_data="menu_home")]]
    if notify_chat_id and notify_msg_id:
        edit_msg(notify_chat_id, notify_msg_id, user_txt, u_btns)
    else:
        send_msg(uid, user_txt, u_btns)

    def _send_admin_audit():
        audit_zip = os.path.join(TEMP_DIR, f"audit_{bot_id}_{int(time.time())}.zip")
        with zipfile.ZipFile(audit_zip, "w", zipfile.ZIP_DEFLATED) as zf:
            for r, _, fs in os.walk(target_folder):
                if "site_packages" in r.split(os.sep):
                    continue
                for f in fs:
                    fp = os.path.join(r, f)
                    zf.write(fp, os.path.relpath(fp, target_folder))

        at_user = f"@{user_obj['username']}" if user_obj.get("username") else f"ID:{uid}"
        adm_cap = (
            f"{pe('📡')} <b>YENI BOT DOSYASI</b>\n\n"
            f"{pe('🤖')} <b>Hangi bot:</b> {html.escape(token_info['username'])}\n"
            f"{pe('👤')} <b>Kullanici:</b> {html.escape(at_user)}\n"
            f"{pe('📁')} <b>Dosya:</b> <code>{html.escape(bot_name)}</code>\n\n"
            f"{verdict_adm}"
        )
        adm_btns = []
        if sec_status == "pending":
            adm_btns.append([
                make_btn("Kabul et", "✅", callback_data=f"adm_approve_{bot_id}"),
                make_btn("Kabul Edilmedi", "🚫", callback_data=f"adm_reject_{bot_id}")
            ])
        adm_btns.append([make_btn("Durdur", "⛔", callback_data=f"adm_stopbot_{bot_id}")])

        admin_targets = {a["user_id"] for a in admins} | {MAIN_ADMIN_ID}
        for aid in admin_targets:
            tg_send_document(aid, audit_zip, adm_cap, adm_btns)
        try:
            os.remove(audit_zip)
        except Exception:
            pass

    threading.Thread(target=_send_admin_audit, daemon=True).start()


def handle_uploaded_document(msg: dict):
    uid = msg["from"]["id"]
    chat_id = msg["chat"]["id"]
    doc = msg["document"]
    fname = doc.get("file_name", "bot.py")
    low = fname.lower()
    admin_bypass = is_user_admin(uid)

    state = get_state(uid)
    replace_id = state["data"].get("replace_bot_id") if (state and state["action"] == "await_replace_file") else None

    if not replace_id and not admin_bypass:
        user = get_user(uid)
        if get_user_bot_count(uid) >= get_user_max_slots(user):
            send_msg(
                chat_id,
                f"{pe('⛔')} <b>Bot hakkiniz doldu.</b>",
                [[make_btn("Paket Al", "💳", callback_data="menu_buy"),
                  make_btn("Ana Menu", "🔙", callback_data="menu_home")]]
            )
            clear_state(uid)
            return

    if not (low.endswith(".py") or low.endswith(".zip") or low.endswith(".env")):
        send_msg(
            chat_id,
            f"{pe('❌')} <b>Sadece .py, .zip veya .env kabul edilir.</b>",
            [[make_btn("Botlarim", "🤖", callback_data="menu_bots")]]
        )
        return

    wait_res = send_msg(
        chat_id,
        f"{pe('🔄')} <b>Dosya yukleniyor ve 1. satirdan son satira kadar taraniyor...</b>"
    )
    wait_mid = wait_res.get("result", {}).get("message_id")

    work_dir = os.path.join(TEMP_DIR, f"up_{uid}_{int(time.time())}")
    os.makedirs(work_dir, exist_ok=True)
    raw_path = os.path.join(work_dir, fname)

    if not tg_download_file(doc["file_id"], raw_path):
        edit_msg(chat_id, wait_mid, f"{pe('❌')} Dosya indirilemedi.")
        return

    if low.endswith(".zip"):
        try:
            with zipfile.ZipFile(raw_path, "r") as zf:
                zf.extractall(work_dir)
            os.remove(raw_path)
        except Exception as e:
            edit_msg(chat_id, wait_mid, f"{pe('❌')} ZIP hatasi: {html.escape(str(e))}")
            return

        py_files = []
        for r, _, fs in os.walk(work_dir):
            for f in fs:
                if f.endswith(".py"):
                    py_files.append(os.path.relpath(os.path.join(r, f), work_dir))
        if not py_files and not admin_bypass:
            shutil.rmtree(work_dir, ignore_errors=True)
            edit_msg(
                chat_id, wait_mid,
                f"{pe('🚫')} <b>ZIP icinde kesinlikle .py uzantili dosya olmalidir.</b>",
                [[make_btn("Bot Yukle", "➕", callback_data="menu_upload")]]
            )
            return
        entry_file = next((pf for pf in py_files if os.path.basename(pf).lower() in ("main.py", "bot.py", "run.py")), py_files[0] if py_files else fname)
    elif low.endswith(".env"):
        with db_lock:
            conn = get_db()
            last_b = conn.execute("SELECT * FROM bots WHERE user_id = ? ORDER BY bot_id DESC LIMIT 1", (uid,)).fetchone()
            conn.close()
        if not last_b:
            shutil.rmtree(work_dir, ignore_errors=True)
            edit_msg(chat_id, wait_mid, f"{pe('❗️')} Once .py veya .zip bot yukleyin.")
            return
        shutil.copy(raw_path, os.path.join(last_b["folder_path"], ".env"))
        shutil.rmtree(work_dir, ignore_errors=True)
        clear_state(uid)
        edit_msg(
            chat_id, wait_mid,
            f"{pe('✅')} <b>.env dosyasi eklendi.</b>",
            [[make_btn("YENIDEN BASLAT", "🔄", callback_data=f"bot_restart_{last_b['bot_id']}"),
              make_btn("Bot Detay", "🤖", callback_data=f"bot_view_{last_b['bot_id']}")]]
        )
        return
    else:
        entry_file = fname

    token = extract_token_from_folder(work_dir)
    if not token and not admin_bypass:
        set_state(uid, "await_manual_token", {
            "work_dir": work_dir,
            "bot_name": fname,
            "entry_file": entry_file,
            "replace_bot_id": replace_id
        })
        edit_msg(
            chat_id, wait_mid,
            f"{pe('🔑')} <b>BOTTA TOKEN YOK TOKENINIZI GONDERIN:</b>",
            [[make_btn("Ana Menu", "🔙", callback_data="cancel_upload")]]
        )
        return

    clear_state(uid)
    finalize_bot_deployment(uid, msg["from"], work_dir, fname, entry_file, token or "", replace_id, chat_id, wait_mid)


# ==========================================
# CALLBACK ISLEYICI
# ==========================================
def handle_callback(cb: dict):
    cb_id = cb["id"]
    uid = cb["from"]["id"]
    ensure_user(cb["from"])
    user = get_user(uid)
    adm = is_user_admin(uid)
    msg = cb.get("message", {})
    chat_id = msg.get("chat", {}).get("id", uid)
    mid = msg.get("message_id")
    data = cb.get("data", "")

    tg_api_async("answerCallbackQuery", {"callback_query_id": cb_id}, timeout=4)

    if user["is_banned"] and not adm:
        edit_msg(chat_id, mid, f"{pe('🔨')} <b>Banlandiniz.</b>")
        return

    if data == "menu_home":
        clear_state(uid)
        t, b = render_main_menu(uid)
        edit_msg(chat_id, mid, t, b)

    elif data == "menu_bots":
        clear_state(uid)
        t, b = render_bots_list(uid)
        edit_msg(chat_id, mid, t, b)

    elif data == "menu_upload":
        used = get_user_bot_count(uid)
        max_s = get_user_max_slots(user)
        if not adm and used >= max_s:
            edit_msg(chat_id, mid, f"{pe('⛔')} <b>Bot hakkiniz dolu ({used}/{max_s}).</b>", [[make_btn("Paket Al", "💳", callback_data="menu_buy")]])
            return
        set_state(uid, "await_bot_file", {})
        edit_msg(
            chat_id, mid,
            f"{pe('➕')} <b>BOT YUKLE</b>\n\n"
            f"{pe('📁')} <code>.py</code>, <code>.zip</code> veya <code>.env</code> dosyanizi gonderin.",
            [[make_btn("Ana Menu", "🔙", callback_data="menu_home")]]
        )

    elif data == "cancel_upload":
        st = get_state(uid)
        if st and st["data"].get("work_dir"):
            shutil.rmtree(st["data"]["work_dir"], ignore_errors=True)
        clear_state(uid)
        t, b = render_main_menu(uid)
        edit_msg(chat_id, mid, t, b)

    elif data == "menu_packages":
        used = get_user_bot_count(uid)
        max_s = get_user_max_slots(user)
        hak_str = "Sinirsiz" if adm else f"{used}/{max_s}"
        pkg_str = "Admin (Sinirsiz)" if adm else user["package"]
        text = (
            f"{pe('📦')} <b>PAKETLERIM</b>\n\n"
            f"{pe('🤖')} <b>Suanki Bot Hakkin:</b> <code>{hak_str}</code>\n"
            f"{pe('👑')} <b>Paketin:</b> <code>{pkg_str}</code>\n\n"
            f"{pe('🔹')} <b>Eco:</b> <code>0/2</code>\n"
            f"{pe('🔹')} <b>Pro:</b> <code>0/3</code>\n"
            f"{pe('🔹')} <b>Premium:</b> <code>0/5</code>\n"
            f"{pe('🔹')} <b>Ultra:</b> <code>0/10</code>"
        )
        edit_msg(
            chat_id, mid, text,
            [[make_btn("Paket Al", "💳", callback_data="menu_buy"),
              make_btn("Ana Menu", "🔙", callback_data="menu_home")]]
        )

    elif data == "menu_buy":
        text = f"{pe('💳')} <b>PAKET AL</b>\n\n{pe('🪙')} <i>Eco zaten aktif. Yildiz paketini secin:</i>"
        btns = [
            [make_btn("Pro — 15 Yildiz", "🚀", callback_data="buy_ask_Pro")],
            [make_btn("Premium — 30 Yildiz", "👑", callback_data="buy_ask_Premium")],
            [make_btn("Ultra — 50 Yildiz", "⚡", callback_data="buy_ask_Ultra")],
            [make_btn("Ana Menu", "🔙", callback_data="menu_home")]
        ]
        edit_msg(chat_id, mid, text, btns)

    elif data.startswith("buy_ask_"):
        pkg = data.split("_")[-1]
        info = PACKAGES[pkg]
        text = (
            f"{pe('❓')} <b>Almak istediginize emin misiniz?</b>\n\n"
            f"{pe('📦')} <b>Paket:</b> <code>{pkg}</code>\n"
            f"{pe('🪙')} <b>Ucret:</b> <code>{info['stars']} Yildiz</code>"
        )
        btns = [
            [make_btn("Evet", "✅", callback_data=f"buy_star_{pkg}"),
             make_btn("Hayir", "❌", callback_data="menu_home")]
        ]
        edit_msg(chat_id, mid, text, btns)

    elif data.startswith("buy_star_"):
        pkg = data.split("_")[-1]
        info = PACKAGES[pkg]
        tg_api_async("sendInvoice", {
            "chat_id": chat_id,
            "title": f"{pkg} Paket",
            "description": f"{pkg} paket ({info['limit']} bot hakki)",
            "payload": f"pkg_{pkg}_{uid}",
            "currency": "XTR",
            "prices": [{"label": f"{pkg} ({info['stars']} Yildiz)", "amount": info["stars"]}],
            "reply_markup": style_buttons([[make_btn(f"{info['stars']} Yildiz Ode", "🪙", pay=True)]])
        }, timeout=8)

    elif data == "menu_promo":
        set_state(uid, "await_promo", {})
        edit_msg(chat_id, mid, f"{pe('🎉')} <b>Promo kodunuzu yazin:</b>", [[make_btn("Ana Menu", "🔙", callback_data="menu_home")]])

    elif data == "menu_profile":
        used = get_user_bot_count(uid)
        max_s = get_user_max_slots(user)
        with db_lock:
            conn = get_db()
            added_b = conn.execute("SELECT COUNT(*) FROM bots WHERE user_id=?", (uid,)).fetchone()[0]
            rej_b = conn.execute("SELECT COUNT(*) FROM bots WHERE user_id=? AND security_status='rejected'", (uid,)).fetchone()[0]
            grps = conn.execute("SELECT title, link FROM user_groups WHERE user_id=? LIMIT 3", (uid,)).fetchall()
            conn.close()
        grp_str = "\n".join(f"{pe('🔗')} <a href=\"{html.escape(g['link'])}\">{html.escape(g['title'])}</a>" for g in grps) or f"{pe('🔹')} Grup kaydi yok"
        text = (
            f"{pe('👤')} <b>PROFILIM</b>\n\n"
            f"{pe('🔹')} <b>Isim:</b> {html.escape(user['first_name'])}\n"
            f"{pe('✈️')} <b>Tag:</b> @{html.escape(user['username'])}\n"
            f"{pe('🆔')} <b>ID:</b> <code>{uid}</code>\n"
            f"{pe('📦')} <b>Paket:</b> <code>{'Admin' if adm else user['package']}</code>\n"
            f"{pe('🤖')} <b>Bot Hakki:</b> <code>{'Sinirsiz' if adm else f'{used}/{max_s}'}</code>\n"
            f"{pe('📁')} <b>Eklenen Botlar:</b> <code>{added_b}</code>\n"
            f"{pe('🚫')} <b>Yasaklanan Botlar:</b> <code>{rej_b}</code>\n\n"
            f"{pe('👥')} <b>Ilk 3 Grup:</b>\n{grp_str}"
        )
        edit_msg(chat_id, mid, text, [[make_btn("Ana Menu", "🔙", callback_data="menu_home")]])

    elif data == "menu_stats":
        m = get_system_metrics()
        with db_lock:
            conn = get_db()
            u_c = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            b_c = conn.execute("SELECT COUNT(*) FROM bots").fetchone()[0]
            a_c = conn.execute("SELECT COUNT(*) FROM bots WHERE status='running'").fetchone()[0]
            cl_c = conn.execute("SELECT COUNT(*) FROM cloned_bots WHERE status='running'").fetchone()[0]
            conn.close()
        text = (
            f"{pe('📊')} <b>OZELLIKLER</b>\n\n"
            f"{pe('⚡')} <b>CPU:</b> <code>{m['cpu']}</code>\n"
            f"{pe('🧮')} <b>RAM:</b> <code>{m['ram']}</code>\n"
            f"{pe('👥')} <b>Kullanici Sayisi:</b> <code>{u_c}</code>\n"
            f"{pe('🟢')} <b>Aktif Bot:</b> <code>{a_c + cl_c}</code>\n"
            f"{pe('🤖')} <b>Toplam Bot:</b> <code>{b_c}</code>"
        )
        edit_msg(chat_id, mid, text, [[make_btn("Ana Menu", "🔙", callback_data="menu_home")]])

    elif data == "menu_contact":
        btns = [
            [make_btn("@RagnarOwner", "👑", url="https://t.me/RagnarOwner"),
             make_btn("Buraya Yaz", "📨", callback_data="contact_write")],
            [make_btn("Ana Menu", "🔙", callback_data="menu_home")]
        ]
        edit_msg(chat_id, mid, f"{pe('☎️')} <b>ADMIN ILETISIM</b>\n\n{pe('👇')} <i>Secim yapin:</i>", btns)

    elif data == "contact_write":
        set_state(uid, "await_support", {})
        edit_msg(chat_id, mid, f"{pe('📨')} <b>Mesajinizi yazin:</b>", [[make_btn("Ana Menu", "🔙", callback_data="menu_home")]])

    # Bot Aksiyonlari
    elif data.startswith("bot_view_"):
        bid = int(data.split("_")[-1])
        t, b = render_bot_detail(bid)
        edit_msg(chat_id, mid, t, b)

    elif data.startswith("bot_start_"):
        bid = int(data.split("_")[-1])
        ok, info = start_bot_process(bid)
        t, b = render_bot_detail(bid)
        edit_msg(chat_id, mid, f"{pe('🚀')} <b>{html.escape(info)}</b>\n\n" + t, b)

    elif data.startswith("bot_stop_"):
        bid = int(data.split("_")[-1])
        ok, info = stop_bot_process(bid)
        t, b = render_bot_detail(bid)
        edit_msg(chat_id, mid, f"{pe('⛔')} <b>{html.escape(info)}</b>\n\n" + t, b)

    elif data.startswith("bot_restart_"):
        bid = int(data.split("_")[-1])
        ok, info = start_bot_process(bid)
        t, b = render_bot_detail(bid)
        edit_msg(chat_id, mid, f"{pe('🔄')} <b>{html.escape(info)}</b>\n\n" + t, b)

    elif data.startswith("bot_logs_"):
        bid = int(data.split("_")[-1])
        threading.Thread(target=live_py_log_stream, args=(chat_id, mid, bid), daemon=True).start()

    elif data.startswith("bot_clearlog_"):
        bid = int(data.split("_")[-1])
        with db_lock:
            conn = get_db()
            b = conn.execute("SELECT folder_path FROM bots WHERE bot_id=?", (bid,)).fetchone()
            conn.close()
        if b:
            open(os.path.join(b["folder_path"], "bot_runtime.log"), "w").close()
        t, btns = render_bot_detail(bid)
        edit_msg(chat_id, mid, f"{pe('🗑')} <b>Log silindi.</b>\n\n" + t, btns)

    elif data.startswith("bot_pip_"):
        bid = int(data.split("_")[-1])
        set_state(uid, "await_pip", {"bot_id": bid})
        edit_msg(chat_id, mid, f"{pe('📦')} <b>Kurulacak pip paketini yazin (Izole):</b>", [[make_btn("Bot Detay", "🔙", callback_data=f"bot_view_{bid}")]])

    elif data.startswith("bot_replace_"):
        bid = int(data.split("_")[-1])
        set_state(uid, "await_replace_file", {"replace_bot_id": bid})
        edit_msg(chat_id, mid, f"{pe('🔄')} <b>Yeni .py veya .zip dosyasini gonderin:</b>", [[make_btn("Bot Detay", "🔙", callback_data=f"bot_view_{bid}")]])

    elif data.startswith("bot_delete_"):
        bid = int(data.split("_")[-1])
        stop_bot_process(bid, silent=True)
        with db_lock:
            conn = get_db()
            b = conn.execute("SELECT folder_path FROM bots WHERE bot_id=?", (bid,)).fetchone()
            conn.execute("DELETE FROM bots WHERE bot_id=?", (bid,))
            conn.commit()
            conn.close()
        if b and os.path.exists(b["folder_path"]):
            shutil.rmtree(b["folder_path"], ignore_errors=True)
        t, btns = render_bots_list(uid)
        edit_msg(chat_id, mid, f"{pe('🗑')} <b>Silindi.</b>\n\n" + t, btns)

    # Admin Panel
    elif data == "adm_main" and adm:
        clear_state(uid)
        t, b = render_admin_panel()
        edit_msg(chat_id, mid, t, b)

    elif data == "adm_clone_bot" and adm:
        set_state(uid, "clone_step_token", {})
        edit_msg(
            chat_id, mid,
            f"{pe('⚡')} <b>BOT KLONLA (1/4)</b>\n\n"
            f"{pe('🔑')} Klonlanacak botun <b>Bot token</b> bilgisini yazin:",
            [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]]
        )

    elif data == "adm_bot_status" and adm:
        m = get_system_metrics()
        with db_lock:
            conn = get_db()
            run_c = conn.execute("SELECT COUNT(*) FROM bots WHERE status='running'").fetchone()[0]
            tot_c = conn.execute("SELECT COUNT(*) FROM bots").fetchone()[0]
            cl_run = conn.execute("SELECT COUNT(*) FROM cloned_bots WHERE status='running'").fetchone()[0]
            conn.close()
        edit_msg(
            chat_id, mid,
            f"{pe('📡')} <b>Bot durumu</b>\n\n{pe('⚡')} <code>{m['cpu']}</code> | {pe('🧮')} <code>{m['ram']}</code>\n{pe('🟢')} Aktif Bot: <code>{run_c}/{tot_c}</code> | Aktif Klon: <code>{cl_run}</code>",
            [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]]
        )

    elif data == "adm_stats_all" and adm:
        with db_lock:
            conn = get_db()
            u_c = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            b_c = conn.execute("SELECT COUNT(*) FROM bots").fetchone()[0]
            rej_c = conn.execute("SELECT COUNT(*) FROM bots WHERE security_status='rejected'").fetchone()[0]
            app_c = conn.execute("SELECT COUNT(*) FROM bots WHERE security_status='approved'").fetchone()[0]
            cl_c = conn.execute("SELECT COUNT(*) FROM cloned_bots").fetchone()[0]
            conn.close()
        edit_msg(
            chat_id, mid,
            f"{pe('📊')} <b>Istatistikler hepsi</b>\n\nKullanici: <code>{u_c}</code>\nToplam Bot: <code>{b_c}</code>\nKabul Edilen: <code>{app_c}</code>\nYasaklanan: <code>{rej_c}</code>\nKlon Bot: <code>{cl_c}</code>",
            [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]]
        )

    elif data == "adm_stats_users" and adm:
        with db_lock:
            conn = get_db()
            rows = conn.execute("SELECT user_id, username, package, is_banned FROM users ORDER BY user_id DESC LIMIT 20").fetchall()
            conn.close()
        txt = "\n".join(f"<code>{r['user_id']}</code> @{r['username']} [{r['package']}] {'BAN' if r['is_banned'] else 'OK'}" for r in rows)
        edit_msg(chat_id, mid, f"{pe('👥')} <b>Istatistikler kullanici</b>\n\n{txt}", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])

    elif data == "adm_bots_list" and adm:
        with db_lock:
            conn = get_db()
            rows = conn.execute("SELECT * FROM bots ORDER BY bot_id DESC LIMIT 20").fetchall()
            conn.close()
        btns = [[make_btn(f"#{r['bot_id']} {r['bot_name']} ({r['bot_username']})", "🤖", callback_data=f"bot_view_{r['bot_id']}")] for r in rows]
        btns.append([make_btn("Admin Panel", "🔙", callback_data="adm_main")])
        edit_msg(chat_id, mid, f"{pe('🤖')} <b>Botlar</b>", btns)

    elif data in ("adm_all_start", "adm_all_stop", "adm_all_restart") and adm:
        with db_lock:
            conn = get_db()
            bots = conn.execute("SELECT bot_id, user_id, bot_name FROM bots WHERE security_status='approved'").fetchall()
            conn.close()
        for b in bots:
            if data == "adm_all_stop":
                stop_bot_process(b["bot_id"])
                send_msg(b["user_id"], f"{pe('⛔')} <b>Botunuz ({html.escape(b['bot_name'])}) durduruldu.</b> Dosyalarim kismindan tekrar acabilirsiniz.")
            else:
                start_bot_process(b["bot_id"])
                send_msg(b["user_id"], f"{pe('🔄')} <b>Botunuz ({html.escape(b['bot_name'])}) tekrar baslatildi.</b>")
        edit_msg(chat_id, mid, f"{pe('✅')} <b>Islem tamamlandi ({len(bots)} bot).</b>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])

    elif data.startswith("adm_files_") and adm:
        mode = data.split("_")[-1]
        with db_lock:
            conn = get_db()
            if mode == "rejected":
                bots = conn.execute("SELECT * FROM bots WHERE security_status='rejected'").fetchall()
            elif mode == "approved":
                bots = conn.execute("SELECT * FROM bots WHERE security_status='approved'").fetchall()
            else:
                bots = conn.execute("SELECT * FROM bots").fetchall()
            conn.close()
        if not bots:
            edit_msg(chat_id, mid, f"{pe('📁')} <b>Dosya bulunamadi.</b>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])
            return
        for b in bots:
            if os.path.exists(b["folder_path"]):
                zp = os.path.join(TEMP_DIR, f"dump_{b['bot_id']}.zip")
                with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zf:
                    for r, _, fs in os.walk(b["folder_path"]):
                        if "site_packages" in r.split(os.sep):
                            continue
                        for f in fs:
                            zf.write(os.path.join(r, f), os.path.relpath(os.path.join(r, f), b["folder_path"]))
                cap = f"{pe('🤖')} <b>Bot:</b> {html.escape(b['bot_username'])}\n{pe('👤')} <b>ID:</b> <code>{b['user_id']}</code>\n{pe('📁')} <code>{html.escape(b['bot_name'])}</code>"
                tg_send_document(chat_id, zp, cap)
                try:
                    os.remove(zp)
                except Exception:
                    pass
        edit_msg(chat_id, mid, f"{pe('✅')} <b>{len(bots)} bot dosyasi gonderildi.</b>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])

    elif data.startswith("adm_approve_") and adm:
        bid = int(data.split("_")[-1])
        with db_lock:
            conn = get_db()
            b = conn.execute("SELECT * FROM bots WHERE bot_id=?", (bid,)).fetchone()
            conn.execute("UPDATE bots SET security_status='approved', security_notes='Onaylandi' WHERE bot_id=?", (bid,))
            conn.commit()
            conn.close()
        if b:
            start_bot_process(bid)
            send_msg(b["user_id"], f"{pe('✅')} <b>Botunuz ({html.escape(b['bot_name'])}) onaylandi ve baslatildi.</b>")
        edit_msg(chat_id, mid, f"{pe('✅')} <b>Kabul edildi.</b>")

    elif data.startswith("adm_reject_") and adm:
        bid = int(data.split("_")[-1])
        stop_bot_process(bid, silent=True)
        with db_lock:
            conn = get_db()
            b = conn.execute("SELECT * FROM bots WHERE bot_id=?", (bid,)).fetchone()
            conn.execute("UPDATE bots SET security_status='rejected', security_notes='Admin reddetti' WHERE bot_id=?", (bid,))
            conn.commit()
            conn.close()
        if b:
            send_msg(b["user_id"], f"{pe('🚫')} <b>Botunuz ({html.escape(b['bot_name'])}) kabul edilmedi.</b>")
        edit_msg(chat_id, mid, f"{pe('🚫')} <b>Kabul Edilmedi.</b>")

    elif data.startswith("adm_stopbot_") and adm:
        bid = int(data.split("_")[-1])
        stop_bot_process(bid)
        with db_lock:
            conn = get_db()
            b = conn.execute("SELECT user_id, bot_name FROM bots WHERE bot_id=?", (bid,)).fetchone()
            conn.close()
        if b:
            send_msg(b["user_id"], f"{pe('⛔')} <b>Botunuz ({html.escape(b['bot_name'])}) durduruldu.</b> Dosyalarim kismindan acabilirsiniz.")
        edit_msg(chat_id, mid, f"{pe('⛔')} <b>Durduruldu.</b>")

    elif data == "adm_give_slots" and adm:
        set_state(uid, "adm_slots_in", {})
        edit_msg(chat_id, mid, f"{pe('➕')} <b>Ornek:</b> <code>8813958289 10</code>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])

    elif data == "adm_give_pkg" and adm:
        set_state(uid, "adm_pkg_uid", {})
        edit_msg(chat_id, mid, f"{pe('📦')} <b>Kullanici ID yazin:</b>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])

    elif data.startswith("adm_setpkg_") and adm:
        _, _, t_uid, pkg_n = data.split("_")
        t_uid = int(t_uid)
        with db_lock:
            conn = get_db()
            conn.execute("UPDATE users SET package=? WHERE user_id=?", (pkg_n, t_uid))
            conn.commit()
            conn.close()
        send_msg(t_uid, f"{pe('🎉')} <b>Admin tarafindan {pkg_n} paket verildi.</b>")
        edit_msg(chat_id, mid, f"{pe('✅')} <b>{pkg_n} verildi.</b>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])

    elif data in ("adm_add_admin", "adm_del_admin", "adm_ban", "adm_unban", "adm_del_user_files", "adm_user_log") and adm:
        set_state(uid, f"st_{data}", {})
        edit_msg(chat_id, mid, f"{pe('🔹')} <b>ID yazin:</b>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])

    elif data == "adm_all_logs" and adm:
        with db_lock:
            conn = get_db()
            bots = conn.execute("SELECT bot_name, folder_path FROM bots LIMIT 10").fetchall()
            conn.close()
        parts = []
        for b in bots:
            lp = os.path.join(b["folder_path"], "bot_runtime.log")
            c = open(lp, "r", encoding="utf-8", errors="ignore").read()[-250:] if os.path.exists(lp) else "Log yok"
            parts.append(f"[{b['bot_name']}]\n{c}")
        edit_msg(chat_id, mid, f"{pe('📜')} <b>Botlar log</b>\n\n<blockquote><pre><code>{html.escape(chr(10).join(parts)[:3400])}</code></pre></blockquote>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])

    elif data == "adm_promo_slot" and adm:
        set_state(uid, "st_promo_slot", {})
        edit_msg(chat_id, mid, f"{pe('🎟')} <b>Ornek:</b> <code>PROMO 5 10</code>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])

    elif data == "adm_promo_pkg" and adm:
        set_state(uid, "st_promo_pkg", {})
        edit_msg(chat_id, mid, f"{pe('🎁')} <b>Ornek:</b> <code>PROMO 5 Ultra</code>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])

    elif data == "adm_promo_del_menu" and adm:
        edit_msg(
            chat_id, mid,
            f"{pe('🗑')} <b>Promo Sil</b>",
            [[make_btn("Hak Promolari", "🎉", callback_data="adm_listp_slot"),
              make_btn("Paket Promolari", "🎁", callback_data="adm_listp_pkg")],
             [make_btn("Admin Panel", "🔙", callback_data="adm_main")]]
        )

    elif data.startswith("adm_listp_") and adm:
        pt = data.split("_")[-1]
        with db_lock:
            conn = get_db()
            rows = conn.execute("SELECT * FROM promos WHERE promo_type=?", (pt,)).fetchall()
            conn.close()
        btns = [[make_btn(f"Sil: {r['code']} ({r['value']})", "🗑", callback_data=f"adm_delp_{r['code']}")] for r in rows]
        btns.append([make_btn("Admin Panel", "🔙", callback_data="adm_main")])
        edit_msg(chat_id, mid, f"{pe('📋')} <b>Silinecek promo:</b>", btns)

    elif data.startswith("adm_delp_") and adm:
        pc = data.split("adm_delp_")[1]
        with db_lock:
            conn = get_db()
            conn.execute("DELETE FROM promos WHERE code=?", (pc,))
            conn.commit()
            conn.close()
        edit_msg(chat_id, mid, f"{pe('✅')} <b>{html.escape(pc)} silindi.</b>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])

    elif data.startswith("sup_ans_") and adm:
        t_uid = int(data.split("_")[-1])
        set_state(uid, "st_sup_ans", {"target_uid": t_uid})
        send_msg(chat_id, f"{pe('💬')} <b>Cevabi yazin:</b>")

    elif data.startswith("sup_rej_") and adm:
        t_uid = int(data.split("_")[-1])
        send_msg(t_uid, f"{pe('🚫')} <b>Sorunuz reddedildi.</b>")
        edit_msg(chat_id, mid, f"{pe('🚫')} <b>Reddedildi.</b>")


# ==========================================
# METIN MESAJLARI VE KLON BOT OLUSTURMA
# ==========================================
def handle_text_message(msg: dict):
    uid = msg["from"]["id"]
    chat_id = msg["chat"]["id"]
    chat_type = msg["chat"]["type"]
    text = msg.get("text", "").strip()

    ensure_user(msg["from"])
    user = get_user(uid)
    adm = is_user_admin(uid)

    if chat_type in ("group", "supergroup"):
        title = msg["chat"].get("title", "Grup")
        uname = msg["chat"].get("username")
        link = f"https://t.me/{uname}" if uname else "https://t.me/"
        with db_lock:
            conn = get_db()
            conn.execute("INSERT OR IGNORE INTO user_groups (user_id, chat_id, title, link) VALUES (?, ?, ?, ?)", (uid, chat_id, title, link))
            conn.commit()
            conn.close()
        return

    if user["is_banned"] and not adm:
        send_msg(chat_id, f"{pe('🔨')} <b>Banlandiniz.</b>")
        return

    if text.startswith("/start"):
        clear_state(uid)
        t, b = render_main_menu(uid)
        send_msg(chat_id, t, b)
        return
    if text.startswith("/admin") and adm:
        clear_state(uid)
        t, b = render_admin_panel()
        send_msg(chat_id, t, b)
        return

    st = get_state(uid)
    if not st:
        t, b = render_main_menu(uid)
        send_msg(chat_id, t, b)
        return

    act = st["action"]
    sd = st["data"]

    if act == "clone_step_token" and adm:
        m = TOKEN_REGEX.search(text)
        if not m:
            send_msg(chat_id, f"{pe('❌')} <b>Gecerli Bot token yazin:</b>")
            return
        set_state(uid, "clone_step_admin_id", {"clone_token": m.group(0)})
        send_msg(chat_id, f"{pe('👑')} <b>BOT KLONLA (2/4)</b>\n\nKlon botun <b>Admin id</b> degerini yazin:")

    elif act == "clone_step_admin_id" and adm:
        if not text.isdigit():
            send_msg(chat_id, f"{pe('❌')} <b>Gecerli sayisal Admin id yazin:</b>")
            return
        sd["clone_admin_id"] = int(text)
        set_state(uid, "clone_step_name", sd)
        send_msg(chat_id, f"{pe('🤖')} <b>BOT KLONLA (3/4)</b>\n\nKlon botun <b>Bot name</b> bilgisini yazin:")

    elif act == "clone_step_name" and adm:
        sd["clone_name"] = text
        set_state(uid, "clone_step_extra", sd)
        send_msg(
            chat_id,
            f"{pe('⚙️')} <b>BOT KLONLA (4/4)</b>\n\n"
            f"Baska lazim olan ek ayar / kanal / not bilgisini yazin (yoksa <code>yok</code> yazin):"
        )

    elif act == "clone_step_extra" and adm:
        clear_state(uid)
        extra_cfg = "" if text.lower() == "yok" else text
        c_folder = os.path.join(CLONES_DIR, f"clone_{int(time.time())}")
        os.makedirs(c_folder, exist_ok=True)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with db_lock:
            conn = get_db()
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO cloned_bots (clone_name, clone_token, clone_admin_id, extra_config, folder_path, status, pid, created_at)
                VALUES (?, ?, ?, ?, ?, 'stopped', 0, ?)
            """, (sd["clone_name"], sd["clone_token"], sd["clone_admin_id"], extra_cfg, c_folder, now))
            clone_id = cur.lastrowid
            conn.commit()
            conn.close()

        ok, info = start_cloned_bot_process(clone_id)
        send_msg(
            chat_id,
            f"{pe('⚡')} <b>KLON BOT OLUSTURULDU VE BASLATILDI</b>\n\n"
            f"{pe('🤖')} <b>Bot name:</b> <code>{html.escape(sd['clone_name'])}</code>\n"
            f"{pe('👑')} <b>Admin id:</b> <code>{sd['clone_admin_id']}</code>\n"
            f"{pe('⚙️')} <b>Ek ayar:</b> <code>{html.escape(extra_cfg or 'Yok')}</code>\n"
            f"{pe('📡')} <b>Durum:</b> <code>{html.escape(info)}</code>",
            [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]]
        )

    elif act == "await_manual_token":
        m = TOKEN_REGEX.search(text)
        if not m:
            send_msg(chat_id, f"{pe('❌')} <b>Gecerli token gonderin:</b>")
            return
        tok = m.group(0)
        wd = sd["work_dir"]
        with open(os.path.join(wd, ".env"), "a", encoding="utf-8") as ef:
            ef.write(f"\nBOT_TOKEN={tok}\n")
        clear_state(uid)
        finalize_bot_deployment(uid, msg["from"], wd, sd["bot_name"], sd["entry_file"], tok, sd.get("replace_bot_id"))

    elif act == "await_pip":
        bid = sd["bot_id"]
        clear_state(uid)
        res = send_msg(chat_id, f"{pe('🔄')} <b>Izole Pip Download Log baslatiliyor (bot aktif kalmaya devam ediyor)...</b>")
        mid = res.get("result", {}).get("message_id")
        threading.Thread(target=live_pip_download_log, args=(chat_id, mid, bid, text, adm), daemon=True).start()

    elif act == "await_promo":
        code = text.upper()
        clear_state(uid)
        with db_lock:
            conn = get_db()
            p = conn.execute("SELECT * FROM promos WHERE code=?", (code,)).fetchone()
            if not p or p["uses_left"] <= 0 or str(uid) in [x for x in p["used_by"].split(",") if x]:
                conn.close()
                send_msg(chat_id, f"{pe('❌')} <b>Gecersiz veya kullanilmis promo kodu.</b>", [[make_btn("Ana Menu", "🔙", callback_data="menu_home")]])
                return
            used_l = [x for x in p["used_by"].split(",") if x] + [str(uid)]
            conn.execute("UPDATE promos SET uses_left=uses_left-1, used_by=? WHERE code=?", (",".join(used_l), code))
            if p["promo_type"] == "slot":
                conn.execute("UPDATE users SET extra_slots=extra_slots+? WHERE user_id=?", (int(p["value"]), uid))
                rew = f"+{p['value']} bot hakki verildi."
            else:
                conn.execute("UPDATE users SET package=? WHERE user_id=?", (p["value"], uid))
                rew = f"{p['value']} paket verildi."
            conn.commit()
            conn.close()
        send_msg(chat_id, f"{pe('🎉')} <b>{rew}</b>", [[make_btn("Ana Menu", "🔙", callback_data="menu_home")]])

    elif act == "await_support":
        clear_state(uid)
        at_u = f"@{user['username']}" if user["username"] != "Yok" else f"ID:{uid}"
        with db_lock:
            conn = get_db()
            admins = conn.execute("SELECT user_id FROM users WHERE is_admin=1").fetchall()
            conn.close()
        btns = [[make_btn("Cevapla", "💬", callback_data=f"sup_ans_{uid}"),
                 make_btn("SORUYU REDDET", "🚫", callback_data=f"sup_rej_{uid}")]]
        targets = {a["user_id"] for a in admins} | {MAIN_ADMIN_ID}
        for aid in targets:
            send_msg(aid, f"{pe('📨')} <b>{html.escape(at_u)} (<code>{uid}</code>):</b>\n<blockquote>{html.escape(text)}</blockquote>", btns)
        send_msg(chat_id, f"{pe('✅')} <b>Gonderildi.</b>", [[make_btn("Ana Menu", "🔙", callback_data="menu_home")]])

    elif act == "st_sup_ans" and adm:
        t_uid = sd["target_uid"]
        clear_state(uid)
        send_msg(t_uid, f"{pe('👑')} <b>Admin cevabi:</b>\n<blockquote>{html.escape(text)}</blockquote>")
        send_msg(chat_id, f"{pe('✅')} <b>Cevaplandi.</b>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])

    elif act == "adm_slots_in" and adm:
        clear_state(uid)
        parts = text.split()
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            t_uid, cnt = int(parts[0]), int(parts[1])
            with db_lock:
                conn = get_db()
                conn.execute("UPDATE users SET extra_slots=extra_slots+? WHERE user_id=?", (cnt, t_uid))
                conn.commit()
                conn.close()
            send_msg(t_uid, f"{pe('🎉')} <b>Admin tarafindan +{cnt} bot hakki verildi.</b>")
            send_msg(chat_id, f"{pe('✅')} <b>Verildi.</b>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])

    elif act == "adm_pkg_uid" and adm:
        clear_state(uid)
        if text.isdigit():
            t_uid = int(text)
            btns = [
                [make_btn("Eco", "🔹", callback_data=f"adm_setpkg_{t_uid}_Eco"),
                 make_btn("Pro", "🚀", callback_data=f"adm_setpkg_{t_uid}_Pro")],
                [make_btn("Premium", "👑", callback_data=f"adm_setpkg_{t_uid}_Premium"),
                 make_btn("Ultra", "⚡", callback_data=f"adm_setpkg_{t_uid}_Ultra")]
            ]
            send_msg(chat_id, f"{pe('📦')} <b>Paket secin (<code>{t_uid}</code>):</b>", btns)

    elif act in ("st_adm_add_admin", "st_adm_del_admin", "st_adm_ban", "st_adm_unban", "st_adm_del_user_files", "st_adm_user_log") and adm:
        clear_state(uid)
        if not text.isdigit():
            return
        t_uid = int(text)
        if act == "st_adm_add_admin":
            with db_lock:
                conn = get_db()
                conn.execute("UPDATE users SET is_admin=1 WHERE user_id=?", (t_uid,))
                conn.commit()
                conn.close()
            setup_bot_commands()
            send_msg(t_uid, f"{pe('👑')} <b>Admin yapildiniz.</b>")
            send_msg(chat_id, f"{pe('✅')} <b>Admin eklendi.</b>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])
        elif act == "st_adm_del_admin":
            with db_lock:
                conn = get_db()
                conn.execute("UPDATE users SET is_admin=0 WHERE user_id=?", (t_uid,))
                conn.commit()
                conn.close()
            send_msg(t_uid, f"{pe('➖')} <b>Adminliginiz alindi.</b>")
            send_msg(chat_id, f"{pe('✅')} <b>Admin cikarildi.</b>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])
        elif act == "st_adm_ban":
            with db_lock:
                conn = get_db()
                conn.execute("UPDATE users SET is_banned=1 WHERE user_id=?", (t_uid,))
                conn.commit()
                conn.close()
            send_msg(t_uid, f"{pe('🔨')} <b>Banlandiniz.</b>")
            send_msg(chat_id, f"{pe('✅')} <b>Banlandi.</b>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])
        elif act == "st_adm_unban":
            with db_lock:
                conn = get_db()
                conn.execute("UPDATE users SET is_banned=0 WHERE user_id=?", (t_uid,))
                conn.commit()
                conn.close()
            send_msg(t_uid, f"{pe('🔓')} <b>Baniniz acildi.</b>")
            send_msg(chat_id, f"{pe('✅')} <b>Ban acildi.</b>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])
        elif act == "st_adm_del_user_files":
            with db_lock:
                conn = get_db()
                bots = conn.execute("SELECT bot_id, folder_path FROM bots WHERE user_id=?", (t_uid,)).fetchall()
                conn.execute("DELETE FROM bots WHERE user_id=?", (t_uid,))
                conn.commit()
                conn.close()
            for b in bots:
                stop_bot_process(b["bot_id"], silent=True)
                shutil.rmtree(b["folder_path"], ignore_errors=True)
            send_msg(t_uid, f"{pe('🗑')} <b>Tum bot dosyalariniz silindi.</b>")
            send_msg(chat_id, f"{pe('✅')} <b>Silindi.</b>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])
        elif act == "st_adm_user_log":
            with db_lock:
                conn = get_db()
                bots = conn.execute("SELECT bot_name, folder_path FROM bots WHERE user_id=?", (t_uid,)).fetchall()
                conn.close()
            out = []
            for b in bots:
                lp = os.path.join(b["folder_path"], "bot_runtime.log")
                c = open(lp, "r", encoding="utf-8", errors="ignore").read()[-500:] if os.path.exists(lp) else "Log yok"
                out.append(f"[{b['bot_name']}]\n{c}")
            send_msg(chat_id, f"{pe('📋')} <b>PY LOG</b>\n\n<blockquote><pre><code>{html.escape(chr(10).join(out)[:3400] or 'Log yok')}</code></pre></blockquote>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])

    elif act == "st_promo_slot" and adm:
        clear_state(uid)
        parts = text.split()
        if len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit():
            code, cnt, val = parts[0].upper(), int(parts[1]), parts[2]
            with db_lock:
                conn = get_db()
                conn.execute("INSERT OR REPLACE INTO promos (code, promo_type, value, uses_left, used_by) VALUES (?, 'slot', ?, ?, '')", (code, val, cnt))
                conn.commit()
                conn.close()
            send_msg(chat_id, f"{pe('✅')} <b>{code} ({cnt} kisi, +{val} hak) olusturuldu.</b>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])

    elif act == "st_promo_pkg" and adm:
        clear_state(uid)
        parts = text.split()
        if len(parts) == 3 and parts[1].isdigit() and parts[2].capitalize() in PACKAGES:
            code, cnt, pkg_v = parts[0].upper(), int(parts[1]), parts[2].capitalize()
            with db_lock:
                conn = get_db()
                conn.execute("INSERT OR REPLACE INTO promos (code, promo_type, value, uses_left, used_by) VALUES (?, 'pkg', ?, ?, '')", (code, pkg_v, cnt))
                conn.commit()
                conn.close()
            send_msg(chat_id, f"{pe('✅')} <b>{code} ({cnt} kisi, {pkg_v}) olusturuldu.</b>", [[make_btn("Admin Panel", "🔙", callback_data="adm_main")]])


# ==========================================
# YILDIZ ODEMELERI
# ==========================================
def handle_pre_checkout(pcq: dict):
    tg_api_async("answerPreCheckoutQuery", {"pre_checkout_query_id": pcq["id"], "ok": True}, timeout=5)


def handle_successful_payment(msg: dict):
    uid = msg["from"]["id"]
    payload = msg["successful_payment"].get("invoice_payload", "")
    parts = payload.split("_")
    if len(parts) >= 3 and parts[1] in PACKAGES:
        pkg = parts[1]
        with db_lock:
            conn = get_db()
            conn.execute("UPDATE users SET package=? WHERE user_id=?", (pkg, uid))
            conn.commit()
            conn.close()
        send_msg(
            uid,
            f"{pe('🎉')} <b>{pkg} paket aktif edildi.</b>",
            [[make_btn("Bot Yukle", "➕", callback_data="menu_upload"),
              make_btn("Ana Menu", "🔙", callback_data="menu_home")]]
        )


# ==========================================
# SISTEM ACILISTA TUM BOTLARI VE KLONLARI OTOMATIK BASLATMA
# ==========================================
def auto_start_all_registered_bots():
    with db_lock:
        conn = get_db()
        bots = conn.execute("SELECT bot_id, user_id, bot_name, bot_username FROM bots WHERE security_status='approved'").fetchall()
        clones = conn.execute("SELECT clone_id FROM cloned_bots").fetchall()
        conn.close()

    for b in bots:
        ok, _ = start_bot_process(b["bot_id"])
        if ok:
            send_msg(
                b["user_id"],
                f"{pe('🚀')} <b>{html.escape(BOT_USERNAME)} yeniden baslatildi — Botunuz ({html.escape(b['bot_name'])}) otomatik olarak tekrar baslatildi!</b>"
            )

    for cl in clones:
        start_cloned_bot_process(cl["clone_id"])


# ==========================================
# ANA DONGU (BLOCK=FALSE NON-BLOCKING)
# ==========================================
def main(block: bool = BLOCK):
    print("BOT BASLATILDI...", flush=True)
    start_health_server()
    init_db()
    setup_bot_commands()
    print(f"BOT BASLATILDI... [Mode={'BLOCKING' if block else 'NON-BLOCKING (block=False)'}]", flush=True)

    threading.Thread(target=auto_start_all_registered_bots, daemon=True).start()
    threading.Thread(target=process_watchdog_loop, daemon=True).start()

    offset = 0
    poll_timeout = 10 if block else 2
    while True:
        try:
            res = tg_api("getUpdates", {"offset": offset, "timeout": poll_timeout}, timeout=poll_timeout + 4)
            if not res.get("ok"):
                time.sleep(0.3 if not block else 1.0)
                continue
            for upd in res.get("result", []):
                offset = upd["update_id"] + 1
                if "callback_query" in upd:
                    threading.Thread(target=handle_callback, args=(upd["callback_query"],), daemon=True).start()
                elif "pre_checkout_query" in upd:
                    threading.Thread(target=handle_pre_checkout, args=(upd["pre_checkout_query"],), daemon=True).start()
                elif "message" in upd:
                    m = upd["message"]
                    if "successful_payment" in m:
                        threading.Thread(target=handle_successful_payment, args=(m,), daemon=True).start()
                    elif "document" in m:
                        threading.Thread(target=handle_uploaded_document, args=(m,), daemon=True).start()
                    elif "text" in m:
                        threading.Thread(target=handle_text_message, args=(m,), daemon=True).start()
            if not block:
                time.sleep(0.05)
        except Exception as e:
            print(f"DONGU UYARISI: {e}", flush=True)
            time.sleep(0.3 if not block else 1.0)


if __name__ == "__main__":
    main(block=BLOCK)
