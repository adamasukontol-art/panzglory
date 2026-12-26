# -*- coding: utf-8 -*-
"""
PANZX BR RANK GLORY — Non-Active & Fast Guest Account Generator
Integrated from Guest Generator reference for PANZX Web System.
Default: 4 accounts, PANZX prefix, Non-Active mode.

Guest functions (register_guest, get_token, send_major_register,
send_newbie, send_choose_region) now use gen.py logic.

Homer / Banner / Bio auto-apply helpers added (mirrors
"homer equip and banner.py"). Constants are filled with real values.
"""

import base64
import hmac
import hashlib
import re
import requests
import string
import random
import json
import time
import os
import sys
import uuid
import threading
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Optional, List, Any, Tuple
from urllib.parse import quote

from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad
import urllib3
import socket

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
try:
    import urllib3.util.connection as _u3_conn
    _u3_conn.allowed_gai_family = lambda: socket.AF_INET
except Exception:
    pass

# ==================== CONFIG ====================
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ACCOUNTS_FILE = os.path.join(CURRENT_DIR, "accounts.json")


class Config:
    ACCOUNTS_FILE = ACCOUNTS_FILE
    API_HEX_KEY = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
    API_SECRET_KEY = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"

    AES_KEY = bytes([0x34, 0x3E, 0x21, 0x3F, 0x44, 0x4D, 0x46, 0x2A,
                 0x34, 0x55, 0x2B, 0x3A, 0x54, 0x24, 0x2E, 0x34])
    AES_IV = bytes([0x74, 0x72, 0x75, 0x31, 0x2A, 0x65, 0x4E, 0x21,
                 0x74, 0x49, 0x43, 0x2E, 0x62, 0x7D, 0x6A, 0x7E])

    CLIENT_SECRET = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
    APP_ID = 100067
    RELEASE_VER = "OB56"
    GAME_VERSION = "1.135.2"
    GAME_VERSION_CODE = "2019121229"
    GA_SV = "1794926872"
    UNITY_VERSION = "2018.4.12f1"

    URL_GUEST_REGISTER = "https://100067.connect.garena.com/api/v2/oauth/guest:register"
    URL_TOKEN_GRANT = "https://100067.connect.garena.com/oauth/guest/token/grant"
    URL_MAJOR_LOGIN = "https://loginbp.ppmainecoonghj.com/MajorLogin"
    URL_MAJOR_REGISTER = "https://loginbp.ppmainecoonghj.com/MajorRegister"
    URL_NEWBIE_CHOICE = "https://loginbp.ppmainecoonghj.com/ChooseNewbieChoice"
    URL_GETLOGIN_IND = "https://clientbp.freefireind.in/GetLoginData"

    REGION_LANG = {
        "BD": "bn", "IND": "hi", "PK": "ur", "SG": "en", "ID": "id",
        "ME": "ar", "CIS": "ru", "TH": "th", "EU": "en", "US": "en",
        "SAC": "es", "LK": "en", "VN": "vi", "BR": "pt", "NA": "en"
    }

    BRAND = "PANZX"
    PASSWORD_PREFIX = "PANZX"
    NICK_PREFIX = "PANZX"


# ==================== HOMER / BANNER CONSTANTS ====================
# Nilai diambil langsung dari "homer equip and banner.py" — JANGAN diubah.

# Skill ID untuk preset loadout Homer (dipakai di SelectPresetLoadout).
_MINI_SKILL_HOMOR: int = 5506

# Payload final (sudah AES-CBC encrypted) untuk ClaimAvatarProficiencyAward.
_MINI_CLAIM_AVATAR: bytes = bytes.fromhex(
    "27 D2 78 C5 57 91 4A 29 99 12 90 FC 2D C8 F6 D2"
)

# Payload final (sudah AES-CBC encrypted) untuk ChooseHeadPic.
_MINI_CHOOSE_PIC: bytes = bytes.fromhex(
    "9B B7 A3 17 CD 23 52 54 FE D7 1E C2 EB A1 E7 18"
)

# Teks bio (BBCode warna). Di-encrypt ulang di _mini_auto_bio.
_MINI_AUTO_BIO: str = "[b][c][ff00ae] @PANZX_TEAM"

# Header standar Unity client (dipakai MajorRegister/Newbie/ChooseRegion).
_UNITY_UA = "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)"


def _mini_client_headers(jwt: str, surl: str, rel_ver: str) -> Dict[str, str]:
    """
    Bangun header standar Unity client untuk endpoint in-game.
    Selaras dengan header yang sudah dipakai GarenaClient
    (send_major_register / send_newbie / send_choose_region).
    """
    host = (surl or "").replace("https://", "").replace("http://", "").split("/")[0]
    return {
        "Host": host,
        "User-Agent": _UNITY_UA,
        "Accept": "*/*",
        "Accept-Encoding": "deflate, gzip",
        "Authorization": f"Bearer {jwt}" if jwt else "Bearer",
        "X-GA": "v1 1",
        "X-GA-SV": str(int(time.time())),
        "ReleaseVersion": str(rel_ver or "OB56"),
        "Content-Type": "application/x-www-form-urlencoded",
        "X-Unity-Version": Config.UNITY_VERSION,
        "Connection": "Keep-Alive",
    }


def _mini_auto_homer(session: requests.Session, jwt: str, surl: str, rel_ver: str) -> bool:
    """
    Terapkan preset loadout Homer.
    Struktur payload PERSIS dari referensi:
      1) GiveAccountNewbieRoles  -> {1: 1}
      2) SelectPresetLoadout     -> homer_fields (dengan skill _MINI_SKILL_HOMOR)
    """
    if _MINI_SKILL_HOMOR is None:
        return False
    try:
        hdrs = _mini_client_headers(jwt, surl, rel_ver)

        # 1) GiveAccountNewbieRoles
        p1 = bytes.fromhex(encrypt_aes(create_proto({1: 1}).hex()))
        r1 = session.post(
            f"{surl}/GiveAccountNewbieRoles",
            headers=hdrs,
            data=p1,
            timeout=8,
            verify=False,
        )
        time.sleep(0.1)

        # 2) SelectPresetLoadout dengan skill Homor
        homer_fields = {
            1: {1: 102000037},
            2: {
                1: 102000037,
                2: 50462976,
                3: 414929892933512066,
                4: 0,
            },
            6: {
                1: {
                    1: 1,
                    2: 102000037,
                    3: {1: 3, 2: _MINI_SKILL_HOMOR},
                    6: "PRESET 1",
                    7: 1,
                }
            },
            11: 1,
        }
        p2 = bytes.fromhex(encrypt_aes(create_proto(homer_fields).hex()))
        r2 = session.post(
            f"{surl}/SelectPresetLoadout",
            headers=hdrs,
            data=p2,
            timeout=8,
            verify=False,
        )
        return r1.status_code == 200 and r2.status_code == 200
    except Exception:
        return False


