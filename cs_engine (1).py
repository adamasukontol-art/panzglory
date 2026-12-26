"""CS RANK account/TCP controller, specialized from the supplied build.
BR gameplay/startup/lifecycle is not included in this module.
"""
import os
import sys
import re
import ssl
import json
import time
import uuid
import hmac
import string
import base64
import random
import hashlib
import asyncio
import queue
import socket
import struct
import threading
import traceback
import math
from datetime import datetime

from rank_config import require_mode


import aiohttp
import requests
import urllib3
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

import MajorloginReqBuild_pb2
import PorTs_pb2
from MajorloginResp_pb2 import MajorLoginRes as MajorLoginResponse
from urllib.parse import urlsplit

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

try:
    from protobuf_decoder.protobuf_decoder import Parser
    HAS_PARSER = True
except ImportError:
    HAS_PARSER = False
    Parser = None

REGION_LIST = ["IND", "ID", "TH", "ME", "EUROPE", "VN", "BD", "PK", "TW", "RU", "NA", "SAC", "BR", "SG", "US"]

REGION_LANG = {
    "ME": "ar", "IND": "hi", "ID": "id", "VN": "vi", "TH": "th",
    "BD": "bn", "PK": "ur", "TW": "zh", "EUROPE": "fr", "RU": "ru",
    "NA": "na", "SAC": "es", "BR": "pt", "SG": "ms", "US": "us",
}

REGION_GROUP = {
    "IND": "IND",
    "BR": "AMERICA", "US": "AMERICA", "NA": "AMERICA", "SAC": "AMERICA",
    "ID": "OTHERS", "TH": "OTHERS", "ME": "OTHERS", "EUROPE": "OTHERS",
    "VN": "OTHERS", "BD": "OTHERS", "PK": "OTHERS", "TW": "OTHERS",
    "RU": "OTHERS", "SG": "OTHERS",
}

REGION_URLS = {
    "IND": {"server": "https://loginbp.ppmainecoonghj.com/", "client": "https://client.ind.freefiremobile.com/"},
    "AMERICA": {"server": "https://loginbp.ppmainecoonghj.com/", "client": "https://client.us.freefiremobile.com/"},
    "OTHERS": {"server": "https://loginbp.ppmainecoonghj.com/", "client": "https://clientbp.ppmainecoonghj.com/"},
}

SECRET = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"

VER_URL_BASE = "https://version.ggwhitehawk.com/live/ver.php"
PLAYSTORE_URL = "https://play.google.com/store/apps/details?id=com.dts.freefireth&hl=en&gl=US"

VER_MAX_ATTEMPTS = 3

USER_AGENT_UNITY = "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)"
USER_AGENT_WEB = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

# OB56 GEN AES key/IV (MajorRegister/MajorLogin/GetLoginData). The old
# pre-OB56 pair here made MajorLogin return HTTP 500 while register worked.
KEY = b'4>!?DMF*4U+:T$.4'
IV = b'tru1*eN!tIC.b}j~'


SESSION_HASH = "1ac4b80ecf0478a44203bf8fac6120f5"

ACCOUNTS_FILE = "accs.txt"
CLAN_TRACKER_FILE = "clan_tracker.json"
UDP_LOG_FILE = "udp_logs.txt"
AUTO_ACCEPT_FRIEND_REQUESTS = True

REGION = "BD"
LANG_CODE = "bn"

SETTLE_AFTER_ALL_JOIN = 1.5
SQUAD_PLAYERS = 4
CS_MODE_ID = 15
CS_MAP_ID = 1


def normalize_match_mode(value=None):
    """This standalone build has one supported queue; reject the other mode."""
    return require_mode(value)


def assignment_mode(value, default_mode_id):
    """Parse an assignment mode, defaulting only missing/zero values."""
    if value in (None, "", 0, "0"):
        return int(default_mode_id)
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None





_PLAY_VERSION = "1.135.3"      # match/UDP content line (kept at 2.133 per request).
_OB_VERSION = "OB56"

HARDCODED_CONFIG = {
    "latest_release_version": "OB56",
    "remote_version": "1.135.3",
    "cdn_url": "https://dl-bs.ggpolarbear.com/live/ABHotUpdates/",
    "abhotupdate_cdn_url": "https://core-bs.ggpolarbear.com/live/ABHotUpdates/",
    "client_ip": "103.200.36.133",
    "vercfg_sign": "1.f46ddde8bb35d74e",
    "region": REGION,
    "lang": LANG_CODE,
    "country_code": REGION,
    "server_url": "https://loginbp.ppmainecoonghj.com/",
    "client_url": "https://clientbp.ppmainecoonghj.com/",
}

_print_lock = threading.Lock()
_file_lock = threading.Lock()
_count_lock = threading.Lock()

_success_count = 0
_failure_count = 0


_log_lock = threading.Lock()
_PENDING_FRIEND_ACCEPT_TASKS = set()

def _log(line):
    ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    with _log_lock:
        print(f"[{ts}] {line}", flush=True)
        try:
            with open(UDP_LOG_FILE, "a", encoding="utf-8") as f:
                f.write(f"[{ts}] {line}\n")
        except Exception:
            pass

def _tag(i, n):
    return f"{i:>2}/{n}"

def gen_nickname(prefix="vai"):
    return _g3_nickname(prefix)

def enc_aes(data):
    return AES.new(KEY, AES.MODE_CBC, IV).encrypt(pad(data, 16))

def dec_aes(data):
    try:
        return unpad(AES.new(KEY, AES.MODE_CBC, IV).decrypt(data), 16)
    except ValueError:
        return AES.new(KEY, AES.MODE_CBC, IV).decrypt(data)



def decode_jwt_payload(token):
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return {}
        p2 = parts[1] + "=" * (-len(parts[1]) % 4)
        return json.loads(base64.urlsafe_b64decode(p2))
    except Exception:
        return {}

def enc_varint(v):
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        out.append(b | (0x80 if v else 0))
        if not v:
            return bytes(out)

def read_varint(data, off):
    v, s = 0, 0
    while True:
        b = data[off]
        off += 1
        v |= (b & 0x7F) << s
        if not (b & 0x80):
            return v, off
        s += 7

def ptag(f, wt):
    return enc_varint((f << 3) | wt)

def f_vint(f, n):
    return ptag(f, 0) + enc_varint(n)

def f_bytes(f, b):
    return ptag(f, 2) + enc_varint(len(b)) + b

def f_str(f, s):
    b = s.encode("utf-8")
    return ptag(f, 2) + enc_varint(len(b)) + b

def parse_proto(data):
    fields = {}
    i = 0
    while i < len(data):
        try:
            key, i = read_varint(data, i)
        except Exception:
            break
        fn, wt = key >> 3, key & 7
        try:
            if wt == 0:
                v, i = read_varint(data, i)
                fields.setdefault(fn, []).append(("varint", v))
            elif wt == 1:
                v = int.from_bytes(data[i:i+8], "little")
                i += 8
                fields.setdefault(fn, []).append(("u64", v))
            elif wt == 2:
                ln, i = read_varint(data, i)
                raw = data[i:i+ln]
                i += ln
                s_ok = False
                try:
                    s = raw.decode("utf-8")
                    if s.isprintable():
                        fields.setdefault(fn, []).append(("string", s))
                        s_ok = True
                except UnicodeDecodeError:
                    pass
                if not s_ok:
                    fields.setdefault(fn, []).append(("bytes", raw.hex()))
            elif wt == 5:
                v = int.from_bytes(data[i:i+4], "little")
                i += 4
                fields.setdefault(fn, []).append(("u32", v))
            else:
                break
        except Exception:
            break
    return fields

def first_value(fields, field_num, want_kind=None):
    for kind, v in fields.get(field_num, []):
        if want_kind is None or kind == want_kind:
            return v
    return None

def _load_json_dict(path):
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}

from shared_accounts import load_accounts, append_account


def load_clan_tracker():
    return _load_json_dict(CLAN_TRACKER_FILE)

def save_clan_tracker(tracker):
    with _file_lock:
        with open(CLAN_TRACKER_FILE, "w", encoding="utf-8") as f:
            json.dump(tracker, f, indent=2, ensure_ascii=False)

