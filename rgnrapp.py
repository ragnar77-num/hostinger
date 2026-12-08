import os, sys, json, time, subprocess, threading, urllib.request, urllib.parse, shutil, zipfile, io, re, html
from datetime import datetime
from flask import Flask

# ================= AYARLAR =================
BOT_TOKEN = "9008293798:AAG2gQIWWJCpxLQ6dtDRYJv1mt1kJ9noSY0"
ADMIN_ID = 8813958289
API = f"https://api.telegram.org/bot{BOT_TOKEN}"
DATA_FILE = "database.json"
BOTS_DIR = "bots"
os.makedirs(BOTS_DIR, exist_ok=True)

# ================= PREMIUM EMOJI =================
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
for line in PREMIUM_EMOJI_TABLE.strip().splitlines():
    parts = line.strip().split()
    if len(parts) == 2:
        EMOJI_MAP[parts[0]] = parts[1]

def e(emoji):
    """Metin içinde premium emoji."""
    if emoji in EMOJI_MAP:
        return f'<tg-emoji emoji-id="{EMOJI_MAP[emoji]}">{emoji}</tg-emoji>'
    return ""

# ================= JSON DB =================
def load_db():
    if not os.path.exists(DATA_FILE):
        d = {"users": {}, "bots": {}, "allowed": {}, "admins": [ADMIN_ID]}
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        return d
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = {}
    d.setdefault("users", {})
    d.setdefault("bots", {})
    d.setdefault("allowed", {})
    d.setdefault("admins", [ADMIN_ID])
    if ADMIN_ID not in d["admins"]:
        d["admins"].append(ADMIN_ID)
    return d

def save_db(d):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)

def is_admin(uid):
    db = load_db()
    return uid == ADMIN_ID or uid in db.get("admins", [])

def is_allowed(uid):
    db = load_db()
    return is_admin(uid) or str(uid) in db.get("allowed", {})

# ================= TELEGRAM API =================
def tg(method, **params):
    try:
        data = urllib.parse.urlencode(params).encode()
        req = urllib.request.Request(f"{API}/{method}", data=data, method="POST")
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as he:
        try:
            body = he.read().decode()
            print(f"[TG ERROR] {method}: {body}")
            return {"ok": False, "desc": body}
        except Exception:
            return {"ok": False}
    except Exception as ex:
        print(f"[TG ERROR] {method}: {ex}")
        return {"ok": False}

def _strip_icons(markup):
    """icon_custom_emoji_id'leri kaldır (fallback)."""
    try:
        m = json.loads(json.dumps(markup))
        for row in m.get("inline_keyboard", []):
            for b in row:
                b.pop("icon_custom_emoji_id", None)
        return m
    except Exception:
        return markup

def send(chat_id, text, kb=None, reply_markup=None, reply_to=None, _retry=True):
    params = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    m = reply_markup or kb
    if m:
        params["reply_markup"] = json.dumps(m, ensure_ascii=False)
    if reply_to:
        params["reply_to_message_id"] = reply_to
    r = tg("sendMessage", **params)
    if not r.get("ok") and m and _retry:
        params["reply_markup"] = json.dumps(_strip_icons(m), ensure_ascii=False)
        r = tg("sendMessage", **params)
    return r