def _mini_auto_banner(session: requests.Session, jwt: str, surl: str, rel_ver: str) -> bool:
    """
    Terapkan banner (avatar proficiency + head pic).
    _MINI_CLAIM_AVATAR dan _MINI_CHOOSE_PIC di referensi SUDAH berupa
    payload final (AES-CBC encrypted), jadi dikirim langsung sebagai data=
    tanpa encrypt_aes() lagi.
    """
    if not _MINI_CLAIM_AVATAR or not _MINI_CHOOSE_PIC:
        return False
    try:
        hdrs = _mini_client_headers(jwt, surl, rel_ver)
        r1 = session.post(
            f"{surl}/ClaimAvatarProficiencyAward",
            headers=hdrs,
            data=_MINI_CLAIM_AVATAR,
            timeout=8,
            verify=False,
        )
        r2 = session.post(
            f"{surl}/ChooseHeadPic",
            headers=hdrs,
            data=_MINI_CHOOSE_PIC,
            timeout=8,
            verify=False,
        )
        return r1.status_code == 200 and r2.status_code == 200
    except Exception:
        return False


def _mini_auto_bio(session: requests.Session, jwt: str, surl: str, rel_ver: str,
                   bio_text: str = None) -> bool:
    """
    Update bio via UpdateSocialBasicInfo.
    Struktur payload persis referensi: {2: 17, 8: bio_text, 9: 1}
    lalu di-AES-CBC encrypt dengan encrypt_aes().
    """
    text = bio_text or _MINI_AUTO_BIO
    if not text:
        return False
    try:
        hdrs = _mini_client_headers(jwt, surl, rel_ver)
        hdrs["user-agent"] = _UNITY_UA
        hdrs["x-unity-version"] = Config.UNITY_VERSION
        hdrs["x-ga-sv"] = str(int(time.time()))
        p = bytes.fromhex(encrypt_aes(create_proto({2: 17, 8: text, 9: 1}).hex()))
        r = session.post(
            f"{surl}/UpdateSocialBasicInfo",
            headers=hdrs,
            data=p,
            timeout=8,
            verify=False,
        )
        return r.status_code == 200
    except Exception:
        return False


# Regional IP pools for authentic MajorLogin registration
REGIONAL_IPS = {
    "BD": ["103.145.210.140", "103.191.178.178", "103.191.179.228", "103.205.180.12", "103.108.144.50"],
    "IND": ["103.212.144.10", "49.36.128.45", "106.51.72.18", "117.211.89.20"],
    "ME": ["178.130.120.15", "82.167.12.33", "212.100.220.14"],
    "SG": ["103.252.112.5", "118.189.15.22", "165.225.112.44"],
    "ID": ["103.10.66.12", "180.252.88.19", "114.124.200.55"],
    "PK": ["110.37.224.15", "182.185.120.25"],
}

INDIA_IPS = ["27.59.76.116", "27.59.76.15", "27.59.76.100", "27.59.76.200"]

REGIONAL_AREAS = {
    "BD": [("Dhaka", "A"), ("Chittagong", "B"), ("Rajshahi", "C"), ("Sylhet", "E"), ("Khulna", "D")],
    "IND": [("Mumbai", "A"), ("Delhi", "B"), ("Bangalore", "C"), ("Kolkata", "D"), ("New Delhi", "DL")],
    "ME": [("Riyadh", "A"), ("Dubai", "B"), ("Jeddah", "C"), ("Cairo", "D")],
    "SG": [("Singapore", "A")],
    "ID": [("Jakarta", "A"), ("Surabaya", "B"), ("Bandung", "C")],
    "PK": [("Karachi", "A"), ("Lahore", "B"), ("Islamabad", "C")],
}

DEVICES = [
    ("Asus ASUS_AI2501_B", "Android OS 12 / API-31 (SP1A.210812.016.C2)", "Adreno (TM) 640", "OpenGL ES 3.2"),
    ("Redmi Note 12 Pro", "Android OS 13 / API-33 (TP1A.220624.014)", "Adreno (TM) 618", "OpenGL ES 3.2"),
    ("Samsung SM-M135F", "Android OS 13 / API-33 (TP1A.220624.014)", "Mali-G68", "OpenGL ES 3.2"),
    ("Realme RMX3630", "Android OS 12 / API-31 (SP1A.210812.016)", "Adreno (TM) 610", "OpenGL ES 3.2"),
    ("Vivo V2149", "Android OS 13 / API-33 (TP1A.220624.014)", "Adreno (TM) 642L", "OpenGL ES 3.2"),
    ("OnePlus CPH2411", "Android OS 13 / API-33 (TP1A.220624.014)", "Adreno (TM) 730", "OpenGL ES 3.2"),
    ("Poco M4 Pro 5G", "Android OS 12 / API-31 (SP1A.210812.016)", "Mali-G57 MC2", "OpenGL ES 3.2"),
]

USER_AGENTS = [
    "GarenaMSDK/4.0.44(Redmi Note 12 Pro;Android 13;bn;BD;app 1.135.2 2019121229;)",
    "GarenaMSDK/4.0.44(Samsung SM-M135F;Android 13;bn;BD;app 1.135.2 2019121229;)",
    "GarenaMSDK/4.0.44(Realme RMX3630;Android 12;bn;BD;app 1.135.2 2019121229;)",
    "GarenaMSDK/4.0.44(Vivo V2149;Android 13;en;BD;app 1.135.2 2019121229;)",
    "GarenaMSDK/4.0.44(OnePlus CPH2411;Android 13;en;BD;app 1.135.2 2019121229;)",
]

