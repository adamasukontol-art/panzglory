__developer__ = "Riduanul Islam"
__developer_id__ = "RiduanCodex"
__brand__ = "SHANTO CODEX"
__project__ = "SHANTO CODEX"

import ast
import asyncio
import hashlib
import hmac
import json
import os
import random
import ssl
import string
import struct
import sys
import threading
import time
import uuid
from datetime import datetime

import aiohttp
import urllib3
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

try:
    import requests as _requests
except ImportError:
    _requests = None

try:
    import httpx as _httpx
except ImportError:
    _httpx = None

sys.dont_write_bytecode = True
urllib3.disable_warnings()

DEVELOPER_NAME = "Riduanul Islam"
BRAND_NAME = "SHANTO CODEX"
TARGET_GEN_COUNT = 4
GEN_THREADS = 1
REGISTER_INTERVAL = 3.0

AES_KEY = b'4>!?DMF*4U+:T$.4'
AES_IV = b'tru1*eN!tIC.b}j~'
CLIENT_VERSION = "1.135.3"
RELEASE_VERSION = "OB56"
REGION_DEFAULT = "BD"
GETLOGIN_HOST_IND = "client.ind.freefiremobile.com"
GETLOGIN_HOST_OTHER = "clientbp.ppmainecoonghj.com"
MAJOR_LOGIN_URL = "https://loginbp.ppmainecoonghj.com/MajorLogin"

DEFAULT_GAME_VERSION = CLIENT_VERSION
DEFAULT_RELEASE_VERSION = RELEASE_VERSION

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)
DEFAULT_ACCOUNTS_PATH = os.path.join(DATA_DIR, "accounts.json")

APP_ID = 100067
GUEST_REGISTER_URL = f"https://{APP_ID}.connect.garena.com/api/v2/oauth/guest:register"
GUEST_TOKEN_GRANT_URL = f"https://{APP_ID}.connect.garena.com/oauth/guest/token/grant"

VERSION_URL = "https://version.common.redflamenco.com"
FALLBACK_LOGIN_URL = (
    MAJOR_LOGIN_URL.rsplit("/MajorLogin", 1)[0].rstrip("/") + "/"
    if "/MajorLogin" in MAJOR_LOGIN_URL
    else "https://loginbp.ppmainecoonghj.com/"
)
HEX_KEY = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
CLIENT_SECRET = HEX_KEY
API_KEY = HEX_KEY.encode("utf-8")

CLIENT_AGENTS = [
    "GarenaMSDK/4.0.42(KB2003 ;Android 13;en;HK;app 2.130.1 2019118332;)",
    "GarenaMSDK/4.0.42(SM-G998B ;Android 14;en;IN;app 2.131.0 2019118527;)",
    "GarenaMSDK/4.0.42(CPH2095 ;Android 12;en;ID;app 2.129.1 2019118142;)",
    "GarenaMSDK/4.0.42(Redmi 2404ARN45A ;Android 13;en;IN;app 2.132.0 2019118721;)",
]

KEYSTREAM = bytes([
    0x30, 0x30, 0x30, 0x32, 0x30, 0x31, 0x37, 0x30,
    0x30, 0x30, 0x30, 0x30, 0x32, 0x30, 0x31, 0x37,
    0x30, 0x30, 0x30, 0x30, 0x30, 0x32, 0x30, 0x31,
    0x37, 0x30, 0x30, 0x30, 0x30, 0x30, 0x32, 0x30
])

GGRE_RAW = bytes.fromhex(
    "474752450101010074020000a1c032da9739fca9d42675b36ae2d8bb1eb62363db9e9aacf5e31b69bba429f196af2a8d07fc613241718f7b614109fa3ad737f74ed07d8102719606abe4a08b9535b4edebc820f32a71b5ec6c13691b95ff26dc3fc04c7b56961743ba398580cc82fe653005f417a05814f4d9a724a4b0c88954c141c765de7ee4833cf72db56cb65b041440fbc85cb901eb6a8c391989645e18233d40eb488411d71cda9af027b9746d05a8d4eafa737db9dd4a876eee8ccb5a7d76ae9ac3c786a2e601bc0ebd50696a34b3b0e0e6ba74b4608cd73b3a513acda9eddc05d23dad74b4840d99e1c7abb7d880c1519806124ba63aeda42a5658e45b7311d5a7d0e1d1e17c95bb83c9f23c6d5ffa32ef2aa1314084727fff95704f5194e2f79cd02c5dd5407a31fade65f53246d7f1f2672ebad8ecbd5cef2f55358f20307b80642f2b694bb34bb51a3eebf615f9e0dc8157f15adea4fb1187daeaf11141c5f4299bdfebf5da802ffcaa2d2c1dcda0ecba2af2fb95a03a93a60189508f1d55a3e8759fc12f1589a40be776f941250127a3a4c50cfb3c5272201181c615a479ff73b269f4d0ad427ec9579fec714ce46821db1285f3aa6c4ac08c18d209dd1db665c497f24926fb63ffc299236bc12b8b0a8eec7b02fa1bd2a0d163b52520706a96aeda5b715144ad6f43760ac1b8e64d5513c4eb0a7beb8f1fc45acc92a8f7cee77fee3e3411a94fb81921ab347a61284d2031899677a0efe11a4fa40a46e53ff3d9e1e333de215eeaab16d8f16885c45f1a11cf28d4fe3d08f58d34a0a326bb9bc4374fc5ebf3f8df781630b04d106791397c26a37f891aeb1722b72c3c21789f0753d63d508b2705d62a4b5671aefae8e902c041dea04bdbf71523a85bbbb3798e162133017d4751665cd1f6f3959dd5d48d7873541b8c0ade5731e94b8177f6b089"
)

_CLIENT_CYCLE = ["aiohttp", "aiohttp", "requests", "requests", "httpx", "httpx"]
_FILE_LOCKS = {}
_FILE_LOCKS_GUARD = threading.Lock()
_VC_CACHE = {}
_VC_LOCK = threading.Lock()