def edit(chat_id, msg_id, text, reply_markup=None, _retry=True):
    params = {"chat_id": chat_id, "message_id": msg_id, "text": text, "parse_mode": "HTML"}
    if reply_markup:
        params["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)
    r = tg("editMessageText", **params)
    if not r.get("ok") and reply_markup and _retry:
        params["reply_markup"] = json.dumps(_strip_icons(reply_markup), ensure_ascii=False)
        r = tg("editMessageText", **params)
    return r

def answer_cb(cb_id, text="", alert=False):
    tg("answerCallbackQuery", callback_query_id=cb_id, text=text, show_alert=alert)

def get_file(file_id):
    r = tg("getFile", file_id=file_id)
    if not r.get("ok"):
        return None
    path = r["result"]["file_path"]
    url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{path}"
    try:
        with urllib.request.urlopen(url, timeout=60) as resp:
            return resp.read()
    except Exception as ex:
        print(f"[FILE ERROR] {ex}")
        return None

# ================= BUTON HELPERS =================
def btn(text, data=None, url=None, style="primary", icon=None):
    """
    icon: premium emoji karakteri. icon_custom_emoji_id olarak eklenir.
    Telegram reddederse send/edit fallback ile ikonsuz gönderilir.
    """
    b = {"text": text, "style": style}
    if icon:
        eid = EMOJI_MAP.get(icon)
        if eid:
            b["icon_custom_emoji_id"] = eid
    if data:
        b["callback_data"] = data
    if url:
        b["url"] = url
    return b

def inline(rows):
    return {"inline_keyboard": rows}

# ================= BOT YÖNETİMİ =================
PROCS = {}
LOGS = {}
BOT_OWNERS = {}  # bid -> uid (çökme bildirimi için)

def bot_dir(bot_id):
    return os.path.join(BOTS_DIR, str(bot_id))

def log_append(bot_id, line):
    LOGS.setdefault(bot_id, []).append(f"[{datetime.now().strftime('%H:%M:%S')}] {line}")
    if len(LOGS[bot_id]) > 300:
        LOGS[bot_id] = LOGS[bot_id][-300:]

def find_entry(folder):
    for name in ["main.py", "bot.py", "app.py", "run.py", "start.py"]:
        p = os.path.join(folder, name)
        if os.path.exists(p):
            return p
    for root, _, files in os.walk(folder):
        for f in files:
            if f.endswith(".py"):
                return os.path.join(root, f)
    return None

def parse_bot_meta(folder):
    token, admin_id, name = None, None, None
    entry = find_entry(folder)
    if not entry:
        return token, admin_id, name
    try:
        with open(entry, "r", encoding="utf-8", errors="ignore") as f:
            src = f.read()
        m = re.search(r'\bBOT_TOKEN\b\s*=\s*[\'"]([0-9]+:[A-Za-z0-9_\-]+)[\'"]', src)
        if m: token = m.group(1)
        m = re.search(r'\bADMIN_ID\b\s*=\s*(\d+)', src)
        if m: admin_id = int(m.group(1))
        m = re.search(r'\bBOT_NAME\b\s*=\s*[\'"]([^\'"]+)[\'"]', src)
        if m: name = m.group(1)
    except Exception:
        pass
    return token, admin_id, name

def get_me_from_token(token):
    """Token'dan bot bilgilerini çek."""
    if not token:
        return None
    try:
        url = f"https://api.telegram.org/bot{token}/getMe"
        with urllib.request.urlopen(url, timeout=15) as r:
            d = json.loads(r.read().decode())
            if d.get("ok"):
                return d["result"]
    except Exception as ex:
        print(f"[getMe ERROR] {ex}")
    return None

def get_bot_display_name(token, fallback):
    """Bot ismini token'dan al -> 'Calisiyor-Hosting' gibi."""
    if token:
        me = get_me_from_token(token)
        if me:
            fname = me.get("first_name") or me.get("username") or fallback
            return fname
    return fallback

def start_bot(bot_id):
    db = load_db()
    info = db["bots"].get(str(bot_id))
    if not info:
        return False, "Bot bulunamadı"
    if bot_id in PROCS and PROCS[bot_id].poll() is None:
        return False, "Zaten çalışıyor"
    folder = bot_dir(bot_id)
    entry = find_entry(folder)
    if not entry:
        return False, "Çalıştırılacak .py dosyası yok"
    try:
        log_append(bot_id, "Başlatılıyor: " + os.path.basename(entry))
        proc = subprocess.Popen(
            [sys.executable, "-u", os.path.basename(entry)],
            cwd=os.path.dirname(entry) or folder,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1
        )
        PROCS[bot_id] = proc
        owner = info.get("uploaded_by")
        BOT_OWNERS[bot_id] = owner
        bot_name = info.get("name") or f"Bot-{bot_id}"

        def reader():
            last_lines = []
            try:
                for line in proc.stdout:
                    ln = line.rstrip()
                    log_append(bot_id, ln)
                    last_lines.append(ln)
                    if len(last_lines) > 30:
                        last_lines = last_lines[-30:]
            except Exception:
                pass
            rc = proc.poll()
            log_append(bot_id, f"Süreç sonlandı (kod: {rc})")
            db2 = load_db()
            if str(bot_id) in db2["bots"]:
                db2["bots"][str(bot_id)]["running"] = False
                save_db(db2)
            # otomatik çökme bildirimi
            try:
                send_crash_report(bot_id, bot_name, owner, last_lines, rc)
            except Exception as ex:
                print("crash notify err", ex)

        threading.Thread(target=reader, daemon=True).start()
        db["bots"][str(bot_id)]["running"] = True
        db["bots"][str(bot_id)]["started_at"] = datetime.now().isoformat()
        save_db(db)
        return True, "Başlatıldı"
    except Exception as ex:
        log_append(bot_id, f"Hata: {ex}")
        return False, str(ex)

def send_crash_report(bot_id, bot_name, owner, last_lines, rc):
    """Bot çöktüğünde sahibine log ile mesaj at."""
    if not owner:
        return
    tail = "\n".join(last_lines[-20:]) if last_lines else "(log yok)"
    safe = html.escape(tail)
    if len(safe) > 3000:
        safe = safe[-3000:]
    txt = (
        f"{e('⚠️')} <b>BOT ÇÖKTÜ!</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"{e('🤖')} Bot: <b>{html.escape(bot_name)}</b>\n"
        f"{e('📁')} Klasör: <code>bots/{bot_id}</code>\n"
        f"{e('⛔')} Çıkış kodu: <code>{rc}</code>\n\n"
        f"{e('📊')} <b>Son loglar:</b>\n"
        f"<pre>{safe}</pre>"
    )
    kb = inline([
        [btn("Logları Gör", f"logs:{bot_id}", icon="📊")],
        [btn("Yeniden Başlat", f"restart:{bot_id}", style="success", icon="🔄")],
        [btn("Botlarım", "mybots", icon="📦")],
    ])
    send(owner, txt, reply_markup=kb)

def stop_bot(bot_id):
    proc = PROCS.get(bot_id)
    if not proc or proc.poll() is not None:
        db = load_db()
        if str(bot_id) in db["bots"]:
            db["bots"][str(bot_id)]["running"] = False
            save_db(db)
        return False, "Çalışmıyor"
    try:
        proc.terminate()
        try: proc.wait(timeout=8)
        except: proc.kill()
        log_append(bot_id, "Durduruldu")
        db = load_db()
        if str(bot_id) in db["bots"]:
            db["bots"][str(bot_id)]["running"] = False
            save_db(db)
        return True, "Durduruldu"
    except Exception as ex:
        return False, str(ex)

def is_running(bot_id):
    p = PROCS.get(bot_id)
    return p is not None and p.poll() is None

# ================= MENÜLER =================
def main_menu_kb(uid):
    rows = [
        [btn("Bot Yükle", "upload", style="success", icon="➕")],
        [btn("Botlarım", "mybots", icon="📦"), btn("Profilim", "profile", icon="👤")],
        [btn("Pip Yükle", "pip", icon="📥")],
    ]
    if is_admin(uid):
        rows.append([btn("Admin Panel", "adminpanel", style="danger", icon="👑")])
    return inline(rows)

def main_menu_text(uid):
    db = load_db()
    user = db["users"].get(str(uid), {})
    uname = user.get("username") or "kullanici"
    return (
        f"{e('🤖')} <b>HOSTING BOT</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"{e('👤')} Hoş geldin, @{uname}\n\n"
        f"{e('📦')} Botlarını yönet, yeni bot yükle.\n"
        f"{e('⚡')} Alttaki menüden seçim yap."
    )

def admin_panel_text():
    return (
        f"{e('👑')} <b>ADMIN PANEL</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"{e('⚙️')} Kullanıcı ve izin yönetimi\n"
        f"Tüm işlemler için kullanıcı ID veya @kullanıcıadı girebilirsin."
    )

def admin_panel_kb():
    return inline([
        [btn("Kullanıcıya giriş izni ver", "allow", style="success", icon="✅")],
        [btn("Kullanıcıdan giriş izni al", "revoke", style="danger", icon="🚫")],
        [btn("Admin yap", "mkadmin", style="success", icon="👑"), btn("Admin çıkar", "rmadmin", style="danger", icon="➖")],
        [btn("Duyuru yap", "duyuru", icon="📢")],
        [btn("Geri", "main", style="danger", icon="🔙")],
    ])

# ================= FLASK =================
flask_app = Flask(__name__)

@flask_app.route("/")
def home():
    return {"status": "ok", "bot": "hosting", "time": datetime.now().isoformat()}

@flask_app.route("/ping")
def ping():
    return "pong"

def keep_alive():
    def run():
        flask_app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
    threading.Thread(target=run, daemon=True).start()
    def self_ping():
        port = int(os.environ.get("PORT", 8080))
        url = f"http://127.0.0.1:{port}/ping"
        while True:
            time.sleep(600)
            try: urllib.request.urlopen(url, timeout=10).read()
            except: pass
    threading.Thread(target=self_ping, daemon=True).start()

# ================= STATE =================
STATE = {}

def resolve_user(db, target):
    target = target.strip().lstrip("@")
    if not target:
        return None
    if target.isdigit():
        return int(target)
    for uid, u in db["users"].items():
        if u.get("username", "").lower() == target.lower():
            return int(uid)
    return None

# ================= HANDLERS =================
def handle_update(u):
    if "message" in u:
        msg = u["message"]
        uid = msg["from"]["id"]
        chat_id = msg["chat"]["id"]
        text = msg.get("text", "")
        db = load_db()
        db["users"].setdefault(str(uid), {
            "id": uid,
            "username": msg["from"].get("username", ""),
            "first_name": msg["from"].get("first_name", ""),
        })
        save_db(db)

        if not is_allowed(uid):
            send(chat_id,
                f"{e('🚫')} <b>Erişim Reddedildi</b>\n\n"
                f"Siktir git orospu cocugu ben sadece adminime cevap veririm izin almak için @RafnarOwner Yaz Hade Uza",
                reply_to=msg["message_id"])
            return

        if text == "/start":
            STATE.pop(uid, None)
            send(chat_id, main_menu_text(uid), kb=main_menu_kb(uid))
            return
        if text == "/admin" and is_admin(uid):
            send(chat_id, admin_panel_text(), kb=admin_panel_kb())
            return

        state = STATE.get(uid)
        if state:
            handle_state(uid, chat_id, text, msg, state)
            return

    elif "callback_query" in u:
        cb = u["callback_query"]
        uid = cb["from"]["id"]
        chat_id = cb["message"]["chat"]["id"]
        msg_id = cb["message"]["message_id"]
        data = cb["data"]

        if not is_allowed(uid):
            answer_cb(cb["id"], "Erişim yok", True)
            return

        route_callback(uid, chat_id, msg_id, data, cb["id"])

def route_callback(uid, chat_id, msg_id, data, cb_id):
    answer_cb(cb_id)

    if data == "upload":
        STATE[uid] = {"action": "upload"}
        edit(chat_id, msg_id,
            f"{e('📤')} <b>Bot Yükle</b>\n\n"
            f"{e('📁')} Bana <b>.py</b>, <b>.zip</b> dosyası veya <b>GitHub URL</b> gönder.\n"
            f"{e('🔙')} İptal için /start",
            inline([[btn("Geri", "main", style="danger", icon="🔙")]]))
        return

    if data == "mybots":
        db = load_db()
        if not db["bots"]:
            edit(chat_id, msg_id, f"{e('📦')} Henüz bot yok.",
                 inline([[btn("Geri", "main", style="danger", icon="🔙")]]))
            return
        rows = []
        for bid, info in db["bots"].items():
            name = info.get("name", f"Bot-{bid}")
            if is_running(int(bid)):
                rows.append([btn(f"{name} - Çalışıyor", f"bot:{bid}", style="success", icon="🟢")])
            else:
                rows.append([btn(f"{name} - Duruyor", f"bot:{bid}", style="danger", icon="🔻")])
        rows.append([btn("Geri", "main", style="danger", icon="🔙")])
        edit(chat_id, msg_id, f"{e('📦')} <b>Botlarım</b>\n\nBir bot seç:", inline(rows))
        return

    if data == "profile":
        db = load_db()
        u = db["users"].get(str(uid), {})
        txt = (
            f"{e('👤')} <b>Profilim</b>\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"{e('👤')} Ad: <b>{u.get('first_name','-')}</b>\n"
            f"{e('🔗')} Kullanıcı: @{u.get('username','-')}\n"
            f"{e('🪙')} ID: <code>{uid}</code>\n"
            f"{e('👑')} Admin: {'Evet' if is_admin(uid) else 'Hayır'}\n"
            f"{e('📦')} Bot sayısı: <b>{len(db['bots'])}</b>"
        )
        edit(chat_id, msg_id, txt, inline([[btn("Geri", "main", style="danger", icon="🔙")]]))
        return

    if data == "pip":
        STATE[uid] = {"action": "pip"}
        edit(chat_id, msg_id,
            f"{e('📥')} <b>Pip Yükle</b>\n\nPaket adını yaz (örn: requests)\n"
            f"{e('🔙')} İptal için /start",
            inline([[btn("Geri", "main", style="danger", icon="🔙")]]))
        return

    if data == "main":
        STATE.pop(uid, None)
        edit(chat_id, msg_id, main_menu_text(uid), main_menu_kb(uid))
        return

    if data == "adminpanel":
        if not is_admin(uid): return
        STATE.pop(uid, None)
        edit(chat_id, msg_id, admin_panel_text(), admin_panel_kb())
        return

    if data.startswith("bot:"):
        bid = data.split(":", 1)[1]
        show_bot(uid, chat_id, msg_id, bid)
        return

    if data.startswith("start:"):
        bid = int(data.split(":", 1)[1])
        ok, msg = start_bot(bid)
        show_bot(uid, chat_id, msg_id, bid, extra=msg)
        return

    if data.startswith("stop:"):
        bid = int(data.split(":", 1)[1])
        ok, msg = stop_bot(bid)
        show_bot(uid, chat_id, msg_id, bid, extra=msg)
        return

    if data.startswith("restart:"):
        bid = int(data.split(":", 1)[1])
        stop_bot(bid)
        time.sleep(1)
        start_bot(bid)
        show_bot(uid, chat_id, msg_id, bid, extra="Yeniden başlatıldı")
        return

    if data.startswith("logs:"):
        bid = data.split(":", 1)[1]
        logs = LOGS.get(int(bid), [])
        raw = "\n".join(logs[-50:]) if logs else "(log yok)"
        if len(raw) > 3500:
            raw = raw[-3500:]
        safe = html.escape(raw)
        edit(chat_id, msg_id, f"{e('📊')} <b>Loglar</b>\n<pre>{safe}</pre>",
             inline([[btn("Geri", f"bot:{bid}", style="danger", icon="🔙")]]))
        return

    if data.startswith("pipbot:"):
        bid = data.split(":", 1)[1]
        STATE[uid] = {"action": "pipbot", "bid": bid}
        edit(chat_id, msg_id,
            f"{e('📥')} Bu bot için paket adı yaz:",
            inline([[btn("Geri", f"bot:{bid}", style="danger", icon="🔙")]]))
        return

    if data.startswith("chg_token:"):
        bid = data.split(":", 1)[1]
        STATE[uid] = {"action": "chg_token", "bid": bid}
        edit(chat_id, msg_id,
            f"{e('🔑')} Yeni token gir (örn: 123:ABC):",
            inline([[btn("Geri", f"bot:{bid}", style="danger", icon="🔙")]]))
        return

    if data.startswith("chg_file:"):
        bid = data.split(":", 1)[1]
        STATE[uid] = {"action": "chg_file", "bid": bid}
        edit(chat_id, msg_id,
            f"{e('📁')} Yeni .py dosyası gönder (bu botun klasörüne yazılacak):",
            inline([[btn("Geri", f"bot:{bid}", style="danger", icon="🔙")]]))
        return

    if data.startswith("del:"):
        bid = data.split(":", 1)[1]
        db = load_db()
        if bid in db["bots"]:
            stop_bot(int(bid))
            shutil.rmtree(bot_dir(bid), ignore_errors=True)
            del db["bots"][bid]
            save_db(db)
        edit(chat_id, msg_id, f"{e('🗑')} Bot silindi.",
             inline([[btn("Geri", "mybots", style="danger", icon="🔙")]]))
        return

    if data == "allow":
        if not is_admin(uid): return
        STATE[uid] = {"action": "allow"}
        edit(chat_id, msg_id,
            f"{e('✅')} <b>Kullanıcıya giriş izni ver</b>\n\n"
            f"{e('👤')} Kullanıcı ID veya @kullanıcıadı yaz:",
            inline([[btn("Geri", "adminpanel", style="danger", icon="🔙")]]))
        return
    if data == "revoke":
        if not is_admin(uid): return
        STATE[uid] = {"action": "revoke"}
        edit(chat_id, msg_id,
            f"{e('🚫')} <b>Kullanıcıdan giriş izni al</b>\n\n"
            f"{e('👤')} Kullanıcı ID veya @kullanıcıadı yaz:",
            inline([[btn("Geri", "adminpanel", style="danger", icon="🔙")]]))
        return
    if data == "mkadmin":
        if not is_admin(uid): return
        STATE[uid] = {"action": "mkadmin"}
        edit(chat_id, msg_id,
            f"{e('👑')} <b>Admin yap</b>\n\n"
            f"{e('👤')} Kullanıcı ID veya @kullanıcıadı yaz:",
            inline([[btn("Geri", "adminpanel", style="danger", icon="🔙")]]))
        return
    if data == "rmadmin":
        if not is_admin(uid): return
        STATE[uid] = {"action": "rmadmin"}
        edit(chat_id, msg_id,
            f"{e('➖')} <b>Admin çıkar</b>\n\n"
            f"{e('👤')} Kullanıcı ID veya @kullanıcıadı yaz:",
            inline([[btn("Geri", "adminpanel", style="danger", icon="🔙")]]))
        return
    if data == "duyuru":
        if not is_admin(uid): return
        STATE[uid] = {"action": "duyuru"}
        edit(chat_id, msg_id,
            f"{e('📢')} <b>Duyuru yap</b>\n\nDuyuru metnini yaz:",
            inline([[btn("Geri", "adminpanel", style="danger", icon="🔙")]]))
        return

def show_bot(uid, chat_id, msg_id, bid, extra=None):
    db = load_db()
    info = db["bots"].get(str(bid))
    if not info:
        edit(chat_id, msg_id, "Bot yok",
             inline([[btn("Geri", "mybots", style="danger", icon="🔙")]]))
        return
    running = is_running(int(bid))
    status = f"{e('🟢')} Çalışıyor" if running else f"{e('🔴')} Duruyor"
    tok = info.get("token", "") or ""
    tok_disp = (tok[:20] + "...") if len(tok) > 20 else (tok or "-")
    name = info.get("name", f"Bot-{bid}")
    txt = (
        f"{e('🤖')} <b>{html.escape(name)}</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"{e('👤')} Bot: @{info.get('bot_username','-')}\n"
        f"{e('👑')} Admin ID: <code>{info.get('admin_id','-')}</code>\n"
        f"{e('🔑')} Token: <code>{html.escape(tok_disp)}</code>\n"
        f"{e('📊')} Durum: {status}\n"
        f"{e('📁')} Klasör: <code>bots/{bid}</code>"
    )
    if extra:
        txt += f"\n\n{html.escape(extra)}"

    if running:
        rows = [
            [btn("Durdur", f"stop:{bid}", style="danger", icon="🚫")],
            [btn("Yeniden Başlat", f"restart:{bid}", icon="🔄")],
            [btn("Loglar", f"logs:{bid}", icon="📊"), btn("Pip Yükle", f"pipbot:{bid}", icon="📥")],
            [btn("Token Değiştir", f"chg_token:{bid}", icon="🔑"), btn("Dosya Değiştir", f"chg_file:{bid}", icon="📁")],
            [btn("Sil", f"del:{bid}", style="danger", icon="🗑")],
        ]
    else:
        rows = [
            [btn("Başlat", f"start:{bid}", style="success", icon="🚀")],
            [btn("Loglar", f"logs:{bid}", icon="📊"), btn("Pip Yükle", f"pipbot:{bid}", icon="📥")],
            [btn("Token Değiştir", f"chg_token:{bid}", icon="🔑"), btn("Dosya Değiştir", f"chg_file:{bid}", icon="📁")],
            [btn("Sil", f"del:{bid}", style="danger", icon="🗑")],
        ]
    rows.append([btn("Geri", "mybots", style="danger", icon="🔙")])
    edit(chat_id, msg_id, txt, inline(rows))

def handle_state(uid, chat_id, text, msg, state):
    action = state["action"]

    if action == "upload":
        if text.startswith("http"):
            STATE.pop(uid, None)
            threading.Thread(target=upload_from_url, args=(uid, chat_id, text), daemon=True).start()
            return
        if "document" in msg:
            doc = msg["document"]
            fname = doc.get("file_name", "")
            if fname.endswith(".py") or fname.endswith(".zip"):
                STATE.pop(uid, None)
                threading.Thread(target=upload_file, args=(uid, chat_id, doc["file_id"], fname), daemon=True).start()
                return
        send(chat_id, f"{e('❗️')} Lütfen .py, .zip veya GitHub URL gönder.")
        return

    if action == "pip":
        STATE.pop(uid, None)
        threading.Thread(target=run_pip, args=(uid, chat_id, text, None), daemon=True).start()
        return

    if action == "pipbot":
        bid = state["bid"]
        STATE.pop(uid, None)
        threading.Thread(target=run_pip, args=(uid, chat_id, text, bid), daemon=True).start()
        return

    if action == "chg_token":
        bid = state["bid"]
        STATE.pop(uid, None)
        db = load_db()
        info = db["bots"].get(bid)
        if not info:
            send(chat_id, "Bot yok"); return
        folder = bot_dir(bid)
        entry = find_entry(folder)
        if not entry:
            send(chat_id, "Dosya yok"); return
        try:
            with open(entry, "r", encoding="utf-8", errors="ignore") as f:
                src = f.read()
            new_src = re.sub(r'BOT_TOKEN\s*=\s*[\'"][^\'"]*[\'"]', f'BOT_TOKEN = "{text.strip()}"', src)
            with open(entry, "w", encoding="utf-8") as f:
                f.write(new_src)
            info["token"] = text.strip()
            # token'dan ismi güncelle
            new_name = get_bot_display_name(text.strip(), info.get("name"))
            info["name"] = new_name
            save_db(db)
            send(chat_id, f"{e('✅')} Token güncellendi.\nYeni isim: <b>{html.escape(new_name)}</b>",
                 inline([[btn("Geri", f"bot:{bid}", style="danger", icon="🔙")]]))
        except Exception as ex:
            send(chat_id, f"{e('❌')} Hata: {html.escape(str(ex))}")
        return

    if action == "chg_file":
        bid = state["bid"]
        if "document" not in msg:
            send(chat_id, f"{e('❗️')} Dosya gönder."); return
        doc = msg["document"]
        data = get_file(doc["file_id"])
        if not data:
            send(chat_id, f"{e('❌')} Dosya alınamadı"); STATE.pop(uid, None); return
        folder = bot_dir(bid)
        fname = doc.get("file_name", "main.py")
        with open(os.path.join(folder, fname), "wb") as f:
            f.write(data)
        if fname != "main.py" and not os.path.exists(os.path.join(folder, "main.py")):
            shutil.copy(os.path.join(folder, fname), os.path.join(folder, "main.py"))
        STATE.pop(uid, None)
        send(chat_id, f"{e('✅')} Dosya güncellendi. Botu yeniden başlat.",
             inline([[btn("Geri", f"bot:{bid}", style="danger", icon="🔙")]]))
        return

    if action in ("allow", "revoke", "mkadmin", "rmadmin"):
        if not is_admin(uid): return
        STATE.pop(uid, None)
        db = load_db()
        tid = resolve_user(db, text)
        if not tid:
            raw = text.strip().lstrip("@")
            if raw.isdigit():
                tid = int(raw)
            else:
                send(chat_id,
                    f"{e('❌')} Kullanıcı bulunamadı.\n"
                    f"Kullanıcının önce /start yazması gerek veya ID'sini direkt yaz.",
                    inline([[btn("Geri", "adminpanel", style="danger", icon="🔙")]]))
                return
        if action == "allow":
            db.setdefault("allowed", {})[str(tid)] = True
            msg_txt = f"{e('✅')} Kullanıcıya giriş izni verildi."
        elif action == "revoke":
            db.get("allowed", {}).pop(str(tid), None)
            msg_txt = f"{e('🚫')} Kullanıcıdan giriş izni alındı."
        elif action == "mkadmin":
            if tid not in db["admins"]:
                db["admins"].append(tid)
            db.setdefault("allowed", {})[str(tid)] = True
            msg_txt = f"{e('👑')} Admin yapıldı."
        else:
            if tid in db["admins"]:
                db["admins"].remove(tid)
                msg_txt = f"{e('➖')} Admin çıkarıldı."
            else:
                msg_txt = f"{e('❌')} Bu kullanıcı zaten admin değil."
        save_db(db)
        send(chat_id, f"{msg_txt}\n\n{e('🪙')} ID: <code>{tid}</code>",
             inline([[btn("Geri", "adminpanel", style="danger", icon="🔙")]]))
        return

    if action == "duyuru":
        if not is_admin(uid): return
        STATE.pop(uid, None)
        db = load_db()
        count = 0
        for u in db["users"].keys():
            try:
                send(int(u), f"{e('📢')} <b>DUYURU</b>\n\n{text}")
                count += 1
                time.sleep(0.05)
            except: pass
        send(chat_id, f"{e('✅')} Duyuru gönderildi: {count} kişi",
             inline([[btn("Geri", "adminpanel", style="danger", icon="🔙")]]))
        return

def upload_file(uid, chat_id, file_id, fname):
    msg = send(chat_id, f"{e('📥')} Dosya indiriliyor...")
    if not msg.get("ok"): return
    mid = msg["result"]["message_id"]
    data = get_file(file_id)
    if not data:
        edit(chat_id, mid, f"{e('❌')} İndirilemedi"); return
    bid = int(time.time())
    folder = bot_dir(bid)
    os.makedirs(folder, exist_ok=True)

    if fname.endswith(".zip"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                z.extractall(folder)
        except Exception as ex:
            edit(chat_id, mid, f"{e('❌')} Zip açılamadı: {html.escape(str(ex))}"); return
        entries = os.listdir(folder)
        if len(entries) == 1 and os.path.isdir(os.path.join(folder, entries[0])):
            inner = os.path.join(folder, entries[0])
            for x in os.listdir(inner):
                shutil.move(os.path.join(inner, x), os.path.join(folder, x))
            os.rmdir(inner)
    else:
        with open(os.path.join(folder, "main.py"), "wb") as f:
            f.write(data)

    finalize_upload(uid, chat_id, mid, bid, fname)

def upload_from_url(uid, chat_id, url):
    msg = send(chat_id, f"{e('📥')} GitHub'dan indiriliyor...")
    if not msg.get("ok"): return
    mid = msg["result"]["message_id"]
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            data = r.read()
    except Exception as ex:
        edit(chat_id, mid, f"{e('❌')} İndirilemedi: {html.escape(str(ex))}"); return
    bid = int(time.time())
    folder = bot_dir(bid)
    os.makedirs(folder, exist_ok=True)
    if url.endswith(".zip") or data[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                z.extractall(folder)
            entries = os.listdir(folder)
            if len(entries) == 1 and os.path.isdir(os.path.join(folder, entries[0])):
                inner = os.path.join(folder, entries[0])
                for x in os.listdir(inner):
                    shutil.move(os.path.join(inner, x), os.path.join(folder, x))
                os.rmdir(inner)
        except Exception as ex:
            edit(chat_id, mid, f"{e('❌')} Zip açılamadı: {html.escape(str(ex))}"); return
    else:
        with open(os.path.join(folder, "main.py"), "wb") as f:
            f.write(data)
    finalize_upload(uid, chat_id, mid, bid, "github")

def finalize_upload(uid, chat_id, mid, bid, fname):
    db = load_db()
    folder = bot_dir(bid)
    token, admin_id, bot_name = parse_bot_meta(folder)
    # token'dan gerçek ismi çek
    name = get_bot_display_name(token, bot_name or f"Bot-{bid}")
    bot_username = ""
    if token:
        me = get_me_from_token(token)
        if me:
            bot_username = me.get("username", "")
            # isim: first_name + " - Hosting"
            fname_me = me.get("first_name") or me.get("username") or name
            name = fname_me

    db["bots"][str(bid)] = {
        "name": name,
        "token": token or "",
        "admin_id": admin_id or uid,
        "bot_username": bot_username,
        "running": False,
        "uploaded_by": uid,
        "created": datetime.now().isoformat(),
    }
    save_db(db)

    log_append(bid, "Yükleme tamamlandı")
    ok, m = start_bot(bid)

    edit(chat_id, mid,
        f"{e('✅')} <b>Bot Yüklendi</b>\n\n"
        f"{e('🤖')} İsim: <b>{html.escape(name)}</b>\n"
        f"{e('🔗')} Kullanıcı: @{bot_username or '-'}\n"
        f"{e('👑')} Admin: <code>{admin_id or '-'}</code>\n"
        f"{e('🚀')} Otomatik başlatma: <b>{m}</b>\n\n"
        f"{e('📊')} Bot Kontrol Merkezi:\n"
        f"  • Çalışıyor mu: {'Evet' if is_running(bid) else 'Hayır'}\n"
        f"  • Çökme durumunda otomatik bildirim aktif.",
        inline([
            [btn("Loglar", f"logs:{bid}", icon="📊")],
            [btn("Botlarım", "mybots", icon="📦"), btn("Menü", "main", style="danger", icon="🔙")],
        ]))

def run_pip(uid, chat_id, pkg, bid):
    msg = send(chat_id, f"{e('📥')} Pip yükleniyor: <code>{html.escape(pkg)}</code>\n<pre>baslatiliyor...</pre>")
    if not msg.get("ok"): return
    mid = msg["result"]["message_id"]
    cwd = bot_dir(int(bid)) if bid else os.getcwd()
    lines = []
    last_update = 0
    try:
        proc = subprocess.Popen(
            [sys.executable, "-m", "pip", "install", pkg, "--upgrade"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, cwd=cwd
        )
        for line in proc.stdout:
            lines.append(line.rstrip())
            if len(lines) > 20:
                lines = lines[-20:]
            now = time.time()
            if now - last_update > 1.5:
                last_update = now
                raw = "\n".join(lines) or "..."
                safe = html.escape(raw)
                try:
                    edit(chat_id, mid,
                        f"{e('📥')} Pip yükleniyor: <code>{html.escape(pkg)}</code>\n<pre>{safe}</pre>")
                except Exception:
                    pass
        proc.wait()
        ok = proc.returncode == 0
        raw = "\n".join(lines[-15:]) or "(çıktı yok)"
        safe = html.escape(raw)
        back = "main" if not bid else f"bot:{bid}"
        edit(chat_id, mid,
            f"{e('✅') if ok else e('❌')} <b>Pip {'tamamlandı' if ok else 'hatalı'}</b>\n<pre>{safe}</pre>",
            inline([[btn("Geri", back, style="danger", icon="🔙")]]))
    except Exception as ex:
        try:
            edit(chat_id, mid, f"{e('❌')} Hata: {html.escape(str(ex))}")
        except: pass

# ================= POLLING =================
def poll():
    offset = 0
    while True:
        try:
            r = tg("getUpdates", offset=offset, timeout=30)
            if not r.get("ok"):
                time.sleep(3); continue
            for u in r["result"]:
                offset = u["update_id"] + 1
                try:
                    threading.Thread(target=handle_update, args=(u,), daemon=True).start()
                except Exception as ex:
                    print("handle error", ex)
        except Exception as ex:
            print("poll err", ex); time.sleep(3)

# ================= MAIN =================
if __name__ == "__main__":
    print("Hosting Bot baslatiliyor...")
    keep_alive()
    db = load_db()
    for bid, info in list(db["bots"].items()):
        if info.get("running"):
            start_bot(int(bid))
    poll()