FIELD_22 = bytes.fromhex(
    "47475245010101006d020000b260ee08e1f86b4c57f9c70f86bba26ed5d1436bcf52e142db3249d905eded757764991ca31a8373cdd26eab"
    "91b80f3f1f6f262f4f10b895d7b6937ddba30a27197453890e9da49373f736c679b8254e2f8e1623e91084a5fdd5374fe478ff99e010834553fddeb"
    "0bec4018d142e49df9bb236675b67e852f92a43586f7a7d4d0d7a197a1d4da32714dab4d069ad53214e2c33b3877420a12459738c4c619cbd815fa8"
    "78bbd104776bb3e1ac7818d5397b04a666ac57f682763ff2df31bc2f846ddc7904f3dce1bda0c4b01f9698e9166f98c84f92640abe3f6317834a42e"
    "5c12573b46842c1a6ea8fe6ca9c006dca48a2087e1f983dfb5692771e4a0b15b337ad669b1d08b40862b176bace5331b49a767375b1a8469012aa70"
    "a67b55fe71b72478201d0b3ac7269c064c960361e92ee7ba8a42cc6b582bf9b965fb388fa9172ad44c4b073ac23c02080a6bcd106b691ffdf4c7cf7"
    "1e42f2063fcf196e9bddc5e85be1fe5048eb1b31b460efbb46d76195eef9904c4cba326f2e17ff51fec17dd965aa06dadd4ab07d6966e4a7c38e8af"
    "d66dfde56c872bb87516a8f7313c797e4d80e5ad4a5f7afad95c1e0449254adae052e71a3fb98399f93ab30848e0d23252dd45e6fd41bc5fa7303df"
    "b846a8fd713a0032a0b0ae96dfba1bbe41d20abd8099e2cb7fccc329d25bd153029139ef05d090a5093ea557693c0a8d491395b8a23ca844b3887dd"
    "5dfc29ac06f4b9be87883a793211b973465e2644c4f5de02b8ab01571401203fc2740423826858cc6da0194c195d27aac4ec4b9d23d506c1501d064"
    "40aca3fc180926d75d4a004d3dff21eb4ea1e8c86e6c9627248eff953e1d192d5c8efc006a7e512388ef2ebdb72ee3ad42d719f28e8f994e12ebf4c"
    "79f2ffe3abd7408ccd2236a7b89b2606247a732c10c4"
)
KEYSTREAM = bytes([0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30])

_VERSION_CONFIG_CACHE: Dict[str, Tuple[str, str, str, str, str]] = {}
_VERCFG_SIGN_CACHE: Dict[str, str] = {}
DEFAULT_VERCFG_SIGN = "1.ca0297f5195a4bdf"


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def encode_varint(n: int) -> bytes:
    if n < 0:
        return b""
    res = bytearray()
    while True:
        towrite = n & 0x7F
        n >>= 7
        if n:
            res.append(towrite | 0x80)
        else:
            res.append(towrite)
            break
    return bytes(res)


def decode_varint(data: bytes, offset: int) -> Tuple[Optional[int], int]:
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


def decode_protobuf_dict(data: bytes) -> dict:
    result: Dict[str, Any] = {}
    offset = 0
    while offset < len(data):
        tag, offset = decode_varint(data, offset)
        if tag is None:
            break
        wire_type = tag & 0x07
        field_num = str(tag >> 3)
        if wire_type == 0:
            val, offset = decode_varint(data, offset)
            result[field_num] = {"type": "int", "data": val}
        elif wire_type == 2:
            length, offset = decode_varint(data, offset)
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


def create_proto(fields: Dict[Any, Any]) -> bytes:
    """
    Serialize dict to protobuf.
    NOTE: empty dict values are SKIPPED (RishuXMaJor field 102 = {} means
    'do not send this field at all'). Empty strings are still emitted as
    length-delimited zero-length fields.
    """
    buf = bytearray()
    for fn in sorted(int(k) for k in fields.keys()):
        value = fields[fn] if fn in fields else fields.get(str(fn))
        if value is None:
            continue
        if isinstance(value, dict) and not value:
            continue
        if isinstance(value, bool):
            buf.extend(encode_varint((fn << 3) | 0))
            buf.extend(encode_varint(int(value)))
        elif isinstance(value, int):
            buf.extend(encode_varint((fn << 3) | 0))
            buf.extend(encode_varint(value))
        elif isinstance(value, str):
            enc = value.encode("utf-8")
            buf.extend(encode_varint((fn << 3) | 2))
            buf.extend(encode_varint(len(enc)))
            buf.extend(enc)
        elif isinstance(value, (bytes, bytearray)):
            buf.extend(encode_varint((fn << 3) | 2))
            buf.extend(encode_varint(len(value)))
            buf.extend(value)
        elif isinstance(value, dict):
            sub = create_proto(value)
            buf.extend(encode_varint((fn << 3) | 2))
            buf.extend(encode_varint(len(sub)))
            buf.extend(sub)
    return bytes(buf)

_FIELD_102_BYTES = create_proto({8: 3602980918476556118})
DEVICES_FILE = os.path.join(CURRENT_DIR, "devices.json")
_FILE_LOCK = threading.Lock()


def encrypt_aes(hex_data: str) -> str:
    """AES-CBC encrypt a hex string, return hex string."""
    cipher = AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV)
    return cipher.encrypt(pad(bytes.fromhex(hex_data), AES.block_size)).hex()


def _save_device_entry(uid_key: str, device_id: str, client_ip: str, dev_tuple: Optional[Tuple[str, str, str, str]] = None) -> None:
    model, sys_sw, gpu_r, gpu_v = dev_tuple or random.choice(DEVICES)
    brand = model.split()[0] if model else "Xiaomi"
    with _FILE_LOCK:
        try:
            devs = {}
            if os.path.exists(DEVICES_FILE):
                with open(DEVICES_FILE, "r", encoding="utf-8") as f:
                    d = json.load(f)
                    if isinstance(d, dict):
                        devs = d
            devs[str(uid_key)] = {
                "unique_device_id": device_id,
                "client_ip": client_ip,
                "brand": brand,
                "model": model,
                "gpu_renderer": gpu_r,
                "gpu_version": gpu_v,
                "system_software": sys_sw,
            }
            tmp = DEVICES_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(devs, f, indent=2)
            os.replace(tmp, DEVICES_FILE)
        except Exception:
            pass


def generate_random_name(prefix: str = "PANZX") -> str:
    clean_pfx = (prefix or "PANZX").strip().rstrip("_")
    chars = string.ascii_uppercase + string.digits
    suffix = "".join(random.choices(chars, k=5))
    return f"{clean_pfx}_{suffix}"


def generate_password() -> str:
    return hashlib.sha256((str(uuid.uuid4()) + str(time.time())).encode()).hexdigest().upper()