VALID_SERVERS = {
    "BD", "IND", "ME", "ID", "VN", "TH", "PK", "TW",
    "RU", "SAC", "BR", "NA", "SG", "US", "EUROPE"
}

REGION_LANG = {
    "ME": "rc_me",
    "IND": "rc_ind",
    "ID": "rc_id",
    "VN": "rc_vn",
    "TH": "rc_th",
    "BD": "rc_bd",
    "PK": "rc_pk",
    "TW": "rc_tw",
    "RU": "rc_ru",
    "SAC": "rc_sac",
    "BR": "rc_br",
    "NA": "rc_na",
    "SG": "rc_sg",
    "US": "rc_us",
    "EUROPE": "rc_eu",
}

REGION_META = {
    "BD": ("103.230.105.1", "Dhaka", "C"),
    "PK": ("39.53.142.10", "Lahore", "PB"),
    "IND": ("152.59.31.224", "Jabalpur", "MP"),
    "ID": ("114.124.210.5", "Jakarta", "JK"),
    "VN": ("113.190.240.8", "Hanoi", "HN"),
    "TH": ("171.96.170.12", "Bangkok", "10"),
    "ME": ("94.200.145.3", "Dubai", "DU"),
    "SG": ("116.14.88.20", "Singapore", "01"),
    "BR": ("177.38.120.4", "Sao Paulo", "SP"),
    "SAC": ("190.45.110.9", "Santiago", "RM"),
    "NA": ("104.28.14.22", "Dallas", "TX"),
    "US": ("172.58.90.11", "New York", "NY"),
    "EUROPE": ("85.214.132.7", "Berlin", "BE"),
    "RU": ("95.165.140.2", "Moscow", "MOW"),
    "TW": ("114.32.110.6", "Taipei", "TPE"),
}

DEVICE_MODELS = [
    ("SM-E135F", "samsung SM-E135F", "Android 14"),
    ("SM-A125F", "samsung SM-A125F", "Android 12"),
    ("SM-A225F", "samsung SM-A225F", "Android 13"),
    ("SM-G991B", "samsung SM-G991B", "Android 13"),
    ("SM-M325F", "samsung SM-M325F", "Android 13"),
    ("Redmi Note 10", "Xiaomi Redmi Note 10", "Android 12"),
    ("Redmi Note 11", "Xiaomi Redmi Note 11", "Android 13"),
    ("M2101K7AG", "Xiaomi M2101K7AG", "Android 12"),
    ("CPH2219", "OPPO CPH2219", "Android 12"),
    ("CPH2365", "OPPO CPH2365", "Android 13"),
    ("vivo 1904", "vivo 1904", "Android 11"),
    ("V2111", "vivo V2111", "Android 12"),
    ("RMX3263", "realme RMX3263", "Android 12"),
    ("RMX3511", "realme RMX3511", "Android 13"),
    ("moto g(30)", "motorola moto g(30)", "Android 12"),
]

DEVICE_CPUS = [
    "ARMv7 VFPv3 NEON VMH",
    "ARMv8-A NEON",
    "ARMv7 VFPv3 NEON",
    "ARMv8.2-A NEON",
]

DEVICE_GPUS = [
    "Adreno (TM) 640", "Adreno (TM) 610", "Adreno (TM) 619",
    "Mali-G52", "Mali-G57", "Mali-G68", "Mali-G77",
    "PowerVR Rogue GE8320",
]

DEVICE_MEMS = ["1993", "2048", "3072", "4096", "6144"]


def _get_file_lock(path):
    abs_path = os.path.abspath(path)
    with _FILE_LOCKS_GUARD:
        if abs_path not in _FILE_LOCKS:
            _FILE_LOCKS[abs_path] = threading.Lock()
        return _FILE_LOCKS[abs_path]


def _normalize_server_url(url, region=REGION_DEFAULT):
    reg = str(region or REGION_DEFAULT).upper()
    u = str(url or "").strip().rstrip("/")
    if reg == "IND":
        if not u or "client.ind.freefiremobile.com" in u or "ppmainecoonghj.com" in u:
            return f"https://{GETLOGIN_HOST_IND}"
    if u:
        return u
    if GETLOGIN_HOST_OTHER:
        return f"https://{GETLOGIN_HOST_OTHER}"
    if reg in ("BR", "US", "NA", "SAC"):
        return "https://client.us.freefiremobile.com"
    return "https://clientbp.ppmainecoonghj.com"


def _resolve_country_code(target_region=REGION_DEFAULT):
    reg_up = str(target_region or REGION_DEFAULT).upper()
    if reg_up == "EUROPE":
        return "GB"
    if reg_up in ("NA", "SAC"):
        return "US"
    if reg_up == "IND":
        return "IN"
    return reg_up[:2]


def generate_device_info():
    model, device_name, android = random.choice(DEVICE_MODELS)
    return {
        "model": model,
        "device_name": device_name,
        "android": android,
        "api": random.choice([30, 31, 32, 33, 34]),
        "build": ''.join(random.choices(string.ascii_uppercase + string.digits, k=6)),
        "cpu": random.choice(DEVICE_CPUS),
        "gpu": random.choice(DEVICE_GPUS),
        "mem": random.choice(DEVICE_MEMS),
        "mac": ':'.join(f"{random.randint(0, 255):02x}" for _ in range(6)),
        "device_id": f"02-{uuid.uuid4()}",
    }


def generate_password(custom_password=None, region=REGION_DEFAULT):
    if custom_password:
        return str(custom_password)
    reg_up = str(region or REGION_DEFAULT).upper()
    pool = string.ascii_uppercase + string.digits
    p1 = "".join(random.choice(pool) for _ in range(5))
    p2 = "".join(random.choice(pool) for _ in range(5))
    return f"ZX_{reg_up}_{p1}_{p2}"


def generate_name(prefix="Sʜᴀɴᴛᴏ"):
    suffix = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
    return f"{prefix}{suffix}➐"


def generate_datadome():
    length = random.randint(150, 200)
    chars = string.ascii_letters + string.digits + "~_-.!*'()"
    return ''.join(random.choices(chars, k=length))


