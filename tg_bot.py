"""Telegram bot for PANZX.

Users link their Telegram chat to their web account (/login), then can check
balance, redeem coupons and push glory. A push uses the same web API as the
website, so the credits are taken from the web account straight away.
Admin commands work only in a chat linked to an admin web account: every call
goes through the web API with that account's own session, which enforces it.
"""
import asyncio
import html
import json
import os
import time
from typing import Callable, Optional

import aiohttp

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "telegram.json")
PUSH_COST = 4
e = html.escape

START_TEXT = """⚡ <b>PANZX Glory Bot</b> ⚡

🚀 <b>Push:</b> /push GUILD_ID [REGION]
💰 <b>Kos:</b> {cost} kredit setiap push ({cost} bot)
🎟 <b>Redeem:</b> /redeem KOD
📊 <b>Status:</b> bot dan glory live
🔗 <b>Akaun web:</b> {acct}

Terima kasih kerana menjadi sebahagian daripada PANZX! 🚀"""

NOT_LINKED = """⚡ <b>PANZX Glory Bot</b> ⚡

Sambungkan akaun web dahulu:
/login USERNAME PASSWORD
Belum ada akaun? /daftar USERNAME PASSWORD (baki mula 0)

Mesej password akan dipadam automatik."""

USER_COMMANDS = [("start", "Menu utama"), ("login", "Sambung akaun web"), ("daftar", "Daftar akaun web"),
                 ("saldo", "Semak baki"), ("push", "Push glory"), ("redeem", "Tebus kod kupon"),
                 ("status", "Status akaun"), ("help", "Bantuan"), ("logout", "Putuskan akaun")]
ADMIN_COMMANDS = USER_COMMANDS[:-1] + [
    ("admin", "Panel admin"), ("pushes", "Push berjalan"), ("logs", "Log console / logs on|off"),
    ("addcredit", "Tambah kredit TG_ID JUMLAH"), ("users", "Senarai user"), ("newuser", "Buat user"),
    ("resetpw", "Reset password user"), ("setcredits", "Set kredit user"), ("deluser", "Padam user"),
    ("coupons", "Senarai kupon"), ("coupon", "Buat kupon"), ("delcoupon", "Padam kupon"),
    ("clearused", "Buang kupon terpakai"), ("notices", "Senarai notis"), ("notice", "Hantar notis"),
    ("delnotice", "Padam notis"), ("pauseall", "Pause semua bot"), ("resumeall", "Resume semua bot"),
    ("restartall", "Restart semua squad"), ("syncguilds", "Sync semua guild"), ("clearlogs", "Kosongkan log"),
    ("squadpause", "Pause/run squad GID"), ("squadrestart", "Restart squad GID"),
    ("squaddelete", "Padam squad GID"), ("tune", "Setting engine"), ("history", "History push"),
    ("settings", "Setting engine semasa"), ("logout", "Putuskan akaun")]

ADMIN_HELP = """<b>Command admin</b>
/admin - panel &amp; ringkasan
/pushes - push berjalan
/logs [n] - log console
/logs on|off - log live
/addcredit TG_ID_ATAU_USERNAME JUMLAH - tambah kredit
/users /newuser u p [kredit] /resetpw u p /setcredits u n /deluser u
/coupons /coupon kredit [qty] /delcoupon kod /clearused
/notices /notice tajuk | mesej /delnotice id
/pauseall /resumeall /restartall /syncguilds /clearlogs
/squadpause|squadrestart|squaddelete GID
/tune max_parallel [idle_timeout]
/logout - putuskan akaun"""


def load_config() -> dict:
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = {}
    d.setdefault("enabled", False)
    d.setdefault("token", "")
    d.setdefault("links", {})
    return d


def save_config(d: dict):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2)


def effective_token(cfg: Optional[dict] = None) -> str:
    return (os.environ.get("TELEGRAM_BOT_TOKEN") or (cfg or load_config()).get("token") or "").strip()


def kb(rows):
    return {"inline_keyboard": [[{"text": t, "callback_data": c} for t, c in r] for r in rows]}