def fetch_version_config(region: str = "BD", session: Optional[requests.Session] = None) -> Tuple[str, str, str, str, str]:
    reg = region.upper()
    if reg in _VERSION_CONFIG_CACHE:
        return _VERSION_CONFIG_CACHE[reg]

    app_version = "1.134.1"
    s = session or requests.Session()
    try:
        ps = s.get("https://play.google.com/store/apps/details?id=com.dts.freefireth&hl=en&gl=US",
                   headers={"User-Agent": "Mozilla/5.0"}, timeout=5, verify=False)
        if ps.status_code == 200:
            matches = re.findall(r'\[\[\["(\d+\.\d+\.\d+)"\]\]', ps.text)
            if matches:
                best = max(matches, key=lambda v: tuple(int(x) for x in v.split(".")))
                if tuple(int(x) for x in best.split(".")) >= (1, 134, 1):
                    app_version = best
    except Exception:
        pass
    lang = Config.REGION_LANG.get(reg, "en")
    url = (
        f"https://version.ggwhitehawk.com/live/ver.php?version={app_version}"
        f"&lang={lang}&device=android&channel=android&appstore=googleplay"
        f"&region={reg}&whitelist_version=1.3.0&whitelist_sp_version=1.0.0"
    )
    res = ("OB56", "1.134.21", "https://loginbp.ppmainecoonghj.com/", "https://ffmconnect.ppmainecoonghj.com", app_version)
    try:
        r = s.get(url, timeout=5, verify=False)
        if r.status_code == 200:
            j = r.json()
            server_url = j.get("server_url") or "https://loginbp.ppmainecoonghj.com/"
            remote_version = j.get("remote_version") or "1.134.21"
            latest_release = j.get("latest_release_version") or "OB56"
            gops = [u.strip() for u in j.get("gop_url", "").split(";") if u.strip()]
            gop_1 = gops[0] if gops else "https://ffmconnect.ppmainecoonghj.com"
            if j.get("vercfg_sign"):
                _VERCFG_SIGN_CACHE[reg] = str(j["vercfg_sign"])
            res = (latest_release, remote_version, server_url, gop_1, app_version)
    except Exception:
        pass

    _VERSION_CONFIG_CACHE[reg] = res
    return res


# ==================== PAYLOAD PROFILES (RishuXMaJor-style) ====================

_MAJOR_LOGIN_PROFILE = {
    4:  "free fire",
    5:  1,
    7:  "2.133.21",
    8:  "Android OS 10 / API-29 (QP1A.190711.020/1617006012)",
    9:  "Handheld",
    10: "Vi India",
    11: "WIFI",
    12: 1600,
    13: 720,
    14: "320",
    15: "ARM64 FP ASIMD AES | 2301 | 8",
    16: 2799,
    17: "PowerVR Rogue GE8320",
    18: "OpenGL ES 3.2 build 1.11@5425693",
    19: None,
    20: None,
    21: "en",
    22: None,
    23: "4",
    24: "Handheld",
    25: "realme RMX2189",
    26: "IND",
    29: None,
    30: 1,
    41: "Vi India",
    42: "WIFI",
    57: "1ac4b80ecf0478a44203bf8fac6120f5",
    60: 19799,
    61: 398,
    62: 5056,
    64: 630,
    65: 19999,
    66: 398,
    67: 19799,
    73: 1,
    74: "/data/app/com.dts.freefiremax-wM_nCGkPxQvCg13Ysj9JlQ==/lib/arm64",
    76: 2,
    77: "38f4751a330688ab124c2c804cec90a5|/data/app/com.dts.freefiremax-wM_nCGkPxQvCg13Ysj9JlQ==/base.apk",
    78: 2,
    79: 2,
    81: "64",
    83: "2019118527",
    85: 3,
    86: "OpenGLES3",
    87: 3071,
    88: 4,
    92: 26920,
    93: "android_max",
    94: "KqsHT6NSaJMIoBpF19ueWylT2LLilQWlyDB5nQyQ2jsLu3lEd8JXKTxMx65YpoRiQkxpKiSBnUtmwpxCc5vDg6wfBGbnRWlykj7m2+kr9/ErkBD9",
    95: 111207,
    96: '{"cur_rate":null,"support_etc2":true}',
    97: 1,
    99: "4",
    100: "4",
    102: {},
    104: 13135,
    105: 1,
    106: "https://dl-tata.freefireind.in/live/ABHotUpdates/|https://core-tata.freefireind.in/live/ABHotUpdates/|b6756df94c9ff39b46f783f0998378a7",
    107: "1.ba9dc3de1bf701c3",
}

_GET_LOGIN_DATA_PROFILE = {
    4:  "free fire",
    5:  1,
    8:  "Android OS 15 / API-35",
    9:  "Handheld",
    10: "airtel",
    11: "CarrierDataNetwork",
    12: 2400,
    13: 1080,
    14: "400",
    15: "ARM64 FP ASIMD AES | 4800 | 8",
    16: 7461,
    17: "Adreno (TM) 710",
    18: "OpenGL ES 3.2",
    19: None,
    20: None,
    21: "en",
    22: None,
    23: "4",
    24: "Handheld",
    25: "motorola moto g96 5G",
    26: "IND",
    29: None,
    30: 1,
    41: "airtel",
    42: "4G",
    57: "1ac4b80ecf0478a44203bf8fac6120f5",
    60: 111316,
    61: 73226,
    62: 690,
    64: 73354,
    65: 111316,
    66: 73354,
    67: 111316,
    73: 3,
    74: "/data/app/arm64",
    76: 2,
    77: "apk",
    78: 2,
    79: 2,
    81: "64",
    83: "2019118527",
    85: 3,
    86: "OpenGLES3",
    87: 4095,
    88: 4,
    90: "New Delhi",
    91: "DL",
    92: 12573,
    93: "android_max",
    94: "KqsHT0wswggWbev04P17TGvl/w+c875HviaAj4qL+YhymI7Psonj/aQgNTNLf+4nm1LzYE6DxxzpZH9FX0Kt119zYuGdivC/V7aWpj4/HNhVAwJy",
    95: 111107,
    96: '{"cur_rate":[60,90,120,144],"support_etc2":true}',
    97: 1,
    99: "0",
    100: "4",
    102: "",
    104: 95926,
    105: 1,
    106: "https://dl.cdn.freefiremobile.com/live/ABHotUpdates/|https://dl-core.cdn.freefiremobile.com/live/ABHotUpdates/|a4332cb1c1a84e51dd77441e4856ed5a",
    107: "1.7a99d677ab872769",
}