def generate_signature(s):
    return hmac.new(API_KEY, s.encode("utf-8"), hashlib.sha256).hexdigest()


def encrypt_aes(data):
    return AES.new(AES_KEY, AES.MODE_CBC, AES_IV).encrypt(pad(data, 16))


def _vr(n):
    if n < 0:
        return b""
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            b |= 0x80
        out.append(b)
        if not n:
            return bytes(out)


def create_proto(fields):
    out = bytearray()
    for field, value in fields.items():
        if isinstance(field, str):
            field = int(field)
        if isinstance(value, dict):
            sub = create_proto(value)
            out.extend(_vr((field << 3) | 2) + _vr(len(sub)) + sub)
        elif isinstance(value, int):
            out.extend(_vr((field << 3) | 0) + _vr(value))
        elif isinstance(value, (str, bytes)):
            encoded = value.encode() if isinstance(value, str) else value
            out.extend(_vr((field << 3) | 2) + _vr(len(encoded)) + encoded)
    return bytes(out)


def decode_protobuf(data, raw_fields=None):
    if not isinstance(data, (bytes, bytearray)):
        return {}
    if raw_fields is None:
        raw_fields = ()
    result = {}
    pos = 0
    n = len(data)
    try:
        while pos < n:
            tag = 0
            shift = 0
            vb = 0
            while pos < n:
                b = data[pos]
                pos += 1
                vb += 1
                tag |= (b & 0x7F) << shift
                shift += 7
                if not (b & 0x80):
                    break
                if vb >= 10:
                    return result
            else:
                return result
            field_num = tag >> 3
            wire = tag & 0x07
            if field_num == 0:
                break
            if wire == 0:
                val = 0
                shift = 0
                vb = 0
                while pos < n:
                    b = data[pos]
                    pos += 1
                    vb += 1
                    val |= (b & 0x7F) << shift
                    shift += 7
                    if not (b & 0x80):
                        break
                    if vb >= 10:
                        return result
                else:
                    return result
                value = val
            elif wire == 1:
                if pos + 8 > n:
                    return result
                raw8 = data[pos:pos + 8]
                pos += 8
                f = struct.unpack('<d', raw8)[0]
                value = struct.unpack('<Q', raw8)[0] if (f != f or abs(f) == float('inf')) else f
            elif wire == 2:
                ln = 0
                shift = 0
                vb = 0
                while pos < n:
                    b = data[pos]
                    pos += 1
                    vb += 1
                    ln |= (b & 0x7F) << shift
                    shift += 7
                    if not (b & 0x80):
                        break
                    if vb >= 10:
                        return result
                else:
                    return result
                if pos + ln > n:
                    return result
                raw = bytes(data[pos:pos + ln])
                pos += ln
                if field_num in raw_fields:
                    value = raw
                elif ln == 0:
                    value = ""
                else:
                    nested = decode_protobuf(raw, raw_fields) if len(raw) >= 4 else {}
                    if nested and encode_protobuf(nested) == raw:
                        value = nested
                    else:
                        try:
                            s = raw.decode('utf-8')
                            ok = all(ord(c) >= 0x80 or 0x20 <= ord(c) <= 0x7E or c in '\t\n\r' for c in s)
                            value = s if ok else raw
                        except Exception:
                            value = raw
            elif wire == 5:
                if pos + 4 > n:
                    return result
                raw4 = data[pos:pos + 4]
                pos += 4
                f = struct.unpack('<f', raw4)[0]
                value = struct.unpack('<I', raw4)[0] if (f != f or abs(f) == float('inf')) else f
            else:
                break
            if field_num in result:
                if isinstance(result[field_num], list):
                    result[field_num].append(value)
                else:
                    result[field_num] = [result[field_num], value]
            else:
                result[field_num] = value
    except Exception:
        return result
    return result


def encode_protobuf(data):
    if not isinstance(data, dict):
        return b""
    out = bytearray()
    try:
        for k, v in data.items():
            f = int(k)
            items = v if isinstance(v, list) else [v]
            for item in items:
                if isinstance(item, str) and len(item) >= 3 and item[0] == 'b' and item[1] in ("'", '"') and item[-1] == item[1]:
                    try:
                        _tv = ast.literal_eval(item)
                        if isinstance(_tv, (bytes, bytearray)):
                            item = bytes(_tv)
                    except Exception:
                        pass
                if isinstance(item, bool):
                    item = int(item)
                if isinstance(item, int):
                    out.extend(_vr((f << 3) | 0))
                    uv = item & 0xFFFFFFFFFFFFFFFF if item < 0 else item
                    out.extend(_vr(uv))
                elif isinstance(item, float):
                    out.extend(_vr((f << 3) | 5))
                    out.extend(struct.pack('<f', item))
                elif isinstance(item, str):
                    bb = item.encode('utf-8')
                    out.extend(_vr((f << 3) | 2))
                    out.extend(_vr(len(bb)))
                    out.extend(bb)
                elif isinstance(item, (bytes, bytearray)):
                    out.extend(_vr((f << 3) | 2))
                    out.extend(_vr(len(item)))
                    out.extend(item)
                elif isinstance(item, dict):
                    sub = encode_protobuf(item)
                    out.extend(_vr((f << 3) | 2))
                    out.extend(_vr(len(sub)))
                    out.extend(sub)
    except Exception:
        return bytes(out)
    return bytes(out)


def _select_http_client():
    available = ["aiohttp"]
    if _requests is not None:
        available.append("requests")
    if _httpx is not None:
        available.append("httpx")
    return random.choice(available)