def track_account_clan(uid, clan_id, account_name="", ingame_id=""):
    tracker = load_clan_tracker()
    if "clans" not in tracker:
        tracker["clans"] = {}
    if "accounts" not in tracker:
        tracker["accounts"] = {}
    clan_key = str(clan_id)
    if clan_key not in tracker["clans"]:
        tracker["clans"][clan_key] = {"accounts": [], "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    if uid not in tracker["clans"][clan_key]["accounts"]:
        tracker["clans"][clan_key]["accounts"].append(uid)
    tracker["accounts"][uid] = {
        "clan_id": clan_key,
        "name": account_name,
        "ingame_id": ingame_id,
        "joined_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    save_clan_tracker(tracker)
    return True

def get_play_store_version():
    headers = {"User-Agent": USER_AGENT_WEB, "Accept-Language": "en-US,en;q=0.9"}
    html = requests.get(PLAYSTORE_URL, headers=headers, timeout=3).text
    versions = re.findall(r"\b(1\.\d{1,3}\.\d{1,3})\b", html)
    if not versions:
        return _PLAY_VERSION
    real = [v for v in versions if v != "1.000.000"]
    return (real or versions)[-1]

def fetch_ver_config(initial_version, region=None, lang=None):
    region = region or REGION
    lang = lang or REGION_LANG.get(region, "en")
    version = initial_version
    last = None
    for attempt in range(1, VER_MAX_ATTEMPTS + 1):
        url = (
            f"{VER_URL_BASE}?version={version}"
            f"&lang={lang}&device=android&channel=3rd_party&appstore=thirdparty"
            f"&region={region}&whitelist_version=1.7.0&whitelist_sp_version=1.0.0"
            f"&device_name=vivo%20V2538"
            f"&device_CPU=ARM64%20FP%20ASIMD%20AES"
            f"&device_GPU=Adreno%20%28TM%29%20722"
            f"&device_mem=7282"
        )
        try:
            cfg = requests.get(url, timeout=3).json()
        except Exception as e:
            last = e
            time.sleep(0.3 * attempt)
            continue
        if cfg.get("code") == 0:
            grp = REGION_GROUP.get(region, "OTHERS")
            cfg["region"] = region
            cfg["lang"] = lang
            cfg["country_code"] = region
            cfg["server_url"] = REGION_URLS[grp]["server"]
            cfg["client_url"] = REGION_URLS[grp]["client"]
            cfg["remote_version"] = _PLAY_VERSION
            cfg["latest_release_version"] = _OB_VERSION
            return cfg
        if cfg.get("remote_version"):
            version = cfg["remote_version"]
        last = cfg
        time.sleep(0.3 * attempt)
    # Non-blocking fallback: pinned OB56/1.135.3, login/generation continues.
    grp = REGION_GROUP.get(region, "OTHERS")
    return {"code": 0, "region": region, "lang": lang,
            "country_code": region,
            "server_url": REGION_URLS[grp]["server"],
            "client_url": REGION_URLS[grp]["client"],
            "remote_version": _PLAY_VERSION,
            "latest_release_version": _OB_VERSION}

# ═══════════════ GUEST ID GENERATOR (ported from guest3.py) ═══════════════
import threading
import requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

_G3_HKEY = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
_G3_AES_KEY = b'4>!?DMF*4U+:T$.4'
_G3_AES_IV = b'tru1*eN!tIC.b}j~'
_G3_KEYSTREAM = [0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30]
_G3_CLIENT_VERSION = "1.135.3"
_G3_MSDK_APP_VER = "1.135.3"
_G3_MSDK_VER_CODE = "2019118525"
_G3_UNITY_VERSION = "2018.4.12f1"
_G3_LANG = "en"
_G3_MSDK_UA = f"GarenaMSDK/4.0.42(NX809J ;Android 9;en;US;app {_G3_MSDK_APP_VER} {_G3_MSDK_VER_CODE};)"
_G3_REGISTER_URL = "https://100067.connect.garena.com/api/v2/oauth/guest:register"
_G3_GRANT_URL = "https://100067.connect.garena.com/api/v2/oauth/guest/token:grant"
_G3_FIELD22_HEX = ("47475245010101008202000048d0c6912766f3f72cedb7201cf7a7098d74888b9eb4070aec58e1cd29f26559fb3b8d32cc302d17c00fe629c20b94bece7b75867df5d2c63ad694fe754b06ca5f200fcc316532ee2d705c69d64e873a976d73f1bada85dedb1271bfd90f13e6eb1f607b197ea5741550829c40b5b9ab59f305fd460c462ac2ba9a50561b453053303105b3329e6aef4bf468da4ae276023c26fa39932d0ec40d874a849550e72f67b2f1e0974f835df6a8b5f3cd886483abd0da7cbccc6cd4df72aa5b104e63ea2bfeaf7b08d5176d2a9b128b8630468f625392397e2e43f63969e842f6e2c001c6da1cab2660eacaf8fdbc20520e1316a538406c480f3eefae89171f542b6aa5a8da797673764b0b05ac26a31511759cbdad6826ab621d208e0cf5282a76eb8453f8f768fd8d52dd408d64c0063149605de6af9b34bdf22202ea8d132cd797bbfb6ac72455000c493b18085957df0144f73b36b1aec77f8f5ca3c838d1c2b7e065db59df08b0e8b87dc6769a12ed8ed729c5a3c58468afc6f0c52604a3448b3dbca6a587ccff08bbdcd22e767169949942742142f52f837bfe97f49c801cad0b2d3fd22101188bd5e1dafeeabc4259abe0c7f2b96c5ded89eac5843e7cb95177755b6cf63edd6abaccf03fadcb7084988b2c28d7f3574da8775f6a2de3a429513837ad8319fefa6eb9bfaa1a1a8b06f9d58778c953ab1fc38b4569879416e65625d15ce233cbfffb2cbd56aeb16e07e05da7a52bff20f1d4e11643a328b28105ab74256507f9fccab3bfd0575b4b6fb0fdbeb448c9a1e4e780a4dfdabb2b487cd83f42764816d9a6f3e313349b95ce6fb5ca6dbb60d2f5c3b5157da94c84e2b7ce0e47e5dcbf4d7c146089b104979a5627e4f70a0a8d51a9ce358761119e0eb5ec3d2d7fea4f87227f9dfeaeb3a4ccd2b4cd38caa754c827d45ff0d00d520db11a49fdb6f0b4010203")
_G3_DEVICE_MODELS = [
    "NX809J", "SM-S918B", "SM-A546B", "SM-G998B", "CPH2415",
    "CPH2451", "2210132G", "23049PCD8G", "M2102J20SG", "V2250",
    "Pixel 7 Pro", "Pixel 8", "OnePlus 11", "Infinix X6831"
]
_G3_ANDROID_VERSIONS = ["9", "10", "11", "12", "13", "14"]

_G3_PW_STASH: dict = {}
_G3_COOLDOWN_UNTIL = 0
_G3_COOLDOWN_LOCK = threading.Lock()

_G3_SESSION = requests.Session()
_G3_SESSION.verify = False
_g3_adapter = requests.adapters.HTTPAdapter(pool_connections=200, pool_maxsize=200, max_retries=1)
_G3_SESSION.mount("https://", _g3_adapter)
_G3_SESSION.mount("http://", _g3_adapter)
_G3_SESSION.headers.update({
    "Accept-Encoding": "gzip, deflate",
    "Connection": "Keep-Alive",
})

def _g3_password(prefix="ARYAN"):
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    rand_str = "".join(random.choices(chars, k=26))
    return f"{prefix}-{rand_str}"

def _g3_nickname(prefix):
    prefix = str(prefix or "aryan")[:6]
    rand_str = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f"{prefix}{rand_str}"[:12]

def _g3_server_time():
    try:
        r = requests.head("https://www.google.com", timeout=5)
        server_date = r.headers.get('Date')
        if server_date:
            from datetime import datetime as _dt, timezone as _tz
            dt = _dt.strptime(server_date, "%a, %d %b %Y %H:%M:%S GMT")
            server_ts = dt.replace(tzinfo=_tz.utc).timestamp()
            return int(server_ts), dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        pass
    return int(time.time()), time.strftime("%Y-%m-%d %H:%M:%S")

def _g3_ua():
    dev = random.choice(_G3_DEVICE_MODELS)
    ver = random.choice(_G3_ANDROID_VERSIONS)
    return f"GarenaMSDK/4.0.42({dev} ;Android {ver};en;US;app {_G3_MSDK_APP_VER} {_G3_MSDK_VER_CODE};)"

def _g3_wait_cooldown():
    with _G3_COOLDOWN_LOCK:
        now = time.time()
        wait_s = _G3_COOLDOWN_UNTIL - now if now < _G3_COOLDOWN_UNTIL else 0
    if wait_s > 0:
        time.sleep(wait_s + 0.2)

def _g3_trigger_cooldown(seconds=8):
    global _G3_COOLDOWN_UNTIL
    with _G3_COOLDOWN_LOCK:
        now = time.time()
        _G3_COOLDOWN_UNTIL = max(_G3_COOLDOWN_UNTIL, now + seconds)

def _g3_sign(payload: str) -> str:
    return hmac.new(_G3_HKEY.encode(), payload.encode(), hashlib.sha256).hexdigest()

def _g3_aes(data: bytes) -> bytes:
    return AES.new(_G3_AES_KEY, AES.MODE_CBC, _G3_AES_IV).encrypt(pad(data, 16))

def _g3_varint(n):
    d = []
    while True:
        b = n & 0x7F; n >>= 7
        if n: b |= 0x80
        d.append(b)
        if not n: break
    return bytes(d)

def _g3_proto(fields: dict) -> bytes:
    out = bytearray()
    for f, v in fields.items():
        if isinstance(v, int):
            out += _g3_varint((f << 3) | 0) + _g3_varint(v)
        elif isinstance(v, (str, bytes)):
            b = v.encode() if isinstance(v, str) else v
            out += _g3_varint((f << 3) | 2) + _g3_varint(len(b)) + b
        elif isinstance(v, dict):
            nested = _g3_proto(v)
            out += _g3_varint((f << 3) | 2) + _g3_varint(len(nested)) + nested
    return bytes(out)

def _g3_first_varint(data: bytes, want: int):
    off = 0
    while off < len(data):
        key = shift = 0
        while True:
            b = data[off]; off += 1
            key |= (b & 0x7F) << shift
            if not (b & 0x80): break
            shift += 7
        fn, wt = key >> 3, key & 7
        if wt == 0:
            v = shift = 0
            while True:
                b = data[off]; off += 1
                v |= (b & 0x7F) << shift
                if not (b & 0x80): break
                shift += 7
            if fn == want: return v
        elif wt == 2:
            ln = shift = 0
            while True:
                b = data[off]; off += 1
                ln |= (b & 0x7F) << shift
                if not (b & 0x80): break
                shift += 7
            off += ln
        elif wt == 1: off += 8
        elif wt == 5: off += 4
        else: break
    return None

def _g3_register(password=None, max_retries=15):
    """guest:register -> (uid, password) or (None, None)."""
    for attempt in range(max_retries):
        _g3_wait_cooldown()
        try:
            pwd = password or _g3_password()
            body = json.dumps({"app_id": 100067, "client_type": 2,
                               "password": pwd, "source": 2}, separators=(',', ':'))
            headers = {
                "User-Agent": _g3_ua(), "Authorization": f"Signature {_g3_sign(body)}",
                "Accept": "application/json", "Content-Type": "application/json; charset=utf-8",
                "Host": "100067.connect.garena.com", "Connection": "Keep-Alive",
            }
            r = _G3_SESSION.post(_G3_REGISTER_URL, headers=headers, data=body,
                                 timeout=3.0, verify=False)
            if r.status_code == 200:
                j = r.json()
                if "data" in j and "uid" in j["data"]:
                    uid = str(j["data"]["uid"])
                    _G3_PW_STASH[uid] = pwd
                    return uid, pwd
            elif r.status_code == 429:
                _g3_trigger_cooldown(10)
            time.sleep(0.15)
        except Exception:
            time.sleep(0.2)
    return None, None

_G3_LAST_ERR = ""

def _g3_token(uid, password=None, max_retries=9, device_id=None):
    """guest token grant -> {access_token, open_id, platform, refresh_token} or None.
    Rotates three request styles: (1) guest3 plain v2, (2) the project's legacy form endpoint
    (same one the login code uses), (3) v2 with signature + device_id.
    Every variant's last failure is kept in _G3_LAST_ERR."""
    global _G3_LAST_ERR
    import uuid as _uuid
    pw = _G3_PW_STASH.get(str(uid)) or password
    if not pw:
        _G3_LAST_ERR = "no password for uid"
        return None
    errs = {}
    legacy_url = "https://100067.connect.garena.com/oauth/guest/token/grant"
    for attempt in range(max_retries):
        variant = ("legacy-form", "v2-plain", "v2-signed")[attempt % 3]
        try:
            if variant == "legacy-form":
                headers = {
                    "Host": "100067.connect.garena.com", "User-Agent": _g3_ua(),
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Accept-Encoding": "gzip, deflate", "Connection": "close",
                }
                form = {"uid": int(uid), "password": pw, "response_type": "token",
                        "client_type": "2", "client_secret": _G3_HKEY, "client_id": "100067"}
                r = _G3_SESSION.post(legacy_url, headers=headers, data=form, timeout=8.0, verify=False)
            else:
                req = {"client_id": 100067, "client_secret": _G3_HKEY, "client_type": 2}
                if variant == "v2-signed":
                    req["device_id"] = device_id or ("02-" + str(_uuid.uuid4()))
                req.update({"password": pw, "response_type": "token", "uid": int(uid)})
                body = json.dumps(req, separators=(',', ':'))
                headers = {
                    "User-Agent": _G3_MSDK_UA, "Accept": "application/json",
                    "Content-Type": "application/json; charset=utf-8",
                    "Host": "100067.connect.garena.com", "Connection": "Keep-Alive",
                }
                if variant == "v2-signed":
                    headers["Authorization"] = f"Signature {_g3_sign(body)}"
                r = _G3_SESSION.post(_G3_GRANT_URL, headers=headers, data=body, timeout=8.0, verify=False)
            if r.status_code == 200:
                j = r.json()
                d = j.get("data") if isinstance(j.get("data"), dict) else j
                if d.get("access_token") and d.get("open_id") is not None:
                    return {"access_token": d["access_token"], "open_id": d.get("open_id", ""),
                            "platform": d.get("platform"), "refresh_token": d.get("refresh_token")}
                errs[variant] = f"HTTP 200 {str(j)[:160]}"
            else:
                errs[variant] = f"HTTP {r.status_code} {str(getattr(r, 'text', ''))[:160]}"
                time.sleep(0.3 * (attempt // 3 + 1))
        except Exception as e:
            errs[variant] = f"{type(e).__name__}: {str(e)[:160]}"
        _G3_LAST_ERR = " | ".join(f"{k}: {v}" for k, v in errs.items())
        time.sleep(0.15)
    return None

def _g3_major_register(open_id, access_token, nickname, login_url, release_version="OB56", max_retries=10, region="BD"):
    """MajorRegister -> in-game account id (str) or None."""
    sync_ts, _ = _g3_server_time()
    encoded = "".join(chr(ord(c) ^ _G3_KEYSTREAM[i % len(_G3_KEYSTREAM)]) for i, c in enumerate(open_id))
    fields = {
        1: nickname[:12], 2: access_token, 3: open_id, 5: 102000007,
        6: 4, 7: 1, 13: 1, 14: encoded.encode('latin1'),
        15: f"rc_{str(region or 'BD').lower()}",
        16: 2, 20: _G3_CLIENT_VERSION, 21: 1, 22: bytes.fromhex(_G3_FIELD22_HEX),
    }
    payload = _g3_aes(_g3_proto(fields))
    url = login_url.rstrip("/") + "/MajorRegister"
    host = url.split("//", 1)[-1].split("/", 1)[0]
    headers = {
        "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
        "Accept": "*/*", "X-GA-SV": str(sync_ts),
        "Authorization": "Bearer", "X-GA": "v1 1",
        "ReleaseVersion": str(release_version),
        "Content-Type": "application/x-www-form-urlencoded",
        "X-Unity-Version": _G3_UNITY_VERSION, "Host": host,
        "Connection": "Keep-Alive",
    }
    for attempt in range(max_retries):
        try:
            r = _G3_SESSION.post(url, data=payload, headers=headers,
                                 timeout=2.0, verify=False)
            if r.status_code == 200:
                aid = _g3_first_varint(r.content, 3)
                if aid: return str(aid)
            time.sleep(0.15)
        except Exception:
            time.sleep(0.15)
    return None

def _normalize_uid(uid):
    s = str(uid).strip()
    if s.isdigit():
        return int(s)
    return s


def guest_register(tag, device_id, max_retries=15):
    uid, password = _g3_register(max_retries=max_retries)
    if not uid:
        raise RuntimeError("guest:register gave up")
    return uid, password

def guest_token(tag, uid, device_id, password):
    tokens = _g3_token(uid, password, device_id=device_id)
    if not tokens:
        raise RuntimeError(f"guest/token:grant failed: {_G3_LAST_ERR}")
    return tokens

def major_register(tag, open_id, access_token, name, password, cfg):
    return _g3_major_register(open_id, access_token, name,
                              "https://loginbp.ppmainecoonghj.com/",
                              cfg.get("latest_release_version", _OB_VERSION),
                              region=cfg.get("region", "BD"))



# ═══════════ MajorLogin (ported from the JXE app.py) ═══════════
_JXE_BAN_STATUS = {2, 3, 8, 9, 10, 14, 15}
_JXE_BAN_WORDS = ("protection bypass", "ban", "suspend", "frozen", "freeze", "terminated", "block", "disabled", "restricted")


def _jxe_login_fields(access_token, open_id, region, server_time_str, rand_ad_id, rand_ip, client_version):
    """MajorLogin request fields, ported from the JXE app.py get_payload."""
    reg = str(region or "IND").upper()
    if reg in ("IND", "IN"):
        return {
            3: server_time_str,
            4: "free fire",
            5: 1,
            7: str(client_version),
            8: "Android OS 14 / API-34 (UP1A.231005.007/E156BXXS6AYD4)",
            9: "Handheld",
            10: "airtel",
            11: "CarrierDataNetwork",
            12: 2340,
            13: 1080,
            14: "295",
            15: "ARM64 FP ASIMD AES | 2200 | 8",
            16: 5586,
            17: "Mali-G57 MC2",
            18: "OpenGL ES 3.2 v1.r38p1",
            19: rand_ad_id,
            20: rand_ip,
            21: "en",
            22: str(open_id),
            23: "4",
            24: "Handheld",
            25: "samsung SM-A155F",
            26: "IND",
            29: str(access_token),
            30: 1,
            41: "airtel",
            42: "4G",
            57: "7428b253defc164018c604a1ebbfebdf",
            60: 108009,
            61: 3859,
            62: 5023,
            64: 3987,
            65: 108009,
            66: 3987,
            67: 108009,
            70: 4,
            73: 3,
            74: "/data/app/~~OlJmIW-Yzl-44x2WnJP4Nw==/com.garena.game.ffi-_eDk_pQQMiFk1YUeqwJBvQ==/lib/arm64",
            76: 3,
            77: "dd9d4c174e0472d34b7fd34bd5924bc9|/data/app/~~OlJmIW-Yzl-44x2WnJP4Nw==/com.garena.game.ffi-_eDk_pQQMiFk1YUeqwJBvQ==/base.apk",
            78: 3,
            79: 2,
            81: "64",
            83: "2019121269",
            85: 3,
            86: "OpenGLES2",
            87: 8191,
            88: 4,
            90: "Coimbatore",
            91: "TN",
            92: 9570,
            93: "android",
            94: "KqsHT54jON6bxITmlrRyOrXWBqKqZ4BoqPzT/mhtriAfRt2dt7gC8pnAJfj11alcEUA5sD8BshSYQhxXT9RFmU6YzcI1FKK4MwxJcF4+kvelPD1H",
            95: 111207,
            96: '{"cur_rate":null,"support_etc2":false}',
            97: 1,
            99: "4",
            100: "4",
            104: 11921,
            105: 1,
            106: "https://dl-tata.freefireind.in/live/ABHotUpdates/|https://core-tata.freefireind.in/live/ABHotUpdates/|dff941d41e6e3a9e76f05ed71fdc8d87",
            107: "1.6168622e0868ddbd",
        }
    return {
        # KAWSAR BD working profile (RcAccountCore base), ported 2026-12-23.
        # Old NGGL BD branch: version 1.132.21, HONOR device, carrier airtel,
        # lang en, 2G -- gateway auth EOF (0b00 then close).
        3: server_time_str, 4: "free fire", 5: 1, 7: str(client_version),
        8: "Android OS 14 / API-34 (UP1A.231005.007/E135FXXSEEZE2)",
        9: "Handheld", 10: "Carrier", 11: "CarrierDataNetwork",
        12: 1672, 13: 750, 14: "338",
        15: "ARMv7 VFPv3 NEON | 2002 | 8", 16: 3702, 17: "Mali-G52",
        18: "OpenGL ES 3.2 v1.r38p1-01bet0-mbs2v41_0.6d20ec041e51b2f2d25dfc265586ebe8",
        19: rand_ad_id,
        20: "103.230.105.1" if reg == "BD" else rand_ip,
        21: "rc_" + reg.lower(), 22: str(open_id), 23: "4",
        24: "Handheld", 25: "samsung SM-E135F", 26: reg,
        29: str(access_token), 30: 1, 41: "Carrier", 42: "4G",
        57: "7428b253defc164018c604a1ebbfebdf",
        60: 52037, 61: 12263, 62: 3723, 63: 3, 64: 12391,
        65: 52037, 66: 12391, 67: 52037, 73: 2,
        74: "/data/app/~~11cX1I9a2OsbN_4l-XiBnQ==/com.dts.freefireth-kdI9kYLF2ST2SRTJZatjvg==/lib/arm",
        76: 1,
        77: "b8e0cd5e295eee42f5860d3c86e483dd|/data/app/~~11cX1I9a2OsbN_4l-XiBnQ==/com.dts.freefireth-kdI9kYLF2ST2SRTJZatjvg==/base.apk",
        78: 3, 79: 1, 81: "32", 83: "2019121229",
        85: 3, 86: "OpenGLES2", 87: 8191, 88: 4,
        90: "Dhaka" if reg == "BD" else reg, 91: "C" if reg == "BD" else "",
        92: 15209, 93: "android",
        94: "KqsHTwH/RGDN0MR+yzK71UI7UefpWrsmG5ee3Tj9n/77BoOFLy3WyYYAq6Av9aKZZZ6co5fPLnK3H5kNh6NZWIF1ZR6ECQoFo/zw4raRlEZLQTxu",
        95: 111207, 96: '{"cur_rate":null,"support_etc2":false}',
        97: 1, 99: "4", 100: "4", 102: "b'\x11]\x12FW\t\r\x05c'",
        103: 1, 104: 5218, 105: 1,
        106: "https://dl-bs.ggpolarbear.com/live/ABHotUpdates/|https://core-bs.ggpolarbear.com/live/ABHotUpdates/|ac2c27398b1d5d95a4b6b6e04fa94066",
        107: "1.7808b26c4b1c200c",
    }

def _jxe_mini_random_ip(region="IND"):
    if str(region).upper() in ("IND", "IN"):
        a, b = random.choice([(27, 56), (27, 61), (49, 36), (106, 200), (157, 48), (223, 178)])
    else:
        a, b = random.choice([(42, 0), (59, 152), (103, 108), (103, 230), (118, 179), (27, 147)])
    return f"{a}.{b}.{random.randint(1, 254)}.{random.randint(2, 253)}"


def _jxe_server_time_str():
    try:
        r = requests.head("https://www.google.com", timeout=3)
        sd = r.headers.get("Date")
        if sd:
            return datetime.strptime(sd, "%a, %d %b %Y %H:%M:%S GMT").strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        pass
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())


def _jxe_encode_varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _jxe_proto(fields):
    buf = bytearray()
    for fn, value in fields.items():
        if isinstance(value, int):
            buf += _jxe_encode_varint((int(fn) << 3) | 0) + _jxe_encode_varint(value)
        else:
            raw = value.encode("utf-8") if isinstance(value, str) else bytes(value)
            buf += _jxe_encode_varint((int(fn) << 3) | 2) + _jxe_encode_varint(len(raw)) + raw
    return bytes(buf)


def _jxe_decode_varint(data, offset):
    result = 0
    shift = 0
    while offset < len(data):
        b = data[offset]
        offset += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, offset
        shift += 7
        if shift > 64:
            return None, offset
    return None, offset


def _jxe_decode(data):
    result = {}
    offset = 0
    while offset < len(data):
        tag, offset = _jxe_decode_varint(data, offset)
        if tag is None:
            break
        wire_type = tag & 0x07
        field_num = str(tag >> 3)
        if wire_type == 0:
            val, offset = _jxe_decode_varint(data, offset)
            result[field_num] = {"type": "int", "data": val}
        elif wire_type == 2:
            length, offset = _jxe_decode_varint(data, offset)
            if length is None or offset + length > len(data):
                break
            val_bytes = data[offset:offset + length]
            offset += length
            try:
                result[field_num] = {"type": "str", "data": val_bytes.decode("utf-8")}
            except Exception:
                result[field_num] = {"type": "bytes", "data": val_bytes}
        else:
            break
    return result


def _jxe_key_iv(resp_bytes, offset=0):
    """AES key/IV the server returns in the MajorLogin reply (b"" when absent)."""
    try:
        buf = resp_bytes[offset:]
        pos = 0
        raw_fields = {}
        while pos < len(buf):
            tag, pos = _jxe_decode_varint(buf, pos)
            if tag is None:
                break
            fn, wt = tag >> 3, tag & 7
            if wt == 0:
                _, pos = _jxe_decode_varint(buf, pos)
            elif wt == 2:
                ln, pos = _jxe_decode_varint(buf, pos)
                if ln is None or pos + ln > len(buf):
                    break
                raw_fields[fn] = buf[pos:pos + ln]
                pos += ln
            elif wt == 1:
                pos += 8
            elif wt == 5:
                pos += 4
            else:
                break
        for kf, vf in ((22, 23), (24, 25), (6, 7)):
            k = raw_fields.get(kf)
            v = raw_fields.get(vf)
            if isinstance(k, (bytes, bytearray)) and len(k) == 16 and isinstance(v, (bytes, bytearray)) and len(v) == 16:
                return bytes(k), bytes(v)
    except Exception:
        pass
    return b"", b""


def _jxe_parse_major_login(resp_bytes):
    """Pick the best protobuf view of the reply. Returns a field dict, "BANNED" or None."""
    low_raw = resp_bytes.decode("latin1", errors="ignore").lower()
    if any(w in low_raw for w in ("protection bypass", "suspended", "account banned")):
        return "BANNED"
    best = None
    best_score = -1
    best_off = 0
    for off in [0, 64, 48, 32, 80, 16, 128, 8, 96, 60, 56, 40, 24, 20]:
        if off >= len(resp_bytes):
            continue
        cand = _jxe_decode(resp_bytes[off:])
        if not cand:
            continue
        keys = set(cand.keys())
        has_jwt = "8" in keys
        has_url = "10" in keys
        if not has_jwt:
            st = cand.get("2", {}).get("data") if isinstance(cand.get("2"), dict) else cand.get("2")
            msg = cand.get("5", {}).get("data") if isinstance(cand.get("5"), dict) else cand.get("5")
            if st in _JXE_BAN_STATUS or (msg and any(w in str(msg).lower() for w in _JXE_BAN_WORDS)):
                return "BANNED"
        score = len(cand) + (100 if has_jwt else 0) + (50 if has_url else 0)
        if score > best_score:
            best = cand
            best_score = score
            best_off = off
        if has_jwt and has_url:
            break
    if best:
        ak, iv = _jxe_key_iv(resp_bytes, best_off)
        best["__AES_AK__"] = ak
        best["__IV_I__"] = iv
    return best


def _jxe_field(parsed, num):
    v = (parsed or {}).get(str(num))
    return v.get("data") if isinstance(v, dict) else None


def _jxe_login_headers(url, release_version):
    from urllib.parse import urlsplit
    return {
        "Host": urlsplit(url).netloc,
        "Accept": "*/*",
        "Accept-Encoding": "deflate, gzip",
        "Authorization": "Bearer",
        "Content-Type": "application/x-www-form-urlencoded",
        "ReleaseVersion": release_version,
        "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
        "X-GA": "v1 1",
        "X-GA-SV": str(int(time.time())),
        "X-Unity-Version": "2018.4.12f1",
    }


def build_major_login_pb2(open_id, access_token, platform, client_version, region="IND",
                          country="IND", lang="en"):
    """Encrypted MajorLogin body using the JXE app.py field table."""
    fields = _jxe_login_fields(access_token, open_id, region, _jxe_server_time_str(),
                               f"Google|{uuid.uuid4()}", _jxe_mini_random_ip(region),
                               client_version or _PLAY_VERSION)
    return enc_aes(_jxe_proto(fields))

def build_get_login_data_pb2(open_id, access_token, platform, client_version, jwt,
                             server_url, region="IND", country="IND", lang="en"):
    """GetLoginData body: same region-aware Rc profile as MajorLogin
    (BD field83=2019121229, IND login-data field83=2019121269)."""
    fields = _jxe_login_fields(access_token, open_id, region, _jxe_server_time_str(),
                               f"Google|{uuid.uuid4()}", _jxe_mini_random_ip(region),
                               client_version or _PLAY_VERSION)
    return enc_aes(_jxe_proto(fields))
def major_login(tag, open_id, access_token, cfg, platform, region=None):
    url = cfg["server_url"].rstrip("/") + "/MajorLogin"
    plain = build_major_login_pb2(open_id, access_token, platform,
                                  cfg["remote_version"], region or cfg.get("region", "IND"),
                                  cfg.get("country_code", "IN"), cfg.get("lang", "en"))
    headers = _jxe_login_headers(url, cfg["latest_release_version"])
    try:
        r = requests.post(url, data=plain, headers=headers, timeout=20)
    except requests.RequestException as exc:
        raise RuntimeError(f"MajorLogin request failed ({type(exc).__name__}): {exc}") from exc
    if r.status_code != 200:
        # Keep a short, printable diagnostic; never include request tokens.
        body = (r.text or "").replace("\r", " ").replace("\n", " ").strip()
        if not body:
            body = f"<binary response: {len(r.content)} bytes>"
        raise RuntimeError(
            f"MajorLogin HTTP {r.status_code} at {urlsplit(url).netloc}; "
            f"content-type={r.headers.get('Content-Type', 'unknown')}; "
            f"response={body[:240]}"
        )
    parsed = _jxe_parse_major_login(r.content)
    if parsed == "BANNED":
        raise RuntimeError("MajorLogin: account banned or suspended")
    jwt = _jxe_field(parsed, 8)
    account_id = _jxe_field(parsed, 1)
    if not jwt or not account_id:
        raise RuntimeError("MajorLogin parse failed")
    server_time = _jxe_field(parsed, 21)
    return {
        "account_id": account_id,
        "jwt": jwt,
        "game_url": _jxe_field(parsed, 10) or cfg["server_url"],
        "region": _jxe_field(parsed, 2) or cfg.get("region", "IND"),
        "aes_key": parsed.get("__AES_AK__", b""),
        "aes_iv": parsed.get("__IV_I__", b""),
        "server_time": int(server_time) if str(server_time).isdigit() else 0,
        "_login_payload": plain,
    }

def _split_addrs(v):
    import re as _re
    return [a for a in _re.split(r"[;,\s]+", str(v or "").strip()) if ":" in a]

def get_login_data(tag, open_id, access_token, cfg, platform, jwt, login=None):
    # Proven saved-ID path (nggl_core): GetLoginData goes to MajorLogin
    # field10 game_url host, reusing the EXACT MajorLogin payload bytes,
    # after a /Ping. Fresh payload + cfg client_url host gave HTTP 500
    # for new IDs while MajorRegister/MajorLogin were OK (AES is fine).
    host = (login or {}).get("game_url") or cfg["client_url"]
    url = str(host).rstrip("/") + "/GetLoginData"
    plain = (login or {}).get("_login_payload") or build_get_login_data_pb2(
        open_id, access_token, platform, cfg["remote_version"], jwt,
        cfg["client_url"], cfg.get("region", "IND"),
        cfg.get("country_code", "IN"), cfg.get("lang", "en"))
    try:
        ping_hdrs = _jxe_login_headers("https://loginbp.ppmainecoonghj.com/Ping",
                                       cfg.get("latest_release_version", _OB_VERSION))
        requests.post("https://loginbp.ppmainecoonghj.com/Ping",
                      data=enc_aes(b""), headers=ping_hdrs, timeout=4)
    except Exception:
        pass
    headers = {
        "User-Agent": USER_AGENT_UNITY,
        "Accept": "*/*",
        "Accept-Encoding": "deflate, gzip",
        "Authorization": f"Bearer {jwt}",
        "X-GA": "v1 1",
        "X-GA-SV": str(int(time.time())),
        "ReleaseVersion": cfg["latest_release_version"],
        "Content-Type": "application/x-www-form-urlencoded",
        "X-Unity-Version": "2018.4.12f1",
    }
    r = requests.post(url, data=plain, headers=headers, timeout=20)
    if r.status_code != 200:
        raise RuntimeError(f"GetLoginData HTTP {r.status_code}")
    body = r.content

    def _try(blob):
        try:
            m = PorTs_pb2.GetLoginData()
            m.ParseFromString(blob)
            if getattr(m, "AccountUID", 0) or getattr(m, "Online_IP_Port", ""):
                return m
        except Exception:
            return None

    cand = _try(body)
    if not cand and len(body) > 64:
        cand = _try(body[64:])
    if not cand:
        for off in range(1, min(128, len(body))):
            cand = _try(body[off:])
            if cand:
                break
    if not cand:
        raise RuntimeError("GetLoginData parse failed")
    return {
        "account_id": getattr(cand, "AccountUID", 0),
        "region": getattr(cand, "Region", "") or cfg.get("region", "IND"),
        "nickname": getattr(cand, "Nickname", ""),
        "game_server": _split_addrs(getattr(cand, "Online_IP_Port", ""))[0] if _split_addrs(getattr(cand, "Online_IP_Port", "")) else "",
        "game_servers": _split_addrs(getattr(cand, "Online_IP_Port", "")),
        "chat_server": getattr(cand, "Chat_IP_Port", "") or getattr(cand, "Account_IP_Port", ""),
        "event_url": getattr(cand, "Event_URL", ""),
    }

def choose_region(tag, region, jwt, cfg):
    """ChooseRegion on the login host; True on HTTP 200."""
    url = "https://loginbp.ppmainecoonghj.com/ChooseRegion"
    payload = enc_aes(_jxe_proto({1: str(region).upper()}))
    headers = _jxe_login_headers(url, cfg.get("latest_release_version", _OB_VERSION))
    headers["Authorization"] = f"Bearer {jwt}"
    try:
        r = requests.post(url, data=payload, headers=headers, timeout=15)
        return r.status_code == 200
    except Exception:
        return False

def build_region_cfg(region):
    region = region.upper()
    grp = REGION_GROUP.get(region, "OTHERS")
    cfg = dict(HARDCODED_CONFIG)
    cfg["region"] = region
    cfg["lang"] = REGION_LANG.get(region, "en")
    cfg["country_code"] = region
    cfg["server_url"] = REGION_URLS[grp]["server"]
    cfg["client_url"] = REGION_URLS[grp]["client"]
    return cfg


def create_one_account(index, total, cfg, custom_name=None):
    tag = _tag(index, total)
    time.sleep(random.uniform(0.05, 0.5))
    try:
        print(f"  [{tag}] register...", end="", flush=True)
        device_id = "02-" + str(uuid.uuid4())
        uid, password = guest_register(tag, device_id)
        print(f" uid={uid}", end="", flush=True)

        print(f"  token...", end="", flush=True)
        tokens = guest_token(tag, uid, device_id, password)
        open_id = tokens["open_id"]
        access_token = tokens["access_token"]
        platform = int(tokens.get("platform", tokens.get("main_active_platform", 4)) or 4)
        print(f" ok", end="", flush=True)

        print(f"  nick...", end="", flush=True)
        nickname = gen_nickname(custom_name if custom_name else "vai")
        print(f" {nickname}", end="", flush=True)

        print(f"  majreg...", end="", flush=True)
        ok = major_register(tag, open_id, access_token, nickname, password, cfg)
        if not ok:
            print(f" skip", end="", flush=True)
        else:
            print(f" ok", end="", flush=True)

        print(f"  login...", end="", flush=True)
        login = major_login(tag, open_id, access_token, cfg, platform, region=cfg["country_code"])
        payload = decode_jwt_payload(login["jwt"]) if login.get("jwt") else {}
        lock_reg = (payload.get("lock_region") or cfg["country_code"]).upper()

        cfg_use = cfg
        if lock_reg != cfg.get("country_code", cfg["region"]):
            cfg_use = build_region_cfg(lock_reg)
            login = major_login(tag, open_id, access_token, cfg_use, platform, region=lock_reg)

        # Fresh accounts: region not chosen yet -> GetLoginData 500 and
        # next MajorLogin missing session fields. ChooseRegion + re-login
        # (saved accounts already did this, hence they work).
        try:
            if choose_region(tag, lock_reg, login["jwt"], cfg_use):
                login = major_login(tag, open_id, access_token, cfg_use, platform, region=lock_reg)
                print(f"  region... ok", end="", flush=True)
        except Exception:
            pass
        print(f"  data...", end="", flush=True)
        try:
            ld = get_login_data(tag, open_id, access_token, cfg_use, platform, login["jwt"], login=login)
            print(f" done", flush=True)
        except Exception as _ld_err:
            # Non-blocking: new IDs can 500 on GetLoginData while
            # MajorRegister/MajorLogin are fine. Keep the MajorLogin
            # session/account; guild+match re-login fetches gateways
            # via the proven saved-ID path. Warn, never FAILED here.
            ld = {}
            print(f" warn ({_ld_err}; continuing with MajorLogin session)", flush=True)

        account = {
            "uid": uid,
            "pass": password,
            "name": nickname,
            "ingame_id": login.get("account_id"),
            "region": lock_reg,
            "open_id": open_id,
            "access_token": access_token,
            "refresh_token": tokens.get("refresh_token"),
            "jwt": login.get("jwt"),
            "game_server": ld.get("game_server"),
            "chat_server": ld.get("chat_server"),
            "game_url": login.get("game_url") or cfg_use["server_url"],
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        append_account(account)
        global _success_count
        with _count_lock:
            _success_count += 1
        return account
    except Exception as e:
        global _failure_count
        with _count_lock:
            _failure_count += 1
        print(f"  X [{tag}] FAILED: {e}")
        return None

def ask_region_menu(default="IND"):
    print(f"\n  Choose Region:")
    row = []
    for i, r in enumerate(REGION_LIST, 1):
        row.append(f"{i:>2}. {r}")
        if i % 3 == 0:
            print(f"      " + "      ".join(row))
            row = []
    if row:
        print(f"      " + "      ".join(row))
    while True:
        try:
            raw = input("  > ").strip().upper()
        except (EOFError, KeyboardInterrupt):
            sys.exit(0)
        if not raw:
            return default
        if raw in REGION_LIST:
            return raw
        if raw.isdigit() and 1 <= int(raw) <= len(REGION_LIST):
            return REGION_LIST[int(raw) - 1]
        print(f"  ! invalid, try again")

def generate_accounts_interactive():
    print(f"\n  Gen Count => ", end="")
    try:
        count = int(input().strip())
    except (ValueError, EOFError, KeyboardInterrupt):
        return []
    if count <= 0:
        return []

    print(f"  Name => ", end="")
    try:
        name_prefix = input().strip()
    except (EOFError, KeyboardInterrupt):
        return []
    if not name_prefix:
        name_prefix = "vai"

    global REGION, LANG_CODE
    REGION = ask_region_menu(default=REGION)
    LANG_CODE = REGION_LANG.get(REGION, "en")
    print(f"\n  Region => {REGION}\n")

    cfg = build_region_cfg(REGION)

    try:
        pv = get_play_store_version()
        fresh = fetch_ver_config(pv, region=REGION, lang=LANG_CODE)
        for k, v in fresh.items():
            # Keep the configured client version stable; accept negotiated metadata only.
            if v and k != "remote_version":
                cfg[k] = v
    except Exception as exc:
        print(f"  ! Version config unavailable; using bundled config: {type(exc).__name__}: {exc}")

    accounts = []
    for i in range(1, count + 1):
        try:
            acc = create_one_account(i, count, cfg, name_prefix)
            if acc:
                accounts.append(acc)
                print(f"  Gen => {acc['name']}")
        except Exception as e:
            print(f"  X [{i}/{count}] failed: {e}")
        time.sleep(0.5)

    return accounts

async def EnC_Vr(N):
    if N < 0:
        return b''
    H = []
    while True:
        BesTo = N & 0x7F
        N >>= 7
        if N:
            BesTo |= 0x80
        H.append(BesTo)
        if not N:
            break
    return bytes(H)

async def CrEaTe_VarianT(field_number, value):
    field_header = (field_number << 3) | 0
    return await EnC_Vr(field_header) + await EnC_Vr(value)

async def CrEaTe_LenGTh(field_number, value):
    field_header = (field_number << 3) | 2
    encoded_value = value.encode() if isinstance(value, str) else value
    return await EnC_Vr(field_header) + await EnC_Vr(len(encoded_value)) + encoded_value

async def CrEaTe_ProTo(fields):
    packet = bytearray()
    for field, value in fields.items():
        if isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    nested = await CrEaTe_ProTo(item)
                    packet.extend(await CrEaTe_LenGTh(field, nested))
                elif isinstance(item, int):
                    packet.extend(await CrEaTe_VarianT(field, item))
                elif isinstance(item, (str, bytes)):
                    packet.extend(await CrEaTe_LenGTh(field, item))
        elif isinstance(value, dict):
            nested_packet = await CrEaTe_ProTo(value)
            packet.extend(await CrEaTe_LenGTh(field, nested_packet))
        elif isinstance(value, int):
            packet.extend(await CrEaTe_VarianT(field, value))
        elif isinstance(value, (str, bytes)):
            packet.extend(await CrEaTe_LenGTh(field, value))
    return packet

async def encrypted_proto(encoded_hex):
    key = b'4>!?DMF*4U+:T$.4'
    iv = b'tru1*eN!tIC.b}j~'
    cipher = AES.new(key, AES.MODE_CBC, iv)
    padded_message = pad(bytes(encoded_hex), AES.block_size)
    return cipher.encrypt(padded_message)

async def GeNeRaTeAccEss(uid, password):
    url = "https://100067.connect.garena.com/oauth/guest/token/grant"
    versions = ['4.0.18P6', '4.0.19P7', '4.0.20P1', '4.1.0P3', '4.1.5P2', '4.2.1P8',
                '4.2.3P1', '5.0.1B2', '5.0.2P4', '5.1.0P1', '5.2.0B1', '5.2.5P3',
                '5.3.0B1', '5.3.2P2', '5.4.0P1', '5.4.3B2', '5.5.0P1', '5.5.2P3']
    models = ['SM-A125F', 'SM-A225F', 'SM-A325M', 'SM-A515F', 'SM-A725F', 'SM-M215F', 'SM-M325FV',
              'Redmi 9A', 'Redmi 9C', 'POCO M3', 'POCO M4 Pro', 'RMX2185', 'RMX3085',
              'moto g(9) play', 'CPH2239', 'V2027', 'OnePlus Nord', 'ASUS_Z01QD']
    android_versions = ['9', '10', '11', '12', '13', '14']
    languages = ['en-US', 'es-MX', 'pt-BR', 'id-ID', 'ru-RU', 'hi-IN']
    countries = ['USA', 'MEX', 'BRA', 'IDN', 'RUS', 'IND']
    ua = (f"GarenaMSDK/{random.choice(versions)}({random.choice(models)};"
          f"Android {random.choice(android_versions)};"
          f"{random.choice(languages)};{random.choice(countries)};)")
    headers = {
        "Host": "100067.connect.garena.com",
        "User-Agent": ua,
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "close"
    }
    data = {
        "uid": uid, "password": password,
        "response_type": "token", "client_type": "2",
        "client_secret": SECRET,
        "client_id": "100067"
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, headers=headers, data=data) as response:
                if response.status != 200:
                    return None, None, None
                response_data = await response.json()
                open_id = response_data.get("open_id")
                access_token = response_data.get("access_token")
                platform = response_data.get("platform")
                if open_id and access_token:
                    return open_id, access_token, platform
                return None, None, None
    except Exception:
        return None, None, None

async def SendRequestJoinClan(base_url, jwt, clan_id, region):
    url = f"{base_url}/RequestJoinClan"
    proto_body = await CrEaTe_ProTo({1: int(clan_id)})
    payload = await encrypted_proto(proto_body)
    headers = {
        "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
        "Accept": "*/*",
        "Accept-Encoding": "deflate, gzip",
        "X-Ga-Sv": "1789534056",
        "Authorization": f"Bearer {jwt}",
        "X-Ga": "v1 1",
        "ReleaseVersion": _OB_VERSION,
        "Content-Type": "application/x-www-form-urlencoded",
        "X-Unity-Version": "2018.4.12f1",
        "Connection": "Keep-Alive",
        "Expect": "100-continue",
        "X-Region": region,
    }
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE
    async with aiohttp.ClientSession() as session:
        async with session.post(url, data=payload, headers=headers, ssl=ssl_context) as response:
            resp = await response.read()
            return response.status, resp

async def join_clan_for_account(account, clan_id):
    uid = str(account.get("uid") or "").strip()
    password = account.get("pass") or account.get("password")
    if not uid or not password:
        return False, "Missing uid or password"

    account_region = (account.get("region") or REGION).upper()

    try:
        open_id, access_token, platform = await GeNeRaTeAccEss(uid, password)
    except Exception as e:
        return False, f"Token grant failed: {e}"
    if not open_id or not access_token:
        return False, "Failed to get token"

    platform = int(platform or 4)
    cfg_local = build_region_cfg(account_region)

    try:
        login = await asyncio.to_thread(
            major_login, "[clan]", open_id, access_token,
            cfg_local, platform, account_region
        )
    except Exception as e:
        return False, f"MajorLogin failed: {e}"

    jwt = login.get("jwt")
    base_url = login.get("game_url") or cfg_local["server_url"]

    payload = decode_jwt_payload(jwt) if jwt else {}
    region_from_jwt = (payload.get("lock_region") or account_region).upper()

    try:
        status, resp = await SendRequestJoinClan(base_url, jwt, clan_id, region_from_jwt)
    except Exception as e:
        return False, f"JoinClan failed: {e}"

    if status == 200:
        track_account_clan(uid, clan_id, account.get("name", ""), account.get("ingame_id", ""))
        return True, "Successfully sent join request"
    return False, f"HTTP {status}"

async def join_clan_interactive():
    print(f"\n  Enter Guild Uid => ", end="")
    try:
        clan_id = input().strip()
    except (EOFError, KeyboardInterrupt):
        return
    if not clan_id or not clan_id.isdigit():
        print(f"  X Guild Uid must be numeric")
        return

    accounts = load_accounts()
    if not accounts:
        print(f"  X No accounts found.")
        return

    tracker = load_clan_tracker()
    accounts_in_clans = tracker.get("accounts", {})
    available = [a for a in accounts if a.get("uid") not in accounts_in_clans]

    if not available:
        print(f"  ! All accounts already in clans.")
        return

    print()
    for acc in available:
        ok_flag, msg = await join_clan_for_account(acc, clan_id)
        if ok_flag:
            print(f"  Joined => {acc.get('name', '?')}")
        else:
            print(f"  X {acc.get('name', '?')} => {msg}")
        await asyncio.sleep(1.0)

def _to_bytes(v):
    if isinstance(v, bytes):
        return v
    if isinstance(v, str):
        try:
            return bytes.fromhex(v)
        except ValueError:
            return v.encode()
    if v is None:
        raise ValueError("cannot convert None")
    return bytes(v)

AUTH_AES_KEY = bytes([0x19, 0x47, 0xB9, 0x74, 0xD9, 0x73, 0xF3, 0x7F,
                      0x42, 0x06, 0x01, 0x38, 0x42, 0x00, 0x10, 0x30])
AUTH_AES_IV = bytes([0x28, 0x7F, 0xCA, 0x7A, 0xF9, 0x67, 0xF3, 0x7A,
                     0x65, 0x02, 0x01, 0x10, 0x40, 0x40, 0x00, 0x30])
AUTH_CMD = 0x65

def _auth_region_byte(region):
    reg = str(region or "IND").upper()
    if reg == "IND":
        return 0x14
    if reg == "BD":
        return 0x19
    if reg == "ME":
        return 0x15
    return 0x15

async def build_auth_datagram(token, account_id, region=REGION):
    payload = token.encode("utf-8") if isinstance(token, str) else token
    p = 16 - (len(payload) % 16)
    data = AES.new(AUTH_AES_KEY, AES.MODE_CBC, AUTH_AES_IV).encrypt(
        payload + bytes([p]) * p)
    out = bytearray()
    out.append(AUTH_CMD & 0xFF)
    out.append(_auth_region_byte(region) & 0xFF)
    out += struct.pack(">Q", int(account_id) & 0xFFFFFFFFFFFFFFFF)
    out += struct.pack(">I", int(time.time()) & 0xFFFFFFFF)
    out += struct.pack(">i", len(data))
    out += data
    return bytes(out)

async def build_auth_packet(account_id, token, server_time, key, iv, region=REGION, typ="OnLine"):
    if isinstance(key,str):
        try: key=bytes.fromhex(key)
        except Exception: key=KEY
    if not isinstance(key,(bytes,bytearray)) or len(key)!=16: key=KEY
    if isinstance(iv,str):
        try: iv=bytes.fromhex(iv)
        except Exception: iv=IV
    if not isinstance(iv,(bytes,bytearray)) or len(iv)!=16: iv=IV
    uid_hex = f"{int(account_id):016x}"
    ts_hex = f"{int(server_time):08x}"
    enc = AES.new(key, AES.MODE_CBC, iv).encrypt(pad(token.encode(), 16)).hex()
    enc_len = f"{len(enc) // 2:08x}"
    reg = str(region).upper()
    if reg == "BD":
        pre_on, pre_chat = "7319", "9219"
    elif reg == "IND":
        pre_on, pre_chat = "7314", "9214"
    else:
        pre_on, pre_chat = "7315", "9215"
    if typ == "OnLine":
        return bytes.fromhex(pre_on + uid_hex + ts_hex + "00000000" + ts_hex + enc_len + enc)  # KAWSAR working: server_time repeated (KAI current-ts auth ignored by BD gateway, no frames)
    return bytes.fromhex(pre_chat + uid_hex + ts_hex + enc_len + enc)

async def send_keep_alive(region=REGION):
    reg = str(region).upper()
    return bytes.fromhex("0214" if reg == "IND" else ("0219" if reg == "BD" else "0215"))

def _rbyte(region):
    reg = str(region or "IND").upper()
    return 0x14 if reg == "IND" else (0x19 if reg == "BD" else 0x15)

def _idc_entries(region):
    reg = str(region or REGION).upper()
    return [{1: "IDC1", 2: 75, 3: reg}, {1: "IDC2", 2: 123, 3: reg}]

def _vi(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)

def _one(field, v):
    if isinstance(v, dict):
        body = _pb(v)
        return _vi((field << 3) | 2) + _vi(len(body)) + body
    if isinstance(v, int):
        return _vi(field << 3) + _vi(v)
    if isinstance(v, (str, bytes)):
        b = v.encode() if isinstance(v, str) else v
        return _vi((field << 3) | 2) + _vi(len(b)) + b
    raise TypeError(type(v))

def _pb(fields):
    out = bytearray()
    for f, v in fields.items():
        if isinstance(v, list):
            for it in v:
                out += _one(f, it)
        else:
            out += _one(f, v)
    return bytes(out)

def _br_rbyte(region):
    r = str(region or "BD").upper()
    return 0x19 if r == "BD" else (0x14 if r == "IND" else 0x15)

def _br_frame(ptype, region, proto, key, iv):
    enc = AES.new(key, AES.MODE_CBC, iv).encrypt(pad(proto, 16))
    return bytes([ptype, _br_rbyte(region)]) + len(enc).to_bytes(4, "big") + enc

def _br_idc(reg, pings=(75, 123)):
    # Original CS: IDC1/IDC2 only. IDC3-first + ping410 put queue in
    # wrong/slow pool: cmd10/11 searching, no match-found.
    return [{1: "IDC1", 2: pings[0], 3: reg},
            {1: "IDC2", 2: pings[1] if len(pings)>1 else 123, 3: reg}]

_C_S1 = "0200044B122D3B02010000000000000000000000000000E3172CED00"
_C_14_1 = b"\x32" + bytes([len(_C_S1)]) + _C_S1.encode() + b"\x30\x30" * 3
_C_14_3 = bytes.fromhex(
    "7e585c521207074f5d030c5c545104570455070f0a555a085201095701025b560601545606010f07100802487d5c4043481e07"
    "1f081a1709034c0757787500566b45627e7a6548407565577a700e7708627a047e7e041005447b5d655070547e437c607f7656"
    "5675704e5877525b5a5b515662410a105f5c5a4c1e637f1c7147430b4f6c557778605b67416b50635850500056575e005a7606"
    "057005067e0c15060045455e56447a665a6672694b5046524b057b79427c715560577b575f0a120e4b470e631b536262186b0f"
    "73406359475343795c481d7918564b47790c13054d1d714b5d75451740515f7e586d414e40595a03000e654e0741507a091b08"
    "4c6668777b1c4c676517505d6e7a4c4e7d7c791f5269057f42440207041005004d7e5c5977037d4a631f560255026b7a647e6b"
    "0007015503746353500e1a0048701a0153626506774f18065e0558610457421856007313771b60010b140745554d7f50477d68"
    "770662600646696876026242541c4a49037f74750a1204074f487402135059457f517b415266604a434506064e79004c5a7b4f"
    "700d14044a58454a5a7c5e5f5b764354425e1267735041537d6041180a6d694305"
)
_C_14_7 = bytes.fromhex("1d02474b420204030506171d677c716374687d5f557051565753")
_C_14_11 = b"\x03" + (
    "bbSQ69i8H3F5AdV2KyoVlWj2cgPtsEL3Pi8QcWkc/NJiGxtxXsmeZDDwFPKPbvd56sULGeaD3qha9S6hKIkIb3oXVAAFErlI76uU2p2AqNdJyaucxz1ba5ecHPCBohQR6E5Y1UzpsgpxutURpI8pbqY0tCpeL1bOT+F5UaysgFmTeoIalHxxEYPQx7OVJHElCV5el0vpIs98JSA3nB8FWin6ckz5Fd0sG4n2g0B7OUOvcreqilCT737xI24wPxLdidSr1AJ2MK0/m3ugV1iqzPXhttKyvfmMNVY8DoXBBUcYt3vpK7mgbnietrOqJIbJC3O4ygX6IWl/hkp+ngsjfeOZSornpzFnxM/kkqZgZjVOweXe61FRU6JsGSeTeY63kqA/mbCPfdwodSYJE2hXfVJofxRG1644gFPYRkCPUjJazd2l9WAh9kd86kYbjphbxwz55ciWvZ3sDJR11W96ezyxJPhJPD8FQoQVmno6BP4e7QI1xe+h35bkS1epZq6K6xUP5YtHFvqbhARMNQKUYYzXQWRFMNL1JgAeMJNO0+eCPL57+RXzRKtlgM/rVsIWhNw8Oo9SdP+7wsGrMK+HIOJaF1apAXNRQ9mCqxI="
).encode()

# Original NGGL BR squad-create encoding (fixed 0515 opcode, as in NGGL).





def cs_create_squad_pkt(region, client_version, key, iv, variant=1):
    reg = str(region or "IND").upper()
    f = {
        1: 1,
        2: {
            2: b"\x01", 3: CS_MODE_ID, 4: SQUAD_PLAYERS - 1, 5: "en",
            8: _br_idc(reg), 9: 6,  # Ranked value observed in official squad capture.
            10: bytes.fromhex("01090a0b12191a202729"),
            11: 1, 13: 1,
            14: {1: _C_14_1, 2: 40, 3: _C_14_3, 4: "w\\Z]", 6: 12, 7: _C_14_7,
                 8: client_version or "2.133.21", 9: 6, 10: 2, 11: _C_14_11},
            19: 329, 21: bytes.fromhex("374f521955"),
            24: [{1: 3, 2: 360}, {1: 4, 2: 391}, {1: 5, 2: 156},
                 {1: 29, 2: 204}, {1: 22, 2: 118}, {1: 14, 2: 139}, {1: 21}],
            30: ("https://dl-sg-production.wildflamestudio.com/"
                 "2832022628717E276054_7104117490_107_1767713981_0"),
        },
    }
    return _br_frame(0x05, reg, _pb(f), key, iv)

def br_join_team_pkt(code, region, client_version, key, iv):
    reg = str(region or "IND").upper()
    field9 = {1: _C_14_1, 2: 40, 3: _C_14_3, 4: "w\\Z]", 6: 12, 7: _C_14_7,
              8: client_version or "2.133.21", 9: 6, 10: 2, 11: _C_14_11}
    f = {1: 4, 2: {
        4: bytes.fromhex("01090a0b121619201d2729"),
        5: str(code), 6: 6, 8: 1,
        9: field9,
        11: _br_idc(reg, (99, 136)),
        13: "en", 16: bytes.fromhex("374f521955"),
        20: [{1: 3, 2: 360}, {1: 4, 2: 391}, {1: 5, 2: 156},
             {1: 29, 2: 204}, {1: 22, 2: 118}, {1: 14, 2: 139}, {1: 21}],
        27: {1: 2, 2: 4}}}
    return _br_frame(0x05, reg, _pb(f), key, iv)

def _region_idc(reg):
    return {"BD":"IDC3","IND":"IDC2","ME":"IDC2","SG":"IDC1"}.get(reg,"IDC3")

def br_ready_pkt(uid, region, key, iv):
    reg = str(region or "BD").upper()
    return _br_frame(0x05, reg, _pb({1: 15, 2: {1: int(uid), 2: 1}}), key, iv)

def br_start_squad_pkt(uid, region, key, iv):
    # Original CS-rank start shape (op9 uid + IDC list). The KAWSAR BR
    # shape (3:1,4:3,7:{IDC3,410},8/13/14) broke CS queue: cmd10 ack
    # but no match-found in 60s.
    reg = str(region or "BD").upper()
    print(f"  [MODE] CS start op9 mode_id={CS_MODE_ID} ranked=6 (create field9=6, join field6=6) idc=IDC1/IDC2(original CS) region={reg}", flush=True)
    return _br_frame(0x05, reg,
                     _pb({1: 9, 2: {1: int(uid), 7: _br_idc(reg)}}),
                     key, iv)

def cs_groupstart_pkt(uid, region, key, iv):
    # Capture 20261223_230540 (CS, BD): real client sends 0319
    # MATCHMAKING (486B) on functional gateway before UDP join; bot
    # never sent type3. MATCHMAKING_CMD 3=GROUPSTART (original CS
    # table). Shape mirrors CS solo-start fields (mode in field2,
    # IDC field7, ranked field8=6, profile field12) sized ~486B.
    # mode_id=15, map_id=1 (assignment/UDP head, original CS).
    reg = str(region or "BD").upper()
    # Single IDC entry (solo-start shape) + profile blob only:
    # frame = 486B, exactly capture 0319 size.
    f = {1: 3, 2: {1: int(uid), 2: CS_MODE_ID,
                   7: {1: "IDC1", 2: 75, 3: reg}, 8: 6, 11: 1,
                   12: {3: _C_14_3}}}
    pkt = _br_frame(0x03, reg, _pb(f), key, iv)
    print(f"  [MODE] CS groupstart 03{0x19 if reg=='BD' else 0x14 if reg=='IND' else 0x15:02x} cmd3 mode_id={CS_MODE_ID} map_id=1 ranked=6 len={len(pkt)} region={reg}", flush=True)
    return pkt

def cs_groupcancel_pkt(uid, region, key, iv):
    # MATCHMAKING_CMD 4=GROUPCANCEL (original CS table), type3 frame.
    reg = str(region or "BD").upper()
    return _br_frame(0x03, reg, _pb({1: 4, 2: {1: int(uid)}}), key, iv)

async def send_op31(group_id, region, key, iv):
    fields = {1: 31, 2: {1: int(group_id)}}
    pkt = f"05{_rbyte(region):02x}"
    return await GeneRaTePk((await CrEaTe_ProTo(fields)).hex(), pkt, key, iv)

async def GeneRaTePk(Pk, N, K, V):
    PkEnc = await EnC_PacKeT(Pk, K, V)
    _ = await DecodE_HeX(int(len(PkEnc) // 2))
    if len(_) == 2:
        HeadEr = N + "000000"
    elif len(_) == 3:
        HeadEr = N + "00000"
    elif len(_) == 4:
        HeadEr = N + "0000"
    elif len(_) == 5:
        HeadEr = N + "000"
    else:
        HeadEr = N + "0000"
    return bytes.fromhex(HeadEr + _ + PkEnc)

async def EnC_PacKeT(HeX, K, V):
    return AES.new(K, AES.MODE_CBC, V).encrypt(pad(bytes.fromhex(HeX), 16)).hex()

async def DecodE_HeX(H):
    R = hex(H)
    F = str(R)[2:]
    if len(F) == 1:
        F = "0" + F
        return F
    else:
        return F

def _decode_frame_payload(payload):
    if not HAS_PARSER:
        return None
    try:
        parsed = Parser().parse(payload.hex())
        decoded = {}
        for r in parsed:
            wt = r.wire_type
            if wt == "length_delimited":
                try:
                    sub = r.data.results
                    nested = {}
                    for sr in sub:
                        if sr.wire_type == "length_delimited":
                            try:
                                inner = sr.data.results
                                nested_inner = {}
                                for ir in inner:
                                    if ir.wire_type == "length_delimited":
                                        nested_inner[str(ir.field)] = {"data": "nested"}
                                    else:
                                        nested_inner[str(ir.field)] = {"data": ir.data}
                                nested[str(sr.field)] = nested_inner
                            except Exception:
                                nested[str(sr.field)] = {"data": str(sr.data)}
                        else:
                            nested[str(sr.field)] = {"data": sr.data}
                    decoded[str(r.field)] = nested
                except Exception:
                    decoded[str(r.field)] = {"data": str(r.data)}
            else:
                decoded[str(r.field)] = {"data": r.data}
        return decoded
    except Exception:
        return None

def _unwrapped_proto_field(container, key):
    if not isinstance(container, dict):
        return None
    value = container.get(str(key), container.get(key))
    while isinstance(value, dict) and "data" in value:
        value = value["data"]
    return value

def _friend_request_target(decoded, own_id=None):
    """Read the incoming UID from the legacy NGGL field-5 social envelope."""
    request = _unwrapped_proto_field(decoded, 5)
    if not isinstance(request, dict):
        return None
    try:
        own = str(int(own_id)) if own_id is not None else ""
    except (TypeError, ValueError, OverflowError):
        own = ""
    for field in (1, 2, 3, 4, 6):
        value = _unwrapped_proto_field(request, field)
        if isinstance(value, bool):
            continue
        if isinstance(value, int):
            value = str(value)
        elif isinstance(value, str):
            value = value.strip()
        else:
            continue
        if value.isdigit() and 6 <= len(value) <= 15 and value != own:
            return value
    return None

async def _confirm_friend_request(target, acct, tag):
    try:
        from friend_request_api import confirm_friend_request
        account_data = {
            "token": acct.get("jwt"),
            "server_url": acct.get("server_url"),
            "release_version": acct.get("release_version"),
            "account_id": acct.get("ingame_id"),
        }
        ok = await confirm_friend_request(target, account_data, tag=tag)
        if ok:
            _log(f"{tag} Friend-request confirmation response received.")
        else:
            _log(f"{tag} Friend-request confirmation was not verified.")
        return bool(ok)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        _log(f"{tag} Friend-request handler failed: {type(exc).__name__}")
        return False

def _schedule_friend_request_acceptance(ptype, decoded, acct, tag, seen_targets):
    if not AUTO_ACCEPT_FRIEND_REQUESTS or ptype != 0x06:
        return None
    target = _friend_request_target(decoded, acct.get("ingame_id"))
    if not target or target in seen_targets:
        return None
    seen_targets.add(target)
    _log(f"{tag} Incoming friend-request notification; attempting confirmation.")
    task = asyncio.create_task(_confirm_friend_request(target, acct, tag))
    _PENDING_FRIEND_ACCEPT_TASKS.add(task)
    task.add_done_callback(_PENDING_FRIEND_ACCEPT_TASKS.discard)
    return task


def _next_tcp_frame(buf):
    """Pop one gateway frame. xx19/xx14/xx15 (2B+4B len, capture) skipped:
    old 1B+4B parse made huge plen, buffer stuck, roster never parsed.
    0500/0300/0600 = 2B prefix + 3B BE len."""
    while True:
        if len(buf) < 5:
            return None
        if buf[1] in (0x19, 0x14, 0x15):
            if len(buf) < 6:
                return None
            bl = int.from_bytes(buf[2:6], "big")
            if bl > 65535:
                del buf[0]; continue
            if len(buf) < 6 + bl:
                return None
            del buf[:6 + bl]; continue
        if buf[1] == 0 and buf[0] not in (0x05, 0x03, 0x06):
            # 0b00 auth-ack etc: 2B prefix + 4B BE len (live head
            # 0b000000000a08d5b5 len15). Old code resync-searched past
            # it and could swallow/block the roster behind it.
            if len(buf) < 6:
                return None
            bl = int.from_bytes(buf[2:6], "big")
            if bl <= 0 or bl > 65535:
                del buf[0]; continue
            if len(buf) < 6 + bl:
                return None
            payload = bytes(buf[6:6 + bl]); ptype = buf[0]
            del buf[:6 + bl]
            return ptype, payload
        if buf[0] in (0x05, 0x03, 0x06) and buf[1] == 0:
            bl = int.from_bytes(buf[2:5], "big")
            if bl > 65535:
                del buf[0]; continue
            if len(buf) < 5 + bl:
                return None
            payload = bytes(buf[5:5 + bl]); ptype = buf[0]
            del buf[:5 + bl]
            return ptype, payload
        nxt = [i for i in (buf.find(b"\x05\x00"), buf.find(b"\x03\x00"), buf.find(b"\x06\x00")) if i > 0]
        if not nxt:
            if len(buf) > 65536:
                del buf[:-4]
            return None
        del buf[:min(nxt)]

def _raw_fields(data):
    out, i = {}, 0
    def rd():
        nonlocal i
        v = s = 0
        while i < len(data):
            b = data[i]; i += 1
            v |= (b & 127) << s
            if not b & 128:
                return v
            s += 7
        raise ValueError
    try:
        while i < len(data):
            tag = rd(); f, wt = tag >> 3, tag & 7
            if not f:
                break
            if wt == 0:
                out.setdefault(f, []).append(rd())
            elif wt == 2:
                ln = rd()
                if i + ln > len(data):
                    break
                out.setdefault(f, []).append(bytes(data[i:i+ln])); i += ln
            elif wt == 5:
                i += 4
            elif wt == 1:
                i += 8
            else:
                break
    except Exception:
        pass
    return out

def _find_team_code(payload, depth=0):
    """7-digit team_code field11 in roster (any subcmd, KAWSAR live parse).
    Old code only cmd==32, code-carrying roster ignored."""
    if depth > 4:
        return None
    for f, vals in _raw_fields(payload).items():
        for v in vals:
            if f == 11 and isinstance(v, (bytes, bytearray)):
                s = bytes(v).decode("utf-8", "ignore").strip()
                if s.isdigit() and len(s) == 7:
                    return s
            if isinstance(v, (bytes, bytearray)) and len(v) >= 2:
                r = _find_team_code(bytes(v), depth + 1)
                if r:
                    return r
    return None

def _extract_team_code(decoded, master_id):
    if not isinstance(decoded, dict):
        return None
    candidates = []
    r5 = decoded.get("5")
    if isinstance(r5, dict):
        for k in ("1", "2", "3", "4", "5", "6", "11"):
            v = r5.get(k)
            if isinstance(v, dict):
                v = v.get("data")
            if isinstance(v, (str, int)):
                candidates.append(str(v))
    for k in ("1", "2", "3"):
        v = decoded.get(k)
        if isinstance(v, dict):
            v = v.get("data")
        if isinstance(v, (str, int)):
            candidates.append(str(v))
    for c in candidates:
        if not c or c == str(master_id):
            continue
        if c.isdigit() and len(c) >= 12 and c != str(master_id):
            continue
        return c
    for c in candidates:
        if c and c != str(master_id):
            return c
    return None


def _scan_match_info(payload, depth=0, allow_nested_log=False):
    if payload is None or depth > 5:
        return None
    # Structured first: find field5 submessage {2:ip:port,3:hexkey,4:eyJ}
    # anywhere nested, so key comes from field3, not raw-scan guess.
    def _find5(data, d):
        if d > 5: return None
        try: fields = _raw_fields(data)
        except Exception: return None
        for vals in fields.values():
            for v in vals:
                if isinstance(v, (bytes, bytearray)):
                    b = bytes(v)
                    try:
                        sub = _raw_fields(b)
                        def _s(n):
                            for x in sub.get(n, []):
                                if isinstance(x, (bytes, bytearray)):
                                    try: return bytes(x).decode()
                                    except Exception: pass
                            return None
                        ip2, k3, t4 = _s(2), _s(3), _s(4)
                        if ip2 and ":" in ip2 and k3 and re.fullmatch(r"[0-9a-fA-F]{16,64}", k3) and len(k3) % 2 == 0 and t4 and t4.startswith("eyJ"):
                            return {"2": ip2.strip(), "3": k3, "4": t4, "42": "03421", "_structured": True}
                    except Exception: pass
                    r = _find5(b, d + 1)
                    if r: return r
        return None
    _structured = _find5(bytes(payload), 0)
    if _structured:
        return _structured
    try:
        _all = _scan_all_match_infos(bytes(payload))
        if _all:
            return _all[0]
    except Exception:
        pass
    if allow_nested_log and 500 < len(payload) <= 2500:
        try:
            _seen = globals().setdefault("_nested_log_seen", set())
            _sig = len(payload)
            if _sig not in _seen:
                _seen.add(_sig)
                def _summ(data, d=0):
                    if d > 3: return ""
                    try: flds = _raw_fields(data)
                    except Exception: return ""
                    parts=[]
                    for f, vals in sorted(flds.items()):
                        for v in vals[:3]:
                            if isinstance(v,(bytes,bytearray)):
                                sub=_summ(bytes(v),d+1) if len(v)>4 else ""
                                parts.append(f"{f}:bytes{len(v)}"+(f"[{sub}]" if sub else ""))
                            else:
                                parts.append(f"{f}:int")
                    return ",".join(parts[:20])
                print(f"  nested fields len={len(payload)}: {_summ(bytes(payload))}", flush=True)
        except Exception:
            pass
    # Raw scan must NOT complete assignment: wrong hex/token guesses
    # caused UDP decode-fail. Wait for structured field5 frame only.
    return None



def _assignment_from_subfields(sub):
    def _s(n):
        for x in sub.get(n, []):
            if isinstance(x, (bytes, bytearray)):
                try: return bytes(x).decode()
                except Exception: pass
        return None
    ip2, k3, t4 = _s(2), _s(3), _s(4)
    if not (ip2 and ":" in ip2 and k3 and t4):
        # xx00 len1332 frames: assignment in same submessage but
        # different field numbers. Accept any-field ip+eyJ+hexkey.
        strs=[]
        for vals in sub.values():
            for x in vals:
                if isinstance(x,(bytes,bytearray)):
                    try: strs.append(bytes(x).decode())
                    except Exception: pass
        ip2=next((x.strip() for x in strs if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}:\d{1,5}",x.strip())),None)
        t4=next((x for x in strs if x.startswith("eyJ") and len(x)>50),None)
        k3=next((x for x in strs if re.fullmatch(r"[0-9a-fA-F]{32}",x)),None) or next((x for x in strs if re.fullmatch(r"[0-9a-fA-F]{16,64}",x) and len(x)%2==0),None)
    if not (ip2 and re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}:\d{1,5}", ip2.strip())
            and k3 and re.fullmatch(r"[0-9a-fA-F]{16,64}", k3) and len(k3) % 2 == 0
            and t4 and t4.startswith("eyJ")):
        return None
    out = {"2": ip2.strip(), "3": k3, "4": t4, "42": "03421", "_structured": True}
    for f, vals in sub.items():
        if str(f) in out or not vals:
            continue
        v = vals[0]
        if isinstance(v, int):
            out[str(f)] = v
        elif isinstance(v, (bytes, bytearray)):
            try:
                s = bytes(v).decode()
                if s.isprintable() and len(s) <= 64:
                    out[str(f)] = s
            except Exception:
                pass
    return out

def _scan_all_match_infos(payload, depth=0, ancestors=()):
    """Every structured assignment in a frame (leader cmd5 may carry
    all players). Each carries uid candidates from ancestor/sibling
    fields so it can be distributed to its owner, never borrowed."""
    if payload is None or depth > 10:
        return []
    try:
        fields = _raw_fields(bytes(payload))
    except Exception:
        return []
    own = []
    for vals in fields.values():
        for v in vals:
            if isinstance(v, int) and v >= 100000:
                own.append(v)
            elif isinstance(v, (bytes, bytearray)):
                try:
                    s = bytes(v).decode().strip()
                    if s.isdigit() and len(s) >= 6:
                        own.append(int(s))
                except Exception:
                    pass
    direct = _assignment_from_subfields(fields)
    out, seen = [], set()
    if direct:
        # Do NOT return early: leader cmd5 (0300 len1676 live) carries
        # leader assignment at this level AND slave assignments nested /
        # repeated below. Early return gave slaves nothing.
        direct["_uid_candidates"] = list(dict.fromkeys(own + list(ancestors)))
        out.append(direct); seen.add((direct.get("2"), direct.get("3"), direct.get("4")))
    for vals in fields.values():
        for v in vals:
            if isinstance(v, (bytes, bytearray)) and len(v) >= 2:
                for item in _scan_all_match_infos(bytes(v), depth + 1, tuple(ancestors) + tuple(own)):
                    sig = (item.get("2"), item.get("3"), item.get("4"))
                    if sig not in seen:
                        seen.add(sig); out.append(item)
    return out

def _jwt_uid_candidates(token):
    out = []
    def _walk(x):
        if isinstance(x, bool):
            return
        if isinstance(x, int) and x >= 100000:
            out.append(x)
        elif isinstance(x, str) and x.strip().isdigit() and len(x.strip()) >= 6:
            out.append(int(x.strip()))
        elif isinstance(x, dict):
            for v in x.values(): _walk(v)
        elif isinstance(x, (list, tuple)):
            for v in x: _walk(v)
    try:
        _pl = decode_jwt_payload(token)
        # Known uid claims first: walking every int can pick match/other
        # ids and make distribution ambiguous/wrong.
        _known = []
        def _find_known(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    if str(k).lower() in ("account_id","accountid","uid","user_id","userid","ingame_id","in_game_id","player_id","playerid","sub","id"):
                        if isinstance(v, int) and v >= 100000: _known.append(v)
                        elif isinstance(v, str) and v.strip().isdigit() and len(v.strip()) >= 6: _known.append(int(v.strip()))
                    _find_known(v)
            elif isinstance(x, (list, tuple)):
                for v in x: _find_known(v)
        _find_known(_pl)
        if _known:
            return list(dict.fromkeys(_known))
        _walk(_pl)
    except Exception:
        pass
    return list(dict.fromkeys(out))

def _distribute_match_infos(holder, match_infos, source_tag, payload, source="frame"):
    """Leader cmd5 may contain every player's assignment while slaves
    only see structured=no on their own sockets. Distribute each by
    uid (JWT claim first, then frame uid field); unmatched/ambiguous
    assignments are logged once and never borrowed by another bot."""
    if not payload or not holder.get("start_sent"):
        return 0
    if source.rsplit("/cmd",1)[-1] in ("6","8","13"):
        return 0  # roster/queue frames carry no assignment
    uid_to_tag = holder.get("uid_to_tag") or {}
    if not uid_to_tag:
        return 0
    items = _scan_all_match_infos(payload)
    if items and (len(items) > 1 or source.endswith("/cmd5")):
        _sig = (source_tag, source, len(items))
        if holder.setdefault("distribute_log_sig", set()).isdisjoint({_sig}):
            holder["distribute_log_sig"].add(_sig)
            print(f"  {source_tag} assignment frame ({source}) carries {len(items)} assignments; distributing by uid")
    recorded = 0
    for item in items:
        jwt_tags = list(dict.fromkeys(uid_to_tag[u] for u in _jwt_uid_candidates(item.get("4")) if u in uid_to_tag))
        frame_tags = list(dict.fromkeys(uid_to_tag[u] for u in item.get("_uid_candidates", []) if u in uid_to_tag))
        _f1 = item.get("1")
        _f1_tag = uid_to_tag.get(_f1) if isinstance(_f1, int) else None
        if len(jwt_tags) == 1:
            target, how = jwt_tags[0], "jwt-uid"
        elif _f1_tag and (not jwt_tags or _f1_tag in jwt_tags):
            target, how = _f1_tag, "field1-uid"
        elif not jwt_tags and len(frame_tags) == 1:
            target, how = frame_tags[0], "frame-uid"
        else:
            _sig = (source_tag, source, tuple(jwt_tags), tuple(frame_tags))
            if holder.setdefault("distribute_unmatched_sig", set()).isdisjoint({_sig}):
                holder["distribute_unmatched_sig"].add(_sig)
                print(f"  {source_tag} assignment ({source}) uid unmatched/ambiguous jwt={jwt_tags} frame={frame_tags}; not borrowing")
            continue
        if target in match_infos:
            continue
        clean = {k: v for k, v in item.items() if not k.startswith("_uid")}
        print(f"  {target} assignment source={source} via={source_tag} matched_by={how} structured=yes")
        if _record_match_info(holder, match_infos, target, clean, source=f"{source}-distribute"):
            recorded += 1
    return recorded

def _assignment_value(minfo, key):
    v = (minfo or {}).get(str(key), (minfo or {}).get(key))
    return v.get("data") if isinstance(v, dict) else v

def _record_match_info(holder, match_infos, tag, minfo, source="frame", frame_info=None):
    """Original CS: every bot needs its OWN assignment token (field4 is
    the account JWT used by UDP 447/448); never borrow another bot's
    token. Server/mode/map/udp_key are match-wide and may be shared so
    a bot whose frame carried only its token (or only the server) can
    complete its assignment from its own later frames."""
    if frame_info is not None and holder.get("start_sent") and ((minfo or {}).get("_structured") or frame_info[1] == 5 or frame_info[0] not in (0x03, 0x05)):
        _pt, _cmd, _plen = frame_info
        print(f"  {tag} scan {_pt:02x}00 len={_plen} cmd={_cmd} "
              f"server={'yes' if _assignment_value(minfo, '2') else 'no'} "
              f"token={'yes' if _assignment_value(minfo, '4') else 'no'} "
              f"structured={'yes' if (minfo or {}).get('_structured') else 'no'}")
    if not minfo or not minfo.get("_structured"):
        # Wait for structured field5 frame; raw/partial guesses never complete.
        _sig=(tag,source,False)
        if holder.get("start_sent") and holder.setdefault("structured_log_sig",set()).isdisjoint({_sig}):
            holder["structured_log_sig"].add(_sig)
            print(f"  {tag} assignment structured=no ({source}) - waiting structured frame") if source != "info-gateway" else None
        return False
    # JWT uid parse is unreliable (live: own-connection cmd5 frame-uid
    # matched S1 but JWT candidates said non-squad, guard blocked match).
    # Trust frame-uid / own-connection assignment; JWT check is log-only.
    _tok = _assignment_value(minfo, "4")
    _uid_map = holder.get("uid_to_tag") or {}
    _own = [u for u, t in _uid_map.items() if t == tag]
    if _tok and _own and _uid_map:
        _cands = _jwt_uid_candidates(_tok)
        if _cands and _own[0] not in _cands:
            _owner = [_uid_map[u] for u in _cands if u in _uid_map]
            _sig = (tag, tuple(_owner), tuple(_cands[:3]))
            if holder.setdefault("wrong_token_sig", set()).isdisjoint({_sig}):
                holder["wrong_token_sig"].add(_sig)
                print(f"  {tag} assignment jwt_uid_match=False (jwt owner={_owner or 'non-squad'}) - trusting frame-uid/own connection, recording")
    shared = holder.setdefault("shared_assignment", {})
    partials = holder.setdefault("partial_assignments", {})
    merged = dict(partials.get(tag) or {})
    for k, v in minfo.items():
        if _assignment_value({k: v}, k) not in (None, ""):
            merged[str(k)] = v
    # publish match-wide fields (never field 4 token)
    for k in ("1", "2", "5", "6", "7", "8", "42"):  # field3 udp_key is per-bot own, never shared
        v = _assignment_value(merged, k)
        if v not in (None, ""):
            shared[k] = v
    for k in ("1", "2", "5", "6", "7", "8", "42"):  # field3 udp_key is per-bot own, never shared
        if _assignment_value(merged, k) in (None, "") and shared.get(k) not in (None, ""):
            merged[k] = shared[k]
    partials[tag] = merged
    server = _assignment_value(merged, "2")
    token = _assignment_value(merged, "4")
    key = _assignment_value(merged, "3")
    _sig = (bool(server), bool(token), bool(key))
    if holder.setdefault("assignment_scan_sig", {}).get(tag) != _sig:
        holder["assignment_scan_sig"][tag] = _sig
        print(f"  {tag} assignment scan ({source}): server={'yes' if server else 'no'} "
              f"token={'yes' if token else 'no'} key={'yes' if key else 'no'} structured=yes "
              f"mode={_assignment_value(merged, '7')} map={_assignment_value(merged, '6')}")
    if not (server and token and key):
        return False
    if tag in match_infos:
        return False
    match_infos[tag] = merged
    import hashlib as _hl
    _uid=[u for u,t in (holder.get("uid_to_tag") or {}).items() if t==tag]
    _jwt_ok=bool(_uid and _uid[0] in _jwt_uid_candidates(token))
    print(f"  {tag} Match found server=yes token=yes structured=yes uid={_uid[0] if _uid else '?'} jwt_uid_match={_jwt_ok} token_hash={_hl.sha256(str(token).encode()).hexdigest()[:8]} key_len={len(str(key))} key_hash={_hl.sha256(str(key).encode()).hexdigest()[:8]}")
    cb = holder.get("on_match_found")
    if cb:
        cb(tag, merged)
    return True

def _log_frame_after_start(holder, tag, ptype, cmd, plen):
    # Queue ack is GLOBAL: cmd10 (queue-start, any frame type e.g. f100)
    # or cmd11 (queue-searching, 0300) on ANY bot (leader or slave)
    # means the squad is in queue. Handle it before the start_sent gate
    # and before log dedupe, so a fast ack can never be missed and the
    # leader never re-sends start (re-start breaks the queue).
    _q={10:'queue-start',11:'queue-searching(0300)',8:'queue-cancel/team-update(0500)',13:'queue-update(0500)',6:'roster'}.get(cmd)
    if cmd in (10, 11):
        holder['queue_state']=_q
        holder['queue_cancelled']=False
        holder['queue_ack_at']=__import__('time').time()
    if cmd == 8 and (holder.get('queue_ack') or holder.get('start_sent')):
        # cmd8 = queue cancelled / team update AFTER queue start.
        # Handle BEFORE log dedupe: screenshot wait 2/2 cmd8 was deduped
        # (same sig seen in wait 1) so queue_cancelled never set and
        # watcher sat full wait. cmd13 after cmd8 must not clear this.
        holder['queue_state']=_q
        if not holder.get('queue_cancelled'):
            print(f"  Queue cancelled cmd8 ({tag} {ptype:02x}00 len={plen}) - will re-ready+start once")
        holder['queue_cancelled']=True
        holder['queue_cancelled_at']=__import__('time').time()
    if cmd == 13:
        holder['queue_state']=_q
    if cmd in (10, 11) and not holder.get('queue_ack'):
        holder['queue_ack']=True
        holder['queue_ack_by']=f"{tag} cmd{cmd} {ptype:02x}00"
        print(f"  Queue ack (global {tag} cmd{cmd} {ptype:02x}00) - queue started, waiting match-found max 60s, no re-start")
    if not holder.get("start_sent"):
        return
    seen = holder.setdefault("frame_cmd_log", {}).setdefault(tag, set())
    sig = (ptype, cmd)
    if sig in seen or len(seen) >= 12:
        return
    seen.add(sig)
    if cmd in (8,10,11,13):
        holder['queue_state']=_q
    print(f"  {tag} frame-after-start {ptype:02x}00 len={plen} cmd={cmd}" + (f" queue_state={_q}" if _q else ""))

def _match_info_from_frame(ptype, cmd, decoded, payload=None):
    is_matchmaking = (ptype == 0x03 and cmd == 5)
    is_reconnect = (ptype == 0x11 and cmd == 3)
    if cmd in (6, 8, 13):
        return None  # roster/dismiss frame: no assignment, no nested log spam
    if not (is_matchmaking or is_reconnect):
        _allow = ptype not in (0x03, 0x05) and payload is not None and 500 < len(payload) <= 2500
        return _scan_match_info(payload, allow_nested_log=_allow)

    def _extract(d):
        if not isinstance(d, dict):
            return None
        r5 = d.get("5") or d.get(5) or {}
        if not isinstance(r5, dict):
            return None
        ip_port = r5.get("2") or r5.get(2)
        udp_key = r5.get("3") or r5.get(3)
        token = r5.get("4") or r5.get(4)
        mcode = r5.get("42") or r5.get(42)
        if isinstance(ip_port, dict):
            ip_port = ip_port.get("data")
        if isinstance(udp_key, dict):
            udp_key = udp_key.get("data")
        if isinstance(token, dict):
            token = token.get("data")
        if isinstance(mcode, dict):
            mcode = mcode.get("data")
        if (isinstance(ip_port, str) and re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}:\d{1,5}", ip_port.strip())
                and isinstance(udp_key, str) and re.fullmatch(r"[0-9a-fA-F]{16,64}", udp_key) and len(udp_key) % 2 == 0
                and isinstance(token, str) and token.startswith("eyJ")):
            r5_clean = dict(r5)
            r5_clean["2"] = ip_port
            r5_clean["3"] = udp_key
            r5_clean["4"] = token
            # The live OB55 match-found (0300) frame carries only match_id/server/
            # udp_key/JWT as field5 subfields; it does NOT expose the UDP header
            # mask as field 42. Fall back to the reference default mask "03421"
            # so the assignment is usable instead of being discarded.
            r5_clean["42"] = str(mcode) if mcode is not None else "03421"
            r5_clean["_structured"] = True
            return r5_clean
        return None

    result = _extract(decoded)
    if result:
        return result

    if payload is not None:
        try:
            alt = parse_proto(payload)
            alt_norm = {}
            for k, vals in alt.items():
                for kind, v in vals:
                    if kind == "bytes":
                        try:
                            nested = parse_proto(bytes.fromhex(v))
                            alt_norm[str(k)] = {
                                str(nk): [{"data": nv} for _, nv in nv_list]
                                for nk, nv_list in nested.items()
                            }
                            break
                        except Exception:
                            pass
                    else:
                        alt_norm.setdefault(str(k), []).append({"data": v})
            return _extract(alt_norm) or _scan_match_info(payload)
        except Exception:
            pass
    return _scan_match_info(payload)

TCP_READY_TIMEOUT = 90.0
TCP_CONNECT_TIMEOUT = 10.0
TCP_STABLE_SECONDS = 1.0

class TcpSquadBarrier:
    def __init__(self, expected_ids):
        self.expected = {int(uid) for uid in expected_ids}
        self.connections = {}
        self.changed = asyncio.Event()
        self.generation = 0

    def register(self, uid, reader, writer):
        self.connections[int(uid)] = (reader, writer)
        self.generation += 1
        self.changed.set()

    def unregister(self, uid, writer):
        item = self.connections.get(int(uid))
        if item and item[1] is writer:
            del self.connections[int(uid)]
            self.generation += 1
            self.changed.set()

    def ready(self):
        for uid in self.expected:
            item = self.connections.get(uid)
            if (item is None or item[1].is_closing() or item[0].at_eof()
                    or getattr(item[0], "_eof", False)):
                return False
        return True

    async def wait_ready(self, timeout=TCP_READY_TIMEOUT, stable=TCP_STABLE_SECONDS):
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        ready_since = None
        last_generation = self.generation
        while True:
            now = loop.time()
            if last_generation != self.generation:
                ready_since = None
                last_generation = self.generation
            if self.ready():
                if ready_since is None:
                    ready_since = now
                if now - ready_since >= stable:
                    return True
            else:
                ready_since = None
            remaining = deadline - now
            if remaining <= 0:
                return False
            self.changed.clear()
            try:
                await asyncio.wait_for(self.changed.wait(), min(0.25, remaining))
            except asyncio.TimeoutError:
                pass


# NGGL timing helpers. These are timing variations, not proven ban prevention.
SAFE_PLAY_MODE = True
BYPASS_TIMING_JITTER = True
BYPASS_PACKET_JITTER = True
BYPASS_HELLO_DELAY = True
BYPASS_KA_JITTER = True


def bypass_jitter(base, spread=0.35):
    if not (SAFE_PLAY_MODE and BYPASS_TIMING_JITTER): return base
    return max(0.05, base + random.uniform(-spread, spread))


def bypass_packet_jitter(base, spread_ratio=0.35):
    if not (SAFE_PLAY_MODE and BYPASS_PACKET_JITTER): return base
    return max(0.1, base + random.uniform(-base * spread_ratio, base * spread_ratio))


def bypass_hello_delay():
    if not (SAFE_PLAY_MODE and BYPASS_HELLO_DELAY): return 0.0
    return random.uniform(0.05, 0.45)


def bypass_ka_jitter(base=3.0):
    if not (SAFE_PLAY_MODE and BYPASS_KA_JITTER): return base
    return max(2.5, base + random.uniform(-0.3, 0.3))


def bypass_human_reconnect_delay(attempt):
    if not (SAFE_PLAY_MODE and BYPASS_TIMING_JITTER): return min(15.0, 0.5 * (2 ** min(attempt-1, 5)))
    return min(15.0, 0.5 * (2 ** min(attempt-1, 5))) + random.uniform(0, 0.5)


async def _open_account_tcp(ip, port, auth_online, ka_bytes):
    reader, writer = await asyncio.wait_for(
        asyncio.open_connection(ip, int(port)), timeout=TCP_CONNECT_TIMEOUT)
    try:
        raw_sock = writer.get_extra_info("socket")
        if raw_sock:
            try:
                raw_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                raw_sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                raw_sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 131072)
                raw_sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 131072)
            except OSError:
                pass
        # KAWSAR working sequence: auth + immediate keepalive, no hello delay.
        # Auth-only (KAI style) got 0b00 then TCP EOF t=0.0s on BD gateway.
        writer.write(auth_online)
        await asyncio.wait_for(writer.drain(), timeout=TCP_CONNECT_TIMEOUT)
        writer.write(ka_bytes)
        await asyncio.wait_for(writer.drain(), timeout=TCP_CONNECT_TIMEOUT)
        if writer.is_closing() or reader.at_eof() or getattr(reader, "_eof", False):
            raise ConnectionError("TCP closed during startup")
        return reader, writer
    except BaseException:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        raise


async def _account_tcp_keepalive(writer, ka_bytes):
    try:
        while True:
            await asyncio.sleep(bypass_ka_jitter(3.0))
            writer.write(ka_bytes)
            await writer.drain()
    except asyncio.CancelledError:
        raise
    except Exception:
        writer.close()



async def _informational_gateway(acct, stop_evt=None, holder=None, match_infos=None, tag=None):
    """Capture ground truth: real client keeps BOTH gateways open -
    functional :39698 (0319/0519) and informational :39800 (1219).
    Rank bot only opened functional. Connect chat_server with ChaT
    packet + keepalive + drain, own credentials, non-blocking."""
    chat = str(acct.get("chat_server") or "")
    if ":" not in chat:
        return
    region = acct.get("region", REGION)
    ip, port = chat.rsplit(":", 1)
    try:
        auth_chat = await build_auth_packet(
            int(acct["ingame_id"]), acct["jwt"], acct["ts"],
            acct["key"], acct["iv"], region, "ChaT")
    except Exception:
        return
    ka = await send_keep_alive(region)
    attempt = 0
    while stop_evt is None or not stop_evt.is_set():
        writer = None; ka_task = None
        try:
            reader, writer = await _open_account_tcp(ip, port, auth_chat, ka)
            attempt = 0
            ka_task = asyncio.create_task(_account_tcp_keepalive(writer, ka))
            _ibuf = bytearray()
            while stop_evt is None or not stop_evt.is_set():
                chunk = await asyncio.wait_for(reader.read(65536), timeout=5.0)
                if not chunk:
                    raise ConnectionError("informational closed")
                # ALL frames scanned: assignment may arrive on the
                # informational gateway, not only functional.
                if (holder is not None and match_infos is not None and tag is not None
                        and holder.get("start_sent") and tag not in match_infos):
                    _ibuf.extend(chunk)
                    if len(_ibuf) > 262144:
                        del _ibuf[:-65536]
                    _mi = _scan_match_info(bytes(_ibuf))
                    _distribute_match_infos(holder, match_infos, tag, bytes(_ibuf), source='info-gateway')
                    _record_match_info(holder, match_infos, tag, _mi, source='info-gateway')
        except asyncio.CancelledError:
            raise
        except Exception:
            attempt += 1
        finally:
            if ka_task is not None:
                ka_task.cancel()
                await asyncio.gather(ka_task, return_exceptions=True)
            _it = locals().get("_info_task")
            if _it is not None:
                _it.cancel()
                await asyncio.gather(_it, return_exceptions=True)
            if writer is not None:
                writer.close()
                try: await writer.wait_closed()
                except Exception: pass
        try:
            await asyncio.sleep(min(15.0, 1.0 * attempt))
        except asyncio.CancelledError:
            raise


async def _fresh_slave_login(acct):
    """Single-session: NEVER re-login. Equip HTTP and TCP auth share
    the one MajorLogin JWT/key/iv/ts; a second MajorLogin kicks the
    gateway session (0b00 then EOF)."""
    print(f"  {acct['tag']} session reuse (single MajorLogin, no re-login)")
    return acct

async def slave_loop(acct, holder, match_infos, stop_evt):
    tag = acct["tag"]
    region = acct.get("region", REGION)
    ip, port = acct["game_server"].split(":")
    key, iv = acct["key"], acct["iv"]
    ingame_id = int(acct["ingame_id"])
    auth_online = await build_auth_packet(ingame_id, acct["jwt"], acct["ts"], key, iv, region, "OnLine")
    ka_bytes = await send_keep_alive(region)
    remote_version = _PLAY_VERSION
    barrier = holder["tcp_barrier"]
    friend_request_targets = set()
    reconnect_attempts = 0
    # Wait leader team_code first: slaves connecting before team exists
    # idle-wait and gateway closes them ("closed before team code").
    try:
        await asyncio.wait_for(holder["team_code_ready"].wait(), timeout=90)
    except asyncio.TimeoutError:
        print(f"  {tag} team code wait timeout; not connecting")
        return
    await asyncio.sleep(acct.get("_connect_delay", 0))  # sequential 1s apart
    while not stop_evt.is_set():
        writer = None
        ka_task = None
        try:
            await _fresh_slave_login(acct)
            region = acct.get("region", REGION)
            ip, port = acct["game_server"].split(":")
            key, iv = acct["key"], acct["iv"]
            ingame_id = int(acct["ingame_id"])
            # Auth ts MUST be the login server_time (acct["ts"]), exactly
            # like the leader. Fresh local epoch time made the gateway
            # reset slaves <0.5s after connect (leader stayed up).
            auth_online = await build_auth_packet(
                ingame_id, acct["jwt"], acct["ts"], key, iv, region, "OnLine")
            reader, writer = await _open_account_tcp(ip, port, auth_online, ka_bytes)
            barrier.register(ingame_id, reader, writer); holder.setdefault('uid_to_tag', {})[int(ingame_id)] = tag
            reconnect_attempts = 0
            _log(f"Tcp Connected => {acct.get('name', tag)}")
            print(f"  {tag} diag gw={ip}:{port} chat={acct.get('chat_server')} "
                  f"auth_prefix={auth_online[:2].hex()} auth_len={len(auth_online)} ts=login_server_time")
            ka_task = asyncio.create_task(_account_tcp_keepalive(writer, ka_bytes))
            # Keep waiting while this transport is alive; do not let an early
            # member time out while another account is still connecting.
            # Drain server frames while waiting (leader reads continuously;
            # slaves that never read get closed by the gateway).
            _pre_buf = bytearray()
            while not holder["team_code_ready"].is_set() and not stop_evt.is_set():
                if (writer.is_closing() or reader.at_eof()
                        or getattr(reader, "_eof", False) or ka_task.done()):
                    raise ConnectionError("TCP closed before team code")
                try:
                    chunk = await asyncio.wait_for(reader.read(65536), timeout=0.5)
                    if not chunk:
                        raise ConnectionError("TCP closed before team code")
                    _pre_buf.extend(chunk)
                    if len(_pre_buf) > 262144:
                        del _pre_buf[:-65536]
                except asyncio.TimeoutError:
                    pass
            if stop_evt.is_set():
                break
            team_code = holder["team_code"]
            writer.write(br_join_team_pkt(team_code, region, remote_version, key, iv))
            await writer.drain()
            _join_sent_at = time.time()
            print(f"  {tag} join sent teamcode={team_code} => {acct.get('name', tag)}")
            _w,_k,_iv,_reg,_uid = writer, key, iv, region, ingame_id
            async def _send_ready(_w=_w,_k=_k,_iv=_iv,_reg=_reg,_uid=_uid,_tag=tag):
                _w.write(br_ready_pkt(_uid, _reg, _k, _iv)); await _w.drain()
                print(f"  {_tag} ready op15 sent")
            holder.setdefault('ready_senders', {})[ingame_id] = _send_ready
            async def _send_groupstart(_w=_w,_k=_k,_iv=_iv,_reg=_reg,_uid=_uid,_tag=tag):
                _w.write(cs_groupstart_pkt(_uid, _reg, _k, _iv)); await _w.drain()
                print(f"  {_tag} groupstart 0319 sent own uid")
            holder.setdefault('groupstart_senders', {})[ingame_id] = _send_groupstart
            _info_task = asyncio.create_task(_informational_gateway(acct, stop_evt, holder, match_infos, tag))
            joined = False
            buf = bytearray(_pre_buf)  # scan pre-team frames too (S3 assignment)
            _pre_buf.clear()
            async def _mark_joined_ready(why):
                nonlocal joined
                if joined:
                    return
                joined = True
                holder["slave_joined"].add(ingame_id)
                print(f"  {tag} join confirm ({why})")
                print(f"  Joined {1 + len(holder['slave_joined'])}/{1 + len(holder.get('slave_total', holder['slave_joined']))} => {acct.get('name', tag)}")
                holder.setdefault('ready', set()).add(ingame_id)  # joined only; original CS sends NO ready op15
            while not stop_evt.is_set():
                # Fallback: no roster confirm in 10s -> ready anyway so the
                # leader start_watcher is not stuck sitting in team forever.
                if not joined and time.time() - _join_sent_at >= 10:
                    await _mark_joined_ready("no-confirm-10s-fallback")
                try:
                    chunk = await asyncio.wait_for(reader.read(65536), timeout=1.0)
                except asyncio.TimeoutError:
                    continue
                except Exception:
                    break
                if not chunk:
                    break
                buf.extend(chunk)
                if holder.get('start_sent') and tag not in match_infos:
                    _distribute_match_infos(holder, match_infos, tag, bytes(buf), source='raw-buffer')
                    _record_match_info(holder, match_infos, tag, _scan_match_info(bytes(buf)), source='raw-buffer')
                while True:
                    _fr = _next_tcp_frame(buf)
                    if _fr is None:
                        break
                    ptype, payload = _fr
                    plen = len(payload)
                    decoded = _decode_frame_payload(payload)
                    _sched = globals().get('_schedule_friend_request_acceptance')
                    if _sched:
                        _sched(ptype, decoded, acct, tag, friend_request_targets)
                    cmd = None
                    if isinstance(decoded, dict):
                        v = decoded.get("4")
                        if isinstance(v, dict):
                            v = v.get("data")
                        if isinstance(v, int):
                            cmd = v
                    # Roster scan: any 0500 roster frame, team_code in
                    # payload, or our own ingame_id anywhere in payload.
                    if not joined and ptype == 0x05 and (
                            plen >= 100
                            or _find_team_code(payload) == str(team_code)
                            or str(ingame_id).encode() in payload):
                        await _mark_joined_ready(f"roster frame 0500 len={plen} cmd={cmd}")
                    _log_frame_after_start(holder, tag, ptype, cmd, plen)
                    _distribute_match_infos(holder, match_infos, tag, payload, source=f"{ptype:02x}00/cmd{cmd}")
                    _record_match_info(holder, match_infos, tag, _match_info_from_frame(ptype, cmd, decoded, payload), source=f"{ptype:02x}00/cmd{cmd}", frame_info=(ptype, cmd, plen))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if not stop_evt.is_set():
                print(f"  {tag} TCP reconnect: {type(exc).__name__}: {exc}")
        finally:
            holder["slave_joined"].discard(ingame_id)
            holder.get('ready_senders', {}).pop(ingame_id, None); holder.get('groupstart_senders', {}).pop(ingame_id, None)
            _it = locals().get("_info_task")
            if _it is not None:
                _it.cancel()
                await asyncio.gather(_it, return_exceptions=True)
            if writer is not None:
                barrier.unregister(ingame_id, writer)
            if ka_task is not None:
                ka_task.cancel()
                await asyncio.gather(ka_task, return_exceptions=True)
            if writer is not None:
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass
        if not stop_evt.is_set():
            reconnect_attempts += 1
            await asyncio.sleep(bypass_human_reconnect_delay(reconnect_attempts))

async def _master_loop_gateways(acct, slave_ids, holder, match_infos, match_mode='CS'):
    """Gateway rotation: try every functional addr from GetLoginData
    until team_code arrives (0b00-only gateway = auth ok, create ignored)."""
    addrs = [a for a in (acct.get("game_servers") or [acct.get("game_server")]) if a and ":" in str(a)]
    for i, addr in enumerate(addrs or [acct.get("game_server")]):
        a2 = dict(acct); a2["game_server"] = addr
        print(f"  Leader gateway {i+1}/{len(addrs)} {addr} key_iv={'yes' if len(a2.get('key') or b'')==16 and len(a2.get('iv') or b'')==16 else 'NO'} ts={'yes' if a2.get('ts') else 'NO'}")
        await _master_loop_once(a2, slave_ids, holder, match_infos, match_mode)
        if holder.get("team_code") or holder.get("team_failed") and holder["team_failed"].is_set() and i == len(addrs)-1:
            break
        if holder.get("team_code"):
            break


async def master_loop(acct, slave_ids, holder, match_infos, match_mode='CS'):
    """Retry leader gateway up to 3x if TCP closes before team_code,
    so assignments check does not fire immediately on first close."""
    for _attempt in range(1, 4):
        await _master_loop_gateways(acct, slave_ids, holder, match_infos, match_mode) if 'match_mode' in _master_loop_gateways.__code__.co_varnames else await _master_loop_gateways(acct, slave_ids, holder, match_infos)
        if holder.get('team_code') or match_infos:
            return
        if _attempt < 3:
            print(f'  Leader no team_code attempt {_attempt}/3; reconnect in 2s (roster wait continues)')
            await asyncio.sleep(2)
    holder['team_failed'].set()

async def _master_loop_once(acct, slave_ids, holder, match_infos, match_mode='CS'):
    match_mode = normalize_match_mode(match_mode)
    tag = acct['tag']
    region = acct.get('region', REGION)
    ip, port = acct['game_server'].split(':')
    key, iv = (acct['key'], acct['iv'])
    jwt = acct['jwt']
    ingame_id = int(acct['ingame_id'])
    ts = acct['ts']
    slave_set = {int(x) for x in slave_ids}
    remote_version = _PLAY_VERSION
    auth_online = await build_auth_packet(ingame_id, jwt, ts, key, iv, region, 'OnLine')
    ka_bytes = await send_keep_alive(region)
    barrier = holder['tcp_barrier']
    writer = None
    ka_task = None
    start_task = None
    deadline = asyncio.get_running_loop().time() + TCP_READY_TIMEOUT
    _leader_info = asyncio.create_task(_informational_gateway(acct, None, holder, match_infos, tag))  # ChaT first, KAWSAR order
    reconnect_attempts = 0
    while writer is None and asyncio.get_running_loop().time() < deadline:
        try:
            reader, writer = await _open_account_tcp(ip, port, auth_online, ka_bytes)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f'  {tag} TCP reconnect: {type(exc).__name__}')
            reconnect_attempts += 1
            await asyncio.sleep(bypass_human_reconnect_delay(reconnect_attempts))
    if writer is None:
        print('  Leader TCP connection failed; team not created.')
        return
    barrier.register(ingame_id, reader, writer); holder.setdefault('uid_to_tag', {})[int(ingame_id)] = tag
    _log(f"Tcp Connected => {acct.get('name', tag)}")
    print(f"  {tag} diag gw={ip}:{port} chat={acct.get('chat_server')} "
          f"auth_prefix={auth_online[:2].hex()} auth_len={len(auth_online)} ts=login_server_time")
    ka_task = asyncio.create_task(_account_tcp_keepalive(writer, ka_bytes))
    _auth_sent_at = time.time()
    _ack_at = None
    _create_sent_at = None
    print('  Leader auth sent t=0.0s; waiting 0b00 auth-ack before team create')
    try:
        pass
    except BaseException:
        _li = locals().get('_leader_info')
        if _li is not None: _li.cancel()
        barrier.unregister(ingame_id, writer)
        ka_task.cancel()
        await asyncio.gather(ka_task, return_exceptions=True)
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        raise
    created = False
    _create_resent = 0
    _seen_prefixes = set()
    op31_sent = False
    buf = bytearray()

    async def _send_create(variant=1, why="ack"):
        nonlocal _create_sent_at
        writer.write(cs_create_squad_pkt(region, remote_version, key, iv, variant=variant))
        await writer.drain()
        _create_sent_at = time.time()
        print(f"  Team create packet sent ({why}) t={_create_sent_at-_auth_sent_at:.1f}s ack_t={(_ack_at-_auth_sent_at) if _ack_at else -1:.1f}s; waiting roster 15s")
    friend_request_targets = set()

    async def start_watcher():
        try:
            await asyncio.wait_for(holder['team_code_ready'].wait(), 90)
        except asyncio.TimeoutError:
            print('  Team code not received; retrying team creation in 5 seconds.')
            holder['team_failed'].set()
            return
        t0 = time.time()
        while time.time() - t0 < 15:
            if holder['slave_joined'] >= slave_set:
                break
            await asyncio.sleep(0.4)
        if not holder['slave_joined'] >= slave_set:
            print(f"  Leader start fallback: 15s after teamcode joined={len(holder['slave_joined'])}/{len(slave_set)} - starting anyway")
            holder['slave_joined'] |= slave_set
            holder.setdefault('ready', set()).update(slave_set)
        await asyncio.sleep(SETTLE_AFTER_ALL_JOIN)
        async def _leader_groupstart(try_no):
            try:
                writer.write(cs_groupstart_pkt(ingame_id, region, key, iv)); await writer.drain()
                print(f'  [M] groupstart 0319 sent leader only (try {try_no}/3)')
            except Exception:
                return False
            return True
        for _qtry in range(1, 4):
            if match_infos:
                return
            holder['queue_ack'] = False
            holder['queue_cancelled'] = False
            holder['_qlog_el'] = None
            print(f"  Joined {1 + len(holder.get('slave_joined', set()))}/4 - queue try {_qtry}/3: leader op9 + leader-only groupstart 0319, no ready")
            try:
                writer.write(br_start_squad_pkt(ingame_id, region, key, iv)); await writer.drain()
            except Exception:
                return
            print(f'  Match started (queue try {_qtry}/3, leader op9)')
            if not await _leader_groupstart(_qtry):
                return
            holder['start_sent'] = True
            _wt0 = time.time()
            while time.time() - _wt0 < 10:
                if holder.get('queue_ack') or match_infos:
                    break
                await asyncio.sleep(0.5)
            if not (holder.get('queue_ack') or match_infos):
                print(f'  No queue-ack/cmd10 in 10s (try {_qtry}/3)')
            else:
                _qdeadline = time.time() + 60
                print(f'  Queue started try {_qtry}/3 - waiting match-found max 60s state={holder.get("queue_state")}')
                while time.time() < _qdeadline and not match_infos:
                    if holder.get('queue_cancelled'):
                        print(f'  Queue cancelled cmd8 try {_qtry}/3 elapsed={60-(_qdeadline-time.time()):.0f}s')
                        break
                    _el = int(60 - (_qdeadline - time.time()))
                    if _el and _el % 15 == 0 and holder.get('_qlog_el') != _el:
                        holder['_qlog_el'] = _el
                        print(f'  Queue waiting {_el}s/60 try {_qtry}/3 state={holder.get("queue_state")} match_found={bool(match_infos)}')
                    await asyncio.sleep(0.5)
                if match_infos:
                    print(f'  Match found within {60-(_qdeadline-time.time()):.0f}s (try {_qtry}/3)')
                    return
                print(f'  No match-found in 60s try {_qtry}/3 state={holder.get("queue_state")}')
            if _qtry < 3 and not match_infos:
                print(f'  Queue retry {_qtry+1}/3: cancel + leader op9 + leader groupstart again')
                try:
                    writer.write(cs_groupcancel_pkt(ingame_id, region, key, iv)); await writer.drain()
                    print('  [M] groupcancel 0319 cmd4 sent')
                except Exception:
                    return
                await asyncio.sleep(2)
        print('  No match-found after 3 queue tries; round stops')
    start_task = asyncio.create_task(start_watcher())
    try:
        while True:
            try:
                chunk = await asyncio.wait_for(reader.read(65536), timeout=1.0)
            except asyncio.TimeoutError:
                _now = time.time()
                if _create_sent_at is None:
                    if _now - _auth_sent_at > 5:
                        try: await _send_create(1, "no-ack-5s-fallback")
                        except Exception: break
                    continue
                _el = _now - _create_sent_at
                if not holder['team_code'] and _el > 45:
                    print(f'  No roster/team_code in 45s after create t={_now-_auth_sent_at:.1f}s; gateway rotate/retry')
                    break
                if (not holder['team_code']) and ((_create_resent == 0 and _el > 15) or (_create_resent == 1 and _el > 30)):
                    _create_resent += 1
                    try: await _send_create(2 if _create_resent == 1 else 1, f"roster-wait-{int(_el)}s-resend")
                    except Exception: pass
                continue
            except Exception as _e:
                print(f'  Leader TCP closed t={time.time()-_auth_sent_at:.1f}s create_sent={_create_sent_at is not None} team_code={holder.get("team_code")} err={type(_e).__name__}')
                break
            if not chunk:
                print(f'  Leader TCP EOF t={time.time()-_auth_sent_at:.1f}s create_sent={_create_sent_at is not None} team_code={holder.get("team_code")}')
                break
            if not _seen_prefixes:
                print(f'  Leader raw frame {chunk[:2].hex()} len={len(chunk)} head={chunk[:8].hex()}')
            buf.extend(chunk)
            if holder.get('start_sent') and tag not in match_infos:
                _distribute_match_infos(holder, match_infos, tag, bytes(buf), source='raw-buffer')
                _record_match_info(holder, match_infos, tag, _scan_match_info(bytes(buf)), source='raw-buffer')
            while True:
                _fr = _next_tcp_frame(buf)
                if _fr is None:
                    break
                ptype, payload = _fr
                plen = len(payload)
                _pfx = f"{ptype:02x}00"
                if _pfx not in _seen_prefixes:
                    _seen_prefixes.add(_pfx)
                    print(f"  Leader frame {_pfx} len={plen}")
                decoded = _decode_frame_payload(payload)
                if ptype == 0x0b:
                    if _ack_at is None:
                        _ack_at = time.time()
                        print(f"  Leader 0b00 auth-ack t={_ack_at-_auth_sent_at:.1f}s fields={_raw_fields(payload)} field1={_raw_fields(payload).get(1)} payload_hex={payload.hex()}")
                    if _create_sent_at is None:
                        try: await _send_create(1, "after-0b00-ack")
                        except Exception: pass
                _schedule_friend_request_acceptance(ptype, decoded, acct, tag, friend_request_targets)
                cmd = None
                if isinstance(decoded, dict):
                    v = decoded.get('4')
                    if isinstance(v, dict):
                        v = v.get('data')
                    if isinstance(v, int):
                        cmd = v
                if ptype == 5 and isinstance(decoded, dict):
                    data = decoded.get('5', {})
                    if (not created) and (plen >= 100):
                        gid = None
                        if isinstance(data, dict):
                            g = data.get('1')
                            if isinstance(g, dict):
                                g = g.get('data')
                            if isinstance(g, int):
                                gid = g
                        if gid is None:
                            gid = ingame_id
                        created = True
                        holder['group_id'] = gid
                    if not holder['team_code']:
                        tc_val = _find_team_code(payload) or _extract_team_code(decoded, ingame_id)
                        if tc_val:
                            holder['team_code'] = tc_val
                            holder['team_code_ready'].set()
                            print(f'  Teamcode => {tc_val} roster_t={time.time()-_auth_sent_at:.1f}s')
                    if created and (not op31_sent) and holder['group_id']:
                        op31_sent = True
                        try:
                            p31 = await send_op31(holder['group_id'], region, key, iv)
                            writer.write(p31)
                            await writer.drain()
                        except Exception:
                            pass
                    if cmd == 10 and not holder.get('queue_ack'):
                        holder['queue_ack'] = True
                        print('  Queue ack (server cmd10) - queue started, waiting match-found')
                    if ptype == 5 and cmd == 9 and not holder.get('queue_ack'):
                        holder['queue_ack'] = True
                        print('  Queue ack (0500 subcmd9) - waiting match-found')
                _log_frame_after_start(holder, tag, ptype, cmd, plen)
                _distribute_match_infos(holder, match_infos, tag, payload, source=f"{ptype:02x}00/cmd{cmd}")
                _record_match_info(holder, match_infos, tag, _match_info_from_frame(ptype, cmd, decoded, payload), source=f"{ptype:02x}00/cmd{cmd}", frame_info=(ptype, cmd, plen))
    finally:
        start_task.cancel()
        try:
            await start_task
        except asyncio.CancelledError:
            pass
        barrier.unregister(ingame_id, writer)
        ka_task.cancel()
        await asyncio.gather(ka_task, return_exceptions=True)
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass

async def _try_login_with_region(rec, account_region, tag):
    uid = rec.get("uid")
    password = rec.get("pass") or rec.get("password")
    rec["open_id"] = None; rec["access_token"] = None; rec["platform"] = None  # fresh login, no cache
    open_id = rec.get("open_id")
    access_token = rec.get("access_token")
    platform = rec.get("platform")

    if not open_id or not access_token:
        open_id, access_token, platform = await get_guest_token(uid, password)
        rec["open_id"] = open_id
        rec["access_token"] = access_token
        rec["platform"] = platform
    platform = int(platform or 4)

    cfg_local = build_region_cfg(account_region)

    login = None
    last_err = None
    for attempt in range(1, 5):
        try:
            login = await asyncio.to_thread(major_login, tag, open_id,
                                            access_token, cfg_local, platform, account_region)
            break
        except Exception as e:
            last_err = e
            await asyncio.sleep(min(2.0 * attempt, 10.0))
    if login is None:
        raise RuntimeError(f"{tag} major_login gave up: {last_err}")

    payload = decode_jwt_payload(login["jwt"]) if login.get("jwt") else {}
    lock_reg = (payload.get("lock_region") or "").upper()

    if lock_reg and lock_reg != account_region:
        account_region = lock_reg
        cfg_local = build_region_cfg(lock_reg)
        login = await asyncio.to_thread(major_login, tag, open_id,
                                        access_token, cfg_local, platform, lock_reg)

    ld = await asyncio.to_thread(get_login_data, tag, open_id, access_token,
                                 cfg_local, platform, login["jwt"])
    return {
        "tag": tag, "uid": uid, "ingame_id": login["account_id"],
        "open_id": open_id, "access_token": access_token, "jwt": login["jwt"],
        "key": _to_bytes(login.get("aes_key") or b""),
        "iv": _to_bytes(login.get("aes_iv") or b""),
        "ts": login.get("server_time", 0),
        "game_server": ld["game_server"], "game_servers": ld.get("game_servers") or [ld["game_server"]],
        "chat_server": ld["chat_server"],
        "server_url": login.get("game_url"), "name": rec.get("name", "?"),
        "cfg": cfg_local,
        "region": account_region,
    }

async def login_account(rec, cfg, tag):
    account_region = (rec.get("region") or REGION).upper()
    attempts = [account_region]
    for fallback in ("IND", "BD", "ME", "SG", "ID", "TH", "VN", "PK"):
        if fallback not in attempts:
            attempts.append(fallback)
    last_err = None
    for reg in attempts:
        try:
            acct = await _try_login_with_region(rec, reg, tag)
            if reg != account_region:
                rec["region"] = reg
            return acct
        except Exception as e:
            last_err = e
            if "implausible result" in str(e) or "HTTP" in str(e):
                rec["open_id"] = None
                rec["access_token"] = None
                rec["platform"] = None
                continue
            raise
    raise RuntimeError(f"{tag} login failed for all regions: {last_err}")

async def get_guest_token(uid, password, max_retries=6):
    url = "https://100067.connect.garena.com/oauth/guest/token/grant"
    versions = ['4.0.18P6', '4.0.19P7', '4.0.20P1', '4.1.0P3', '4.1.5P2', '4.2.1P8',
                '4.2.3P1', '5.0.1B2', '5.0.2P4', '5.1.0P1', '5.2.0B1', '5.2.5P3',
                '5.3.0B1', '5.3.2P2', '5.4.0P1', '5.4.3B2', '5.5.0P1', '5.5.2P3']
    models = ['SM-A125F', 'SM-A225F', 'SM-A325M', 'SM-A515F', 'SM-A725F', 'SM-M215F', 'SM-M325FV',
              'Redmi 9A', 'Redmi 9C', 'POCO M3', 'POCO M4 Pro', 'RMX2185', 'RMX3085',
              'moto g(9) play', 'CPH2239', 'V2027', 'OnePlus Nord', 'ASUS_Z01QD']
    android_versions = ['9', '10', '11', '12', '13', '14']
    languages = ['en-US', 'es-MX', 'pt-BR', 'id-ID', 'ru-RU', 'hi-IN']
    countries = ['USA', 'MEX', 'BRA', 'IDN', 'RUS', 'IND']
    ua = (f"GarenaMSDK/{random.choice(versions)}({random.choice(models)};"
          f"Android {random.choice(android_versions)};"
          f"{random.choice(languages)};{random.choice(countries)};)")
    headers = {
        "Host": "100067.connect.garena.com",
        "User-Agent": ua,
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "close",
    }
    data = {
        "uid": _normalize_uid(uid), "password": password,
        "response_type": "token", "client_type": "2",
        "client_secret": SECRET, "client_id": "100067",
    }
    last_err = None
    for attempt in range(1, max_retries + 1):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, headers=headers, data=data) as r:
                    if r.status != 200:
                        last_err = f"HTTP {r.status}"
                        await asyncio.sleep(min(2.0 * attempt, 10.0))
                        continue
                    j = await r.json()
                    oid = j.get("open_id")
                    tok = j.get("access_token")
                    plat = j.get("platform", 4)
                    if oid and tok:
                        return oid, tok, int(plat or 4)
                    last_err = f"missing fields: {j}"
        except Exception as e:
            last_err = str(e)
        await asyncio.sleep(min(2.0 * attempt, 10.0))
    raise RuntimeError(f"guest token grant failed: {last_err}")

# Wait for every local CS worker and TCP cleanup before returning.
MATCH_ASSIGNMENT_TIMEOUT = 180.0
MATCH_RETRY_DELAY = 5.0
REQUEUE_MIN_DELAY = 1.0  # Existing CS delay range.
REQUEUE_MAX_DELAY = 15.0

def next_requeue_delay(rng=random, match_mode="CS"):
    normalize_match_mode(match_mode)
    return rng.uniform(REQUEUE_MIN_DELAY, REQUEUE_MAX_DELAY)

def squad_completion_result(expected_tags, reasons, evidence):
    expected = set(expected_tags)
    if not expected or set(reasons) != expected:
        return "unconfirmed"
    if all(reasons[t] == "match_end_103" for t in expected):
        return "confirmed_103"
    allowed = {"match_end_103", "nggl_death_or_end_107", "udp_disconnect", "udp_inactive"}
    if any(reasons[t] not in allowed for t in expected):
        return "unconfirmed"
    # Distinguish a locally observed match from a failed startup. Either way
    # a failed attempt may be retried, but it must not count as a played round.
    if not all(evidence.get(t, {}).get("seen_match_state") for t in expected
               if reasons[t] not in ("match_end_103", "nggl_death_or_end_107")):
        return "unconfirmed"
    return "local_sessions_ended_unconfirmed"


async def run_homeruse_cs_session(account, assignment, done):
    """Run each original homeruse session in its own isolated child process."""
    def field(key, default=None):
        value = assignment.get(str(key), assignment.get(key, default))
        return value.get('data', default) if isinstance(value, dict) else value
    payload = {
        'tag': account['tag'], 'account_id': account['ingame_id'],
        'server_ip_port': field(2), 'udp_key': field(3), 'join_token': field(4),
        'match_code': str(field(42)), 'match_id': field(1, 0) or 0,
        'game_mode': assignment_mode(field(7), CS_MODE_ID),
        'map_id': field(6, 1) or 1, 'match_mode': field(8, 6) or 6,
        'sleep_ms': field(5, 0) or 0, 'region': account['region'],
        'client_version': _PLAY_VERSION,
        'release_version': account.get('release_version', ''),
        'server_url': account.get('server_url', ''),
        'access_token': account.get('access_token', ''),
    }
    from pathlib import Path
    worker = Path(__file__).resolve().parent / 'homer_player' / 'homer_worker.py'
    proc = await asyncio.create_subprocess_exec(sys.executable, '-u', str(worker),
              cwd=str(worker.parent), stdin=asyncio.subprocess.PIPE)
    try:
        proc.stdin.write((json.dumps(payload) + '\n').encode())
        await proc.stdin.drain()
        proc.stdin.close()
        await proc.stdin.wait_closed()
        try:
            code = await asyncio.wait_for(proc.wait(), timeout=3000.0)
        except asyncio.TimeoutError:
            code = None
            print(f"  [HOMERUSE] {account['tag']} safety timeout; match end unconfirmed")
        reason = 'match_end_103' if code == 0 else 'reference_session_unconfirmed'
        done.setdefault('reasons', {})[account['tag']] = reason
        done.setdefault('end_evidence', {})[account['tag']] = {'seen_match_state': code == 0}
    finally:
        if proc.returncode is None:
            try: proc.terminate()
            except ProcessLookupError: pass
            try: await asyncio.wait_for(proc.wait(), 5)
            except asyncio.TimeoutError:
                try: proc.kill()
                except ProcessLookupError: pass
                await proc.wait()


async def run_one_squad(batch, region_hint=None, match_mode='CS'):
    if not batch:
        return
    try:
        match_mode = normalize_match_mode(match_mode)
    except ValueError as exc:
        print(f'  Invalid match mode: {exc}')
        return False
    expected_game_mode = CS_MODE_ID
    expected_map_id = CS_MAP_ID
    if region_hint:
        cfg = build_region_cfg(region_hint)
    else:
        cfg = build_region_cfg(batch[0].get('region', REGION))
    logged_in = []
    for i, rec in enumerate(batch):
        tag = '[M]' if i == 0 else f'[S{i}]'
        try:
            if rec.get('jwt') and rec.get('key') and rec.get('ts'):
                acct = dict(rec); print(f'  {tag} session reuse (equip+TCP same MajorLogin)')
            else:
                acct = await login_account(rec, cfg, tag)
            acct['tag'] = tag; acct['_rec'] = rec; acct['_cfg'] = cfg
            acct['_connect_delay'] = max(0, i - 1) * 1.0
            logged_in.append(acct)
        except Exception as exc:
            print(f'  {tag} login failed: {type(exc).__name__}')
        await asyncio.sleep(1.5)
    if len(logged_in) != len(batch) or len(logged_in) < 2:
        print('  Not all squad accounts logged in; stopping.')
        return False
    master = logged_in[0]
    slaves = logged_in[1:]
    slave_ids = [int(s['ingame_id']) for s in slaves]
    squad_ids = [int(a['ingame_id']) for a in logged_in]
    print(f"  Team Leader => {master.get('name', '?')}")
    holder = {'group_id': None, 'team_code': None, 'team_code_ready': asyncio.Event(), 'team_failed': asyncio.Event(), 'slave_joined': set(), 'ready': set(), 'queue_ack': False, 'slave_total': set(slave_ids), 'master_id': None, 'tcp_barrier': TcpSquadBarrier(squad_ids)}
    match_infos = {}
    slave_stop = asyncio.Event()
    squad_done = {'event': asyncio.Event(), 'count': 0, 'total': len(logged_in), 'started_at': time.time()}
    udp_tasks = {}
    _first_udp_at = [None]
    def _on_match_found(tag, minfo):
        if tag in udp_tasks:
            return
        acct = next((a for a in logged_in if a['tag'] == tag), None)
        if acct is None:
            print(f"  {tag} assignment received but account not found; UDP not started")
            return
        def _uu(v):
            return v.get('data') if isinstance(v, dict) else v
        print(f"  {tag} assignment: server={_uu(minfo.get('2'))} mode={_uu(minfo.get('7'))} map={_uu(minfo.get('6'))}")
        print(f"  [UDP] {tag} UDP task start (per-bot, not waiting all 4)")
        if _first_udp_at[0] is None:
            _first_udp_at[0] = time.monotonic()
        udp_tasks[tag] = asyncio.create_task(run_homeruse_cs_session(acct, minfo, squad_done))
    holder['on_match_found'] = _on_match_found
    slave_tasks = [asyncio.create_task(slave_loop(s, holder, match_infos, slave_stop)) for s in slaves]
    master_task = asyncio.create_task(master_loop(master, slave_ids, holder, match_infos, match_mode=match_mode))
    expected_tags = [a['tag'] for a in logged_in]
    deadline = time.monotonic() + MATCH_ASSIGNMENT_TIMEOUT
    try:
        while time.monotonic() < deadline:
            if holder['team_failed'].is_set():
                break
            if all((t in match_infos for t in expected_tags)):
                break
            if udp_tasks and _first_udp_at[0] and time.monotonic() - _first_udp_at[0] > 90 and not holder.get('_assignment_wait_logged'):
                holder['_assignment_wait_logged'] = True
                print(f"  UDP already started for {sorted(udp_tasks)}; missing {[t for t in expected_tags if t not in match_infos]}; slave TCP readers stay alive, waiting assignments until deadline")
            if master_task.done() and not match_infos:
                try:
                    master_task.result()
                except asyncio.CancelledError:
                    pass
                except Exception as exc:
                    print(f'  Leader connection/team error: {type(exc).__name__}: {exc}')
                break
            await asyncio.sleep(0.5)
    except asyncio.CancelledError:
        slave_stop.set()
        for task in slave_tasks + [master_task]:
            task.cancel()
        await asyncio.gather(*slave_tasks + [master_task], return_exceptions=True)
        raise
    missing = [t for t in expected_tags if t not in match_infos]
    if missing and udp_tasks:
        print(f"  Missing assignments {missing} but UDP running for {sorted(udp_tasks)}; continuing match for joined bots")
        missing = []
    if missing:
        slave_stop.set()
        for t in slave_tasks + [master_task]:
            t.cancel()
        await asyncio.gather(*slave_tasks + [master_task], return_exceptions=True)
        print(f"  Match not reached (team_code={holder.get('team_code')}); missing assignments for: {', '.join(missing)}; stopping.")
        return False
    # squad_done/udp_tasks already created per-bot on match-found
    tcp_tasks = slave_tasks + [master_task]
    result = False
    try:

        def _u(v):
            return v.get('data') if isinstance(v, dict) else v
        assignments = [match_infos[a['tag']] for a in logged_in if a['tag'] in match_infos]
        endpoints = {_u(r['2']) for r in assignments}
        ids = {str(_u(r.get('1'))) for r in assignments if _u(r.get('1')) not in (None, '', 0)}
        if len(endpoints) != 1 or len(ids) > 1:
            print('  Squad assignments disagree; stopping without joining.')
            return False
        modes = [_u(r.get('7')) for r in assignments]
        resolved_modes = [assignment_mode(value, expected_game_mode) for value in modes]
        if any((value != expected_game_mode for value in resolved_modes)):
            print(f'  Assignment does not match selected {match_mode}; refusing UDP join.')
            return False
        if any((value in (None, '', 0, '0') for value in modes)):
            print(f'  Assignment mode missing; defaulting to {match_mode} mode {expected_game_mode}.')
        differing = [a['tag'] for a, r in zip([a for a in logged_in if a['tag'] in match_infos], assignments) if str(_u(r.get('8')) or '') not in ('6', '')]
        if differing:
            print(f'  Ranked type field differs from 6 for {differing}; forcing CS RANK join (ranked type 6).')
        for a, r5 in zip([a for a in logged_in if a['tag'] in match_infos], assignments):
            server_ip_port = _u(r5['2'])
            udp_key = _u(r5['3'])
            join_token = _u(r5['4'])
            match_code = str(_u(r5['42']))
            real_match_id = _u(r5.get('1')) or 0
            real_map_id = _u(r5.get('6')) or expected_map_id
            real_game_mode = assignment_mode(_u(r5.get('7')), expected_game_mode)
            real_match_mode = _u(r5.get('8')) or 1
            real_sleep_ms = _u(r5.get('5')) or 0
            print(f"  {a['tag']} assignment: mode={real_game_mode} match_mode={real_match_mode} map={real_map_id}")
            udp_tasks.setdefault(a['tag'], asyncio.create_task(run_homeruse_cs_session(a, r5, squad_done)))
        print('  Match Post')
        session_results = await asyncio.gather(*udp_tasks.values(), return_exceptions=True)
        reasons = squad_done.get('reasons', {})
        if any((isinstance(x, BaseException) for x in session_results)):
            print(f'  One or more UDP sessions failed; retry required: {reasons}')
            return False
        outcome = squad_completion_result(expected_tags, reasons, squad_done.get('end_evidence', {}))
        result = outcome != 'unconfirmed'
        if outcome == 'local_sessions_ended_unconfirmed':
            print('  All local sessions ended. Server match end is NOT confirmed; next round is allowed by the selected retry policy.')
        elif not result:
            print(f'  Match start/end unconfirmed: {reasons}; attempt will not count as a completed round.')
        else:
            print('  Match end indicated by cmd 103 for every account.')
        return result
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        print(f'  Squad run error: {type(exc).__name__}: {exc}')
        return False
    finally:
        for task in udp_tasks.values():
            if not task.done():
                task.cancel()
        await asyncio.gather(*udp_tasks.values(), return_exceptions=True)
        slave_stop.set()
        for task in tcp_tasks:
            task.cancel()
        await asyncio.gather(*tcp_tasks, return_exceptions=True)

async def run_squad_game(accounts, region_hint=None, retry_failures=False, match_mode='CS'):
    match_mode = normalize_match_mode(match_mode)
    try:
        with open(UDP_LOG_FILE, 'w', encoding='utf-8') as f:
            f.write(f'# {datetime.now().isoformat()}\n')
    except Exception:
        pass
    if not accounts:
        return False
    batches = [accounts[i:i + SQUAD_PLAYERS] for i in range(0, len(accounts), SQUAD_PLAYERS)]
    if any((len(batch) < 2 for batch in batches)):
        print('  Each squad needs at least two accounts; cannot start a one-account batch.')
        return False
    for batch_index, batch in enumerate(batches):
        if batch_index:
            delay = next_requeue_delay(match_mode=match_mode)
            print(f'  Waiting {delay:.1f} seconds after the previous squad sessions closed.')
            await asyncio.sleep(delay)
        attempt = 0
        while True:
            attempt += 1
            try:
                if await run_one_squad(batch, region_hint=region_hint, match_mode=match_mode):
                    break
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                print(f'  Squad attempt failed: {type(exc).__name__}')
            if not retry_failures:
                return False
            print(f'  Match attempt {attempt} failed or was unconfirmed; retrying the same squad in {MATCH_RETRY_DELAY:g} seconds. Server-side match state may be unknown.')
            await asyncio.sleep(MATCH_RETRY_DELAY)
    return True

async def start_match_interactive():
    match_mode = 'CS'
    accounts = load_accounts()
    if len(accounts) < 2:
        print(f'  X Need at least 2 accounts (found {len(accounts)})')
        return
    while True:
        try:
            raw = input('  How many matches to run? (1-10000): ').strip()
            match_limit = int(raw)
            if 1 <= match_limit <= 10000:
                break
            print('  ! Enter a number between 1 and 10000')
        except ValueError:
            print('  ! Enter a valid whole number')
        except (EOFError, KeyboardInterrupt):
            print('  Match automation cancelled')
            return
    print(f'  Auto Match enabled: {match_limit} rounds. Press Ctrl+C to stop.')
    print('  WARNING: disconnects/retries do not prove server match completion; IDs may overlap or go offline.')
    for round_no in range(1, match_limit + 1):
        print(f'\n  ===== Match {round_no}/{match_limit} =====')
        try:
            completed = await run_squad_game(accounts, retry_failures=True, match_mode=match_mode)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f'  ! Match {round_no} error: {exc}')
            completed = False
        if not completed:
            print('  Automatic matches stopped: the squad could not be run.')
            return
        if round_no < match_limit:
            delay = next_requeue_delay()
            print(f'  Next match starting {delay:.1f} seconds after local sessions closed...')
            await asyncio.sleep(delay)
    print(f'  Auto Match finished: {match_limit} rounds attempted.')

def main_menu():
    while True:
        print()
        print("                Anurag Glory")
        print()
        print("  1. Gen Accounts")
        print("  2. Join Guild")
        print("  3. Start Match")
        print()
        try:
            choice = input("  > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if choice == "1":
            try:
                generate_accounts_interactive()
            except Exception as e:
                print(f"  X {e}")
        elif choice == "2":
            try:
                asyncio.run(join_clan_interactive())
            except Exception as e:
                print(f"  X {e}")
        elif choice == "3":
            try:
                asyncio.run(start_match_interactive())
            except Exception as e:
                print(f"  X {e}")
        else:
            print(f"  ! Invalid choice")
        print()
        try:
            input("  Press Enter to continue...")
        except (EOFError, KeyboardInterrupt):
            break

if __name__ == "__main__":
    try:
        main_menu()
    except KeyboardInterrupt:
        print("\n  interrupted")