def build_login_and_data_payloads(
    access_token: str,
    open_id: str,
    platform: Any,
    game_version: str,
    lang_code: str = "en",
    region: str = "BD",
    client_ip: Optional[str] = None,
    device_id: Optional[str] = None,
    device_profile: Optional[Dict[str, Any]] = None,
    jwt_token: Optional[str] = None,
) -> Tuple[bytes, bytes]:
    device_id = device_id or f"Google|{uuid.uuid4()}"
    plat_str = str(platform)
    now_str_val = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    reg_upper = region.upper()

    if not client_ip or client_ip == "direct":
        if reg_upper == "IND":
            client_ip = random.choice(INDIA_IPS)
        else:
            ip_pool = REGIONAL_IPS.get(reg_upper, REGIONAL_IPS["BD"])
            client_ip = random.choice(ip_pool)

    major_login = dict(_MAJOR_LOGIN_PROFILE)
    major_login.update({
        3:   now_str_val,
        19:  device_id,
        20:  client_ip,
        21:  lang_code or "en",
        22:  str(open_id),
        23:  plat_str,
        26:  reg_upper,
        29:  str(access_token),
        99:  plat_str,
        100: plat_str,
    })

    if isinstance(device_profile, dict):
        if device_profile.get("system_software"):
            major_login[8] = str(device_profile["system_software"])
        if device_profile.get("gpu_renderer"):
            major_login[17] = str(device_profile["gpu_renderer"])
        if device_profile.get("gpu_version"):
            major_login[18] = str(device_profile["gpu_version"])
        if device_profile.get("model"):
            major_login[25] = str(device_profile["model"])

    auth_field_29 = str(jwt_token) if jwt_token else str(access_token)
    get_login_data = dict(_GET_LOGIN_DATA_PROFILE)
    get_login_data.update({
        3:   now_str_val,
        7:   game_version or "1.134.21",
        19:  device_id,
        20:  client_ip,
        21:  lang_code or "en",
        22:  str(open_id),
        23:  plat_str,
        26:  reg_upper,
        29:  auth_field_29,
        99:  "0",
        100: plat_str,
    })

    if isinstance(device_profile, dict):
        if device_profile.get("system_software"):
            get_login_data[8] = str(device_profile["system_software"])
        if device_profile.get("gpu_renderer"):
            get_login_data[17] = str(device_profile["gpu_renderer"])
        if device_profile.get("gpu_version"):
            get_login_data[18] = str(device_profile["gpu_version"])
        if device_profile.get("model"):
            get_login_data[25] = str(device_profile["model"])

    cipher1 = AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV)
    enc_ml = cipher1.encrypt(pad(create_proto(major_login), AES.block_size))

    cipher2 = AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV)
    enc_ld = cipher2.encrypt(pad(create_proto(get_login_data), AES.block_size))

    return enc_ml, enc_ld


def _xor_open_id(open_id: str) -> bytes:
    b = open_id.encode("utf-8")
    return bytes(x ^ KEYSTREAM[i % len(KEYSTREAM)] for i, x in enumerate(b))