async def _post_random(url, headers, data, timeout_total, timeout_connect, force_client=None):
    client = force_client if force_client else _select_http_client()

    if client == "httpx" and _httpx is not None:
        try:
            async with _httpx.AsyncClient(
                timeout=_httpx.Timeout(timeout_total, connect=timeout_connect),
                follow_redirects=False,
                verify=False,
            ) as s:
                r = await s.post(url, headers=headers, content=data)
                return r.status_code, r.text
        except Exception:
            return None, None

    elif client == "requests" and _requests is not None:
        def _sync():
            try:
                r = _requests.post(
                    url, headers=headers, data=data,
                    timeout=(timeout_connect, timeout_total),
                    verify=False,
                    allow_redirects=False,
                )
                return r.status_code, r.text
            except Exception:
                return None, None
        try:
            return await asyncio.to_thread(_sync)
        except Exception:
            return None, None

    try:
        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE
        conn = aiohttp.TCPConnector(resolver=aiohttp.ThreadedResolver(), ssl=ssl_ctx)
        async with aiohttp.ClientSession(connector=conn) as s:
            async with s.post(
                url, headers=headers, data=data,
                timeout=aiohttp.ClientTimeout(total=timeout_total, connect=timeout_connect),
            ) as r:
                return r.status, await r.text()
    except Exception:
        return None, None


async def fetch_version_info(region=REGION_DEFAULT):
    reg = str(region or REGION_DEFAULT).upper()
    now = time.time()
    with _VC_LOCK:
        cached = _VC_CACHE.get(reg)
        if cached and (now - cached["ts"]) < 300:
            return cached["data"]

    fallback_lu = FALLBACK_LOGIN_URL if FALLBACK_LOGIN_URL.endswith("/") else FALLBACK_LOGIN_URL + "/"
    res = (CLIENT_VERSION, RELEASE_VERSION, fallback_lu, "https://ffmconnect.ppmainecoonghj.com")
    with _VC_LOCK:
        _VC_CACHE[reg] = {"data": res, "ts": now}
    return res


async def register_account(password, gop_url, app_version, target_region=REGION_DEFAULT, client_hint=None):
    device = generate_device_info()
    datadome = generate_datadome()

    payload = json.dumps(
        {"app_id": APP_ID, "client_type": 2, "password": password, "source": 2},
        separators=(",", ":")
    )
    sig = generate_signature(payload)

    country_code = _resolve_country_code(target_region)
    ua = random.choice(CLIENT_AGENTS) if not app_version else (
        f"GarenaMSDK/4.0.42({device['model']} ;{device['android']};"
        f"en;{country_code};app {app_version} 2019118525;)"
    )

    headers = {
        "User-Agent": ua,
        "Accept": "application/json",
        "Content-Type": "application/json; charset=utf-8",
        "Connection": "Keep-Alive",
        "Accept-Encoding": "gzip",
        "Authorization": f"Signature {sig}",
        "Cookie": f"datadome={datadome}",
    }

    endpoints = [GUEST_REGISTER_URL]
    if gop_url:
        custom_reg = f"{str(gop_url).rstrip('/')}/api/v2/oauth/guest:register"
        if custom_reg not in endpoints:
            endpoints.append(custom_reg)

    for url in endpoints:
        status, text = await _post_random(
            url, headers, payload,
            timeout_total=random.uniform(12.0, 20.0),
            timeout_connect=random.uniform(5.0, 10.0),
            force_client=client_hint,
        )
        if status is None or text is None:
            continue
        try:
            d = json.loads(text)
            if d.get("code") == 0 and isinstance(d.get("data"), dict) and "uid" in d["data"]:
                return status, str(d["data"]["uid"]), device, datadome
        except Exception:
            continue

    return None, None, device, datadome


async def grant_token(uid, password, gop_url, app_version, device, datadome, target_region=REGION_DEFAULT):
    """Exchange a newly registered guest UID/password for an OAuth token."""
    country_code = _resolve_country_code(target_region)
    user_agent = (
        f"GarenaMSDK/4.0.42({device['model']} ;{device['android']};"
        f"en;{country_code};app {app_version} 2019118525;)"
        if app_version
        else random.choice(CLIENT_AGENTS)
    )
    form = {
        "uid": str(uid),
        "password": str(password),
        "response_type": "token",
        "client_type": "2",
        "client_secret": CLIENT_SECRET,
        "client_id": str(APP_ID),
    }
    headers = {
        "User-Agent": user_agent,
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
        "Connection": "Keep-Alive",
    }
    try:
        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE
        conn = aiohttp.TCPConnector(resolver=aiohttp.ThreadedResolver(), ssl=ssl_ctx)
        timeout = aiohttp.ClientTimeout(total=30, connect=10)
        async with aiohttp.ClientSession(connector=conn, timeout=timeout) as session:
            async with session.post(GUEST_TOKEN_GRANT_URL, data=form, headers=headers) as response:
                body = await response.text()
                if response.status != 200:
                    return None
                data = json.loads(body)
                if data.get("access_token") and data.get("open_id"):
                    return {
                        "open_id": str(data.get("open_id") or ""),
                        "access_token": str(data.get("access_token") or ""),
                        "platform": data.get("platform", 4),
                    }
                return None
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, TypeError):
        return None