USER_KB = kb([[("💰 Saldo", "saldo"), ("🎟 Redeem Kod", "redeem")],
              [("🚀 Push Glory", "push"), ("📊 Status", "status")],
              [("🔌 Putuskan Akaun", "putus"), ("❓ Bantuan", "help")]])
ADMIN_KB = kb([[("📥 Push berjalan", "pushes"), ("📜 Log 30", "logs30")],
               [("🟢 Log live ON", "liveon"), ("🔴 Log live OFF", "liveoff")],
               [("📊 Ringkasan", "admin"), ("🚪 Logout", "putus")]])


class TelegramBot:
    def __init__(self, base_url: str, session_for: Callable[[str], str], log=print):
        self.base = base_url.rstrip("/")
        self.session_for = session_for
        self.log = log
        self.task: Optional[asyncio.Task] = None
        self.live_task: Optional[asyncio.Task] = None
        self.live_chats: set = set()
        self.username = ""
        self.error = ""
        self._stop = False
        self._fails: dict = {}
        self.link_codes: dict = {}  # one-time code -> expiry, links a chat to the admin account
        self.admin_username = "admin"

    def make_link_code(self) -> str:
        now = time.time()
        self.link_codes = {k: v for k, v in self.link_codes.items() if v > now}
        code = os.urandom(6).hex()
        self.link_codes[code] = now + 600
        return code

    async def _set_menu(self, sess, token, chat, admin: bool):
        cmds = ADMIN_COMMANDS if admin else USER_COMMANDS
        try:
            await self._tg(sess, token, "setMyCommands", scope={"type": "chat", "chat_id": chat},
                           commands=[{"command": c, "description": d} for c, d in cmds])
        except Exception:
            pass

    @property
    def running(self) -> bool:
        return bool(self.task and not self.task.done())

    def start(self):
        if self.running:
            return
        self._stop = False
        self.error = ""
        self.task = asyncio.create_task(self._run())

    async def stop(self):
        self._stop = True
        for t in (self.task, self.live_task):
            if t:
                t.cancel()
                try:
                    await t
                except BaseException:
                    pass
        self.task = self.live_task = None
        self.live_chats.clear()

    # ---- Telegram API ----
    async def _tg(self, sess, token, method, **params):
        async with sess.post(f"https://api.telegram.org/bot{token}/{method}", json=params,
                             timeout=aiohttp.ClientTimeout(total=70)) as r:
            return await r.json()

    async def _run(self):
        token = effective_token()
        if not token:
            self.error = "No token"
            return
        async with aiohttp.ClientSession() as sess:
            me = await self._tg(sess, token, "getMe")
            if not me.get("ok"):
                self.error = "Token tidak sah"
                self.log(f"[TG] getMe failed: {me.get('description')}")
                return
            self.username = me["result"].get("username", "")
            self.log(f"[TG] bot @{self.username} online")
            try:
                await self._tg(sess, token, "setMyCommands", commands=[
                    {"command": c, "description": d} for c, d in USER_COMMANDS])
                for cid, uname in load_config()["links"].items():
                    me = await self._me(sess, uname)
                    if me and me.get("is_admin"):
                        await self._set_menu(sess, token, int(cid), True)
            except Exception:
                pass
            self.live_task = asyncio.create_task(self._live_loop(sess, token))
            offset = 0
            while not self._stop:
                try:
                    res = await self._tg(sess, token, "getUpdates", offset=offset, timeout=50,
                                         allowed_updates=["message", "callback_query"])
                    if not res.get("ok"):
                        self.error = str(res.get("description"))
                        await asyncio.sleep(5)
                        continue
                    self.error = ""
                    for u in res.get("result", []):
                        offset = u["update_id"] + 1
                        if u.get("callback_query"):
                            asyncio.create_task(self._on_callback(sess, token, u["callback_query"]))
                        elif (u.get("message") or {}).get("text"):
                            asyncio.create_task(self._on_message(sess, token, u["message"]))
                except asyncio.CancelledError:
                    raise
                except Exception as ex:
                    self.error = str(ex)[:120]
                    await asyncio.sleep(5)

    # ---- local web API (as the linked user) ----
    async def api(self, sess, username, path, body=None):
        try:
            async with sess.request("POST" if body is not None else "GET", self.base + path, json=body,
                                    cookies={"session": self.session_for(username)}) as r:
                return await r.json()
        except Exception as ex:
            return {"ok": False, "error": str(ex)}

    async def _public_api(self, sess, path, body):
        try:
            async with sess.post(self.base + path, json=body) as r:
                return await r.json()
        except Exception as ex:
            return {"ok": False, "error": str(ex)}

    async def _me(self, sess, username):
        d = await self.api(sess, username, "/api/auth/me")
        return d if d.get("ok") else None

    # ---- live log pump ----
    async def _live_loop(self, sess, token):
        last = None
        while not self._stop:
            await asyncio.sleep(4)
            if not self.live_chats:
                last = None
                continue
            cfg = load_config()
            admin = None
            for cid in list(self.live_chats):
                u = cfg["links"].get(str(cid))
                if u:
                    admin = u
                    break
            if not admin:
                continue
            d = await self.api(sess, admin, "/api/admin/logs")
            logs = d.get("logs") or []
            sigs = [f"{x.get('time')}|{x.get('message')}" for x in logs]
            if last is None:
                last = sigs[-1] if sigs else ""
                continue
            new = sigs[sigs.index(last) + 1:] if last in sigs else sigs[-10:]
            if sigs:
                last = sigs[-1]
            if new:
                text = "<pre>" + e("\n".join(new[-15:])) + "</pre>"
                for cid in list(self.live_chats):
                    try:
                        await self._tg(sess, token, "sendMessage", chat_id=cid, text=text[:3900], parse_mode="HTML")
                    except Exception:
                        pass

    # ---- update handlers ----
    async def _send(self, sess, token, chat, text, markup=None):
        for i in range(0, max(len(text), 1), 3900):
            p = {"chat_id": chat, "text": text[i:i + 3900], "parse_mode": "HTML",
                 "disable_web_page_preview": True}
            if markup and i + 3900 >= len(text):
                p["reply_markup"] = markup
            await self._tg(sess, token, "sendMessage", **p)

    async def _on_callback(self, sess, token, cq):
        chat = cq["message"]["chat"]["id"]
        try:
            await self._tg(sess, token, "answerCallbackQuery", callback_query_id=cq["id"])
        except Exception:
            pass
        m = {"saldo": "/saldo", "status": "/status", "help": "/help", "putus": "/logout", "admin": "/admin",
             "pushes": "/pushes", "logs30": "/logs 30", "liveon": "/logs on", "liveoff": "/logs off"}
        c = cq.get("data")
        if c == "redeem":
            return await self._send(sess, token, chat, "Hantar: <code>/redeem KOD</code>")
        if c == "push":
            return await self._send(sess, token, chat,
                                    f"Hantar: <code>/push GUILD_ID [REGION]</code>\nKos {PUSH_COST} kredit.")
        if c in m:
            await self._dispatch(sess, token, chat, m[c], delete_id=None)

    async def _on_message(self, sess, token, msg):
        text = msg["text"].strip()
        if text.startswith("/"):
            await self._dispatch(sess, token, msg["chat"]["id"], text, delete_id=msg.get("message_id"))

    async def _dispatch(self, sess, token, chat, text, delete_id):
        head, _, rest = text.partition(" ")
        cmd = head[1:].split("@")[0].lower()
        a = rest.strip()
        parts = a.split()
        say = lambda t, m=None: self._send(sess, token, chat, t, m)
        cfg = load_config()
        user = cfg["links"].get(str(chat))

        async def wipe():
            if delete_id:
                try:
                    await self._tg(sess, token, "deleteMessage", chat_id=chat, message_id=delete_id)
                except Exception:
                    pass

        if cmd in ("login", "daftar"):
            await wipe()
            if len(parts) < 2:
                return await say(f"Guna: <code>/{cmd} USERNAME PASSWORD</code>")
            if self._fails.get(chat, (0, 0))[0] >= 5 and time.time() - self._fails[chat][1] < 300:
                return await say("Terlalu banyak cubaan. Cuba lagi 5 minit.")
            if cmd == "daftar":
                d = await self._public_api(sess, "/api/auth/register", {"username": parts[0], "password": parts[1]})
                if not d.get("ok"):
                    return await say(f"Gagal: {e(str(d.get('error')))}")
            d = await self._public_api(sess, "/api/auth/login", {"username": parts[0], "password": parts[1]})
            if not d.get("ok"):
                n = self._fails.get(chat, (0, 0))[0] + 1
                self._fails[chat] = (n, time.time())
                return await say("Username atau password salah.")
            self._fails.pop(chat, None)
            uname = parts[0].strip().lower()
            cfg["links"] = {k: v for k, v in cfg["links"].items() if k != str(chat)}
            cfg["links"][str(chat)] = uname
            save_config(cfg)
            await self._set_menu(sess, token, chat, bool(d.get("is_admin")))
            if d.get("is_admin"):
                await say(f"Login admin berjaya (@{e(uname)}). Taip /admin.", ADMIN_KB)
            else:
                await say(START_TEXT.format(cost=PUSH_COST, acct="@" + e(uname)), USER_KB)
            return
        if cmd == "start" and a.startswith("link_"):
            code = a[5:]
            if self.link_codes.pop(code, 0) > time.time():
                cfg["links"][str(chat)] = self.admin_username
                save_config(cfg)
                await self._set_menu(sess, token, chat, True)
                return await say(f"✅ Chat ini dipautkan ke akaun admin (@{e(self.admin_username)}).\n"
                                 "Semua command admin kini ada di menu. Taip /admin.", ADMIN_KB)
            return await say("Kod pautan tamat tempoh atau tidak sah. Jana semula di panel admin.")
        if cmd in ("start", "help", "bantuan") and not user:
            return await say(NOT_LINKED)
        if not user:
            return await say(NOT_LINKED)
        me = await self._me(sess, user)
        if not me:
            return await say("Akaun web tidak ditemui. /login semula.")
        is_admin = bool(me.get("is_admin"))
        credits = me.get("credits", 0)

        if cmd == "start":
            return await say(START_TEXT.format(cost=PUSH_COST, acct="@" + e(user)), ADMIN_KB if is_admin else USER_KB)
        if cmd in ("help", "bantuan"):
            return await say(START_TEXT.format(cost=PUSH_COST, acct="@" + e(user)) + ("\n\n" + ADMIN_HELP if is_admin else ""),
                             USER_KB)
        if cmd in ("logout", "putus"):
            cfg["links"].pop(str(chat), None)
            save_config(cfg)
            self.live_chats.discard(chat)
            await self._set_menu(sess, token, chat, False)
            return await say("Akaun diputuskan. /login untuk sambung semula.")
        if cmd == "saldo":
            return await say(f"💰 Baki @{e(user)}: <b>{credits}</b> kredit")
        if cmd == "redeem":
            if not parts:
                return await say("Guna: <code>/redeem KOD</code>")
            d = await self.api(sess, user, "/api/user/redeem", {"code": parts[0]})
            if not d.get("ok"):
                return await say(f"Gagal: {e(str(d.get('error')))}")
            return await say(f"✅ +{d.get('credits_added')} kredit. Baki: <b>{d.get('new_balance')}</b>")
        if cmd == "push":
            if not parts:
                return await say(f"Guna: <code>/push GUILD_ID [REGION]</code>\nKos {PUSH_COST} kredit. Baki anda: {credits}")
            region = (parts[1] if len(parts) > 1 else "BD").upper()
            d = await self.api(sess, user, "/api/user/start_guild",
                               {"clan_id": parts[0], "region": region, "count": PUSH_COST})
            if not d.get("ok"):
                return await say(f"❌ {e(str(d.get('error')))}")
            return await say(f"🚀 Push dimulakan untuk guild <code>{e(parts[0])}</code> [{e(region)}]\n"
                             f"💰 Ditolak {PUSH_COST} kredit. Baki web: <b>{d.get('credits_left')}</b>")
        if cmd == "status":
            h = await self.api(sess, user, "/api/user/history")
            rows = (h.get("history") or [])[:8]
            lines = [f"📊 <b>@{e(user)}</b> - baki {credits} kredit"]
            for g in rows:
                lines.append(f"• {e(str(g.get('clan_id') or g.get('guild_id')))} [{e(str(g.get('region', 'BD')))}] "
                             f"bot hidup: {g.get('current_bots', 0)}/{g.get('count')}")
            if not rows:
                lines.append("Belum ada push.")
            return await say("\n".join(lines))

        # ---------- admin only ----------
        if not is_admin:
            return await say("Command ini untuk admin sahaja. Guna /help.")
        try:
            out = await self._admin_cmd(sess, user, chat, cmd, a, parts)
        except Exception as ex:
            out = f"Error: {e(str(ex))}"
        if out is None:
            return await say("Command tidak dikenali. /help")
        await say(out, ADMIN_KB if cmd == "admin" else None)

    @staticmethod
    def _res(d, ok):
        return ok if d.get("ok") else f"Gagal: {e(str(d.get('error') or d))}"

    async def _admin_cmd(self, sess, user, chat, cmd, a, parts):
        api = lambda p, b=None: self.api(sess, user, p, b)
        if cmd == "admin":
            st, cp, sq = await asyncio.gather(api("/api/admin/stats"), api("/api/admin/coupons"), api("/api/admin/squads"))
            if not st.get("ok"):
                return self._res(st, "")
            cps = cp.get("coupons") or []
            unused = [c for c in cps if not c.get("used_by")]
            off = max(0, st["total_bots"] - st["online_bots"])
            pushes = len(sq.get("teams") or [])
            return (f"🛠 <b>Panel admin PANZX</b>\nUser: {st['total_users']}\n"
                    f"Total kredit user: {st['total_credits']}\n"
                    f"Kupon: {len(cps)} (belum dipakai {len(unused)}, sisa kredit {sum(int(c.get('credits', 0)) for c in unused)})\n"
                    f"Akun game: {st['total_bots']} (online {st['online_bots']}, offline {off})\n"
                    f"Total match: {st['total_matches']}\nTotal glory guild (live): {st['total_glory']}\n"
                    f"Push berjalan: {pushes}\n\n/pushes /logs [n] /logs on|off /addcredit TG_ID JUMLAH /logout\n"
                    f"Semua command: /help")
        if cmd == "pushes":
            d = await api("/api/admin/squads")
            t = d.get("teams") or []
            if not t:
                return "Tiada push berjalan."
            return "\n".join(f"#{e(str(x.get('group_id') or x.get('clan_id')))} [{e(str(x.get('region', 'BD')))}] "
                             f"{x.get('alive_bots', 0)}/{x.get('count', 4)} bot, {x.get('active_matches', 0)} match, "
                             f"glory {x.get('group_glory', 0)}" for x in t)
        if cmd == "logs":
            if parts and parts[0].lower() in ("on", "off"):
                if parts[0].lower() == "on":
                    self.live_chats.add(chat)
                    return "🟢 Log live ON"
                self.live_chats.discard(chat)
                return "🔴 Log live OFF"
            n = int(parts[0]) if parts and parts[0].isdigit() else 15
            d = await api("/api/admin/logs")
            L = (d.get("logs") or [])[-min(n, 40):]
            return "<pre>" + (e("\n".join(f"[{x.get('time', '')}] {x.get('message', '')}" for x in L)) or "kosong") + "</pre>"
        if cmd in ("addcredit", "addcredits") and len(parts) >= 2:
            who, amt = parts[0], int(parts[1])
            target = load_config()["links"].get(who) or who.lstrip("@").lower()
            d = await api("/api/admin/credits/add", {"username": target, "amount": amt})
            return self._res(d, f"✅ @{e(target)} baki baru: {d.get('new_balance')}")
        if cmd == "history":
            d = await api("/api/admin/history")
            return "\n".join(f"@{e(str(x['username']))} -> {e(str(x.get('guild_id')))} x{x.get('count')} [{e(str(x.get('region')))}]"
                             for x in (d.get("history") or [])[:15]) or "Tiada history."
        if cmd == "settings":
            d = await api("/api/admin/settings")
            d.pop("ok", None)
            return "<pre>" + e(json.dumps(d, indent=1)) + "</pre>"
        if cmd == "users":
            d = await api("/api/admin/users")
            return "\n".join(f"{e(x['username'])} - {x['credits']} kredit, {len(x.get('guilds', []))} guild"
                             for x in d.get("users") or []) or "Tiada user."
        if cmd == "newuser" and len(parts) >= 2:
            d = await api("/api/admin/user/action", {"username": parts[0], "action": "create_user", "password": parts[1],
                                                     "credits": int(parts[2]) if len(parts) > 2 else 0})
            return self._res(d, f"User {e(parts[0])} dibuat.")
        if cmd == "resetpw" and len(parts) >= 2:
            return self._res(await api("/api/admin/user/action", {"username": parts[0], "action": "reset_password",
                                                                  "password": parts[1]}), "Password dikemas kini.")
        if cmd == "setcredits" and len(parts) >= 2:
            d = await api("/api/admin/user/action", {"username": parts[0], "action": "set_credits", "credits": int(parts[1])})
            return self._res(d, f"Kredit baru: {d.get('new_balance')}")
        if cmd == "deluser" and parts:
            return self._res(await api("/api/admin/user/action", {"username": parts[0], "action": "delete_user"}), "User dipadam.")
        if cmd == "coupons":
            d = await api("/api/admin/coupons")
            return "\n".join(f"<code>{e(x['code'])}</code> {x.get('credits')} kredit"
                             f"{' (guna: ' + e(str(x['used_by'])) + ')' if x.get('used_by') else ''}"
                             for x in (d.get("coupons") or [])[:40]) or "Tiada kupon."
        if cmd == "coupon" and parts:
            d = await api("/api/admin/coupon/create", {"credits": int(parts[0]), "count": int(parts[1]) if len(parts) > 1 else 1})
            return self._res(d, "\n".join(f"<code>{e(c)}</code>" for c in (d.get("codes") or [d.get("code")])))
        if cmd == "delcoupon" and parts:
            return self._res(await api("/api/admin/coupon/delete", {"code": parts[0]}), "Kupon dipadam.")
        if cmd == "clearused":
            d = await api("/api/admin/coupon/delete", {"mode": "used"})
            return self._res(d, f"{d.get('removed', 0)} kupon dibuang.")
        if cmd == "notices":
            d = await api("/api/admin/notices")
            return "\n".join(f"<code>{e(str(n.get('id')))}</code> {e(str(n.get('title')))}"
                             for n in d.get("notices") or []) or "Tiada notis."
        if cmd == "notice" and "|" in a:
            t, _, m = a.partition("|")
            return self._res(await api("/api/admin/notice/create", {"title": t.strip(), "message": m.strip()}), "Notis dihantar.")
        if cmd == "delnotice" and parts:
            return self._res(await api("/api/admin/notice/dismiss", {"id": parts[0]}), "Notis dipadam.")
        bulk = {"pauseall": "pause_all", "resumeall": "resume_all", "restartall": "restart_all",
                "syncguilds": "sync_guilds", "clearlogs": "clear_logs"}
        if cmd in bulk:
            return self._res(await api("/api/admin/bulk", {"action": bulk[cmd]}), f"{bulk[cmd]} selesai.")
        sq = {"squadpause": "toggle_pause", "squadrestart": "restart"}
        if cmd in sq and parts:
            return self._res(await api("/api/team/action", {"group_id": parts[0], "action": sq[cmd]}), "Selesai.")
        if cmd == "squaddelete" and parts:
            return self._res(await api("/api/team/delete", {"group_id": parts[0]}), "Squad dipadam.")
        if cmd == "tune" and parts:
            b = {"max_concurrent_matches": int(parts[0])}
            if len(parts) > 1:
                b["match_idle_timeout"] = float(parts[1])
            return self._res(await api("/api/admin/settings", b), "Setting dikemas kini.")
        if cmd in ("addcredit", "newuser", "resetpw", "setcredits", "deluser", "coupon", "delcoupon", "notice",
                   "delnotice", "squadpause", "squadrestart", "squaddelete", "tune"):
            return "Argumen kurang. Lihat /help"
        return None
