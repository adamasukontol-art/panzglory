"""Telegram admin bot for PANZX. Long-polls the Bot API and drives the local
admin HTTP API, so every command does exactly what the admin page does."""
import asyncio
import html
import json
import os
import time
from typing import Optional

import aiohttp

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "telegram.json")

HELP = """<b>PANZX Admin Bot</b>
/login &lt;password&gt; - sahkan chat ini sebagai admin
/logout - buang akses chat ini

<b>Status</b>
/ping /stats /squads /logs [n] /history /settings

<b>Users</b>
/users
/newuser &lt;user&gt; &lt;pass&gt; [credits]
/resetpw &lt;user&gt; &lt;pass&gt;
/setcredits &lt;user&gt; &lt;n&gt;
/addcredits &lt;user&gt; &lt;n&gt;
/deluser &lt;user&gt;

<b>Kupon</b>
/coupons
/coupon &lt;credits&gt; [qty]
/delcoupon &lt;code&gt;
/clearused

<b>Notis</b>
/notices
/notice &lt;title&gt; | &lt;message&gt;
/delnotice &lt;id&gt;

<b>Bot &amp; Squad</b>
/pauseall /resumeall /restartall /syncguilds /clearlogs
/squadpause &lt;gid&gt; /squadrestart &lt;gid&gt; /squaddelete &lt;gid&gt;
/tune &lt;max_parallel&gt; [idle_timeout]"""


def load_config() -> dict:
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = {}
    d.setdefault("enabled", False)
    d.setdefault("token", "")
    d.setdefault("chats", [])
    return d


def save_config(d: dict):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2)


def effective_token(cfg: Optional[dict] = None) -> str:
    return (os.environ.get("TELEGRAM_BOT_TOKEN") or (cfg or load_config()).get("token") or "").strip()


e = html.escape


