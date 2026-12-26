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
import socket
import struct
import threading
import traceback
import math
from datetime import datetime

import aiohttp
import requests
import urllib3
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

import MajorloginReqBuild_pb2
import PorTs_pb2
from MajorloginResp_pb2 import MajorLoginRes as MajorLoginResponse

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

REGION = "BD"
LANG_CODE = "bn"

SETTLE_AFTER_ALL_JOIN = 1.5
SQUAD_PLAYERS = 4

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

MOVE_HZ = 10.0
MOVE_INTERVAL = 1.0 / MOVE_HZ
DASH_VEL = 501
STEP_PER_TICK = DASH_VEL / (MOVE_HZ * 0.1)
STICK_DIST = 150.0
CHASE_Y_LERP = 0.5
POSE_STANDING = 0
POSE_DASHING = 2
CMD_PLAYER_STATE_UPLOAD = 2001
CHAT_FOLLOW_TRIGGERS = (1, 2)

JHUND_MAX_AGE = 10.0
JHUND_DASH_DIST = 6000.0
JHUND_SLOT_MIN = 120.0
JHUND_SLOT_MAX = 260.0
LEADER_DEADZONE = 220.0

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


def _jxe_login_fields(access_token, open_id, region, server_time_str, rand_ad_id, rand_ip):
    """MajorLogin request fields, ported from the JXE app.py get_payload."""
    reg = str(region or "IND").upper()
    if reg in ("IND", "IN"):
        return {
            3: server_time_str,
            4: "free fire",
            5: 1,
            7: "1.135.3",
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
        3: server_time_str, 4: "free fire", 5: 1, 7: "1.135.3",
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
                               f"Google|{uuid.uuid4()}", _jxe_mini_random_ip(region))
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
    r = requests.post(url, data=plain, headers=headers, timeout=20)
    if r.status_code != 200:
        raise RuntimeError(f"MajorLogin HTTP {r.status_code}")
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
            # Pin the login client_version to the hardcoded seed (1.132.13);
            # never let ver.php override it. Other negotiated fields (cdn, sign) kept.
            if v and k != "remote_version":
                cfg[k] = v
    except Exception:
        pass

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

CRC7_TABLE = bytes([
    0,9,18,27,36,45,54,63,72,65,90,83,108,101,126,119,25,16,11,2,61,52,47,38,
    81,88,67,74,117,124,103,110,50,59,32,41,22,31,4,13,122,115,104,97,94,87,
    76,69,43,34,57,48,15,6,29,20,99,106,113,120,71,78,85,92,100,109,118,127,
    64,73,82,91,44,37,62,55,8,1,26,19,125,116,111,102,89,80,75,66,53,60,39,
    46,17,24,3,10,86,95,68,77,114,123,96,105,30,23,12,5,58,51,40,33,79,70,
    93,84,107,98,121,112,7,14,21,28,35,42,49,56,65,72,83,90,101,108,119,126,
    9,0,27,18,45,36,63,54,88,81,74,67,124,117,110,103,16,25,2,11,52,61,38,
    47,115,122,97,104,87,94,69,76,59,50,41,32,31,22,13,4,106,99,120,113,78,
    71,92,85,34,43,48,57,6,15,20,29,37,44,55,62,1,8,19,26,109,100,127,118,73,
    64,91,82,60,53,46,39,24,17,10,3,116,125,102,111,80,89,66,75,23,30,5,12,
    51,58,33,40,95,86,77,68,123,114,105,96,14,7,28,21,42,35,56,49,70,79,84,
    93,98,107,112,121,
])

_DELTA = 0x9E3779B9
_ROUNDS = 16
_FIELD_SIZES = {0: 1, 1: 2, 2: 2, 3: 1, 4: 2}
_FIELD_NAMES = {0: "sendOption", 1: "cmd", 2: "orderId", 3: "flags", 4: "length"}

HDR_RELIABLE = 10
UDP_HEAD_AND_ENCRY_SIZE = 40
MTU_LIMIT = 1300
_SALT_LEN, _ZERO_LEN = 2, 7

def optimize_udp_socket(sock):
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 262144)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 262144)
    except Exception:
        pass

async def crc7_buff(crc, buf):
    c = crc & 0x7F
    for b in buf:
        c = CRC7_TABLE[((2 * (c & 0xFF)) ^ (b & 0xFF)) & 0xFF] & 0x7F
    return c & 0x7F