async def major_register(release_v, access_token, open_id, name, game_version, lang_code, login_url=None):
    """Register the guest identity with the game server using Local_Config settings."""
    field14 = bytes(ord(c) ^ KEYSTREAM[i % 32] for i, c in enumerate(open_id))
    if login_url:
        base_login = str(login_url).rstrip("/")
        url = MAJOR_LOGIN_URL.replace(
            "https://loginbp.ppmainecoonghj.com", base_login
        ) if "https://loginbp.ppmainecoonghj.com" in MAJOR_LOGIN_URL else f"{base_login}/MajorRegister"
        if url.endswith("/MajorLogin"):
            url = url[:-len("/MajorLogin")] + "/MajorRegister"
    else:
        url = (
            MAJOR_LOGIN_URL[:-len("/MajorLogin")] + "/MajorRegister"
            if MAJOR_LOGIN_URL.endswith("/MajorLogin")
            else f"{FALLBACK_LOGIN_URL.rstrip('/')}/MajorRegister"
        )

    headers = {
        "Accept": "*/*",
        "Accept-Encoding": "deflate, gzip",
        "Authorization": "Bearer",
        "Content-Type": "application/x-www-form-urlencoded",
        "ReleaseVersion": str(release_v or RELEASE_VERSION),
        "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
        "X-GA": "v1 1",
        "X-GA-SV": str(int(time.time())),
        "X-Unity-Version": "2018.4.12f1",
    }

    fields = {
        1: name,
        2: access_token,
        3: open_id,
        5: 102000007,
        6: 4,
        7: 1,
        13: 1,
        14: field14,
        15: lang_code,
        16: 2,
        20: str(game_version or CLIENT_VERSION),
        21: 1,
        22: GGRE_RAW,
    }

    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE
    conn = aiohttp.TCPConnector(resolver=aiohttp.ThreadedResolver(), ssl=ssl_ctx)
    try:
        payload = encrypt_aes(encode_protobuf(fields))
        async with aiohttp.ClientSession(connector=conn, timeout=aiohttp.ClientTimeout(total=25)) as session:
            async with session.post(url, headers=headers, data=payload) as response:
                content = await response.read()
                if response.status == 200 and content:
                    for off in (0, 64, 48, 32, 80, 16, 8, 96, 128):
                        if off >= len(content):
                            continue
                        try:
                            parsed = decode_protobuf(content[off:])
                            if parsed and 3 in parsed:
                                return parsed
                        except Exception:
                            pass
                    if len(content) % 16 == 0:
                        try:
                            plain = AES.new(AES_KEY, AES.MODE_CBC, AES_IV).decrypt(content)
                            pad_len = plain[-1]
                            if 1 <= pad_len <= 16 and all(b == pad_len for b in plain[-pad_len:]):
                                plain = plain[:-pad_len]
                            parsed = decode_protobuf(plain)
                            if parsed and 3 in parsed:
                                return parsed
                        except Exception:
                            pass
                    return {"_error": f"HTTP 200 unexpected payload ({len(content)}B) @ {url} rv={release_v} cv={game_version}"}

                body_preview = content[:120].decode("utf-8", errors="replace").strip() if content else "empty"
                return {
                    "_error": f"HTTP {response.status} ({body_preview}) @ {url} rv={release_v} cv={game_version}"
                }
    except Exception as exc:
        return {"_error": f"{type(exc).__name__}: {str(exc)[:120]} @ {url}"}


async def gen_get_payload(access_token, open_id, platform, version, lang_code="en", region=REGION_DEFAULT):
    device_id = f"Google|{uuid.uuid4()}"
    ip_addr, city_name, state_code = REGION_META.get(region, ("103.230.105.1", "Dhaka", "C"))

    base = {
        "3": str(datetime.now())[:-7],
        "4": "free fire",
        "5": 1,
        "7": str(version),
        "8": "Android OS 14 / API-34 (UP1A.231005.007/E135FXXSEEZE2)",
        "9": "Handheld",
        "10": "Carrier",
        "11": "CarrierDataNetwork",
        "12": 1672,
        "13": 750,
        "14": "338",
        "15": "ARMv7 VFPv3 NEON | 2002 | 8",
        "16": 3702,
        "17": "Mali-G52",
        "18": "OpenGL ES 3.2 v1.r38p1-01bet0-mbs2v41_0.6d20ec041e51b2f2d25dfc265586ebe8",
        "19": device_id,
        "20": ip_addr,
        "21": lang_code,
        "22": str(open_id),
        "23": str(platform),
        "24": "Handheld",
        "25": "samsung SM-E135F",
        "26": region,
        "29": str(access_token),
        "30": 1,
        "41": "Carrier",
        "42": "4G",
        "57": "7428b253defc164018c604a1ebbfebdf",
        "60": 52037,
        "61": 12263,
        "62": 3723,
        "63": 3,
        "64": 12391,
        "65": 52037,
        "66": 12391,
        "67": 52037,
        "73": 2,
        "74": "/data/app/~~11cX1I9a2OsbN_4l-XiBnQ==/com.dts.freefireth-kdI9kYLF2ST2SRTJZatjvg==/lib/arm",
        "76": 1,
        "77": "b8e0cd5e295eee42f5860d3c86e483dd|/data/app/~~11cX1I9a2OsbN_4l-XiBnQ==/com.dts.freefireth-kdI9kYLF2ST2SRTJZatjvg==/base.apk",
        "78": 3,
        "79": 1,
        "81": "32",
        "83": "2019121229",
        "85": 3,
        "86": "OpenGLES2",
        "87": 8191,
        "88": int(platform),
        "92": 15209,
        "93": "android",
        "94": "KqsHTwH/RGDN0MR+yzK71UI7UefpWrsmG5ee3Tj9n/77BoOFLy3WyYYAq6Av9aKZZZ6co5fPLnK3H5kNh6NZWIF1ZR6ECQoFo/zw4raRlEZLQTxu",
        "95": 111207,
        "96": '{"cur_rate":null,"support_etc2":false}',
        "97": 1,
        "100": str(platform),
        "102": "b'\x11]\x12FW\t\r\x05c'",
        "104": 5218,
        "105": 1,
        "106": "https://dl-bs.ggpolarbear.com/live/ABHotUpdates/|https://core-bs.ggpolarbear.com/live/ABHotUpdates/|ac2c27398b1d5d95a4b6b6e04fa94066",
        "107": "1.7808b26c4b1c200c",
    }

    major = dict(base)
    major["99"] = str(platform)

    if region == "IND":
        login_data = {
            "3": str(datetime.now())[:-7],
            "4": "free fire",
            "5": 1,
            "7": str(version),
            "8": "Android OS 15 / API-35 (V1TDS35H.83-20-5-14/24971a-330658)",
            "9": "Handheld",
            "10": "airtel",
            "11": "WIFI",
            "12": 2400,
            "13": 1080,
            "14": "400",
            "15": "ARM64 FP ASIMD AES | 2200 | 8",
            "16": 7612,
            "17": "PowerVR B-Series BXM-8-256",
            "18": "OpenGL ES 3.2 build 1.15@6133110",
            "19": device_id,
            "20": "152.59.31.224",
            "21": lang_code,
            "22": str(open_id),
            "23": str(platform),
            "24": "Handheld",
            "25": "motorola moto g54 5G",
            "26": "IND",
            "29": str(access_token),
            "30": 1,
            "41": "airtel",
            "42": "WIFI",
            "57": "7428b253defc164018c604a1ebbfebdf",
            "60": 114357,
            "61": 19849,
            "62": 639,
            "64": 20374,
            "65": 114357,
            "66": 20374,
            "67": 114357,
            "73": 3,
            "74": "/data/app/~~Mr6cMT79PYUj97KuJGEBrQ==/com.garena.game.ffi-aofv3G1fCx5GFdDg47Oi8Q==/lib/arm64",
            "76": 3,
            "77": "dd9d4c174e0472d34b7fd34bd5924bc9|/data/app/~~Mr6cMT79PYUj97KuJGEBrQ==/com.garena.game.ffi-aofv3G1fCx5GFdDg47Oi8Q==/base.apk",
            "78": 3,
            "79": 2,
            "81": "64",
            "83": "2019121269",
            "85": 3,
            "86": "OpenGLES2",
            "87": 3071,
            "88": int(platform),
            "90": "Jabalpur",
            "91": "MP",
            "92": 11422,
            "93": "android",
            "94": "KqsHTwQQgziZ3ASdbaca24VYSnL1s1FSwpGOcobnswClOF330XNEm0smFYu9mxXsmAn5qsy+61LhDMGQPqiWErJVyRTho7rxHMyzIRWWecvKC9ik",
            "95": 111207,
            "96": '{"cur_rate":[60,30,90,120],"support_etc2":false}',
            "99": "0",
            "100": str(platform),
            "102": {},
            "104": 22481,
            "105": 1,
            "106": "https://dl-tata.freefireind.in/live/ABHotUpdates/|https://core-tata.freefireind.in/live/ABHotUpdates/|ac2c27398b1d5d95a4b6b6e04fa94066",
            "107": "1.1686d744a88f55b9",
        }
    else:
        login_data = dict(base)
        login_data["90"] = city_name
        login_data["91"] = state_code
        login_data["99"] = "0"
        login_data["103"] = 1

    proto1 = encode_protobuf(major)
    proto2 = encode_protobuf(login_data)
    return encrypt_aes(proto1), encrypt_aes(proto2)