class GarenaClient:
    def __init__(self, session: Optional[requests.Session] = None):
        self.session = session or requests.Session()
        self.session.verify = False

    def register_guest(self, password: str, retries: int = 3) -> Optional[str]:
        url = Config.URL_GUEST_REGISTER
        payload = {
            "app_id": Config.APP_ID,
            "client_type": 2,
            "password": password,
            "source": 2,
        }
        body = json.dumps(payload, separators=(",", ":"))
        sig = hmac.new(Config.API_SECRET_KEY.encode(), body.encode(), hashlib.sha256).hexdigest()
        headers = {
            "User-Agent": "GarenaMSDK/4.0.30",
            "Accept": "application/json",
            "Content-Type": "application/json; charset=utf-8",
            "Connection": "Keep-Alive",
            "Accept-Encoding": "gzip",
            "Authorization": f"Signature {sig}",
        }
        for _ in range(retries):
            try:
                r = self.session.post(url, data=body, headers=headers, timeout=15, verify=False)
                if r.status_code != 200:
                    print(f"[GEN] register_guest HTTP {r.status_code}: {r.text[:120]}", flush=True)
                    time.sleep(0.1)
                    continue
                d = r.json()
                if d.get("code") != 0:
                    print(f"[GEN] register_guest rejected: {str(d)[:160]}", flush=True)
                    time.sleep(0.1)
                    continue
                uid = d.get("data", {}).get("uid")
                if uid:
                    return str(uid)
            except Exception as _e:
                print(f"[GEN] register_guest error: {_e}", flush=True)
                time.sleep(0.1)
        return None

    def get_token(self, uid: str, password: str, retries: int = 3) -> Optional[Dict[str, Any]]:
        url = Config.URL_TOKEN_GRANT
        payload = {
            "uid": str(uid),
            "password": password,
            "response_type": "token",
            "client_type": "2",
            "client_secret": Config.CLIENT_SECRET,
            "client_id": str(Config.APP_ID),
        }
        headers = {
            "User-Agent": "GarenaMSDK/4.0.30",
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
            "Connection": "Keep-Alive",
        }
        for _ in range(retries):
            try:
                r = self.session.post(url, data=payload, headers=headers, timeout=30, verify=False)
                if r.status_code != 200:
                    print(f"[GEN] get_token HTTP {r.status_code}: {r.text[:120]}", flush=True)
                    time.sleep(0.1)
                    continue
                d = r.json()
                at = d.get("access_token")
                oi = d.get("open_id")
                if at and oi:
                    return {"access_token": at, "open_id": oi, "platform": 4}
            except Exception as _e:
                print(f"[GEN] get_token error: {_e}", flush=True)
                time.sleep(0.1)
        return None

    def send_major_register(self, nickname: str, access_token: str, open_id: str, region: str = "BD", retries: int = 2) -> Optional[int]:
        lang = Config.REGION_LANG.get(region.upper(), "en")
        fields = {
            1: nickname,
            2: access_token,
            3: open_id,
            5: 102000007,
            6: 4,
            7: 1,
            13: 1,
            14: _xor_open_id(open_id),
            15: lang,
            16: 2,
            20: "1.135.2",
            21: 1,
            22: FIELD_22,
        }
        encrypted = AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV).encrypt(
            pad(create_proto(fields), AES.block_size)
        )
        headers = {
            "Host": "loginbp.ppmainecoonghj.com",
            "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "Accept": "*/*",
            "Accept-Encoding": "deflate, gzip",
            "X-GA-SV": str(int(time.time())),
            "Authorization": "Bearer",
            "X-GA": "v1 1",
            "ReleaseVersion": "OB56",
            "Content-Type": "application/x-www-form-urlencoded",
            "X-Unity-Version": "2018.4.12f1",
            "Content-Length": str(len(encrypted)),
        }
        for _ in range(retries):
            try:
                r = self.session.post(Config.URL_MAJOR_REGISTER, data=encrypted, headers=headers, timeout=30, verify=False)
                if r.status_code != 200:
                    print(f"[GEN] major_register HTTP {r.status_code}: {r.text[:120]}", flush=True)
                    time.sleep(0.1)
                    continue
                proto = decode_protobuf_dict(r.content)
                aid = proto.get("3", {}).get("data") or proto.get(3, {}).get("data") if isinstance(proto.get("3") or proto.get(3), dict) else None
                if aid:
                    return int(aid)
                parsed = decode_protobuf_dict(r.content)
                if "3" in parsed:
                    v = parsed["3"]
                    return int(v["data"] if isinstance(v, dict) else v)
            except Exception:
                time.sleep(0.1)
        return None

    def send_newbie(self, account_id: int, choice: int = 3, retries: int = 2) -> bool:
        plain = create_proto({1: int(account_id), 2: 1, 3: int(choice)})
        encrypted = AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV).encrypt(
            pad(plain, AES.block_size)
        )
        headers = {
            "Host": "loginbp.ppmainecoonghj.com",
            "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "Accept": "*/*",
            "Accept-Encoding": "deflate, gzip",
            "X-GA-SV": str(int(time.time())),
            "Authorization": "Bearer",
            "X-GA": "v1 1",
            "ReleaseVersion": "OB56",
            "Content-Type": "application/x-www-form-urlencoded",
            "X-Unity-Version": "2018.4.12f1",
            "Content-Length": str(len(encrypted)),
        }
        for _ in range(retries):
            try:
                r = self.session.post(Config.URL_NEWBIE_CHOICE, headers=headers, data=encrypted, timeout=30, verify=False)
                if r.status_code == 200:
                    return True
                time.sleep(0.1)
            except Exception:
                time.sleep(0.1)
        return False

    def send_choose_region(self, jwt: str, region: str = "BD", retries: int = 2) -> bool:
        region = str(region or "BD").upper()
        host = "loginbp.ppmainecoonghj.com"
        url = f"https://{host}/ChooseRegion"
        body = AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV).encrypt(
            pad(create_proto({1: region}), AES.block_size)
        )
        headers = {
            "Host": host,
            "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 10; K)",
            "Accept": "*/*",
            "Accept-Encoding": "gzip",
            "Expect": "100-continue",
            "Authorization": f"Bearer {jwt}",
            "X-GA": "v1 1",
            "ReleaseVersion": "OB56",
            "Content-Type": "application/x-www-form-urlencoded",
            "X-Unity-Version": "2018.4.12f1",
            "Content-Length": str(len(body)),
            "Connection": "Keep-Alive",
        }
        for _ in range(retries):
            try:
                r = self.session.post(url, headers=headers, data=body, timeout=30, verify=False)
                if r.status_code == 200:
                    return True
                time.sleep(0.1)
            except Exception:
                time.sleep(0.1)
        return False

    def major_login(self, payload: bytes, login_url: str, release_version: str, retries: int = 3) -> Optional[Dict[str, Any]]:
        url = f"{login_url.rstrip('/')}/MajorLogin"
        hdrs = {
            "Host": "loginbp.ppmainecoonghj.com",
            "Accept": "*/*",
            "Accept-Encoding": "deflate, gzip",
            "Authorization": "Bearer ",
            "Content-Type": "application/x-www-form-urlencoded",
            "ReleaseVersion": release_version,
            "User-Agent": f"UnityPlayer/{Config.UNITY_VERSION} (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "X-GA": "v1 1",
            "X-GA-SV": str(int(time.time())),
            "X-Unity-Version": Config.UNITY_VERSION,
        }
        for _ in range(retries):
            try:
                resp = self.session.post(url, headers=hdrs, data=payload, verify=False, timeout=8)
                if resp.status_code != 200 or len(resp.content) < 40:
                    continue
                if b"Protection Bypass" in resp.content or b"account banned" in resp.content.lower():
                    return None
                best = None
                best_score = -1
                best_off = 0
                for offset in [0, 64, 48, 32, 80, 16, 128, 8, 96, 60, 56, 40, 24, 20, 12, 4]:
                    if offset >= len(resp.content):
                        continue
                    cb = resp.content[offset:]
                    cand = decode_protobuf_dict(cb)
                    if not cand:
                        continue
                    keys = set(cand.keys())
                    has_jwt = ("8" in keys) or (8 in keys)
                    has_url = ("10" in keys) or (10 in keys)
                    score = len(cand) + (100 if has_jwt else 0) + (50 if has_url else 0)
                    if score > best_score:
                        best = cand
                        best_score = score
                        best_off = offset
                    if has_jwt and has_url:
                        break
                if best and (("8" in best) or (8 in best)):
                    best["__RAW_HEX__"] = resp.content.hex()
                    best["__OFFSET__"] = best_off
                    return best
            except Exception:
                time.sleep(0.05)
        return None

    def get_login_data(self, payload: bytes, jwt_token: str, server_url: str, release_version: str) -> Optional[Dict[str, Any]]:
        base = server_url.rstrip("/")
        url = f"{base}/GetLoginData"
        hdrs = {
            "Accept": "*/*",
            "Accept-Encoding": "deflate, gzip",
            "Authorization": f"Bearer {jwt_token}",
            "Content-Type": "application/x-www-form-urlencoded",
            "Host": base.replace("https://", "").replace("http://", "").split("/")[0],
            "ReleaseVersion": str(release_version),
            "User-Agent": f"UnityPlayer/{Config.UNITY_VERSION} (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "X-GA": "v1 1",
            "X-GA-SV": str(int(time.time())),
            "X-Unity-Version": Config.UNITY_VERSION,
            "X-EP-Counter": "1",
        }
        try:
            resp = self.session.post(url, headers=hdrs, data=payload, verify=False, timeout=10)
            if resp.status_code != 200 or len(resp.content) < 50:
                return None
            for off in [0, 64, 48, 32, 16, 8, 4]:
                if off >= len(resp.content):
                    continue
                cand = decode_protobuf_dict(resp.content[off:])
                if cand and ("6" in cand or 6 in cand or "7" in cand or 7 in cand):
                    return cand
            return None
        except Exception:
            return None


def _save_account_record(data: Dict[str, Any], output_filename: Optional[str] = None) -> None:
    filename = output_filename or Config.ACCOUNTS_FILE
    with _FILE_LOCK:
        existing = []
        if os.path.exists(filename):
            try:
                with open(filename, "r", encoding="utf-8") as f:
                    content = json.load(f)
                    if isinstance(content, list):
                        existing = content
            except Exception:
                existing = []
        for acc in existing:
            if str(acc.get("uid")) == str(data.get("uid")):
                return
        existing.append(data)
        try:
            tmp = filename + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(existing, f, indent=2)
            os.replace(tmp, filename)
        except Exception:
            pass