async def uleb_encode(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            b |= 0x80
        out.append(b)
        if not n:
            break
    return bytes(out)

async def tea_enc(v0, v1, k0, k1, k2, k3):
    s = 0
    for _ in range(_ROUNDS):
        s = (s + _DELTA) & 0xFFFFFFFF
        v0 = (v0 + (((((v1 << 4) & 0xFFFFFFFF) + k0) & 0xFFFFFFFF ^ ((v1 + s) & 0xFFFFFFFF) ^ (((v1 >> 5) + k1) & 0xFFFFFFFF)))) & 0xFFFFFFFF
        v1 = (v1 + (((((v0 << 4) & 0xFFFFFFFF) + k2) & 0xFFFFFFFF ^ ((v0 + s) & 0xFFFFFFFF) ^ (((v0 >> 5) + k3) & 0xFFFFFFFF)))) & 0xFFFFFFFF
    return v0, v1

async def tea_dec(v0, v1, k0, k1, k2, k3):
    s = (_DELTA * _ROUNDS) & 0xFFFFFFFF
    for _ in range(_ROUNDS):
        v1 = (v1 - (((((v0 << 4) & 0xFFFFFFFF) + k2) & 0xFFFFFFFF ^ ((v0 + s) & 0xFFFFFFFF) ^ (((v0 >> 5) + k3) & 0xFFFFFFFF)))) & 0xFFFFFFFF
        v0 = (v0 - (((((v1 << 4) & 0xFFFFFFFF) + k0) & 0xFFFFFFFF ^ ((v1 + s) & 0xFFFFFFFF) ^ (((v1 >> 5) + k1) & 0xFFFFFFFF)))) & 0xFFFFFFFF
        s = (s - _DELTA) & 0xFFFFFFFF
    return v0, v1

async def tea_cbc_encrypt(padded, key_bytes):
    k0, k1, k2, k3 = (struct.unpack_from("<I", key_bytes, o)[0] for o in (0, 4, 8, 12))
    out = bytearray(len(padded))
    prev_cipher = bytearray(8)
    prev_intermediate = bytearray(8)
    for i in range(0, len(padded), 8):
        xored = bytearray(8)
        for j in range(8):
            xored[j] = padded[i + j] ^ prev_cipher[j]
        e0, e1 = await tea_enc(struct.unpack_from("<I", xored, 0)[0],
                               struct.unpack_from("<I", xored, 4)[0], k0, k1, k2, k3)
        enc = bytearray(8)
        struct.pack_into("<I", enc, 0, e0)
        struct.pack_into("<I", enc, 4, e1)
        for j in range(8):
            out[i + j] = enc[j] ^ prev_intermediate[j]
        prev_cipher[:] = out[i:i + 8]
        prev_intermediate[:] = xored
        if i % 64 == 0:
            await asyncio.sleep(0)
    return bytes(out)

async def tea_cbc_decrypt(body, key_bytes):
    k0, k1, k2, k3 = (struct.unpack_from("<I", key_bytes, o)[0] for o in (0, 4, 8, 12))
    out = bytearray(len(body))
    prev_intermediate = bytearray(8)
    prev_cipher = bytearray(8)
    xored = bytearray(8)
    dec = bytearray(8)
    for i in range(0, len(body), 8):
        for j in range(8):
            xored[j] = body[i + j] ^ prev_intermediate[j]
        d0, d1 = await tea_dec(struct.unpack_from("<I", xored, 0)[0],
                               struct.unpack_from("<I", xored, 4)[0], k0, k1, k2, k3)
        struct.pack_into("<I", dec, 0, d0)
        struct.pack_into("<I", dec, 4, d1)
        for j in range(8):
            out[i + j] = dec[j] ^ prev_cipher[j]
        prev_cipher[:] = body[i:i + 8]
        prev_intermediate[:] = dec
        if i % 64 == 0:
            await asyncio.sleep(0)
    return bytes(out)

async def build_padded(content):
    pad_len = (8 - (len(content) + 10) % 8) % 8
    return bytes([pad_len, 0, 0]) + b"\x00" * pad_len + content + b"\x00" * 7

async def oicq_unpad(padded):
    if not padded or len(padded) < 8:
        return None
    if not all(padded[-1 - i] == 0 for i in range(7)):
        return None
    pad_len = padded[0] & 0x07
    s = 3 + pad_len
    e = len(padded) - 7
    return padded[s:e] if s < e else b""

async def encode_header(layout, so, cmd, oid, flags, length, k, v80):
    out = bytearray()
    for code in layout:
        value = {0: so, 1: cmd, 2: oid, 3: flags, 4: length}[code]
        if _FIELD_SIZES[code] == 1:
            out.append((value & 0xFF) ^ k)
        else:
            v = ((value & 0xFFFF) ^ v80) & 0xFFFF
            out.append(v & 0xFF)
            out.append((v >> 8) & 0xFF)
    return bytes(out)

async def layouts_from_mask(mask):
    s = str(mask).strip()
    try:
        ru = [int(c) for c in s]
    except ValueError:
        ru = [0, 1, 2, 3, 4]
    if sorted(ru) != [0, 1, 2, 3, 4]:
        ru = [0, 1, 2, 3, 4]
    return ru, [c for c in ru if c != 2]

async def build_packet(msg_key, layout, so, cmd, oid, flags, content, key, encrypted=True):
    k = key[0]
    v80 = ((k << 8) | k) & 0xFFFF
    body = await tea_cbc_encrypt(await build_padded(content), key) if encrypted else content
    hdr = bytearray([msg_key, 0])
    for code in layout:
        value = {0: so, 1: cmd, 2: oid, 3: flags, 4: len(body)}[code]
        if _FIELD_SIZES[code] == 1:
            hdr.append((value & 0xFF) ^ k)
        else:
            v = ((value & 0xFFFF) ^ v80) & 0xFFFF
            hdr.append(v & 0xFF)
            hdr.append((v >> 8) & 0xFF)
    packet = bytearray(hdr + body)
    packet[1] = await crc7_buff(0, bytes(packet[2:])) & 0x7F
    return bytes(packet)

async def build_hello_packet(text, key, layout):
    data = text.encode("utf-8")[:25]
    content = len(data).to_bytes(4, "little") + data + b"\x00" * 9
    k = key[0]
    v80 = ((k << 8) | k) & 0xFFFF
    layout = [int(c) for c in str(layout).strip()]
    enc_body = await tea_cbc_encrypt(await build_padded(content), key)
    header_bytes = await encode_header(layout, 1, 1, 0, 1, len(enc_body), k, v80)
    packet = bytearray([0x63, 0x00]) + header_bytes + enc_body
    packet[1] = await crc7_buff(0, bytes(packet[2:])) & 0x7F
    return bytes(packet).hex()

def _put_varint(out, v):
    v = int(v)
    while v >= 0x80:
        out.append((v & 0x7F) | 0x80)
        v >>= 7
    out.append(v & 0x7F)

def _put_zigvarint(out, v):
    z = (int(v) << 1) ^ (int(v) >> 63)
    _put_varint(out, z & 0xFFFFFFFFFFFFFFFF)

def _put_string(out, s):
    raw = s.encode("utf-8") if isinstance(s, str) else s
    _put_zigvarint(out, len(raw))
    out += raw

def _rd_varint(b, p):
    v = i = 0
    while True:
        c = b[p + i]
        v |= (c & 0x7F) << (7 * i)
        i += 1
        if not c & 0x80:
            return v, p + i

def _zag(v):
    return (v >> 1) ^ -(v & 1)

def _tea_encrypt_len(n):
    t = 1 + _SALT_LEN + n + _ZERO_LEN
    r = t % 8
    return t + (8 - r if r else 0)

def _dg_size(token_len, reliable=True):
    zv = bytearray()
    _put_zigvarint(zv, token_len)
    body = len(zv) + token_len
    return (HDR_RELIABLE if reliable else 8) + _tea_encrypt_len(body)

def split_token_bytes(token_bytes):
    n = len(token_bytes)
    raw = int(n * 0.85)
    p1 = raw - (raw % 40)
    while UDP_HEAD_AND_ENCRY_SIZE + _dg_size(p1) > MTU_LIMIT and p1 > 40:
        p1 -= 40
    return token_bytes[:p1], token_bytes[p1:]

def build_join_info_head(account_id, game_mode=15, match_mode=1, map_id=1,
                         country="IN", client_version="2.133.21",
                         client_version_code="2019118527",
                         client_url=("csoversea.stronghold.freefiremobile.com;"
                                     "0.0.0.0;34.126.76.45;34.87.177.14;"
                                     "34.87.170.230;35.185.183.57"),
                         room_id=0, match_id=0,
                         drift_bottle_owner_id=0, drift_bottle_owner_name="",
                         enable_antihack_tick=1, friend_count=0,
                         client_ip="", client_fingerprint="",
                         session_tag=0, is_emulator=1):
    room = int(match_id or room_id)
    b = bytearray()
    _put_varint(b, int(account_id))
    _put_varint(b, room)
    b.append(1)
    b.append(int(game_mode) & 0xFF)
    _put_varint(b, room)
    b.append(int(map_id) & 0xFF)
    b.append(0)
    _put_varint(b, 0)
    _put_varint(b, 0)
    b.append(0)
    b.append(int(is_emulator) & 0xFF)
    b.append(0)
    b.append(1)
    b.append(2)
    b.append(3)
    b.append(int(enable_antihack_tick) & 0xFF)
    b.append(1)
    _put_string(b, country)
    _put_varint(b, 0)
    b.append(1)
    b.append(2)
    b.append(0)
    b.append(1)
    b.append(0)
    b.append(0)
    b.append(4)
    _put_string(b, client_version)
    _put_string(b, client_version_code)
    _put_string(b, client_url)
    b.append(0)
    b.append(0)
    _put_varint(b, int(friend_count))
    b.append(0)
    _put_varint(b, int(drift_bottle_owner_id))
    _put_string(b, drift_bottle_owner_name or "")
    b.append(1)
    _put_string(b, "")
    _put_string(b, "")
    b.append(0)
    _put_varint(b, 0)
    _put_varint(b, 0)
    b.append(0)
    b.append(0)
    b.append(0)
    _put_varint(b, 0)
    _put_string(b, "")
    _put_varint(b, 0)
    b.append(0)
    b.append(1)
    b.append(0)
    b.append(0)
    _put_varint(b, 0)
    _put_varint(b, 0)
    b.append(0)
    b.append(1)
    _put_string(b, "")
    _put_varint(b, 0)
    b.append(0)
    b.append(0)
    b.append(0)
    b.append(int(match_mode) & 0xFF)
    b.append(0)
    _put_varint(b, int(session_tag))
    b.append(2)
    b.append(0)
    _put_string(b, client_ip or "")
    _put_string(b, client_fingerprint or "")
    return bytes(b)

def build_join_post_body(account_id, token_part2, **kw):
    body = bytearray()
    body += build_join_info_head(account_id, **kw)
    _put_string(body, token_part2)
    return bytes(body)

async def build_join_match_startup(join_token, udp_key, match_code, account_id, block_val,
                                   server_ip="", region="BD",
                                   client_version="2.133.21",
                                   client_version_code="2019118527",
                                   access_token="",
                                   match_id=0, country="IN",
                                   map_id=1, game_mode=15, match_mode=1):
    join_token = join_token.strip()
    udp_key_b = bytes.fromhex(udp_key)
    match_code = [int(c) for c in str(match_code).strip()]
    enc_token = join_token.encode("utf-8") if isinstance(join_token, str) else join_token
    part1, part2 = split_token_bytes(enc_token)
    prepare_body = bytearray()
    _put_string(prepare_body, part1)
    prepare_pkt = (await build_packet(0x5E, match_code, 2, 447, 0, 1,
                                      bytes(prepare_body), udp_key_b)).hex()
    post_body = build_join_post_body(
        account_id, part2,
        game_mode=game_mode, match_mode=match_mode, map_id=map_id,
        country=country,
        client_version=client_version,
        client_version_code=client_version_code,
        match_id=int(match_id or block_val),
        client_ip=server_ip.split(":")[0] if server_ip else "",
    )
    post_pkt = await build_packet(0x5A, match_code, 2, 448, 1, 1, post_body, udp_key_b)
    return [prepare_pkt], post_pkt.hex()

async def decode_packet(packet, key, mask=None):
    import itertools
    data = bytes(packet) if isinstance(packet, bytes) else bytes.fromhex(packet)
    if len(data) < 8:
        return None
    k = key[0]
    v80 = ((k << 8) | k) & 0xFFFF
    crc_ok = (data[1] & 0x7F) == await crc7_buff(0, data[2:])
    if mask:
        ru, nr = await layouts_from_mask(mask)
        layouts = [("RUDP", ru), ("nonRUDP", nr)]
        # CS in-match sync (len34 etc) may use a different field order than
        # the assignment mask; fall back to every layout so cmd101/2001
        # identity frames are not dropped as decode-fail.
        layouts += [("RUDP", list(p)) for p in itertools.permutations([0, 1, 2, 3, 4]) if list(p) != ru]
        layouts += [("nonRUDP", list(p)) for p in itertools.permutations([0, 1, 3, 4]) if list(p) != nr]
    else:
        layouts = [("RUDP", list(p)) for p in itertools.permutations([0, 1, 2, 3, 4])]
        layouts += [("nonRUDP", list(p)) for p in itertools.permutations([0, 1, 3, 4])]
    cands = []
    for kind, layout in layouts:
        off = 2
        f = {}
        ok = True
        for code in layout:
            size = _FIELD_SIZES[code]
            if off + size > len(data):
                ok = False
                break
            f[_FIELD_NAMES[code]] = (data[off] ^ k) if size == 1 else \
                ((data[off] | (data[off + 1] << 8)) ^ v80) & 0xFFFF
            off += size
        if not ok:
            continue
        if f["flags"] > 7 or f["sendOption"] > 7:
            continue
        extra = 3 if (f["flags"] & 4) else 0
        if off + extra > len(data):
            continue
        if f["length"] != len(data) - off - extra:
            continue
        ack_order = None
        if extra == 3:
            ack_order = ((data[off] | (data[off + 1] << 8)) ^ v80) & 0xFFFF
        body = data[off + extra:off + extra + f["length"]]
        content = None
        if f["flags"] & 1:
            if len(body) < 8 or len(body) % 8 != 0:
                continue
            content = await oicq_unpad(await tea_cbc_decrypt(body, key))
            if content is None:
                continue
        else:
            content = body
        score = (2 if crc_ok else 0) + (1 if content is not None else 0) + (3 if f["cmd"] in (1,2,3,4,100,101,103,107,130,250,447,448,551,1901,2001,2012,20001) else 0)
        cands.append({"kind": kind, "layout": layout, "headerLen": off, "msgKey": data[0],
                      "cmd": f["cmd"], "flags": f["flags"], "sendOrder": f["sendOption"],
                      "orderId": f.get("orderId"), "ackOrder": ack_order, "length": f["length"],
                      "content": content, "crcOk": crc_ok, "score": score})
    if not cands:
        return None
    cands.sort(key=lambda c: c["score"], reverse=True)
    return cands[0]

async def peek_homer_traffic(cs_session, packet, key, mask, now):
    """Header-only look at a frame decode_packet() dropped.

    decode_packet() discards an encrypted frame whose body fails the join-phase
    TEA key (every in-match reliable packet in the real-client capture). The
    command id is NOT encrypted, so read just the header and tell the session
    when the server sends skill/bomb traffic (cmd 250 / 538 / 1090) right after
    our Homer cast. Never raises, never changes any state besides a log line.
    """
    try:
        data = bytes(packet)
        if len(data) < 8 or not mask:
            return
        k = key[0]
        v80 = ((k << 8) | k) & 0xFFFF
        ru, nr = await layouts_from_mask(mask)
        for layout in (ru, nr):
            off = 2
            f = {}
            ok = True
            for code in layout:
                size = _FIELD_SIZES[code]
                if off + size > len(data):
                    ok = False
                    break
                f[_FIELD_NAMES[code]] = (data[off] ^ k) if size == 1 else \
                    ((data[off] | (data[off + 1] << 8)) ^ v80) & 0xFFFF
                off += size
            if not ok or f["flags"] > 7 or f["sendOption"] > 7:
                continue
            extra = 3 if (f["flags"] & 4) else 0
            if off + extra > len(data) or f["length"] != len(data) - off - extra:
                continue
            if f["cmd"] in (250, 538, 1090):
                cs_session.note_homer_traffic(f["cmd"], now)
            return
    except Exception:
        return

PROTOCOL = {0: "NONE", 1: "INIT", 2: "HEARTBEAT", 3: "MATCHMAKING", 4: "STATS", 5: "GROUP",
            6: "FRIEND", 7: "MAIL", 8: "INVENTORY", 9: "BACKPACK", 10: "ACTIVITY", 11: "ACCOUNT",
            12: "CLAN", 13: "PROFILE", 14: "ROOM", 15: "PRESENCE", 16: "ELITEPASS",
            17: "RECONNECTION", 18: "CHANNEL", 19: "STORE", 21: "PET", 22: "MANUAL",
            23: "CHAMPIONSHIP", 24: "ANTIADDICTION", 25: "FRESH", 26: "LINKAGE", 27: "ATTENDANCE",
            28: "LIMITEDEVENT", 29: "FFANTI", 30: "CHAT", 31: "CUP", 32: "VIPCARD", 34: "CREDITSCORE",
            35: "GAMESERVERMANAGER", 36: "MINIGAME", 37: "WORKSHOP", 38: "CUSTOMEVENT",
            39: "ACHIEVEMENT", 40: "GIN", 41: "WEAPONPOWER", 42: "CSRANKINGMATCH",
            43: "BRRANKINGMATCH", 44: "OCCUPATION", 45: "MODESTATS", 46: "HIPPOINVENTORY",
            47: "PRIME", 48: "TEAMTOPUP", 49: "RELAYMART", 50: "REMATCH", 51: "GOOGLE_PLAY",
            52: "LBS", 53: "SHAREDGACHA", 54: "ESPORTS", 55: "SOCIALHALL"}

GROUP_CMD = {0: "NONE", 1: "CREATE", 2: "INVITE", 3: "INVITE_NTF", 4: "ACCEPT", 5: "REFUSE",
             6: "JOIN_NTF", 7: "LEAVE", 8: "LEAVE_NTF", 9: "START", 10: "START_NTF", 11: "STOP",
             12: "STOP_NTF", 13: "DISMISS_NTF", 14: "GROUPINFO", 15: "READY", 16: "READY_NTF",
             17: "CHANGE", 18: "CHANGE_NTF", 19: "JOINROOM", 20: "SPECTATEROOM",
             21: "SHOWEMOTE", 22: "SHOWEMOTE_NTF", 33: "JOIN", 34: "JOINREQUEST_NTF",
             35: "KICKOUT", 44: "ACCEPTJOIN_NTF", 45: "START_ROOM_MATCHMAKING",
             46: "STOP_ROOM_MATCHMAKING", 47: "START_ROOM_MATCHMAKING_NTF",
             48: "STOP_ROOM_MATCHMAKING_NTF", 49: "CREATE_ROOM", 55: "MIGRATE_GROUP",
             56: "MIGRATE_GROUP_NTF", 57: "TRANSFER_LEADER", 58: "TRANSFER_LEADER_NTF",
             102: "GROUP_NOTIFY_102"}

MATCHMAKING_CMD = {0: "NONE", 1: "START", 2: "CANCEL", 3: "GROUPSTART", 4: "GROUPCANCEL",
                   5: "MATCHMAKINGSUSS_NTF", 6: "DROPMATCH", 7: "GAMEOPENINGINFO",
                   8: "CHECKINGAMEPLAYER", 9: "CLEARINGAMEPLAYER", 10: "ANTIADDICTION_NTF",
                   11: "START_NTF", 14: "STOP_NTF", 15: "RANKING_BANNED",
                   16: "TEAMMATE_RANKING_BANNED", 17: "CDT_HACKER_NTF",
                   18: "GETMATCHMAKINGINFO", 19: "PUNISHINGAMEPLAYER", 23: "SPECTATE"}

RECONNECTION_CMD = {0: "NONE", 1: "RECONNECT", 2: "TIMEOUT", 3: "MATCHMAKINGSUSS_NTF",
                    4: "CANCEL", 5: "GROUPINFO", 6: "LEAVEMATCH_NTF"}

STATS_CMD = {0: "NONE", 1: "MATCHSTATS_NTF", 2: "UPDATEMMR_NTF"}

CMD_TABLES = {3: MATCHMAKING_CMD, 4: STATS_CMD, 5: GROUP_CMD, 17: RECONNECTION_CMD}

UDP_CMD = {1: "UDP_HELLO", 2: "UDP_ACK", 3: "UDP_PING", 4: "UDP_BYEBYE", 5: "UDP_LONGTIMENOSEE",
           6: "MUDP_CONNECT_ACK", 100: "RUDP_JOIN_MATCH", 101: "RUDP_PLAYER_JOIN",
           102: "RUDP_PLAYER_QUIT", 103: "RUDP_MATCH_END", 107: "RUDP_DEAD",
           110: "RUDP_BATTLE_START", 116: "RUDP_SYNC_SCENE_INFO", 117: "RUDP_SAFE_ZONE",
           130: "RUDP_JOIN_MATCH_FINISHED", 551: "RUDP_QUICK_CHAT",
           1901: "RUDP_GRI_SYNC", 2000: "RUDP_SERVER_TIME",
           2001: "RUDP_MY_STATE", 2012: "RUDP_OTHER_STATES",
           447: "RUDP_JOIN_MATCH_PREPARE", 448: "RUDP_JOIN_MATCH_POST"}

LEAVE_REASONS = {0: "NORMAL", 1: "OFFLINE", 2: "DROPMATCH", 3: "ALLJOINROOM",
                 4: "SOLOJOINROOM", 5: "KICKOUT", 6: "MERGEGROUP", 7: "TIMEOUT"}

def describe(ptype, cmd):
    p = PROTOCOL.get(ptype, f"UNKNOWN_{ptype}")
    if isinstance(cmd, int):
        return f"{p}/{CMD_TABLES.get(ptype, {}).get(cmd, f'CMD_{cmd}')}"
    return p

def udp_cmd_name(cmd):
    return UDP_CMD.get(cmd, f"CMD_{cmd}")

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
def _nggl_group_frame(plain, key, iv):
    encrypted = AES.new(key, AES.MODE_CBC, iv).encrypt(pad(plain, 16))
    return bytes.fromhex("0515") + len(encrypted).to_bytes(4, "big") + encrypted

def nggl_create_team(key, iv, game_version="2.133.21"):
    fields = {
        1: 1, 2: {2: bytes.fromhex("01"), 3: 1, 4: 3, 5: "en",
            8: {1: "IDC3", 2: 123, 3: "IND"}, 9: 1,
            10: bytes.fromhex("01090a0b1219202729"), 11: 2, 13: 1,
            14: {1: "08FBA33B4BABE2790205390333330000009700050092005F72697EB2134DCBB2467625142201040e38e848dc0e748c3f6aa04d81000000ff1113090dcacfa16d",
                 2: 478, 3: "7e585d55", 4: "y[Z]", 6: 12, 7: "15686677735a7506101c",
                 8: str(game_version), 9: 3, 10: 1, 11: "03626253513637754174"},
            19: 329, 21: bytes.fromhex("374f521955"), 24: {1: 21},
            27: "a_6534489873065906362"}}
    return _nggl_group_frame(_pb(fields), key, iv)

def br_create_squad_pkt(region, client_version, key, iv, variant=1):
    reg = str(region or "IND").upper()
    f = {
        1: 1,
        2: {
            2: b"\x01", 3: 15, 4: SQUAD_PLAYERS - 1, 5: "en",
            8: _br_idc(reg), 9: 6,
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

CS_MODE_ID = 15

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

def _pput_varint(out, v):
    v = int(v)
    while v >= 0x80:
        out.append((v & 0x7F) | 0x80)
        v >>= 7
    out.append(v & 0x7F)

def _pput_zig(out, v):
    z = (int(v) << 1) ^ (int(v) >> 63)
    _pput_varint(out, z & 0xFFFFFFFFFFFFFFFF)

def _pput_float(o, f):
    bits = struct.unpack("<I", struct.pack("<f", f))[0]
    _pput_varint(o, bits)

def _prd_varint(b, p):
    v = i = 0
    while True:
        c = b[p + i]
        v |= (c & 0x7F) << (7 * i)
        i += 1
        if not c & 0x80:
            return v, p + i

def _pzag(v):
    return (v >> 1) ^ -(v & 1)

def _decode_other_states(body):
    players = {}
    if body is None or len(body) < 4:
        return players
    p = 2
    while p < len(body) - 1:
        try:
            sid = body[p]; p += 1
            x, p = _prd_varint(body, p); y, p = _prd_varint(body, p); z, p = _prd_varint(body, p)
            vx, p = _prd_varint(body, p); vy, p = _prd_varint(body, p); vz, p = _prd_varint(body, p)
            yr = body[p]; p += 1; ay = body[p]; p += 1; axz = body[p]; p += 1
            ps = body[p]; p += 1; pp = body[p]; p += 1
            plat, p = _prd_varint(body, p); cus = body[p]; p += 1
        except (IndexError, ValueError):
            break
        pos = (_pzag(x), _pzag(y), _pzag(z))
        if not (1 <= sid <= 64) or any(abs(v) > 4000000 for v in pos):
            break
        players[sid] = {
            "pos": pos,
            "vel": (_pzag(vx), _pzag(vy), _pzag(vz)),
            "yrot": yr, "aim_y": ay, "aim_xz": axz,
            "physx_state": ps, "physx_pose": pp,
            "platform": plat, "custom": cus,
        }
    return players

def _decode_my_state(body):
    if body is None or len(body) < 4:
        return None
    try:
        if len(body) >= 9 and body[0] == 0 and 1 <= body[1] <= 8 and 1 <= body[2] <= 32:
            p = 3
        else:
            p = 0
            _pid, p = _prd_varint(body, p)
        x, p = _prd_varint(body, p)
        y, p = _prd_varint(body, p)
        z, p = _prd_varint(body, p)
    except (IndexError, ValueError):
        return None
    return (_pzag(x), _pzag(y), _pzag(z))

def _decode_player_join(body):
    if body is None or len(body) < 4:
        return None
    try:
        p = 0
        uid, p = _prd_varint(body, p); _s, p = _prd_varint(body, p)
        pid, p = _prd_varint(body, p); rl, p = _prd_varint(body, p)
        n = _pzag(rl)
        name = body[p:p+n].decode("utf-8", "replace")
    except (IndexError, ValueError):
        return None
    return uid, pid, name

def _cs_capture_identity(cs_session, content, account_id):
    """Feed a cmd-101 (S2C_RUDP_PlayerJoin_Res) body into the CS gameplay
    session state. Returns True when this join established OUR identity.

    Mirrors the BR engine: every join builds the roster, and the join whose
    user_id equals our account_id sets state.my_id. Without that, my_id stays
    None and CSGameplay.tick() bails at its first gate -> the CS-rank bot joins
    (447/448) but never sends a single movement packet.
    """
    state = getattr(cs_session, "state", None)
    if state is None:
        return False
    info = _decode_player_join(content)
    if not info:
        return False
    uid, full_id, pname = info
    try:
        state.add_player(full_id, pname)
    except Exception:
        pass
    try:
        if uid == int(account_id):
            cur_id = state.snapshot().my_id
            if cur_id is None or cur_id != full_id:
                state.set_identity(full_id)
                return True
    except Exception:
        pass
    return False

def _sync_squad_slot_bus(cs_session, my_slot=None):
    bus_path = getattr(cs_session, "squad_bus_path", None)
    state = getattr(cs_session, "state", None)
    acct = str(getattr(cs_session, "account_id", "") or "")
    if not bus_path or state is None:
        return
    now = time.time()
    # The four squad accounts run in separate processes on one machine, so the
    # read-modify-write below races: two bots that both read before either
    # writes would drop one entry forever until that process re-published.
    # A sidecar flock serialises the critical section so every squadmate's
    # slot always lands in the bus.
    lock_file = None
    try:
        try:
            import fcntl
            lock_file = open(bus_path + ".lock", "a+")
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        except Exception:
            if lock_file is not None:
                try:
                    lock_file.close()
                except Exception:
                    pass
            lock_file = None
        data = {}
        if os.path.exists(bus_path):
            try:
                with open(bus_path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict):
                    data = {k: v for k, v in raw.items()
                            if isinstance(v, dict) and now - float(v.get("ts", 0)) < 1800.0}
            except Exception:
                data = {}
        changed = False
        if my_slot is not None and acct:
            prev = data.get(acct)
            if not prev or prev.get("slot") != int(my_slot):
                data[acct] = {"slot": int(my_slot), "ts": now}
                changed = True
        if changed:
            tmp = f"{bus_path}.{os.getpid()}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, bus_path)
        for k, v in data.items():
            if k != acct and "slot" in v:
                try:
                    state.add_squad_mate(int(v["slot"]))
                except Exception:
                    pass
    except Exception:
        pass
    finally:
        if lock_file is not None:
            try:
                import fcntl
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
            try:
                lock_file.close()
            except Exception:
                pass


def _cs_pick_enemy(state, players, my_pos):
    """Nearest live enemy short-id from a cmd-2012 players dict, excluding
    teammates and self. Uses roster teams, shared squad slots, and spawn-side
    classification; falls back to excluding close-spawn clusters if bimodal.
    """
    if my_pos is None:
        return None
    snap = state.snapshot()
    if snap.my_id is None:
        return None
    mates = state.teammates()
    my_short = snap.my_short
    # Mid-round safety fallback if teammates are still unknown: if there are
    # players far across the CS map (>28k) AND players right next to us (<16k),
    # prefer the far enemy side instead of walking to a nearby teammate.
    cands = []
    for short, info in players.items():
        if short == my_short or short in mates:
            continue
        # Knocked/downed players (physx_pose == 8) are never chase targets -
        # in particular a knocked teammate we failed to classify must not be
        # walked into. Knocked enemies are skipped too: walking to a corpse
        # instead of a live enemy is never the intent.
        if info.get("physx_pose") == 8:
            continue
        pos = info.get("pos")
        if not pos:
            continue
        d2 = (pos[0] - my_pos[0]) ** 2 + (pos[2] - my_pos[2]) ** 2
        cands.append((short, info, d2))
    if not cands:
        return None
    if not mates and any(d2 > 28000.0 ** 2 for _, _, d2 in cands) and any(d2 < 16000.0 ** 2 for _, _, d2 in cands):
        far_cands = [c for c in cands if c[2] >= 20000.0 ** 2]
        if far_cands:
            cands = far_cands
    best_up, best_up_d = None, None
    best_any, best_any_d = None, None
    for short, info, d2 in cands:
        if best_any_d is None or d2 < best_any_d:
            best_any_d, best_any = d2, short
        if info.get("physx_pose") != 8 and (best_up_d is None or d2 < best_up_d):
            best_up_d, best_up = d2, short
    return best_up if best_up is not None else best_any

def _cs_feed_target(cs_session, players, now):
    """Bridge live enemy positions (cmd 2012) into the CS gameplay session state.

    Always locks onto the nearest live enemy from cmd 2012 so MovementPlanner
    and Homer both track and move directly toward the closest enemy.
    """
    state = getattr(cs_session, "state", None)
    if state is None:
        return False
    _sync_squad_slot_bus(cs_session)
    # spawn-distance teammate heuristic removed: it permanently tagged the
    # entire enemy team as mates on CS-size maps, so no enemy was ever a
    # chase candidate. Mates now come from the squad bus / roster only.
    snap = state.snapshot()
    if snap.my_id is None or snap.my_pos is None:
        return False
    short = _cs_pick_enemy(state, players, snap.my_pos)
    if short is None:
        if snap.target_short is not None:
            state.set_target(None)
        return False
    if snap.target_short != short:
        state.set_target(short)
    state.update_target(players[short], now)
    return True

def _decode_quick_chat(body):
    if body is None or len(body) < 3:
        return None
    try:
        p = 0
        cid, p = _prd_varint(body, p)
        _iid, p = _prd_varint(body, p)
        sender, p = _prd_varint(body, p)
    except (IndexError, ValueError):
        return None
    return cid, sender & 0xFF, sender

def _decode_server_time(body):
    if body is None or len(body) < 1:
        return None
    try:
        tick, _ = _prd_varint(body, 0)
    except (IndexError, ValueError):
        return None
    return tick

def _build_player_state(pid, pos, rot, tdir, vel, aim, ps=0, pp=0, plat=0, ping=0):
    o = bytearray()
    _pput_varint(o, pid)
    _pput_zig(o, pos[0]); _pput_zig(o, pos[1]); _pput_zig(o, pos[2])
    _pput_zig(o, rot[0]); _pput_zig(o, rot[1]); _pput_zig(o, rot[2])
    _pput_zig(o, tdir[0]); _pput_zig(o, tdir[1])
    _pput_zig(o, vel[0]); _pput_zig(o, vel[1]); _pput_zig(o, vel[2])
    o.append(ps & 0xFF); o.append(pp & 0xFF)
    _pput_float(o, aim[0]); _pput_float(o, aim[1]); _pput_float(o, aim[2])
    _pput_varint(o, plat); o.append(0); _pput_varint(o, ping)
    o.append(0); _pput_varint(o, 0); o.append(0)
    return bytes(o)

def _build_c2s_state(pid, pos, rot, tdir, vel, aim, server_time, ps=0, pp=0, ping=0):
    o = bytearray()
    o += _build_player_state(pid, pos, rot, tdir, vel, aim, ps=ps, pp=pp, ping=ping)
    _pput_varint(o, server_time & 0xFFFFFFFF)
    return bytes(o)

def _captured_own_fields(body):
    # Matches cs_rank_udpxrishu parse_server_pos + captured S2C cmd 2001:
    # body[0]==0, 1<=team<=8, 1<=slot<=32, followed by zigzag x, y, z (and optional fields).
    if not body or len(body) < 9 or body[0] != 0 or not (1 <= body[1] <= 8) or not (1 <= body[2] <= 32):
        return None
    team = body[1]
    slot = body[2]
    try:
        values = []
        p = 0
        while p < len(body) and len(values) < 23:
            val, p = _prd_varint(body, p)
            values.append(val)
        if len(values) >= 15:
            return {"team": team, "slot": slot, "stick_a": values[6], "stick_aux": values[7], "stick_b": values[8],
                    "input_a": values[9], "input_b": values[10], "physx_state": values[14]}
        return {"team": team, "slot": slot, "stick_a": 0, "stick_aux": 0, "stick_b": 0,
                "input_a": 0, "input_b": 0, "physx_state": 0}
    except (IndexError, ValueError):
        return {"team": team, "slot": slot, "stick_a": 0, "stick_aux": 0, "stick_b": 0,
                "input_a": 0, "input_b": 0, "physx_state": 0}


def _cs_adopt_own_state(cs_session, content, brain=None):
    """Adopt the plaintext S2C cmd-2001 own-state echo onto the live CS session.

    Mirrors css3's _on_own_state (the user-attested working reference), which
    runs with NO crc gate - the body is shape-validated by _decode_my_state and
    _captured_own_fields (fixed 00 02 prefix, 23 varints). This echo is the
    authoritative source of our in-match identity for movement: css3 builds the
    cmd-2001 upload entity as (1 << 24) | slot from it (slot = v[2]) and never
    derives movement identity from the encrypted cmd-101 join. Returns
    (my_pos, own_fields) so the receive loop can keep its own bookkeeping.
    """
    mp = _decode_my_state(content)
    own_fields = _captured_own_fields(content)
    state = getattr(cs_session, "state", None)
    if own_fields is not None:
        try:
            cs_session.own_fields = own_fields
        except Exception:
            pass
        # The movement entity id is (team << 24) | slot. css3 hardcodes team 1
        # and takes the slot from this echo; cmd 101 is encrypted and never
        # yields a usable identity, so the echo slot is authoritative. The
        # echo id is tracked separately so death/revive matching works even
        # when cmd 101 grabbed an identity from another id space first.
        echo_id = (1 << 24) | own_fields["slot"]
        if state is not None:
            try:
                set_echo = getattr(state, "set_echo_identity", None)
                if set_echo is not None:
                    set_echo(echo_id)
                elif state.my_id is None:
                    state.set_identity(echo_id)
            except Exception:
                pass
        _sync_squad_slot_bus(cs_session, own_fields["slot"])
    if mp is not None and state is not None:
        # RESYNC, do not overwrite. css3 drives its position locally and only
        # rebases when the server moves it FAR (AUTO_MOVE_RESYNC_DISTANCE); the
        # router's on_my_state already uses seed_my_pos for the same reason. An
        # unconditional set_my_pos here yanked the bot back to the server's
        # (lagging) echo every packet, so its own planned advance never
        # accumulated and it never actually walked.
        try:
            state.seed_my_pos(mp)
        except Exception:
            pass
    if mp is not None and brain is not None:
        brain.my_pos = mp
    return mp, own_fields


def _captured_move_body(entity_id, pos, sticks, inputs, velocity, pose, aim,
                        net_tick, counter_ms, physx_state=0, stick_aux=0):
    # C2S 2001: exact 24-varint field ordering in the user's capture.
    # net_tick and input/stick semantics remain inferred, not proven.
    o = bytearray()
    _pput_varint(o, entity_id)
    for v in pos: _pput_zig(o, v)
    for v in (sticks[0], stick_aux, sticks[1], inputs[0], inputs[1]): _pput_varint(o, v)
    for v in velocity: _pput_zig(o, v)
    for v in (physx_state, pose): _pput_varint(o, v)
    for v in aim: _pput_float(o, v)
    for v in (0, 0, net_tick, 0, 0, 0, counter_ms): _pput_varint(o, v)
    return bytes(o)


async def _send_position(loop, sock, remote, udp_key_b, nr, pid, old_pos, new_pos,
                         server_time, aim_yaw=0.0, speed=500, ping=90, own_fields=None):
    if own_fields is None:
        return
    new_pos = tuple(int(v) for v in new_pos)
    old_pos = tuple(int(v) for v in old_pos)
    dx, dz = new_pos[0] - old_pos[0], new_pos[2] - old_pos[2]
    dist = math.sqrt(dx * dx + dz * dz)
    if dist >= 1:
        ux, uz = dx / dist, dz / dist
        velocity = (int(ux * speed), 0, int(uz * speed))
        aim = (ux, 0.0, uz)
        pose = POSE_DASHING
    else:
        rad = math.radians(aim_yaw)
        velocity = (0, 0, 0)
        aim = (math.sin(rad), 0.0, math.cos(rad))
        pose = POSE_STANDING
    entity = (1 << 24) | own_fields["slot"]
    body = _captured_move_body(entity, new_pos,
              (own_fields["stick_a"], own_fields["stick_b"]),
              (own_fields["input_a"], own_fields["input_b"]), velocity, pose, aim,
              int(ping) & 0xFFFFFFFF, int(server_time) & 0xFFFFFFFF,
              physx_state=own_fields["physx_state"], stick_aux=own_fields["stick_aux"])
    # The supplied capture uses plaintext flags=0 for most movement packets.
    # Reuse this match's negotiated header layout, key byte and CRC instead
    # of hard-coding the capture's fc key or precomputed checksum. Do not send
    # piggyback ACKs: their three-byte format is not yet fully established.
    pkt = await build_packet(0x6A, nr, 0, CMD_PLAYER_STATE_UPLOAD, None, 0,
                             body, udp_key_b, encrypted=False)
    try:
        await loop.sock_sendto(sock, pkt, remote)
    except OSError:
        pass

class _BotBrain:
    def __init__(self, pid, squad_ids, squad_count):
        self.pid = pid
        self.squad_ids = set(squad_ids)
        self.squad_count = max(1, squad_count)
        self.slot_index = 0
        idx = 0
        for sid in sorted(self.squad_ids):
            if sid == pid:
                self.slot_index = idx
                break
            idx += 1

        slot_ang = (2 * math.pi / self.squad_count) * self.slot_index
        er = random.uniform(JHUND_SLOT_MIN, JHUND_SLOT_MAX)
        self.enemy_off = (math.cos(slot_ang) * er, math.sin(slot_ang) * er)

        lead_ang = (2 * math.pi / self.squad_count) * self.slot_index + math.pi
        lr = random.uniform(120.0, 260.0)
        self.leader_off = (math.cos(lead_ang) * lr, math.sin(lead_ang) * lr)

        self.my_pos = None
        self.server_time_ms = 0
        self.joined_at = time.time()
        self.target_short = None
        self.target_pos = None
        self.target_vel = (0.0, 0.0)
        self.target_seen = 0.0
        self.teammates = {}
        self.enemies = {}
        self.yaw = 0.0
        self.my_short = pid & 0xFF
        self.my_team = (pid >> 24) & 0xFF
        self.random_goal = None
        self.random_until = 0.0
        self.leader_pos = None
        self.identity_set = False

    def set_identity(self, full_id):
        self.my_short = full_id & 0xFF
        self.my_team = (full_id >> 24) & 0xFF
        self.pid = int(full_id)
        self.identity_set = True

    def is_teammate(self, short_id, roster):
        if short_id == self.my_short:
            return False
        ent = roster.get(short_id)
        if not ent:
            return False
        return ((ent[0] >> 24) & 0xFF) == self.my_team

    def update_positions(self, players, roster):
        self.teammates.clear()
        self.enemies.clear()
        for sid, info in players.items():
            if sid == self.my_short:
                continue
            pos = info.get("pos")
            if not pos:
                continue
            if self.is_teammate(sid, roster):
                self.teammates[sid] = pos
            else:
                if info.get("physx_pose") != 8:
                    self.enemies[sid] = pos
        if self.teammates and self.my_pos is not None:
            best = None
            best_d = None
            for sid, p in self.teammates.items():
                d = (p[0] - self.my_pos[0])**2 + (p[2] - self.my_pos[2])**2
                if best_d is None or d < best_d:
                    best_d = d
                    best = p
            self.leader_pos = best
        else:
            self.leader_pos = None

    def set_target(self, short_id):
        if short_id == self.my_short:
            return
        if short_id != self.target_short:
            self.target_pos = None
            self.target_seen = 0.0
            self.target_vel = (0.0, 0.0)
        self.target_short = short_id

    def clear_target(self):
        self.target_short = None
        self.target_pos = None
        self.target_seen = 0.0
        self.target_vel = (0.0, 0.0)

    def update_target_pos(self, info, now):
        prev = self.target_pos
        prev_seen = self.target_seen
        self.target_pos = info["pos"]
        self.target_seen = now
        if prev is not None and prev_seen > 0:
            dt = now - prev_seen
            if 0.01 < dt < 2.0:
                vx = (info["pos"][0] - prev[0]) / dt
                vz = (info["pos"][2] - prev[2]) / dt
                if abs(vx) < 30000 and abs(vz) < 30000:
                    self.target_vel = (vx, vz)

    def nearest_enemy(self):
        if self.my_pos is None or not self.enemies:
            return None
        my = self.my_pos
        best_sid = None
        best_d = 1e18
        for sid, pos in self.enemies.items():
            dx = pos[0] - my[0]; dz = pos[2] - my[2]
            d = dx * dx + dz * dz
            if d < best_d:
                best_d = d
                best_sid = sid
        return best_sid

    def server_time_now(self, now):
        if self.server_time_ms:
            return (self.server_time_ms + int((now - self.joined_at) * 1000.0)) & 0xFFFFFFFF
        return int((now - self.joined_at) * 1000.0) & 0xFFFFFFFF

    def plan(self, now):
        if self.my_pos is None:
            return None
        my = self.my_pos
        eox, eoz = self.enemy_off
        lox, loz = self.leader_off

        if (self.target_short is None
                or self.target_pos is None
                or (now - self.target_seen) > JHUND_MAX_AGE):
            auto = self.nearest_enemy()
            if auto is not None:
                self.set_target(auto)

        if (self.target_short is not None
                and self.target_pos is not None
                and (now - self.target_seen) <= JHUND_MAX_AGE):
            tx, ty, tz = self.target_pos
            age = now - self.target_seen
            if 0.05 < age < 1.0:
                vx, vz = self.target_vel
                tx += vx * age
                tz += vz * age
            tx += eox
            tz += eoz
            dx = tx - my[0]; dz = tz - my[2]
            dist = math.sqrt(dx * dx + dz * dz)
            new_y = int(my[1] + (ty - my[1]) * CHASE_Y_LERP)
            if dist <= STICK_DIST:
                if dist >= 1:
                    self.yaw = math.degrees(math.atan2(dx, dz))
                return (my[0], new_y, my[2]), dist, False
            step = STEP_PER_TICK
            if dist > JHUND_DASH_DIST:
                step = DASH_VEL * (MOVE_INTERVAL / 0.1)
            move = step if dist > step else dist
            self.yaw = math.degrees(math.atan2(dx, dz))
            nx = int(my[0] + dx / dist * move)
            nz = int(my[2] + dz / dist * move)
            return (nx, new_y, nz), dist, True

        if self.leader_pos is not None:
            tx = self.leader_pos[0] + lox
            tz = self.leader_pos[2] + loz
            ty = self.leader_pos[1]
            dx = tx - my[0]; dz = tz - my[2]
            dist = math.sqrt(dx * dx + dz * dz)
            if dist < LEADER_DEADZONE:
                return (my[0], my[1], my[2]), dist, False
            new_y = int(my[1] + (ty - my[1]) * CHASE_Y_LERP)
            step = STEP_PER_TICK
            if dist > JHUND_DASH_DIST:
                step = DASH_VEL * (MOVE_INTERVAL / 0.1)
            move = step if step < dist else dist
            self.yaw = math.degrees(math.atan2(dx, dz))
            nx = int(my[0] + dx / dist * move)
            nz = int(my[2] + dz / dist * move)
            return (nx, new_y, nz), dist, True

        if self.random_goal is None or now >= self.random_until:
            ang = random.uniform(0, 2 * math.pi)
            r = random.uniform(1500.0, 3000.0)
            self.random_goal = (int(my[0] + math.cos(ang) * r),
                                my[1],
                                int(my[2] + math.sin(ang) * r))
            self.random_until = now + random.uniform(1.0, 2.0)
        tx, ty, tz = self.random_goal
        dx = tx - my[0]; dz = tz - my[2]
        dist = math.sqrt(dx * dx + dz * dz)
        if dist < 50.0:
            self.random_goal = None
            return (my[0], my[1], my[2]), 0.0, False
        step = STEP_PER_TICK
        move = step if dist > step else dist
        self.yaw = math.degrees(math.atan2(dx, dz))
        nx = int(my[0] + dx / dist * move)
        nz = int(my[2] + dz / dist * move)
        return (nx, my[1], nz), dist, True

# TCP transport barrier: ready means connected and startup writes drained, not
# a server-side authentication acknowledgement.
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


async def _open_account_tcp(ip, port, auth_online, ka_bytes):
    reader, writer = await asyncio.wait_for(
        asyncio.open_connection(ip, int(port)), timeout=TCP_CONNECT_TIMEOUT)
    try:
        # KAWSAR working sequence: auth + immediate keepalive.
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
            await asyncio.sleep(3)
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
    try:
        await asyncio.wait_for(holder["team_code_ready"].wait(), timeout=90)
    except asyncio.TimeoutError:
        print(f"  {tag} team code wait timeout; not connecting")
        return
    await asyncio.sleep(acct.get("_connect_delay", 0))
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
            await asyncio.sleep(2.0)

async def _master_loop_gateways(acct, slave_ids, holder, match_infos, match_mode='CS'):
    """Gateway rotation: try every functional addr from GetLoginData
    until team_code arrives (0b00-only gateway = auth ok, create ignored)."""
    addrs = [a for a in (acct.get("game_servers") or [acct.get("game_server")]) if a and ":" in str(a)]
    for i, addr in enumerate(addrs or [acct.get("game_server")]):
        a2 = dict(acct); a2["game_server"] = addr
        print(f"  Leader gateway {i+1}/{len(addrs)} {addr} key_iv={'yes' if len(a2.get('key') or b'')==16 and len(a2.get('iv') or b'')==16 else 'NO'} ts={'yes' if a2.get('ts') else 'NO'}")
        await _master_loop_once(a2, slave_ids, holder, match_infos)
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

async def _master_loop_once(acct, slave_ids, holder, match_infos):
    tag = acct["tag"]
    region = acct.get("region", REGION)
    ip, port = acct["game_server"].split(":")
    key, iv = acct["key"], acct["iv"]
    jwt = acct["jwt"]
    ingame_id = int(acct["ingame_id"])
    ts = acct["ts"]
    slave_set = {int(x) for x in slave_ids}
    remote_version = _PLAY_VERSION
    auth_online = await build_auth_packet(ingame_id, jwt, ts, key, iv, region, "OnLine")
    ka_bytes = await send_keep_alive(region)
    barrier = holder["tcp_barrier"]
    writer = None
    ka_task = None
    start_task = None
    deadline = asyncio.get_running_loop().time() + TCP_READY_TIMEOUT
    _leader_info = asyncio.create_task(_informational_gateway(acct, None, holder, match_infos, tag))  # ChaT first, KAWSAR order
    while writer is None and asyncio.get_running_loop().time() < deadline:
        try:
            reader, writer = await _open_account_tcp(ip, port, auth_online, ka_bytes)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"  {tag} TCP reconnect: {type(exc).__name__}")
            await asyncio.sleep(2.0)
    if writer is None:
        print("  Leader TCP connection failed; team not created.")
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
        writer.write(br_create_squad_pkt(region, remote_version, key, iv, variant=variant))
        await writer.drain()
        _create_sent_at = time.time()
        print(f"  Team create packet sent ({why}) t={_create_sent_at-_auth_sent_at:.1f}s ack_t={(_ack_at-_auth_sent_at) if _ack_at else -1:.1f}s; waiting roster 15s")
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
                cmd = None
                if isinstance(decoded, dict):
                    v = decoded.get("4")
                    if isinstance(v, dict):
                        v = v.get("data")
                    if isinstance(v, int):
                        cmd = v
                if ptype == 0x05 and isinstance(decoded, dict):
                    data = decoded.get("5", {})
                    if not created and plen >= 100:
                        gid = None
                        if isinstance(data, dict):
                            g = data.get("1")
                            if isinstance(g, dict):
                                g = g.get("data")
                            if isinstance(g, int):
                                gid = g
                        if gid is None:
                            gid = ingame_id
                        created = True
                        holder["group_id"] = gid
                    if not holder["team_code"]:
                        tc_val = _find_team_code(payload) or _extract_team_code(decoded, ingame_id)
                        if tc_val:
                            holder["team_code"] = tc_val
                            holder["team_code_ready"].set()
                            print(f'  Teamcode => {tc_val} roster_t={time.time()-_auth_sent_at:.1f}s')
                    if created and not op31_sent and holder["group_id"]:
                        op31_sent = True
                        try:
                            p31 = await send_op31(holder["group_id"], region, key, iv)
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

# NGGL BR UDP: original token split, 447/448 serialization, hello, and replies.
async def has_ssan_zig(n):
    z = (n << 1) & 0xFFFFFFFFFFFFFFFF
    out = bytearray()
    while z >= 0x80: out.append((z & 0x7F) | 0x80); z >>= 7
    out.append(z); return bytes(out)

async def nggl_build_hello_packet(text, key, layout):
    data = text.encode("utf-8")
    if len(data) > 25: raise ValueError("too long")
    content = b"\x10\x00\x00\x00" + data + b"\x00" * (29 - 4 - len(data))
    k = key[0] if key else 10
    v80 = ((k << 8) | k) & 0xFFFF
    layout = [int(c) for c in str(layout).strip()] if isinstance(layout, str) else list(layout)
    padded = await build_padded(content)
    enc_body = await tea_cbc_encrypt(padded, key)
    hdr = await encode_header(layout, 1, 1, 0, 1, len(enc_body), k, v80)
    pkt = bytearray([0x63, 0x00]) + hdr + enc_body
    pkt[1] = await crc7_buff(0, pkt[2:]) & 0x7F
    return bytes(pkt).hex()

async def nggl_build_match_startup_packets(token, udp_key, match_code, account_id, block_val,
                                      server_ip="", region="IND", client_version="2.133.21",
                                      client_version_code="2019118527", access_token="",
                                      mode_id=1, map_id=1):
    token = token.strip()
    udp_key = bytes.fromhex(udp_key)
    match_code = [int(ch) for ch in str(match_code).strip()]
    # Controlled experiment: preserve Anugl join body; use CS token splitting.
    # Official ranked capture uses 1060-byte chunks. This test's token is
    # expected to fit one prepare chunk; refuse rather than truncate.
    # The reference CS-rank join carries token[1060:] in a single cmd-448 body and
    # the Anugl framer has no MTU guard, so long tokens are allowed (the live OB55
    # CS-rank JWT is ~3.3 KB). Kept permissive for the BR path as well.
    if len(token) > 100000:
        raise ValueError("Token implausibly long")
    thunder_jwt, sharma_jwt = token[:1060], token[1060:]
    eth = thunder_jwt.encode() if isinstance(thunder_jwt, str) else thunder_jwt
    esh = sharma_jwt.encode() if isinstance(sharma_jwt, str) else sharma_jwt
    garena420 = await has_ssan_zig(len(eth)) + eth
    reg = str(region).upper() if region else "IND"
    csoversea_block = bytes.fromhex(
        "ca0163736f7665727365612e7374726f6e67686f6c642e66726565666972656d6f62696c652e636f6d"
        "3b302e302e302e303b33342e3132362e37362e34353b33342e38372e3137372e31343b33342e38372e"
        "3137302e3233303b33352e3138352e3138332e35370000000000000100000000000000000000000001"
        "00000800000100000000000100a8a2d7bebd8d8bdf110200")
    mid = bytes.fromhex('0000000001000102030101') + await has_ssan_zig(len(reg)) + reg.encode()
    mid += bytes.fromhex('0001030003000004')
    mid += await has_ssan_zig(len(client_version)) + client_version.encode()
    mid += await has_ssan_zig(len(client_version_code)) + client_version_code.encode()
    mid += csoversea_block
    clean_ip = server_ip.split(':')[0] if server_ip else "0.0.0.0"
    mid += await has_ssan_zig(len(clean_ip)) + clean_ip.encode()
    if access_token:
        clean_acc = access_token.strip()
        mid += await has_ssan_zig(len(clean_acc)) + clean_acc.encode()
    mid += await has_ssan_zig(len(esh)) + esh
    tg = (await uleb_encode(int(account_id)) + await uleb_encode(int(block_val)) +
          await uleb_encode(1) + await uleb_encode(int(mode_id)) +
          await uleb_encode(int(block_val)) + await uleb_encode(int(map_id)) + mid)
    process = await build_packet(0x5E, match_code, 2, 447, 0, 1, garena420, udp_key)
    loading = await build_packet(0x5A, match_code, 2, 448, 1, 1, tg, udp_key)
    return process.hex(), loading.hex()

async def nggl_classify(frame):
    return {1: "HELLO", 2: "ACK", 3: "PING", 100: "JOIN_MATCH"}.get(frame["cmd"], "DATA")

async def nggl_reply_for(frame, key, mask, ack_key=0x68, ping_key=0x6D, hello_key=0x5B, ack_style="short"):
    _, nr = await layouts_from_mask(mask)
    typ = await nggl_classify(frame)
    if typ == "HELLO":
        if ack_style == "echo":
            content = frame["content"] if frame["content"] else b"\x10\x00\x00\x00"
            return typ, await build_packet(hello_key, nr, 1, 1, None, 1, content, key)
        return typ, await build_packet(ack_key, nr, 0, 2, None, 1, b"\x01\x00", key)
    if typ == "ACK":
        content = frame["content"] if frame["content"] else b"\x01\x00"
        return typ, await build_packet(ack_key, nr, 0, 2, None, 1, content, key)
    if typ == "PING":
        c = frame["content"]
        counter = c[:4] if len(c) >= 4 else c
        return typ, await build_packet(ping_key, nr, 0, 3, None, 0, counter + b"\x00\x00\x00", key, encrypted=False)
    if typ == "JOIN_MATCH":
        return typ, await build_packet(ack_key, nr, 0, 2, None, 1, b"\x02\x00", key)
    return typ, None

async def nggl_keepalive_ping(sock, addr, key_bytes, mask, stop_event):
    nr = (await layouts_from_mask(mask))[1]
    ping_keys = [0x66, 0x6D, 0x69, 0x6C, 0x6B, 0x6E, 0x6F, 0x70]
    loop = asyncio.get_running_loop()
    t0 = time.monotonic()
    i = 0
    while not stop_event.is_set():
        el_ms = int((time.monotonic() - t0) * 1000.0)
        tick = (0xFFFFFFFF - 2 * el_ms) & 0xFFFFFFFF
        body = bytearray()
        _pput_varint(body, tick)
        body += b"\x00\x00\x00"
        pkt = await build_packet(ping_keys[i % len(ping_keys)], nr, 0, 3, None, 0,
                                 bytes(body), key_bytes, encrypted=False)
        try:
            await loop.sock_sendto(sock, pkt, addr)
        except OSError:
            pass
        i += 1
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=max(0.1, 3.0 + random.uniform(-1.2, 1.2)))
        except asyncio.TimeoutError:
            pass


async def play_game_idle(server_ip_port, prepare_packets, post_packet, udp_key, match_code,
                        account_id, player_region, client_version, tag="[?]",
                        account_jwt="", sleep_ms=0, squad_done=None, name="",
                        squad_ids=None, cs_session=None):
    end_reason = "error"
    startup_mono = None
    seen_match_state = False
    captured_own_fields = None
    disconnect_mono = None
    ping_task = move_task = sock = None
    stop_event = asyncio.Event()
    brain = _BotBrain(int(account_id), squad_ids or [int(account_id)],
                      len(squad_ids or [int(account_id)]))
    roster = {}
    try:
        ip, port = server_ip_port.rsplit(":", 1)
        port = int(port)
        loop = asyncio.get_running_loop()
        resolved_ip = await loop.getaddrinfo(ip, port, family=socket.AF_INET, type=socket.SOCK_DGRAM)
        remote = resolved_ip[0][4]
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind(("0.0.0.0", 0))
        except OSError:
            pass
        optimize_udp_socket(sock)
        sock.setblocking(False)
        trace_dir = os.environ.get('MID_PRIVATE_UDP_TRACE')
        trace_file = None
        if trace_dir:
            os.makedirs(trace_dir, mode=0o700, exist_ok=True)
            fd = os.open(os.path.join(trace_dir, f"session_{account_id}_{time.time_ns()}.jsonl"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            trace_file = os.fdopen(fd, 'w', buffering=1)
            def record_trace(event, **fields):
                trace_file.write(json.dumps(dict(event=event, time=time.time(), **fields)) + "\n")
            record_trace('assignment', account_id=int(account_id), udp_key=udp_key, match_code=str(match_code), remote=list(remote))
            original_send, original_recv = loop.sock_sendto, loop.sock_recvfrom
            async def traced_send(s, data, addr):
                result = await original_send(s, data, addr)
                if s is sock: record_trace('send', data=bytes(data).hex())
                return result
            async def traced_recv(s, n):
                data, addr = await original_recv(s, n)
                if s is sock and addr == remote: record_trace('recv', data=data.hex())
                return data, addr
            loop.sock_sendto, loop.sock_recvfrom = traced_send, traced_recv
        if cs_session is None:
            raise ValueError("CS gameplay session required")
        # The Anugl lifecycle owns this socket; cs.zip provides the state,
        # planner, movement packet builder and Homer skill sender.
        cs_session.sock = sock
        cs_session.addr = remote
        udp_key_b = bytes.fromhex(udp_key)
        _, nr = await layouts_from_mask(match_code)
        await asyncio.sleep(random.uniform(0.05, 0.45))
        hello = await nggl_build_hello_packet(f"{account_id}_2585", udp_key_b, match_code)
        _hello_b = bytes.fromhex(hello)
        # Leader-proven live order: HELLO (0x63) first, then 447/448.
        # AUTH-first (0135/0140) got slaves no UDP reply joined=False.
        # No ping before join ack: capture sends AUTH 447/448 first;
        # pre-join ping/ACK packets can make server drop the join.
        ack_state = "waiting_for_hello_reply"
        startup_sent = False
        join_match_received = False
        _udp_logged=set(); _cmd2_post_ack_done=False; _inmatch_sends=0; _last_tick=0.0; _join_resends=0; _last_join_send=0.0; _recv_cmds=set(); _cmds_logged=False; _recv_any=0
        last_activity = time.time()
        handshake_started = time.time()
        session_started = handshake_started
        local_closed = False
        recv_orders = set()
        ack_next = 0

        def _note_order(oid):
            nonlocal ack_next
            if oid is None:
                return False
            recv_orders.add(oid)
            advanced = False
            while ack_next in recv_orders:
                recv_orders.remove(ack_next)
                ack_next = (ack_next + 1) & 0xFFFF
                advanced = True
            return advanced

        async def _send_seq_ack(addr, seq_id):
            pkt = await build_packet(0x68, nr, 0, 2, None, 1,
                                     struct.pack("<H", seq_id & 0xFFFF), udp_key_b)
            try:
                await loop.sock_sendto(sock, pkt, addr)
            except OSError:
                pass

        async def move_loop():
            import cs_gameplay
            from cs_gameplay import CSGameplay
            gameplay = CSGameplay(cs_session, sock, remote)
            # Wake at the CS-rank send cadence (BR pacing: 1.5 s/packet) so
            # movement emits on schedule instead of being capped by the loop.
            tick_dt = getattr(cs_gameplay, "MOVE_INTERVAL_SECONDS", 1.5)
            next_diagnostic = time.monotonic() + 10.0
            while not stop_event.is_set():
                try:
                    previous = gameplay.movement_count
                    gameplay.tick(time.time())
                    if time.monotonic() >= next_diagnostic:
                        snap = cs_session.state.snapshot()
                        entered = getattr(snap, "phase_set_at", 0.0) or 0.0
                        phase_age = (time.time() - entered) if entered else -1.0
                        print(f"  [TEST] {tag} state: identity={snap.my_id is not None} position={snap.my_pos is not None} joined={snap.joined_at is not None} phase={snap.phase} phase_age={phase_age:.1f}s alive={snap.alive} blocked={snap.blocked_ticks} sends={gameplay.movement_count} tick_sends={_inmatch_sends} target={snap.target_short}", flush=True)
                        next_diagnostic += 10.0
                    if previous == 0 and gameplay.movement_count:
                        if trace_file: record_trace('first_movement_attempt')
                        print(f"  [CS] {tag} first position send attempted; acceptance unconfirmed", flush=True)
                    await asyncio.sleep(tick_dt)
                except Exception as exc:
                    print(f"  [CS] {tag} gameplay error: {type(exc).__name__}", flush=True)
                    await asyncio.sleep(1.0)

        async def _inmatch_tick_loop():
            nonlocal _inmatch_sends, _last_tick
            while not stop_event.is_set():
                await asyncio.sleep(2.0)
                if not startup_sent:
                    continue  # tick even before joined/cmd2, keep UDP alive
                # Joined even without identity/cmd101: tick must send (>0),
                # not wait on recv-timeout (frequent recv starved it live).
                _last_tick = time.time(); _inmatch_sends += 1
                try:
                    _tb = bytearray(); _pput_varint(_tb, int(time.time()*1000) & 0xFFFFFFFF); _tb += b"\x00\x00\x00"
                    await loop.sock_sendto(sock, await build_packet(0x66, nr, 0, 3, None, 0, bytes(_tb), udp_key_b, encrypted=False), remote)
                    await loop.sock_sendto(sock, await build_packet(0x68, nr, 0, 2, None, 1, b"\x01\x00", udp_key_b), remote)
                except Exception:
                    pass
                if _inmatch_sends <= 3 or _inmatch_sends % 6 == 0:
                    print(f"  [UDP] {tag} in-match tick sends={_inmatch_sends} identity={'yes' if getattr(cs_session,'own_fields',None) else 'waiting cmd101/2001'}", flush=True)

        async def send_startup():
            nonlocal ack_state, startup_sent, move_task, startup_mono, ping_task
            if startup_sent:
                return
            # CS RANK join is a two-part handshake: cmd 447 carries token[:1060] and
            # cmd 448 carries token[1060:]. The live JWT (~3.3 KB) is split across the
            # two, so the server needs BOTH halves to authenticate the join.
            # Capture order: 447 chunks then 448 back-to-back, NO ACK
            # packet between them (ACK cmd2 mid-handshake = no join ack).
            if prepare_packets:
                for pp in prepare_packets:
                    await loop.sock_sendto(sock, bytes.fromhex(pp), remote)
                    await asyncio.sleep(0.05)
            await loop.sock_sendto(sock, bytes.fromhex(post_packet), remote)
            try:
                cs_session.c2s_order_id = len(prepare_packets or []) + 1
            except Exception:
                pass
            startup_sent = True
            startup_mono = time.monotonic()
            _last_join_send=time.time()
            print(f"  [UDP] {tag} 447+448 sent (original CS)", flush=True)
            ack_state = "thunder_sharma_sent"
            ping_task = asyncio.create_task(nggl_keepalive_ping(sock, remote, udp_key_b, match_code, stop_event))
            move_task = asyncio.create_task(move_loop())
            asyncio.create_task(_inmatch_tick_loop())
            print(f"  [CS] {tag} match startup delivered (cmd 447 prepare + 448); identity capture armed (cmd 101)")

        # HELLO first (leader-proven); 447/448 on hello ack, or after 2s
        # no-ack timeout in recv loop below.
        print(f"  [UDP] {tag} hello sent dest={remote[0]}:{remote[1]} len={len(_hello_b)} op=0x{_hello_b[0]:02x} tag=_2585 (HELLO first, then 447/448)", flush=True)
        await loop.sock_sendto(sock, _hello_b, remote)
        while not local_closed:
            if time.time() - session_started > 3000.0:
                end_reason = "maximum_duration_unconfirmed"
                break
            if not startup_sent and time.time() - handshake_started > 45.0:
                end_reason = "handshake_timeout"
                break
            try:
                resp, saddr = await asyncio.wait_for(loop.sock_recvfrom(sock, 65535), timeout=1.5)
            except asyncio.TimeoutError:
                if ack_state == "ready_to_send_thunder" and not startup_sent:
                    await send_startup()
                elif ack_state == "waiting_for_hello_reply" and not startup_sent and time.time() - handshake_started > 2.0:
                    # Capture/original hello (0x63, _2585) is unchanged, but do
                    # not gate the join on a hello reply: send 447/448 anyway.
                    print(f"  [UDP] {tag} no hello ack in 2s (recv_any={_recv_any}); sending 447+448 without waiting", flush=True)
                    await send_startup()
                elif ack_state == "waiting_for_hello_reply" and time.time() - last_activity > 7.0:
                    await loop.sock_sendto(sock, bytes.fromhex(hello), remote)
                    last_activity = time.time()
                elif startup_sent and not seen_match_state and _join_resends < 3 and time.time() - _last_join_send > 8.0:
                    _join_resends += 1; _last_join_send = time.time()
                    print(f"  [UDP] {tag} no join ack/sync, resend 447+448 try={_join_resends}", flush=True)
                    if not _cmds_logged:
                        _cmds_logged=True
                        print(f"  [UDP] {tag} received cmds={sorted(_recv_cmds)}", flush=True)
                    for pp in (prepare_packets or []):
                        await loop.sock_sendto(sock, bytes.fromhex(pp), remote); await asyncio.sleep(0.05)
                    await loop.sock_sendto(sock, bytes.fromhex(post_packet), remote)
                elif startup_sent and seen_match_state and time.time() - _last_tick > 5.0:
                    # Joined (cmd2) but identity/cmd101 may not have arrived:
                    # keep sending original CS in-match tick (ping+ACK) so
                    # server streams own-state; count sends in log.
                    _last_tick = time.time(); _inmatch_sends += 1
                    _tb = bytearray(); _pput_varint(_tb, int(time.time()*1000) & 0xFFFFFFFF); _tb += b"\x00\x00\x00"
                    await loop.sock_sendto(sock, await build_packet(0x66, nr, 0, 3, None, 0, bytes(_tb), udp_key_b, encrypted=False), remote)
                    await loop.sock_sendto(sock, await build_packet(0x68, nr, 0, 2, None, 1, b"\x01\x00", udp_key_b), remote)
                    if _inmatch_sends <= 3 or _inmatch_sends % 6 == 0:
                        print(f"  [UDP] {tag} in-match tick sends={_inmatch_sends} identity={'yes' if getattr(cs_session,'own_fields',None) else 'waiting cmd101/2001'}", flush=True)
                elif startup_sent and time.time() - last_activity > 150.0:
                    end_reason = "udp_inactive"
                    break
                continue
            if not resp:
                continue
            last_activity = time.time()
            _recv_any += 1
            if _recv_any <= 5:
                print(f"  [UDP] {tag} recv any #{_recv_any} from={saddr[0]}:{saddr[1]} len={len(resp)} head={resp[:8].hex()}", flush=True)
            frame = await decode_packet(resp, udp_key_b, match_code)
            if not frame:
                if _recv_any <= 5:
                    print(f"  [UDP] {tag} recv decode-fail len={len(resp)} head={resp[:8].hex()}", flush=True)
                if saddr == remote:
                    await peek_homer_traffic(cs_session, resp, udp_key_b,
                                             match_code, time.time())
                continue
            cmd = frame.get("cmd")
            if cmd is not None: _recv_cmds.add(cmd)
            content = frame.get("content")
            if cmd in (1,2,100,101,2001,20001,2012,20000,20012) and cmd not in _udp_logged:
                _udp_logged.add(cmd)
                _lbl={1:'hello ack',2:'join ack (cmd2)',100:'join match cmd100',101:'cmd101 joined',2001:'sync 2001',20001:'sync 20001',2012:'sync 2012',20000:'sync 20000',20012:'sync 20012'}[cmd]
                print(f"  [UDP] {tag} {_lbl}", flush=True)
                if cmd in (101,2001,20001,2012,20000,20012): seen_match_state=True
            if cmd == 2 and startup_sent and saddr == remote and not _cmd2_post_ack_done:
                # Original CS post-ack: cmd2 = server accepted 447/448 join.
                # Reply ACK 0100, send one ping/tick, resend 448 once, and
                # treat as joined (cmd101 may never arrive in CS).
                _cmd2_post_ack_done = True
                seen_match_state = True
                try:
                    _st = cs_session.state
                    if getattr(_st, 'joined_at', None) is None:
                        _st.joined_at = time.time()
                except Exception:
                    pass
                _ack0100 = await build_packet(0x68, nr, 0, 2, None, 1, b"\x01\x00", udp_key_b)
                await loop.sock_sendto(sock, _ack0100, remote)
                _tick_body = bytearray(); _pput_varint(_tick_body, int(time.time()*1000) & 0xFFFFFFFF); _tick_body += b"\x00\x00\x00"
                _ping = await build_packet(0x66, nr, 0, 3, None, 0, bytes(_tick_body), udp_key_b, encrypted=False)
                await loop.sock_sendto(sock, _ping, remote)
                await asyncio.sleep(0.15)
                await loop.sock_sendto(sock, bytes.fromhex(post_packet), remote)
                _last_join_send = time.time()
                print(f"  [UDP] {tag} cmd2 post-ack: ACK 0100 + ping/tick + 448 resend once; joined=True (cmd2)", flush=True)
            # Dispatch validated Anugl-decoded payloads into cs.zip's state
            # handlers. Anugl alone handles disconnect and end-of-match.
            # css3 - the user-attested working reference - feeds EVERY decoded
            # server frame to its state handlers (move_state.on_server_frame(frame))
            # with no CRC gate; crcOk is informational there, and it is here too.
            # Requiring crcOk starved the live CS path: when the checksum did not
            # validate, cmd 2001 (own pos/slot), 2012 (enemies), 1901 (round
            # phase) and 250 (Homer ack) were all dropped, so the planner never
            # got a position, a phase or a target and nothing moved. decode_packet
            # already length-validates and each handler shape-validates its body.
            if saddr == remote and cmd not in (4, 101, 103, 107):
                cs_session.router.dispatch(cmd, content, time.time())
            if startup_sent and saddr == remote and (frame.get("flags", 0) & 1) and cmd != 2 and frame.get("orderId") is not None:
                _note_order(frame.get("orderId"))
                try:
                    cs_session.ack_next = ack_next
                    cs_session.ack_pending = True
                except Exception:
                    pass
                await _send_seq_ack(saddr, ack_next)
            if cmd in (4, 103):
                # End markers must come from the assigned endpoint and have a
                # valid CRC. A disconnect is evidence, not confirmed match end.
                if saddr != remote or not frame.get("crcOk") or not startup_sent:
                    continue
                if cmd == 4:
                    disconnect_mono = time.monotonic()
                    end_reason = "udp_disconnect"
                else:
                    end_reason = "match_end_103"
                break
            if cmd == 107:
                # Death subject is not decoded here (identity is captured
                # separately via cmd 101). Preserve the session until end/disconnect.
                if saddr == remote and frame.get("crcOk") and startup_sent:
                    if trace_file: record_trace('death_event_unclassified')
                continue
            if cmd == 101:
                if startup_sent and saddr == remote:
                    if _cs_capture_identity(cs_session, content, account_id) and trace_file:
                        record_trace('identity_captured')
                continue
            if cmd == 2001:
                # Own-state echo: plaintext, shape-validated, adopted with NO crc
                # gate exactly like css3's _on_own_state. This is where our
                # in-match identity ((1 << 24) | slot) and authoritative position
                # come from - NOT the encrypted cmd-101 join, which never yields a
                # usable id and is why CSGameplay.tick() used to bail forever
                # (no movement, no Homer). _cs_adopt_own_state is the real branch
                # the regression tests drive.
                if startup_sent and saddr == remote:
                    seen_match_state = True
                    mp, own_fields = _cs_adopt_own_state(cs_session, content, brain)
                    if own_fields is not None:
                        captured_own_fields = own_fields
                else:
                    mp = _decode_my_state(content)
                    if mp is not None:
                        brain.my_pos = mp
                    # Routine position updates are intentionally quiet.
            elif cmd == 2012:
                players = _decode_other_states(content)
                if players:
                    brain.update_positions(players, roster)
                    if brain.target_short is None:
                        target = brain.nearest_enemy()
                        if target is not None:
                            brain.set_target(target)
                    if brain.target_short is not None:
                        if brain.target_short in players:
                            brain.update_target_pos(players[brain.target_short], time.time())
                        else:
                            brain.clear_target()
                    # Bridge the live enemy into the CS gameplay planner state so
                    # CSGameplay/MovementPlanner actually chases it (the legacy
                    # `brain` above is a dead end for movement).
                    _cs_feed_target(cs_session, players, time.time())
            elif cmd == 551:
                chat = _decode_quick_chat(content)
                if chat and chat[0] in CHAT_FOLLOW_TRIGGERS:
                    brain.set_target(chat[1])
            elif cmd == 130:
                if startup_sent and saddr == remote and frame.get("crcOk"):
                    seen_match_state = True
                print(f"  Bot In Match => {tag}")
            pt = await nggl_classify(frame)
            if pt == "HELLO" and ack_state in ("waiting_for_hello_reply", "thunder_sharma_sent"):
                _, response = await nggl_reply_for(frame, udp_key_b, match_code, ack_style="short")
                if response:
                    await loop.sock_sendto(sock, response, saddr)
                if ack_state == "waiting_for_hello_reply":
                    ack_state = "ack_sent_waiting"
            elif pt == "ACK":
                if ack_state == "waiting_for_hello_reply":
                    _, response = await nggl_reply_for(frame, udp_key_b, match_code)
                    if response:
                        await loop.sock_sendto(sock, response, saddr)
                    ack_state = "ready_to_send_thunder"
                elif ack_state == "ack_sent_waiting":
                    ack_state = "ready_to_send_thunder"
                else:
                    _, response = await nggl_reply_for(frame, udp_key_b, match_code)
                    if response:
                        await loop.sock_sendto(sock, response, saddr)
            elif pt == "PING":
                _, response = await nggl_reply_for(frame, udp_key_b, match_code)
                if response:
                    await loop.sock_sendto(sock, response, saddr)
            elif pt == "JOIN_MATCH" and not join_match_received:
                if not (startup_sent and saddr == remote and frame.get("orderId") is not None):
                    _, response = await nggl_reply_for(frame, udp_key_b, match_code)
                    if response:
                        await loop.sock_sendto(sock, response, saddr)
                join_match_received = True
            if ack_state == "ready_to_send_thunder" and not startup_sent:
                await send_startup()
    except asyncio.CancelledError:
        end_reason = "cancelled"
        raise
    except Exception as exc:
        print(f"  {tag} UDP session error: {type(exc).__name__}: {exc}")
    finally:
        print(f"  {tag} UDP session ended: {end_reason}")
        if trace_file:
            record_trace('end', reason=end_reason)
            trace_file.close()
        if squad_done is not None:
            squad_done.setdefault("reasons", {})[tag] = end_reason
            squad_done.setdefault("end_evidence", {})[tag] = {
                "startup_mono": startup_mono, "seen_match_state": seen_match_state,
                "disconnect_mono": disconnect_mono,
            }
        stop_event.set()
        tasks = [t for t in (ping_task, move_task) if t]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        if sock:
            sock.close()
        if squad_done is not None:
            squad_done["count"] = squad_done.get("count", 0) + 1
            if squad_done["count"] >= squad_done["total"]:
                squad_done["event"].set()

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

# User-approved policy: all local UDP sessions must end, but disconnect or
# inactivity is NOT proof that the match has ended on the server. Requeue may
# overlap a server-side match; retries wait to avoid a tight loop.
MATCH_RETRY_DELAY = 30.0

def squad_completion_result(expected_tags, reasons, evidence):
    expected = set(expected_tags)
    if not expected or set(reasons) != expected:
        return "unconfirmed"
    if all(reasons[t] == "match_end_103" for t in expected):
        return "confirmed_103"
    allowed = {"match_end_103", "udp_disconnect", "udp_inactive"}
    if any(reasons[t] not in allowed for t in expected):
        return "unconfirmed"
    # Distinguish a locally observed match from a failed startup. Either way
    # a failed attempt may be retried, but it must not count as a played round.
    if not all(evidence.get(t, {}).get("seen_match_state") for t in expected
               if reasons[t] != "match_end_103"):
        return "unconfirmed"
    return "local_sessions_ended_unconfirmed"


async def run_one_squad(batch, region_hint=None):
    if not batch:
        return
    if region_hint:
        cfg = build_region_cfg(region_hint)
    else:
        cfg = build_region_cfg(batch[0].get("region", REGION))

    logged_in = []
    for i, rec in enumerate(batch):
        tag = "[M]" if i == 0 else f"[S{i}]"
        try:
            if rec.get('jwt') and rec.get('key') and rec.get('ts'):
                acct = dict(rec); print(f'  {tag} session reuse (equip+TCP same MajorLogin)')
            else:
                acct = await login_account(rec, cfg, tag)
            acct["tag"] = tag; acct["_rec"] = rec; acct["_cfg"] = cfg
            acct["_connect_delay"] = max(0, i - 1) * 1.0
            logged_in.append(acct)
        except Exception as exc:
            print(f"  {tag} login failed: {type(exc).__name__}")
        await asyncio.sleep(1.5)

    if len(logged_in) != len(batch) or len(logged_in) < 2:
        print("  Not all squad accounts logged in; stopping.")
        return False

    master = logged_in[0]
    slaves = logged_in[1:]
    slave_ids = [int(s["ingame_id"]) for s in slaves]
    squad_ids = [int(a["ingame_id"]) for a in logged_in]
    print(f"  Team Leader => {master.get('name', '?')}")
    holder = {
        "group_id": None,
        "team_code": None,
        "team_code_ready": asyncio.Event(),
        "slave_joined": set(), "ready": set(), "queue_ack": False,
        "master_id": None,
        "tcp_barrier": TcpSquadBarrier(squad_ids),
    }
    match_infos = {}
    slave_stop = asyncio.Event()
    squad_done = {"event": asyncio.Event(), "count": 0, "total": len(logged_in), "started_at": time.time()}
    udp_tasks = {}
    _first_udp_at = [None]
    async def _udp_for(acct, r5):
        def _uu(v):
            return v.get("data") if isinstance(v, dict) else v
        server_ip_port = _uu(r5["2"]); udp_key = _uu(r5["3"]); join_token = _uu(r5["4"])
        match_code = str(_uu(r5["42"])); real_match_id = _uu(r5.get("1")) or 0
        real_map_id = _uu(r5.get("6")) or 1; real_game_mode = _uu(r5.get("7")) or 15
        real_sleep_ms = _uu(r5.get("5")) or 0
        thunder, post_packet = await nggl_build_match_startup_packets(
            join_token, udp_key, match_code, int(acct["ingame_id"]), real_match_id,
            server_ip=server_ip_port, region=acct["region"], client_version=_PLAY_VERSION,
            client_version_code="2019118527", access_token=acct["access_token"],
            mode_id=real_game_mode, map_id=real_map_id)
        await play_game_idle(server_ip_port, thunder if isinstance(thunder, list) else [thunder], post_packet, udp_key, match_code,
            int(acct["ingame_id"]), acct["region"], _PLAY_VERSION, tag=acct["tag"],
            account_jwt=join_token, sleep_ms=real_sleep_ms, squad_done=squad_done,
            name=acct.get("name", "?"), squad_ids=squad_ids)
    def _on_match_found(tag, minfo):
        if tag in udp_tasks:
            return
        acct = next((a for a in logged_in if a["tag"] == tag), None)
        if acct is None:
            print(f"  {tag} assignment received but account not found; UDP not started"); return
        def _uu(v):
            return v.get("data") if isinstance(v, dict) else v
        print(f"  {tag} assignment: server={_uu(minfo.get('2'))} mode={_uu(minfo.get('7'))} map={_uu(minfo.get('6'))}")
        print(f"  [UDP] {tag} UDP task start (per-bot, not waiting all 4)")
        if _first_udp_at[0] is None:
            _first_udp_at[0] = time.monotonic()
        udp_tasks[tag] = asyncio.create_task(_udp_for(acct, minfo))
    holder['on_match_found'] = _on_match_found
    slave_tasks = [asyncio.create_task(slave_loop(s, holder, match_infos, slave_stop)) for s in slaves]
    master_task = asyncio.create_task(master_loop(master, slave_ids, holder, match_infos))
    expected_tags = [a["tag"] for a in logged_in]
    deadline = time.time() + 180
    try:
        while time.time() < deadline:
            if all(t in match_infos for t in expected_tags):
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
                    print(f"  Leader connection/team error: {type(exc).__name__}: {exc}")
                break
            await asyncio.sleep(0.5)
    except asyncio.CancelledError:
        slave_stop.set()
        for task in slave_tasks + [master_task]:
            task.cancel()
        await asyncio.gather(*(slave_tasks + [master_task]), return_exceptions=True)
        raise
    missing = [t for t in expected_tags if t not in match_infos]
    if missing and udp_tasks:
        print(f"  Missing assignments {missing} but UDP running for {sorted(udp_tasks)}; continuing match for joined bots")
        missing = []
    if missing:
        slave_stop.set()
        for t in slave_tasks + [master_task]:
            t.cancel()
        await asyncio.gather(*(slave_tasks + [master_task]), return_exceptions=True)
        print(f"  Match not reached (team_code={holder.get('team_code')}); missing assignments for: {', '.join(missing)}; stopping.")
        return False
    # squad_done/udp_tasks already created per-bot on match-found
    tcp_tasks = slave_tasks + [master_task]
    result = False
    try:
        # Refuse to start UDP sessions if assignment endpoints or known match IDs differ.
        def _u(v):
            return v.get("data") if isinstance(v, dict) else v
        assignments = [match_infos[a["tag"]] for a in logged_in if a["tag"] in match_infos]
        endpoints = {_u(r["2"]) for r in assignments}
        ids = {str(_u(r.get("1"))) for r in assignments if _u(r.get("1")) not in (None, "", 0)}
        if len(endpoints) != 1 or len(ids) > 1:
            print("  Squad assignments disagree; stopping without joining.")
            return False
        for a, r5 in zip([a for a in logged_in if a["tag"] in match_infos], assignments):
            server_ip_port = _u(r5["2"])
            udp_key = _u(r5["3"])
            join_token = _u(r5["4"])
            match_code = str(_u(r5["42"]))
            real_match_id = _u(r5.get("1")) or 0
            real_map_id = _u(r5.get("6")) or 1
            real_game_mode = _u(r5.get("7")) or 15
            real_match_mode = _u(r5.get("8")) or 1
            real_sleep_ms = _u(r5.get("5")) or 0
            print(f"  {a['tag']} assignment: mode={real_game_mode} match_mode={real_match_mode} map={real_map_id}")
            if a["tag"] in udp_tasks:
                continue
            thunder, post_packet = await nggl_build_match_startup_packets(
                join_token, udp_key, match_code, int(a["ingame_id"]), real_match_id,
                server_ip=server_ip_port, region=a["region"],
                client_version=_PLAY_VERSION,
                client_version_code="2019118527", access_token=a["access_token"],
                mode_id=real_game_mode, map_id=real_map_id,
            )
            prepare_packets = thunder if isinstance(thunder, list) else [thunder]
            udp_tasks[a["tag"]] = asyncio.create_task(play_game_idle(
                server_ip_port, prepare_packets, post_packet, udp_key, match_code,
                int(a["ingame_id"]), a["region"],
                _PLAY_VERSION, tag=a["tag"],
                account_jwt=join_token, sleep_ms=real_sleep_ms,
                squad_done=squad_done, name=a.get("name", "?"), squad_ids=squad_ids,
            ))
        print("  Match Post")
        # Do not cancel other sessions when one fails: wait for all local UDP
        # sessions to finish before deciding whether to run or retry.
        session_results = await asyncio.gather(*udp_tasks.values(), return_exceptions=True)
        reasons = squad_done.get("reasons", {})
        if any(isinstance(x, BaseException) for x in session_results):
            print(f"  One or more UDP sessions failed; retry required: {reasons}")
            return False
        outcome = squad_completion_result(expected_tags, reasons,
                                           squad_done.get("end_evidence", {}))
        result = outcome != "unconfirmed"
        if outcome == "local_sessions_ended_unconfirmed":
            print("  All local sessions ended. Server match end is NOT confirmed; "
                  "next round is allowed by the selected retry policy.")
        elif not result:
            print(f"  Match start/end unconfirmed: {reasons}; attempt will not count as a completed round.")
        else:
            print("  Match end indicated by cmd 103 for every account.")
        return result
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        print(f"  Squad run error: {type(exc).__name__}: {exc}")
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

async def run_squad_game(accounts, region_hint=None, retry_failures=False):
    try:
        with open(UDP_LOG_FILE, "w", encoding="utf-8") as f:
            f.write(f"# {datetime.now().isoformat()}\n")
    except Exception:
        pass
    if not accounts:
        return False
    batches = [accounts[i:i + SQUAD_PLAYERS] for i in range(0, len(accounts), SQUAD_PLAYERS)]
    if any(len(batch) < 2 for batch in batches):
        print("  Each squad needs at least two accounts; cannot start a one-account batch.")
        return False
    # Batches and retries are serialized. Retry only the failed batch, not
    # earlier successful squads, and never start while prior local tasks run.
    for batch in batches:
        attempt = 0
        while True:
            attempt += 1
            try:
                if await run_one_squad(batch, region_hint=region_hint):
                    break
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                print(f"  Squad attempt failed: {type(exc).__name__}")
            if not retry_failures:
                return False
            print(f"  Match attempt {attempt} failed or was unconfirmed; "
                  f"retrying the same squad in {MATCH_RETRY_DELAY:g} seconds. "
                  "Server-side match state may be unknown.")
            await asyncio.sleep(MATCH_RETRY_DELAY)
    return True

async def start_match_interactive():
    accounts = load_accounts()
    if len(accounts) < 2:
        print(f"  X Need at least 2 accounts (found {len(accounts)})")
        return
    while True:
        try:
            raw = input("  How many matches to run? (1-10000): ").strip()
            match_limit = int(raw)
            if 1 <= match_limit <= 10000:
                break
            print("  ! Enter a number between 1 and 10000")
        except ValueError:
            print("  ! Enter a valid whole number")
        except (EOFError, KeyboardInterrupt):
            print("  Match automation cancelled")
            return
    print(f"  Auto Match enabled: {match_limit} rounds. Press Ctrl+C to stop.")
    print("  WARNING: disconnects/retries do not prove server match completion; IDs may overlap or go offline.")
    for round_no in range(1, match_limit + 1):
        print(f"\n  ===== Match {round_no}/{match_limit} =====")
        try:
            completed = await run_squad_game(accounts, retry_failures=True)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"  ! Match {round_no} error: {exc}")
            completed = False
        if not completed:
            print("  Automatic matches stopped: the squad could not be run.")
            return
        if round_no < match_limit:
            print("  Next match starting automatically in 5 seconds...")
            await asyncio.sleep(5)
    print(f"  Auto Match finished: {match_limit} rounds attempted.")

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