async def gen_major_login(payload, login_url, release_version):
    url = MAJOR_LOGIN_URL or f"{str(login_url or FALLBACK_LOGIN_URL).rstrip('/')}/MajorLogin"
    headers = {
        "Accept": "*/*",
        "Authorization": "Bearer",
        "Content-Type": "application/x-www-form-urlencoded",
        "ReleaseVersion": f"{release_version or RELEASE_VERSION}",
        "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
        "X-GA": "v1 1",
        "X-GA-SV": str(int(time.time())),
        "X-Unity-Version": "2018.4.12f1",
    }
    try:
        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE
        async with aiohttp.ClientSession() as s:
            async with s.post(
                url, data=payload, headers=headers, ssl=ssl_ctx,
                timeout=aiohttp.ClientTimeout(total=15)
            ) as r:
                if r.status != 200:
                    return None
                content = await r.read()
                if len(content) > 64:
                    d = decode_protobuf(content[64:], raw_fields=(22, 23))
                    if d and 8 in d:
                        return d
                d = decode_protobuf(content, raw_fields=(22, 23))
                if d:
                    return d
    except Exception:
        return None


async def choose_region(region, jwt, login_url, release_version):
    url = f"{login_url.rstrip('/')}/ChooseRegion"
    payload = encrypt_aes(create_proto({1: region.upper()}))
    headers = {
        "Accept-Encoding": "gzip",
        "Authorization": f"Bearer {jwt}",
        "Connection": "Keep-Alive",
        "Content-Type": "application/x-www-form-urlencoded",
        "ReleaseVersion": f"{release_version}",
        "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
        "X-GA": "v1 1",
        "X-GA-SV": str(int(time.time())),
        "X-Unity-Version": "2018.4.12f1",
    }
    try:
        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE
        async with aiohttp.ClientSession() as s:
            async with s.post(
                url, data=payload, headers=headers, ssl=ssl_ctx,
                timeout=aiohttp.ClientTimeout(total=15)
            ) as r:
                return r.status
    except Exception:
        return None


async def gen_get_login_data(payload, jwt, server_url, release_version):
    url = f"{server_url.rstrip('/')}/GetLoginData"
    headers = {
        "Accept": "*/*",
        "Authorization": f"Bearer {jwt}",
        "Content-Type": "application/x-www-form-urlencoded",
        "ReleaseVersion": f"{release_version}",
        "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
        "X-GA": "v1 1",
        "X-GA-SV": str(int(time.time())),
        "X-Unity-Version": "2018.4.12f1",
    }
    try:
        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE
        async with aiohttp.ClientSession() as s:
            async with s.post(
                url, data=payload, headers=headers, ssl=ssl_ctx,
                timeout=aiohttp.ClientTimeout(total=15)
            ) as r:
                content = await r.read()
                if r.status != 200:
                    return r.status, None
                for off in [0, 64, 48, 32, 16]:
                    if off >= len(content):
                        continue
                    d = decode_protobuf(content[off:])
                    if d and len(d) >= 3:
                        return r.status, d
                return r.status, decode_protobuf(content)
    except Exception:
        return None, None


async def _rate_limit_register(reg_state):
    async with reg_state["lock"]:
        now = time.monotonic()
        wait = max(REGISTER_INTERVAL - (now - reg_state["ts"]), reg_state["pause_until"] - now)
        if wait > 0:
            await asyncio.sleep(wait)
        reg_state["ts"] = time.monotonic()