class AccountGenerator:
    @classmethod
    def create_one(
        cls,
        region: str = "BD",
        prefix: str = "PANZX",
        session: Optional[requests.Session] = None,
        custom_password: Optional[str] = None,
        output_filename: Optional[str] = None,
        active_mode: bool = True,
    ) -> Optional[Dict[str, Any]]:
        api = GarenaClient(session)

        def _gd(rj, k):
            if not rj:
                return None
            v = rj.get(str(k))
            if isinstance(v, dict) and "data" in v:
                return v["data"]
            if k in rj and not isinstance(rj[k], dict):
                return rj[k]
            if isinstance(v, dict):
                return v.get("data")
            return None

        release_v, game_version, login_url, gop_url, app_version = fetch_version_config(region, api.session)
        lang = Config.REGION_LANG.get(region.upper(), "en")

        for _attempt in range(3):
            try:
                password = custom_password or generate_password()

                uid = api.register_guest(password)
                if not uid:
                    print("[GEN] step failed: register_guest", flush=True)
                    continue

                tok = api.get_token(uid, password)
                if not tok:
                    print(f"[GEN] step failed: get_token ({uid})", flush=True)
                    continue

                open_id = tok["open_id"]
                access_token = tok["access_token"]
                platform = tok.get("platform", 4)
                if region.upper() == "IND":
                    client_ip = random.choice(INDIA_IPS)
                else:
                    client_ip = random.choice(REGIONAL_IPS.get(region.upper(), REGIONAL_IPS["BD"]))
                device_id = f"Google|{uuid.uuid4()}"
                dev_tuple = random.choice(DEVICES)
                dev_prof = {
                    "model": dev_tuple[0],
                    "system_software": dev_tuple[1],
                    "gpu_renderer": dev_tuple[2],
                    "gpu_version": dev_tuple[3],
                }
                _save_device_entry(uid, device_id, client_ip, dev_tuple=dev_tuple)
                _save_device_entry(open_id, device_id, client_ip, dev_tuple=dev_tuple)

                nick = generate_random_name(prefix)
                account_id = api.send_major_register(nick, access_token, open_id, region)
                if not account_id:
                    dev_tuple = random.choice(DEVICES)
                    dev_prof = {
                        "model": dev_tuple[0],
                        "system_software": dev_tuple[1],
                        "gpu_renderer": dev_tuple[2],
                        "gpu_version": dev_tuple[3],
                    }
                    account_id = api.send_major_register(nick, access_token, open_id, region)
                if not account_id:
                    print(f"[GEN] step failed: major_register ({uid})", flush=True)
                    continue

                api.send_newbie(int(account_id), 3)

                res_json = None
                for _login_att in range(3):
                    mp, _ = build_login_and_data_payloads(
                        access_token, open_id, platform, game_version, lang, region,
                        client_ip, device_id=device_id, device_profile=dev_prof
                    )
                    res_json = api.major_login(mp, login_url, release_v)
                    if res_json and (("8" in res_json) or (8 in res_json)):
                        break
                    time.sleep(0.01)

                if not res_json:
                    print(f"[GEN] step failed: major_login ({uid})", flush=True)
                    continue

                jwt_token = _gd(res_json, 8)
                server_url_raw = _gd(res_json, 10)

                if not jwt_token:
                    continue

                _jreg = ""
                try:
                    _pp = str(jwt_token).split(".")[1]
                    _pp += "=" * (-len(_pp) % 4)
                    _jc = json.loads(base64.urlsafe_b64decode(_pp))
                    _jreg = str(_jc.get("lock_region") or _jc.get("noti_region") or "").upper()
                except Exception:
                    pass
                _region_mismatch = bool(_jreg) and _jreg != region.upper()
                if _region_mismatch:
                    print(f"[GEN] {uid}: server assigned region {_jreg}, wanted {region.upper()} - sending ChooseRegion", flush=True)
                if not server_url_raw or _region_mismatch:
                    _cr_ok = api.send_choose_region(jwt_token, region)
                    if _region_mismatch:
                        print(f"[GEN] {uid}: ChooseRegion {'ok' if _cr_ok else 'refused'}", flush=True)
                    for _login_att2 in range(3):
                        mp2, _ = build_login_and_data_payloads(
                            access_token, open_id, platform, game_version, lang, region,
                            client_ip, device_id=device_id, device_profile=dev_prof
                        )
                        res_json2 = api.major_login(mp2, login_url, release_v)
                        if res_json2 and (("10" in res_json2) or (10 in res_json2)):
                            res_json = res_json2
                            break
                        time.sleep(0.01)

                    jwt_token = _gd(res_json, 8) or jwt_token
                    server_url_raw = _gd(res_json, 10)
                    account_id = _gd(res_json, 1) or account_id

                if not server_url_raw:
                    continue
                if region.upper() == "IND" and ("client.ind.freefiremobile.com" in str(server_url_raw) or "ppmainecoonghj.com" in str(server_url_raw)):
                    server_url_raw = "https://clientbp.freefireind.in"

                server_time = _gd(res_json, 21)
                aes_ak = _gd(res_json, 22)
                iv_i = _gd(res_json, 23)
                if "__RAW_HEX__" in res_json and "__OFFSET__" in res_json:
                    try:
                        _raw = bytes.fromhex(res_json["__RAW_HEX__"])[int(res_json["__OFFSET__"]):]
                        _off = 0
                        _rf = {}
                        while _off < len(_raw):
                            _tag, _off = decode_varint(_raw, _off)
                            if _tag is None: break
                            _fn, _wt = _tag >> 3, _tag & 7
                            if _wt == 0: _, _off = decode_varint(_raw, _off)
                            elif _wt == 2:
                                _ln, _off = decode_varint(_raw, _off)
                                if _ln is None or _off + _ln > len(_raw): break
                                _rf[_fn] = _raw[_off:_off + _ln]; _off += _ln
                            elif _wt == 1: _off += 8
                            elif _wt == 5: _off += 4
                            else: break
                        if isinstance(_rf.get(22), (bytes, bytearray)) and len(_rf[22]) == 16:
                            aes_ak = _rf[22]
                        if isinstance(_rf.get(23), (bytes, bytearray)) and len(_rf[23]) == 16:
                            iv_i = _rf[23]
                    except Exception:
                        pass
                ak_hex = (aes_ak.hex() if isinstance(aes_ak, (bytes, bytearray)) else (str(aes_ak).encode("latin1").hex() if isinstance(aes_ak, str) and len(aes_ak) == 16 else (str(aes_ak) if aes_ak else "")))
                iv_hex = (iv_i.hex() if isinstance(iv_i, (bytes, bytearray)) else (str(iv_i).encode("latin1").hex() if isinstance(iv_i, str) and len(iv_i) == 16 else (str(iv_i) if iv_i else "")))
                st_val = int(server_time) if (server_time and str(server_time).isdigit()) else int(time.time())

                level = 1
                exp = 0
                func_addrs = "" if region.upper() == "IND" else "202.81.106.94:39699"
                info_addrs = "" if region.upper() == "IND" else "202.81.106.13:39801"

                if active_mode:
                    try:
                        _, login_payload = build_login_and_data_payloads(
                            access_token, open_id, platform, game_version, lang, region,
                            client_ip, device_id=device_id, device_profile=dev_prof,
                            jwt_token=jwt_token,
                        )
                        ld_data = api.get_login_data(login_payload, jwt_token, server_url_raw, release_v)
                        if ld_data:
                            def _gf(f, d=None):
                                v = ld_data.get(str(f), {}).get("data")
                                return v if v is not None else d
                            level = int(_gf(6, 2) or 2)
                            exp = int(_gf(7, 48) or 48)
                            nick = _gf(4, nick) or nick
                            func_addrs = _gf(14, func_addrs) or func_addrs
                            info_addrs = _gf(32, info_addrs) or info_addrs
                            acc_id_ld = _gf(1)
                            if acc_id_ld:
                                account_id = acc_id_ld
                        else:
                            level = 2
                            exp = 48
                    except Exception:
                        level = 2
                        exp = 48

                    try:
                        api.send_newbie(int(account_id), 3)
                    except Exception:
                        pass

                    # ── Auto Homer / Banner / Bio ──
                    _sess = api.session
                    try:
                        _mini_auto_homer(_sess, jwt_token, server_url_raw, release_v)
                    except Exception:
                        pass
                    try:
                        _mini_auto_banner(_sess, jwt_token, server_url_raw, release_v)
                    except Exception:
                        pass
                    try:
                        _mini_auto_bio(_sess, jwt_token, server_url_raw, release_v)
                    except Exception:
                        pass

                    record = {
                        "uid": str(uid),
                        "password": password,
                        "account_id": str(account_id or ""),
                        "name": nick,
                        "region": region.upper(),
                        "date_created": now_str(),
                        "jwt_token": jwt_token,
                        "server_url": server_url_raw,
                        "functional_addrs": func_addrs,
                        "informational_addrs": info_addrs,
                        "access_token": access_token,
                        "server_time": st_val,
                        "aes_ak": ak_hex,
                        "iv_i": iv_hex,
                        "activation": True,
                        "activated": True,
                        "status": "ACTIVE",
                        "password_source": "custom" if custom_password else "generated",
                        "level": level,
                        "exp": exp,
                        "bio": _MINI_AUTO_BIO,
                        "bio_status": True,
                    }
                else:
                    record = {
                        "uid": str(uid),
                        "password": password,
                        "account_id": str(account_id or ""),
                        "name": nick,
                        "region": region.upper(),
                        "date_created": now_str(),
                        "jwt_token": jwt_token,
                        "server_url": server_url_raw,
                        "functional_addrs": "202.81.106.94:39699",
                        "informational_addrs": "202.81.106.13:39801",
                        "access_token": access_token,
                        "server_time": st_val,
                        "aes_ak": ak_hex,
                        "iv_i": iv_hex,
                        "activation": False,
                        "activated": False,
                        "status": "NON-ACTIVE",
                        "password_source": "custom" if custom_password else "generated",
                        "level": 1,
                        "exp": 0,
                        "bio": None,
                        "bio_status": False,
                    }

                _save_account_record(record, output_filename)
                return record

            except Exception:
                time.sleep(0.1)

        return None

    @classmethod
    def generate_batch(
        cls,
        count: int = 4,
        region: str = "BD",
        prefix: str = "PANZX",
        active_mode: bool = True,
        callback=None,
    ) -> List[Dict[str, Any]]:
        # Prefer the newer generator (riduan_generator); fall back to the built-in one.
        try:
            import riduan_generator as _rg
            _new = _rg.RiduanCodexEngine.RiduanCodex_CreateGuestAccounts(
                count=count, region=region, prefix=prefix, active_mode=active_mode, callback=callback
            )
            if _new:
                return list(_new)
            if callback:
                callback("[WARN] New generator returned no accounts, falling back to built-in generator...")
        except Exception as _e:
            if callback:
                callback(f"[WARN] New generator error: {_e}; falling back to built-in generator...")

        results: List[Dict[str, Any]] = []
        cb_lock = threading.Lock()

        def _emit(msg: str):
            if callback:
                with cb_lock:
                    callback(msg)

        mode_label = "Active" if active_mode else "Non-Active"
        _emit(f"Initializing PANZX {mode_label} Guest Generation ({count} accounts, Region: {region})...")

        def _worker(idx: int) -> Optional[Dict[str, Any]]:
            _emit(f"[Account {idx}/{count}] Generating guest credentials ({prefix}_)...")
            acc = cls.create_one(region=region, prefix=prefix, active_mode=active_mode)
            if acc:
                _emit(f"[OK] [Account {idx}/{count}] Created: {acc.get('name')} | UID: {acc.get('uid')} | Status: {acc.get('status')}")
                return acc
            _emit(f"[WARN] [Account {idx}/{count}] Generation failed, retrying...")
            retry_acc = cls.create_one(region=region, prefix=prefix, active_mode=active_mode)
            if retry_acc:
                _emit(f"[OK] [Account {idx}/{count}] Created: {retry_acc.get('name')} | UID: {retry_acc.get('uid')}")
                return retry_acc
            return None

        max_workers = min(max(1, count), 8)
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = [pool.submit(_worker, idx) for idx in range(1, count + 1)]
            for fut in as_completed(futures):
                try:
                    acc = fut.result()
                    if acc:
                        results.append(acc)
                except Exception:
                    pass

        _emit(f"Generated {len(results)}/{count} PANZX accounts successfully.")
        return results


if __name__ == "__main__":
    print("=" * 60)
    print("  PANZX BR RANK GLORY — GUEST ACCOUNT GENERATOR")
    print("=" * 60)
    def _print_cb(msg):
        print(f"[*] {msg}")
    res = AccountGenerator.generate_batch(count=4, region="BD", prefix="PANZX", callback=_print_cb)
    print(f"\nCompleted! Generated {len(res)} accounts.")
    for r in res:
        print(f"UID: {r['uid']} | Password: {r['password']} | Name: {r['name']}")