class TelegramBot:
    def __init__(self, base_url: str, admin_cookie: str, admin_user: str, admin_password: str, log=print):
        self.base = base_url.rstrip("/")
        self.cookie = admin_cookie
        self.admin_user = admin_user
        self.admin_password = admin_password
        self.log = log
        self.task: Optional[asyncio.Task] = None
        self.username = ""
        self.error = ""
        self._stop = False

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
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except BaseException:
                pass
        self.task = None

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
            await self._set_commands(sess, token)
            offset = 0
            while not self._stop:
                try:
                    res = await self._tg(sess, token, "getUpdates", offset=offset, timeout=50,
                                         allowed_updates=["message"])
                    if not res.get("ok"):
                        self.error = str(res.get("description"))
                        await asyncio.sleep(5)
                        continue
                    self.error = ""
                    for u in res.get("result", []):
                        offset = u["update_id"] + 1
                        msg = u.get("message") or {}
                        if msg.get("text"):
                            asyncio.create_task(self._handle(sess, token, msg))
                except asyncio.CancelledError:
                    raise
                except Exception as ex:
                    self.error = str(ex)[:120]
                    await asyncio.sleep(5)

    async def _set_commands(self, sess, token):
        cmds = [("help", "Senarai command"), ("login", "Login admin"), ("stats", "Statistik"),
                ("squads", "Senarai squad"), ("users", "Senarai user"), ("coupons", "Senarai kupon"),
                ("coupon", "Buat kupon"), ("addcredits", "Tambah credit"), ("notice", "Hantar notis"),
                ("pauseall", "Pause semua bot"), ("resumeall", "Resume semua bot"),
                ("restartall", "Restart semua squad"), ("logs", "Log terkini")]
        try:
            await self._tg(sess, token, "setMyCommands",
                           commands=[{"command": c, "description": d} for c, d in cmds])
        except Exception:
            pass

    # ---- local admin API ----
    async def api(self, sess, path, body=None):
        try:
            async with sess.request("POST" if body is not None else "GET", self.base + path,
                                    json=body, cookies={"session": self.cookie}) as r:
                return await r.json()
        except Exception as ex:
            return {"ok": False, "error": str(ex)}

    # ---- command handling ----
    async def _handle(self, sess, token, msg):
        chat = msg["chat"]["id"]
        text = msg["text"].strip()
        if not text.startswith("/"):
            return
        head, _, rest = text.partition(" ")
        cmd = head[1:].split("@")[0].lower()
        args = rest.strip()

        async def say(t):
            for i in range(0, len(t), 3900):
                await self._tg(sess, token, "sendMessage", chat_id=chat, text=t[i:i + 3900],
                               parse_mode="HTML", disable_web_page_preview=True)

        cfg = load_config()
        if cmd in ("start", "help"):
            return await say(HELP)
        if cmd == "login":
            if args == self.admin_password:
                if chat not in cfg["chats"]:
                    cfg["chats"].append(chat)
                    save_config(cfg)
                try:  # remove the password from chat history
                    await self._tg(sess, token, "deleteMessage", chat_id=chat, message_id=msg["message_id"])
                except Exception:
                    pass
                return await say("Login berjaya. Taip /help untuk semua command.")
            return await say("Password salah.")
        if chat not in cfg["chats"]:
            return await say("Belum login. Guna /login &lt;password&gt;")
        if cmd == "logout":
            cfg["chats"] = [c for c in cfg["chats"] if c != chat]
            save_config(cfg)
            return await say("Logout.")
        try:
            out = await self._run_cmd(sess, cmd, args)
        except Exception as ex:
            out = f"Error: {e(str(ex))}"
        await say(out if out is not None else "Command tidak dikenali. /help")

    @staticmethod
    def _res(d, ok_text):
        return ok_text if d.get("ok") else f"Gagal: {e(str(d.get('error') or d))}"

    async def _run_cmd(self, sess, cmd, a):
        api = lambda p, b=None: self.api(sess, p, b)
        parts = a.split()
        if cmd == "ping":
            d = await api("/api/ping")
            return f"pong - {e(str(d.get('app')))} {e(str(d.get('version')))}"
        if cmd == "stats":
            d = await api("/api/admin/stats")
            if not d.get("ok"):
                return self._res(d, "")
            return (f"<b>Stats</b>\nUsers: {d['total_users']}\nCredits: {d['total_credits']}\n"
                    f"Bots online: {d['online_bots']}/{d['total_bots']}\nLive matches: {d['active_matches']}\n"
                    f"Total matches: {d['total_matches']}\nGlory: {d['total_glory']}\n"
                    f"Coupons: {d['total_coupons']}")
        if cmd == "squads":
            d = await api("/api/admin/squads")
            t = d.get("teams") or []
            if not t:
                return "Tiada squad."
            return "\n".join(f"#{e(str(x.get('group_id') or x.get('clan_id')))} [{e(str(x.get('region','BD')))}] "
                             f"{x.get('alive_bots',0)}/{x.get('count',4)} bots, {x.get('active_matches',0)} match"
                             for x in t)
        if cmd == "logs":
            n = int(parts[0]) if parts and parts[0].isdigit() else 15
            d = await api("/api/admin/logs")
            L = (d.get("logs") or [])[-min(n, 40):]
            return "<pre>" + e("\n".join(f"[{x.get('time','')}] {x.get('message','')}" for x in L) or "kosong") + "</pre>"
        if cmd == "history":
            d = await api("/api/admin/history")
            h = (d.get("history") or [])[:15]
            return "\n".join(f"@{e(str(x['username']))} -> {e(str(x.get('guild_id')))} x{x.get('count')} [{e(str(x.get('region')))}]" for x in h) or "Tiada history."
        if cmd == "settings":
            d = await api("/api/admin/settings")
            d.pop("ok", None)
            return "<pre>" + e(json.dumps(d, indent=1)) + "</pre>"
        if cmd == "users":
            d = await api("/api/admin/users")
            u = d.get("users") or []
            return "\n".join(f"{e(x['username'])} - {x['credits']} cr, {len(x.get('guilds', []))} guild" for x in u) or "Tiada user."
        if cmd == "newuser" and len(parts) >= 2:
            d = await api("/api/admin/user/action", {"username": parts[0], "action": "create_user", "password": parts[1],
                                                     "credits": int(parts[2]) if len(parts) > 2 else 0})
            return self._res(d, f"User {e(parts[0])} dibuat.")
        if cmd == "resetpw" and len(parts) >= 2:
            d = await api("/api/admin/user/action", {"username": parts[0], "action": "reset_password", "password": parts[1]})
            return self._res(d, "Password dikemas kini.")
        if cmd == "setcredits" and len(parts) >= 2:
            d = await api("/api/admin/user/action", {"username": parts[0], "action": "set_credits", "credits": int(parts[1])})
            return self._res(d, f"Credit baru: {d.get('new_balance')}")
        if cmd == "addcredits" and len(parts) >= 2:
            d = await api("/api/admin/credits/add", {"username": parts[0], "amount": int(parts[1])})
            return self._res(d, f"Credit baru: {d.get('new_balance')}")
        if cmd == "deluser" and parts:
            d = await api("/api/admin/user/action", {"username": parts[0], "action": "delete_user"})
            return self._res(d, "User dipadam.")
        if cmd == "coupons":
            d = await api("/api/admin/coupons")
            c = d.get("coupons") or []
            return "\n".join(f"<code>{e(x['code'])}</code> {x.get('credits')} cr {'(guna: '+e(str(x['used_by']))+')' if x.get('used_by') else ''}" for x in c[:40]) or "Tiada kupon."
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
            return "\n".join(f"<code>{e(str(n.get('id')))}</code> {e(str(n.get('title')))}" for n in d.get("notices") or []) or "Tiada notis."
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
        if cmd in ("newuser", "resetpw", "setcredits", "addcredits", "deluser", "coupon", "delcoupon",
                   "notice", "delnotice", "squadpause", "squadrestart", "squaddelete", "tune"):
            return "Argumen kurang. Lihat /help"
        return None