async def create_one_account(
    cv, rv, lu, gop, region, region_lang, used_names,
    reg_state=None, prefix="Sʜᴀɴᴛᴏ", custom_password=None, client_hint=None
):
    region_up = str(region or REGION_DEFAULT).upper()
    password = generate_password(custom_password, region=region_up)
    name = generate_name(prefix)
    while name in used_names:
        name = generate_name(prefix)

    if client_hint is None and reg_state is not None:
        await _rate_limit_register(reg_state)

    st, uid, device, datadome = await register_account(
        password, gop, cv, target_region=region_up, client_hint=client_hint
    )
    if not uid:
        return None, f"register(status={st})"

    tok = await grant_token(uid, password, gop, cv, device, datadome, target_region=region_up)
    if not tok:
        return None, f"grant(uid={uid})"

    access_token = tok["access_token"]
    open_id = tok["open_id"]
    platform = tok.get("platform", 4)

    mr = await major_register(rv, access_token, open_id, name, cv, region_lang, login_url=lu)
    if not mr or 3 not in mr:
        detail = mr.get("_error", "no field 3 in response") if isinstance(mr, dict) else "empty response"
        return None, f"major_reg(uid={uid}, {detail})"
    account_id = mr[3]

    mlp, ldp = await gen_get_payload(access_token, open_id, platform, cv, region_lang, region_up)

    ml = await gen_major_login(mlp, lu, rv)
    if not ml or 8 not in ml:
        return None, f"login#1(uid={uid})"
    jwt_token = ml[8]
    server_url = ml.get(10)
    server_region = ml.get(2)

    if not server_url or (server_region and str(server_region).upper() != region_up):
        cr_status = await choose_region(region_up, jwt_token, lu, rv)
        if cr_status != 200:
            return None, f"choose_region({cr_status}, uid={uid})"
        mlp2, ldp = await gen_get_payload(access_token, open_id, platform, cv, region_lang, region_up)
        ml2 = await gen_major_login(mlp2, lu, rv)
        if not ml2 or 8 not in ml2:
            return None, f"login#2(uid={uid})"
        jwt_token = ml2[8]
        server_url = ml2.get(10)
        server_region = ml2.get(2)
        if not server_url:
            return None, f"no_server_url(uid={uid})"

    final_region = str(server_region).upper() if server_region else region_up
    if final_region != region_up:
        return None, f"region_mismatch(got={final_region}, expected={region_up})"

    _, ld = await gen_get_login_data(ldp, jwt_token, server_url, rv)

    level = 2
    exp = 48
    f_addr = "" if final_region == "IND" else "202.81.106.94:39699"
    i_addr = "" if final_region == "IND" else "202.81.106.13:39801"
    final_nick = name

    if isinstance(ld, dict):
        try:
            if isinstance(ld.get(6), int) and ld[6] > 0:
                level = int(ld[6])
        except Exception:
            pass
        try:
            if isinstance(ld.get(7), int) and ld[7] >= 0:
                exp = int(ld[7])
        except Exception:
            pass
        if isinstance(ld.get(4), str) and ld[4].strip():
            final_nick = ld[4].strip()
        if isinstance(ld.get(14), str) and ":" in ld[14]:
            f_addr = ld[14].strip()
        if isinstance(ld.get(32), str) and ":" in ld[32]:
            i_addr = ld[32].strip()

    raw_ak = ml.get(22)
    raw_iv = ml.get(23)
    ak_hex = raw_ak.hex() if isinstance(raw_ak, (bytes, bytearray)) else ""
    iv_hex = raw_iv.hex() if isinstance(raw_iv, (bytes, bytearray)) else ""
    st_num = int(ml[21]) if isinstance(ml.get(21), int) else int(time.time())
    norm_surl = _normalize_server_url(server_url, final_region)

    return {
        "uid": str(uid),
        "password": str(password),
        "name": final_nick,
        "nickname": final_nick,
        "account_id": str(account_id),
        "region": final_region,
        "jwt_token": str(jwt_token),
        "token": str(jwt_token),
        "server_url": norm_surl,
        "functional_addrs": f_addr,
        "informational_addrs": i_addr,
        "access_token": str(access_token),
        "open_id": str(open_id),
        "platform": str(platform),
        "server_time": st_num,
        "aes_ak": ak_hex,
        "iv_i": iv_hex,
        "level": level,
        "exp": exp,
        "date_created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }, None


def save_accounts_json(accounts, path):
    with _get_file_lock(path):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(accounts, f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)


def append_account_record(record, path):
    with _get_file_lock(path):
        items = []
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    old = json.load(f)
                    if isinstance(old, list):
                        items = old
            except Exception:
                items = []
        uid_s = str(record.get("uid", ""))
        if not any(str(x.get("uid")) == uid_s for x in items):
            items.append(record)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(items, f, indent=2, ensure_ascii=False)
            os.replace(tmp, path)


def _read_existing_accounts(path):
    with _get_file_lock(path):
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        return data
            except Exception:
                pass
        return []


async def generate_accounts_batch(
    cv, rv, lu, gop, region, count=TARGET_GEN_COUNT,
    output_path=None, also_save_default=False,
    prefix="Sʜᴀɴᴛᴏ-", custom_password=None, callback=None, cli_print=False
):
    region_up = str(region or REGION_DEFAULT).upper()
    region_lang = REGION_LANG.get(region_up, f"rc_{region_up.lower()}")
    reg_state = {"lock": asyncio.Lock(), "ts": 0.0, "pause_until": 0.0}

    lock = asyncio.Lock()
    batch_accounts = []
    used_names = set()
    attempts = [0]
    count = max(1, int(count))
    max_attempts = max(count * 8, 24)
    last_errors = []

    if output_path:
        for item in _read_existing_accounts(output_path):
            if isinstance(item, dict) and item.get("name"):
                used_names.add(item["name"])

    if also_save_default:
        for item in _read_existing_accounts(DEFAULT_ACCOUNTS_PATH):
            if isinstance(item, dict) and item.get("name"):
                used_names.add(item["name"])

    if cli_print:
        print(f"[{region_up}] Generating {count} accounts...")
    if callback:
        callback(f"Guild Glory Account Pipeline Online -> Queue: {count} | Server: {region_up}")

    worker_count = 1

    async def worker():
        while True:
            async with lock:
                if len(batch_accounts) >= count or attempts[0] >= max_attempts:
                    return
                attempts[0] += 1
                cur_attempt = attempts[0]

            if callback:
                callback(f"Generating guild bot ({len(batch_accounts)}/{count}) [Attempt #{cur_attempt}]...")

            acc, err = await create_one_account(
                cv, rv, lu, gop, region_up, region_lang, used_names,
                reg_state=reg_state, prefix=prefix, custom_password=custom_password
            )
            if acc and err is None:
                async with lock:
                    if len(batch_accounts) >= count:
                        return
                    used_names.add(acc["name"])
                    batch_accounts.append(acc)
                    n = len(batch_accounts)

                    if output_path:
                        cli_record = {
                            "uid": acc["uid"],
                            "password": acc["password"],
                            "name": acc["name"],
                            "account_id": acc["account_id"],
                            "region": acc["region"],
                        }
                        append_account_record(cli_record, output_path)

                    if also_save_default:
                        append_account_record(acc, DEFAULT_ACCOUNTS_PATH)

                if cli_print:
                    print(
                        f"[{n}/{count}] UID: {acc['uid']} | "
                        f"Pass: {acc['password']} | Name: {acc['name']} | "
                        f"AccountID: {acc['account_id']} | Server: {acc['region']}"
                    )
                if callback:
                    callback(f"Generated {n}/{count} -> {acc.get('name')} ({acc.get('uid')})")
            else:
                if err and (not last_errors or last_errors[-1] != str(err)):
                    last_errors.append(str(err))
                    if len(last_errors) > 5:
                        del last_errors[0]
                    if cli_print:
                        print(f"[RETRY] Account attempt failed: {err}")
                await asyncio.sleep(2.5)

    await asyncio.gather(*[asyncio.create_task(worker()) for _ in range(worker_count)])

    if cli_print and output_path:
        print(f"Done! {len(batch_accounts)}/{count} accounts saved to {output_path}")
        if len(batch_accounts) < count and last_errors:
            print("Last errors:")
            for error in last_errors:
                print(f" - {error}")
    if callback:
        callback(f"Guild Glory Squad Ready -> {len(batch_accounts)}/{count} accounts collected.")

    return batch_accounts


async def generate_exact_four(cv, rv, lu, gop, region, path):
    return await generate_accounts_batch(
        cv, rv, lu, gop, region,
        count=TARGET_GEN_COUNT,
        output_path=path,
        also_save_default=False,
        cli_print=True,
    )


def _run_coro_sync(coro):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class RiduanCodexNet:
    def RiduanCodex_packets(
        self, tok, oid, plat, g_ver, lng="en", reg=REGION_DEFAULT, ip=None, dev_id=None, hw=None
    ):
        async def _build():
            return await gen_get_payload(
                access_token=tok,
                open_id=oid,
                platform=plat,
                version=g_ver,
                lang_code=lng,
                region=str(reg or REGION_DEFAULT).upper(),
            )
        return _run_coro_sync(_build())


class RiduanCodexEngine:
    @staticmethod
    def RiduanCodex_ResolveVersionConfiguration(region=REGION_DEFAULT):
        reg_up = str(region or REGION_DEFAULT).upper()
        cv, rv, lu, gop = _run_coro_sync(fetch_version_info(reg_up))
        if not cv or not lu or not gop:
            cv = CLIENT_VERSION
            rv = RELEASE_VERSION
            lu = FALLBACK_LOGIN_URL
            gop = "https://ffmconnect.ppmainecoonghj.com"
        return (rv, cv, lu, gop, cv)

    @classmethod
    def RiduanCodex_GenerateGuestAccount(
        cls,
        region=REGION_DEFAULT,
        prefix="Sʜᴀɴᴛᴏ-",
        session=None,
        custom_password=None,
        output_filename=None,
        active_mode=True,
    ):
        reg_up = str(region or REGION_DEFAULT).upper()
        if reg_up not in VALID_SERVERS:
            return None

        async def _single():
            cv, rv, lu, gop = await fetch_version_info(reg_up)
            if not cv or not lu or not gop:
                return None
            out_path = output_filename or os.path.join(DATA_DIR, f"accounts_{reg_up}.json")
            accs = await generate_accounts_batch(
                cv, rv, lu, gop, reg_up,
                count=1,
                output_path=out_path,
                also_save_default=True,
                prefix=prefix,
                custom_password=custom_password,
                cli_print=False,
            )
            return accs[0] if accs else None

        return _run_coro_sync(_single())

    @classmethod
    def RiduanCodex_CreateGuestAccounts(
        cls, count=4, region=REGION_DEFAULT, prefix="Sʜᴀɴᴛᴏ-", active_mode=True, callback=None
    ):
        reg_up = str(region or REGION_DEFAULT).upper()
        if reg_up not in VALID_SERVERS:
            if callback:
                callback(f"[ERR] Unsupported server region: {reg_up}")
            return []

        async def _batch():
            cv, rv, lu, gop = await fetch_version_info(reg_up)
            if not cv or not lu or not gop:
                if callback:
                    callback(f"[ERR] Failed to fetch version info for {reg_up}")
                return []
            region_backup_file = os.path.join(DATA_DIR, f"accounts_{reg_up}.json")
            return await generate_accounts_batch(
                cv, rv, lu, gop, reg_up,
                count=int(count),
                output_path=region_backup_file,
                also_save_default=True,
                prefix=prefix,
                callback=callback,
                cli_print=False,
            )

        return _run_coro_sync(_batch())


async def main():
    if len(sys.argv) > 1:
        server_input = sys.argv[1].strip().upper()
    else:
        print("Available Servers:", ", ".join(sorted(VALID_SERVERS)))
        server_input = input("Enter Server Name: ").strip().upper()

    if server_input not in VALID_SERVERS:
        print(f"Invalid Server: {server_input}")
        return

    game_version, release_version, login_url, gop_url_1 = await fetch_version_info(server_input)
    if not gop_url_1 or not login_url or not game_version:
        print("Failed to fetch game version from server.")
        return

    if not login_url.endswith("/"):
        login_url += "/"

    output_file = os.path.join(DATA_DIR, f"accounts_{server_input}.json")
    await generate_exact_four(
        game_version, release_version, login_url, gop_url_1, server_input, output_file
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, EOFError):
        sys.exit(0)
