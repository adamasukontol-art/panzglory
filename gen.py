#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ═══════════════════════════════════════════════════════════════════════════
#   PANZX TEAM & B10 TEAM FAST GENERATE V2.0
#   PANZX TEAM x B10 TEAM PREMIUM
# ═══════════════════════════════════════════════════════════════════════════
import os, sys, time, json, random, string, hmac, hashlib, subprocess, secrets
from typing import Dict, Optional, Any
import urllib3

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# ═══════════════════════════════════════════════════════════════════════════
#  COLORS & UI EFFECTS (FULL CYAN/BLUE)
# ═══════════════════════════════════════════════════════════════════════════
class C:
    CYAN  = '\033[96m'
    BLUE  = '\033[94m'
    GREEN = '\033[92m'
    WHITE = '\033[97m'
    DIM   = '\033[2m'
    BOLD  = '\033[1m'
    END   = '\033[0m'

def loading_animation(text):
    chars = "◐◓◑◒"
    for _ in range(15):
        for char in chars:
            sys.stdout.write(f"\r{C.CYAN}[{char}] {C.WHITE}{text}{C.END}")
            sys.stdout.flush()
            time.sleep(0.04)
    sys.stdout.write(f"\r{C.GREEN}[✓] {C.WHITE}{text} {C.END}\n")

def type_writer(text, color=C.CYAN, delay=0.04):
    for char in text:
        sys.stdout.write(f"{color}{char}{C.END}")
        sys.stdout.flush()
        time.sleep(delay)
    print()

def _banner_art(offset=0.0):
    logo = [
        "██████╗ ██████╗ ██╗   ██╗    ████████╗███████╗ █████╗ ███╗   ███╗",
        "██╔════╝██╔════╝ ██║   ██║    ╚══██╔══╝██╔════╝██╔══██╗████╗ ████║",
        "██║     ██║  ███╗██║   ██║       ██║   █████╗  ███████║██╔████╔██║",
        "██║     ██║   ██║██║   ██║       ██║   ██╔══╝  ██╔══██║██║╚██╔╝██║",
        "╚██████╗╚██████╔╝╚██████╔╝       ██║   ███████╗██║  ██║██║ ╚═╝ ██║",
        " ╚═════╝ ╚═════╝  ╚═════╝        ╚═╝   ╚══════╝╚═╝  ╚═╝╚═╝     ╚═╝",
    ]
    return [C.BOLD + C.BLUE + line + C.END for line in logo]

def _render_banner(offset=0.0):
    sys.stdout.write("\033[2J\033[H")
    for line in _banner_art(offset):
        sys.stdout.write(line + "\033[K\n")
    sys.stdout.write(f"{C.BLUE}╔══════════════════════════════════════════════════╗{C.END}\033[K\n")
    sys.stdout.write(f"{C.BLUE}║{C.BOLD}{C.WHITE}      PANZX TEAM  x  B10 TEAM  FAST GENERATE       {C.END}{C.BLUE}║{C.END}\033[K\n")
    sys.stdout.write(f"{C.BLUE}║{C.CYAN}          PANZX TEAM PREMIUM GENERATOR              {C.BLUE}║{C.END}\033[K\n")
    sys.stdout.write(f"{C.BLUE}╚══════════════════════════════════════════════════╝{C.END}\033[K\n")
    sys.stdout.write(f"{C.DIM}────────────────────────────────────────────────────{C.END}\033[K\n")
    sys.stdout.flush()

def print_banner():
    frames = 18
    for frame in range(frames):
        _render_banner((frame * 0.045) % 1.0)
        time.sleep(0.10)
    _render_banner((frames * 0.045) % 1.0)

# ═══════════════════════════════════════════════════════════════════════════
#  BOOTSTRAP
# ═══════════════════════════════════════════════════════════════════════════
class _Bootstrapper:
    @staticmethod
    def install() -> None:
        required = [('requests', 'requests'), ('Crypto', 'pycryptodome')]
        for mod_name, pip_name in required:
            try: __import__(mod_name)
            except ImportError:
                subprocess.run([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', pip_name, '-q'],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)

_Bootstrapper.install()
import requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ═══════════════════════════════════════════════════════════════════════════
#  CONFIG (EXACT VALUES FROM GNR.py)
# ═══════════════════════════════════════════════════════════════════════════
class Config:
    ACCOUNTS_FILE = "accounts.json"
    API_SECRET_KEY = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
    AES_KEY = bytes([89, 103, 38, 116, 99, 37, 68, 69, 117, 104, 54, 37, 90, 99, 94, 56])
    AES_IV  = bytes([54, 111, 121, 90, 68, 114, 50, 50, 69, 51, 121, 99, 104, 106, 77, 37])
    
    NAME_PREFIX = "PANZX_"
    GEN_COUNT = 4
    DEFAULT_REGION = "BD"
    REGION_LANG = {
        "ME": "ar", "IND": "hi", "ID": "id", "VN": "vi", "TH": "th",
        "BD": "bn", "PK": "ur", "TW": "zh", "CIS": "ru", "SAC": "es",
        "BR": "pt", "NA": "en", "LK": "en",
    }
    
    OAUTH_REGISTER_URL = "https://100067.connect.garena.com/api/v2/oauth/guest:register"
    OAUTH_TOKEN_URL    = "https://100067.connect.garena.com/oauth/guest/token/grant"
    MAJOR_REGISTER_URL = "https://loginbp.ppmainecoonghj.com/MajorRegister"
    NEWBIE_URL         = "https://loginbp.ppmainecoonghj.com/ChooseNewbieChoice"
    MAJOR_LOGIN_URL    = "https://loginbp.ppmainecoonghj.com/MajorLogin"
    CHOOSE_REGION_URL  = "https://loginbp.ppmainecoonghj.com/ChooseRegion"
    GET_LOGIN_URL      = "https://clientbp.ppmainecoonghj.com/GetLoginData"
    
    XOR_KEY = [0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30,0x31,0x37,
               0x30,0x30,0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30]
    
    FIELD_22_HEX = (
        "474752450101010062020000a78910bd098e3ff2e4345d59a31db114ea088f37e32e65"
        "212ff96621793d9eb78720d0bf2ac95176569765247ada5eb01376b3b9931794a4946"
        "d76ef8890779f3f2129317e6e1cb2fdcf7b06247cea343b8d4f167eff85a2e1dfe99"
        "b4583a7e1a155dbe7f7f85cff3b223eb77222ec1228f3ee1ef6ce7f8ca24b00a554"
        "e497328812f8df74c82d519ae3e3ceab436eb145e8a517089a7cef6a4efb22214b2"
        "a4b19989b74807584afe5e52825e7ac60e19a596a9bf02d961de6a0ed2515ec6023"
        "fdb7684d9464b97b21c527ce61b6bee4ef30d20a1fa33a996952d44d44e44f2f86c"
        "768aaf2a7808ad60f91048dca0207961ba7c2555c48341b30190debc775edb2cee24"
        "4cf51fca3760ce4388be2db45e80b813b5beb9c784007b7762d7a1e428affc8a3a4"
        "cd76cbaef648a274297fde33233dccd3f272cb77f39a1affe0365a24954111f768f72"
        "0e77535af024bea2b2726c3bac992374755c3deacf09235e6865d456e651680d115a"
        "751a797225eaacdf9a513cf104526e1a32e5296e111a33ae581a63850837921df848"
        "9adfd41ea895b7cf3f5b2e45d538a6e4f032f590ccbb7daf5fa9c50adadee0799661"
        "4c3f957bda349e6c484fdf55970d1943ad7955a76671298b6d98b636b69ebde6bc94"
        "dbd93ac3393a6ae230130445b2d744189167854a5617be2393e7d8fbb5719a1b4754"
        "1ba466167e3e05a6c244f1301ee2035acf94dffc8adbde747d5cd85e35ead3acc372"
        "a59c4220e54bf63f9d80485f3de2518495c1d0f78c911d2da595911fd2a1989cf17"
        "cf3ded5f6c92dea64d675c555c11df92d6c517ca5d0d61a8962f43f76ec7e87596c"
        "8325ebf9ab0f8e6d2eca33c511ceac6980906ebd68c478665591dcecf788ec6ef34c"
        "fbe3fcc279c6147c5bf91cd43cdc9704236"
    )
    
    FF_CLIENT_VERSION = "1.132.10"
    FF_CLIENT_VERSION_CODE = "2019121227"
    FF_ENGINE_HASH = "1ac4b80ecf0478a44203bf8fac6120f5"
    FF_GPU_VERSION = "OpenGL ES 3.2 v1.r38p1-01bet0-mbs2v41_0.6d20ec041e51b2f2d25dfc265586ebe8"
    FF_EXTRA_INFO = "KqsHT3r+fXQIu/dyZrEa8fJBhbJ5uqDES7YsAUfu+Mck9A+Bly6lFfYk7Q7Nj68pqI8I3g4Oz3gLxWef6Eh/jKyzHug="
    FF_HOT_UPDATE_URLS = "https://dl-bs.ggpolarbear.com/live/ABHotUpdates/|https://core-bs.ggpolarbear.com/live/ABHotUpdates/|1c2462939e53942fc995400436a3dc7b"
    FF_HOT_UPDATE_SIGN = "c8e41b7a93f02d56e1a94c7b8203f5d1"
    FF_UNKNOWN_102 = bytes([0x42, 0x54, 0x4C, 0x10, 0x53, 0x0E, 0x5B, 0x04, 0x30])
    FF_EXTRA_JSON = '{"cur_rate":null,"support_etc2":false}'
    FF_PKG = "com.dts.freefireth"
    FF_LANG = "en"
    FF_REGION = "IN"
    FF_CARRIER = "JIO"
    
    ACTIVATION_REGIONS = {
        "IND": "https://client.ind.freefiremobile.com",
        "BD":  "https://client.bd.freefiremobile.com",
        "ID":  "https://client.id.freefiremobile.com",
        "TH":  "https://client.th.freefiremobile.com",
        "VN":  "https://client.vn.freefiremobile.com",
        "TW":  "https://clientbp.ppmainecoonghj.com",
        "ME":  "https://clientbp.ppmainecoonghj.com",
        "PK":  "https://clientbp.ggpolarbear.com",
        "BR":  "https://clientbp.ggpolarbear.com",
        "NA":  "https://clientbp.ggpolarbear.com",
        "LK":  "https://clientbp.ggpolarbear.com",
        "CIS": "https://clientbp.ggpolarbear.com",
        "SAC": "https://clientbp.ggpolarbear.com",
    }

# ═══════════════════════════════════════════════════════════════════════════
#  HELPERS
# ═══════════════════════════════════════════════════════════════════════════
class ProtoBuilder:
    @staticmethod
    def encode_varint(n: int) -> bytes:
        if n < 0: return b''
        out = bytearray()
        while True:
            b = n & 0x7F; n >>= 7
            if n: b |= 0x80
            out.append(b)
            if not n: break
        return bytes(out)

    @classmethod
    def create_field(cls, field_num: int, value) -> bytes:
        if isinstance(value, int):
            return cls.encode_varint((field_num << 3) | 0) + cls.encode_varint(value)
        elif isinstance(value, (str, bytes)):
            v = value.encode() if isinstance(value, str) else value
            return cls.encode_varint((field_num << 3) | 2) + cls.encode_varint(len(v)) + v
        return b''

    @classmethod
    def build(cls, fields_dict: Dict[int, any]) -> bytes:
        return b''.join(cls.create_field(k, v) for k, v in fields_dict.items())

def read_varint(data, offset):
    r, s = 0, 0
    while True:
        b = data[offset]; offset += 1
        r |= (b & 0x7F) << s
        if not (b & 0x80): break
        s += 7
    return r, offset

def parse_proto(data):
    out = {}; off = 0
    while off < len(data):
        try:
            tag, off = read_varint(data, off)
        except Exception: break
        f = tag >> 3; w = tag & 0x7
        if f == 0: break
        try:
            if w == 0: v, off = read_varint(data, off); out[f] = v
            elif w == 2:
                ln, off = read_varint(data, off)
                val = data[off:off + ln]; off += ln
                try: out[f] = val.decode("utf-8")
                except Exception: out[f] = val.hex()
            else: break
        except Exception: break
    return out

def aes_encrypt(plain):
    return AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV).encrypt(pad(plain, AES.block_size))

def aes_decrypt(ciphertext, key=None, iv=None):
    k = key if key is not None else Config.AES_KEY
    i_ = iv if iv is not None else Config.AES_IV
    if not ciphertext or len(ciphertext) % 16 != 0:
        return ciphertext
    try:
        from Crypto.Util.Padding import unpad as _unpad
        try:
            return _unpad(AES.new(k, AES.MODE_CBC, i_).decrypt(ciphertext), AES.block_size)
        except ValueError:
            return AES.new(k, AES.MODE_CBC, i_).decrypt(ciphertext)
    except Exception:
        return ciphertext

def xor_open_id(open_id: str) -> bytes:
    b = open_id.encode("utf-8")
    return bytes(x ^ Config.XOR_KEY[i % len(Config.XOR_KEY)] for i, x in enumerate(b))

def _ags_generate_password() -> str:
    suffix_chars = string.ascii_uppercase + string.digits
    suffix = "".join(secrets.choice(suffix_chars) for _ in range(5))
    return f"PANZX{suffix}"

def build_custom_name(prefix: str) -> str:
    base = prefix.upper() if prefix else "PANZX_"
    random_chars = ''.join(random.choices(string.ascii_lowercase, k=4))
    return f"{base}{random_chars}"

# ═══════════════════════════════════════════════════════════════════════════
#  VIRTUAL DEVICE (RAM ONLY)
# ═══════════════════════════════════════════════════════════════════════════
_DEVICES_MEM: Dict[str, Dict[str, Any]] = {}
_FF_PAYLOAD_CACHE: Dict[str, bytes] = {}

def _ff_pkg_dir() -> str:
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    return Config.FF_PKG + "-" + "".join(random.choice(alphabet) for _ in range(11)) + "=="

def _ff_md5(nchars: int = 32) -> str:
    return "".join(random.choice("0123456789abcdef") for _ in range(nchars))

def get_ff_device(account_identifier: str) -> Dict[str, Any]:
    acc_key = str(account_identifier)
    dev = _DEVICES_MEM.get(acc_key)
    if dev: return dev
    device_list = [
        ("Xiaomi", "Redmi 1912375Y", "Mali-G52", "Android OS 10 / API-29 (QP1A.190711.020/V12.0.26.0.QCDINXM)"),
        ("Xiaomi", "Redmi Note 8", "Adreno (TM) 610", "Android OS 10 / API-29 (QP1A.190711.020/QP1A.190711.020)"),
        ("Samsung", "SM-A205F", "Mali-G52 MP2", "Android OS 10 / API-29 (QP1A.190711.020)"),
        ("Vivo", "V2027", "Mali-G57 MC2", "Android OS 11 / API-30 (RP1A.200720.011)"),
        ("OPPO", "CPH2145", "Adreno (TM) 610", "Android OS 10 / API-29 (QP1A.190711.020)"),
        ("Realme", "RMX2026", "Mali-G57 MC2", "Android OS 11 / API-30 (RP1A.200720.011)"),
        ("Xiaomi", "M2007J17G", "Adreno (TM) 618", "Android OS 10 / API-29 (QKQ1.190828.002)"),
    ]
    brand, model, gpu, os_ver = random.choice(device_list)
    dev = {
        "unique_device_id": f"Google|{secrets.token_hex(16)}",
        "brand": brand, "model": model, "gpu_renderer": gpu, "system_software": os_ver,
        "screen_dpi": str(random.choice([320, 360, 400, 420])),
        "memory": random.randint(2800, 6500),
        "processor_details": f"ARMv7 VFPv3 NEON | {random.randint(1800, 2400)} | {random.randint(4, 8)}",
        "client_ip": f"{random.randint(103, 223)}.{random.randint(10, 250)}.{random.randint(10, 250)}.{random.randint(10, 250)}",
        "package_dir": _ff_pkg_dir(), "library_token": _ff_md5(),
    }
    _DEVICES_MEM[acc_key] = dev
    return dev

def build_ff_login_fields(open_id: str, access_token: str, platform: str = "4", region: str = "BD") -> Dict[int, Any]:
    dev = get_ff_device(open_id)
    pkg_dir = dev["package_dir"]
    lib_token = dev["library_token"]
    return {
        3: str(int(time.time())), 4: "free fire", 5: 1, 7: Config.FF_CLIENT_VERSION,
        8: dev.get("system_software", "Android OS 11 / API-30 (RP1A.200720.011)"),
        9: "Handheld", 10: Config.FF_CARRIER, 11: "WIFI", 12: 1600, 13: 720, 14: dev.get("screen_dpi", "400"),
        15: dev.get("processor_details", "ARMv7 VFPv3 NEON | 2179 | 6"), 16: int(dev.get("memory", 4422)),
        17: dev.get("gpu_renderer", "Mali-G57 MC2"), 18: Config.FF_GPU_VERSION,
        19: dev.get("unique_device_id", "Google|0"), 20: dev.get("client_ip", "128.166.125.13"),
        21: Config.FF_LANG, 22: open_id, 23: platform, 24: "Handheld", 25: dev.get("model", "V2027"),
        26: Config.FF_REGION, 29: access_token, 30: 1, 41: Config.FF_CARRIER, 42: "WIFI",
        57: Config.FF_ENGINE_HASH, 60: 53041, 61: 7291, 62: 2176, 63: 2176, 64: 7395, 65: 53041, 66: 7395, 67: 53041,
        70: 4, 73: 2, 74: f"/data/app/{pkg_dir}/lib/arm", 76: 1,
        77: f"{lib_token}|/data/app/{pkg_dir}/base.apk", 78: 6, 79: 1, 81: "32", 83: Config.FF_CLIENT_VERSION_CODE, 85: 3,
        86: "OpenGLES2", 87: 3071, 88: 4, 92: 9329, 93: "3rd_party", 94: Config.FF_EXTRA_INFO,
        95: 111207, 96: Config.FF_EXTRA_JSON, 97: 1, 98: 0, 99: platform, 100: platform, 102: Config.FF_UNKNOWN_102,
        104: 47591, 105: 1, 106: Config.FF_HOT_UPDATE_URLS, 107: Config.FF_HOT_UPDATE_SIGN,
    }

def build_ff_login_payload(open_id: str, access_token: str, platform: str = "4", region: str = "BD") -> bytes:
    region = str(region or Config.DEFAULT_REGION).upper()
    key = f"{open_id}|{platform}|{region}"
    cached = _FF_PAYLOAD_CACHE.get(key)
    if cached: return cached
    plain = ProtoBuilder.build(build_ff_login_fields(open_id, access_token, platform, region))
    enc = aes_encrypt(plain)
    _FF_PAYLOAD_CACHE[key] = enc
    return enc

# ═══════════════════════════════════════════════════════════════════════════
#  GARENA CLIENT (EXACT GNR.py LOGIC)
# ═══════════════════════════════════════════════════════════════════════════
class GarenaClient:
    def __init__(self):
        self.session = requests.Session()
        self.session.verify = False

    def register_guest(self, password: str) -> str:
        payload = {"app_id": 100067, "client_type": 2, "password": password, "source": 2}
        body = json.dumps(payload, separators=(",", ":"))
        sig = hmac.new(Config.API_SECRET_KEY.encode(), body.encode(), hashlib.sha256).hexdigest()
        headers = {
            "User-Agent": "GarenaMSDK/4.0.30", "Accept": "application/json",
            "Content-Type": "application/json; charset=utf-8", "Connection": "Keep-Alive",
            "Accept-Encoding": "gzip", "Authorization": f"Signature {sig}",
        }
        r = self.session.post(Config.OAUTH_REGISTER_URL, data=body, headers=headers, timeout=15, verify=False)
        if r.status_code != 200: raise RuntimeError(f"HTTP {r.status_code}")
        d = r.json()
        if d.get("code") != 0: raise RuntimeError(f"{d.get('message')}")
        return str(d["data"]["uid"])

    def get_token(self, uid: str, password: str):
        payload = {"uid": uid, "password": password, "response_type": "token",
                   "client_type": "2", "client_secret": Config.API_SECRET_KEY, "client_id": "100067"}
        headers = {"User-Agent": "GarenaMSDK/4.0.30", "Accept": "application/json",
                   "Accept-Encoding": "gzip", "Connection": "Keep-Alive"}
        r = self.session.post(Config.OAUTH_TOKEN_URL, data=payload, headers=headers, timeout=30, verify=False)
        if r.status_code != 200: raise RuntimeError(f"HTTP {r.status_code}")
        d = r.json()
        at = d.get("access_token"); oi = d.get("open_id")
        if not at or not oi: raise RuntimeError("token missing")
        return at, oi

    def send_major_register(self, nickname: str, access_token: str, open_id: str, region: str = "BD") -> int:
        lang = Config.REGION_LANG.get(region, "en")
        fields = {
            1: nickname, 2: access_token, 3: open_id, 5: 102000007, 6: 4, 7: 1, 13: 1,
            14: xor_open_id(open_id), 15: lang, 16: 2, 20: "1.132.21", 21: 1,
            22: bytes.fromhex(Config.FIELD_22_HEX),
        }
        encrypted = aes_encrypt(ProtoBuilder.build(fields))
        headers = {
            "Host": "loginbp.ppmainecoonghj.com",
            "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "Accept": "*/*", "Accept-Encoding": "deflate, gzip", "X-GA-SV": str(int(time.time())),
            "Authorization": "Bearer", "X-GA": "v1 1", "ReleaseVersion": "OB55",
            "Content-Type": "application/x-www-form-urlencoded", "X-Unity-Version": "2018.4.12f1",
            "Content-Length": str(len(encrypted)),
        }
        r = self.session.post(Config.MAJOR_REGISTER_URL, data=encrypted, headers=headers, timeout=30, verify=False)
        if r.status_code != 200: raise RuntimeError(f"HTTP {r.status_code}")
        aid = parse_proto(r.content).get(3)
        if not aid: raise RuntimeError("no account_id")
        return int(aid)

    def send_newbie(self, account_id: int, choice: int = 3) -> bool:
        plain = ProtoBuilder.build({1: int(account_id), 2: 1, 3: int(choice)})
        encrypted = aes_encrypt(plain)
        headers = {
            "Host": "loginbp.ppmainecoonghj.com",
            "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "Accept": "*/*", "Accept-Encoding": "deflate, gzip", "X-GA-SV": str(int(time.time())),
            "Authorization": "Bearer", "X-GA": "v1 1", "ReleaseVersion": "OB55",
            "Content-Type": "application/x-www-form-urlencoded", "X-Unity-Version": "2018.4.12f1",
            "Content-Length": str(len(encrypted)),
        }
        r = self.session.post(Config.NEWBIE_URL, headers=headers, data=encrypted, timeout=30, verify=False)
        if r.status_code != 200: raise RuntimeError(f"HTTP {r.status_code}")
        return True

    def send_major_login(self, access_token: str, open_id: str, region: str = "BD", platform: str = "4"):
        region = str(region or Config.DEFAULT_REGION).upper()
        encrypted = build_ff_login_payload(open_id, access_token, platform, region)
        headers = {
            "Host": "loginbp.ppmainecoonghj.com",
            "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "Accept": "*/*", "Accept-Encoding": "deflate, gzip", "X-GA-SV": str(int(time.time())),
            "Authorization": "Bearer", "X-GA": "v1 1", "ReleaseVersion": "OB55",
            "Content-Type": "application/x-www-form-urlencoded", "X-Unity-Version": "2018.4.12f1",
            "Content-Length": str(len(encrypted)),
        }
        r = self.session.post(Config.MAJOR_LOGIN_URL, data=encrypted, headers=headers, timeout=30, verify=False)
        if r.status_code != 200: raise RuntimeError(f"HTTP {r.status_code}")
        raw = r.content
        for buf in (aes_decrypt(raw), raw[64:] if len(raw) > 64 else b"", raw):
            if not buf: continue
            try: parsed = parse_proto(buf)
            except Exception: continue
            jwt = parsed.get(8)
            if isinstance(jwt, bytes):
                try: jwt = jwt.decode("utf-8", "ignore")
                except Exception: jwt = ""
            if isinstance(jwt, str) and jwt.startswith("eyJ") and jwt.count(".") == 2:
                sixteen = []
                for fnum in sorted(parsed.keys()):
                    v = parsed[fnum]
                    vals = v if isinstance(v, list) else [v]
                    for val in vals:
                        if isinstance(val, (bytes, bytearray)) and len(val) == 16:
                            sixteen.append(bytes(val))
                session_key = sixteen[-2] if len(sixteen) >= 2 else Config.AES_KEY
                session_iv  = sixteen[-1] if len(sixteen) >= 2 else Config.AES_IV
                def _s(field):
                    v = parsed.get(field)
                    if isinstance(v, bytes):
                        try: return v.decode("utf-8", "ignore")
                        except Exception: return ""
                    return str(v or "")
                server_url = _s(10).strip()
                if server_url and "://" not in server_url: server_url = f"https://{server_url}"
                srv_region = (_s(6).strip() or _s(2).strip()).upper()
                return jwt, session_key, session_iv, server_url, srv_region
        raise RuntimeError("no JWT")

    def send_choose_region(self, jwt: str, region: str = "BD") -> int:
        region = str(region or Config.DEFAULT_REGION).upper()
        host = "loginbp.ppmainecoonghj.com"
        url = f"https://{host}/ChooseRegion"
        body = aes_encrypt(ProtoBuilder.build({1: region}))
        headers = {
            "Host": host, "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 10; K)",
            "Accept": "*/*", "Accept-Encoding": "gzip", "Expect": "100-continue",
            "Authorization": f"Bearer {jwt}", "X-GA": "v1 1", "ReleaseVersion": "OB55",
            "Content-Type": "application/x-www-form-urlencoded", "X-Unity-Version": "2018.4.12f1",
            "Content-Length": str(len(body)), "Connection": "Keep-Alive",
        }
        r = self.session.post(url, headers=headers, data=body, timeout=30, verify=False)
        return r.status_code

    def send_getlogindata(self, jwt: str, open_id: str, region: str = "BD", platform: str = "4",
                          url_override: str = "", access_token: str = "",
                          session_key: bytes = None, session_iv: bytes = None):
        base_url = str(url_override or "").strip().rstrip("/") or Config.ACTIVATION_REGIONS.get(region, "https://clientbp.ggpolarbear.com")
        host = base_url.replace("https://", "").replace("http://", "").split("/")[0]
        region = str(region or Config.DEFAULT_REGION).upper()
        key = f"{open_id}|{platform}|{region}"
        encrypted = _FF_PAYLOAD_CACHE.get(key)
        if not encrypted: encrypted = build_ff_login_payload(open_id, access_token or jwt, platform, region)
        url = f"{base_url}/GetLoginData"
        headers = {
            "Host": host, "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "Accept": "*/*", "Accept-Encoding": "deflate, gzip", "X-GA-SV": str(int(time.time())),
            "Authorization": f"Bearer {jwt}", "X-GA": "v1 1", "ReleaseVersion": "OB55",
            "Content-Type": "application/x-www-form-urlencoded", "X-Unity-Version": "2018.4.12f1",
            "Content-Length": str(len(encrypted)),
        }
        r = self.session.post(url, headers=headers, data=encrypted, timeout=30, verify=False)
        if r.status_code != 200: raise RuntimeError(f"HTTP {r.status_code}")
        raw = r.content
        sk = session_key if session_key is not None else Config.AES_KEY
        si = session_iv  if session_iv  is not None else Config.AES_IV
        for buf in (aes_decrypt(raw, sk, si), raw[64:] if len(raw) > 64 else b"", raw):
            if not buf: continue
            try: p = parse_proto(buf)
            except Exception: continue
            online = p.get(14)
            if isinstance(online, bytes):
                try: online = online.decode("utf-8", "ignore")
                except Exception: online = ""
            if online and ":" in str(online):
                chat = p.get(32)
                if isinstance(chat, bytes):
                    try: chat = chat.decode("utf-8", "ignore")
                    except Exception: chat = ""
                return str(online), str(chat) if chat else None
        raise RuntimeError("no gateway")

# ═══════════════════════════════════════════════════════════════════════════
#  MAIN LOGIC
# ═══════════════════════════════════════════════════════════════════════════
def generate_account(region: str) -> Optional[Dict[str, any]]:
    try:
        client = GarenaClient()
        password = _ags_generate_password()
        uid = client.register_guest(password)
        access_token, open_id = client.get_token(uid, password)
        nickname = build_custom_name(Config.NAME_PREFIX)
        account_id = client.send_major_register(nickname, access_token, open_id, region)
        client.send_newbie(account_id, 3)

        return {
            "uid": uid,
            "password": password,
            "nickname": nickname,
            "ingame_uid": str(account_id),
        }
    except Exception:
        return None

def save_accounts(accounts):
    save_data = [{"name": acc["nickname"], "uid": acc["uid"], "password": acc["password"], "ingame_uid": acc["ingame_uid"]} for acc in accounts]
    with open(Config.ACCOUNTS_FILE, "w", encoding="utf-8") as f:
        json.dump(save_data, f, indent=2, ensure_ascii=False)
    return save_data

def load_accounts() -> list:
    if not os.path.exists(Config.ACCOUNTS_FILE):
        return []
    try:
        with open(Config.ACCOUNTS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def activate_existing_account(uid, password, ingame_uid, region) -> bool:
    try:
        client = GarenaClient()
        access_token, open_id = client.get_token(uid, password)
        login = client.send_major_login(access_token, open_id, region)
        if not login: return False
        jwt, session_key, session_iv, server_url, srv_region = login

        if str(region).upper() == "TW":
            try: client.send_choose_region(jwt, region)
            except Exception: pass
            login2 = client.send_major_login(access_token, open_id, region)
            if not login2: return False
            jwt, session_key, session_iv, server_url, srv_region = login2
            server_url = Config.ACTIVATION_REGIONS.get("TW", "https://clientbp.ppmainecoonghj.com")
            srv_region = "TW"

        client.send_getlogindata(jwt, open_id, region, "4", server_url, access_token, session_key, session_iv)
        client.send_newbie(int(ingame_uid), 3)
        return True
    except Exception:
        return False

# ═══════════════════════════════════════════════════════════════════════════
#  MENUS
# ═══════════════════════════════════════════════════════════════════════════
def generate_accounts_menu():
    regions = list(Config.REGION_LANG.keys())
    print(f"\n{C.BLUE}╔══════════════════════════════════════════════════╗{C.END}")
    print(f"{C.BLUE}║{C.CYAN}          PANZX TEAM x B10 TEAM FAST GENERATE      {C.BLUE}║{C.END}")
    print(f"{C.BLUE}╠══════════════════════════════════════════════════╣{C.END}")
    print(f"{C.BLUE}║{C.WHITE}  Available: {C.CYAN}{', '.join(regions)}{C.BLUE}║{C.END}")
    print(f"{C.BLUE}║{C.WHITE}  Default:   {C.CYAN}{Config.DEFAULT_REGION}{C.BLUE}                          ║{C.END}")
    print(f"{C.BLUE}╚══════════════════════════════════════════════════╝{C.END}")
    
    choice = input(f"{C.BLUE}  ➤ {C.WHITE}Enter Region: {C.CYAN}").strip().upper()
    region = Config.DEFAULT_REGION if not choice or choice not in regions else choice
    
    print(f"\n{C.BLUE}╔══════════════════════════════════════════════════╗{C.END}")
    print(f"{C.BLUE}║{C.CYAN}           ENTER GENERATION COUNT                 {C.BLUE}║{C.END}")
    print(f"{C.BLUE}╠══════════════════════════════════════════════════╣{C.END}")
    print(f"{C.BLUE}║{C.WHITE}  Default:   {C.CYAN}{Config.GEN_COUNT}{C.BLUE}                             ║{C.END}")
    print(f"{C.BLUE}╚══════════════════════════════════════════════════╝{C.END}")
    
    count_str = input(f"{C.BLUE}  ➤ {C.WHITE}Enter Acc Count: {C.CYAN}").strip()
    try:
        count = int(count_str) if count_str else Config.GEN_COUNT
    except:
        count = Config.GEN_COUNT
    
    print(f"\n{C.DIM}─────────────────────────────────────────────────{C.END}")
    print(f"{C.GREEN}[✓] {C.WHITE}Region Selected: {C.CYAN}{region}{C.END}")
    print(f"{C.GREEN}[✓] {C.WHITE}Generating {C.CYAN}{count}{C.WHITE} Accounts...{C.END}")
    print(f"{C.DIM}─────────────────────────────────────────────────{C.END}\n")
    
    accounts = []
    failed = 0
    
    for i in range(1, count + 1):
        loading_animation(f"Generating Account {i}/{count}...")
        acc = generate_account(region)
        if acc:
            accounts.append(acc)
            print(f"""
{C.BLUE}╔══════════════════════════════════════════════════╗
{C.BLUE}║ {C.CYAN}ACCOUNT {i} SUCCESSFULLY CREATED!{C.BLUE}
{C.BLUE}╠══════════════════════════════════════════════════╣
{C.BLUE}║ {C.WHITE}NAME        : {C.CYAN}{acc['nickname']:<29}
{C.BLUE}║ {C.WHITE}UID         : {C.CYAN}{acc['uid']:<29}
{C.BLUE}║ {C.WHITE}PASSWORD    : {C.CYAN}{acc['password']:<29}
{C.BLUE}║ {C.WHITE}INGAME UID  : {C.CYAN}{acc['ingame_uid']:<29}
{C.BLUE}║ {C.WHITE}STATUS      : {C.DIM}NOT ACTIVATED
{C.BLUE}╚══════════════════════════════════════════════════╝{C.END}
""")
        else:
            failed += 1
            print(f"{C.BLUE}╔══════════════════════════════════════════════════╗{C.END}")
            print(f"{C.BLUE}║ {C.DIM}✗ ACCOUNT {i} FAILED!{C.BLUE}                        ║{C.END}")
            print(f"{C.BLUE}╚══════════════════════════════════════════════════╝{C.END}\n")
    
    if accounts:
        save_accounts(accounts)
    
    print(f"{C.DIM}─────────────────────────────────────────────────{C.END}")
    type_writer(f"✓ COMPLETED: {len(accounts)}", C.GREEN, 0.05)
    type_writer(f"✗ FAILED: {failed}", C.DIM, 0.05)
    type_writer("✓ SAVED TO accounts.json", C.CYAN, 0.05)

def load_and_activate_menu():
    accounts = load_accounts()
    if not accounts:
        print(f"{C.BLUE}[!] No accounts found in {Config.ACCOUNTS_FILE}{C.END}")
        return
    
    print(f"\n{C.BLUE}╔══════════════════════════════════════════════════╗{C.END}")
    print(f"{C.BLUE}║{C.CYAN}         PANZX TEAM LOAD & ACTIVATE                 {C.BLUE}║{C.END}")
    print(f"{C.BLUE}╠══════════════════════════════════════════════════╣{C.END}")
    print(f"{C.BLUE}║{C.WHITE}  Total Accounts: {C.CYAN}{len(accounts)}{C.BLUE}                        ║{C.END}")
    print(f"{C.BLUE}╚══════════════════════════════════════════════════╝{C.END}")
    
    region = input(f"{C.BLUE}  ➤ {C.WHITE}Enter Region for Activation: {C.CYAN}").strip().upper()
    if region not in Config.REGION_LANG:
        region = Config.DEFAULT_REGION
    
    print(f"\n{C.DIM}─────────────────────────────────────────────────{C.END}")
    print(f"{C.GREEN}[✓] {C.WHITE}Activating {C.CYAN}{len(accounts)}{C.WHITE} Accounts...{C.END}")
    print(f"{C.DIM}─────────────────────────────────────────────────{C.END}\n")
    
    success = 0
    failed = 0
    
    for i, acc in enumerate(accounts, 1):
        loading_animation(f"Activating Account {i}/{len(accounts)}...")
        ingame_uid = acc.get("ingame_uid")
        if not ingame_uid:
            failed += 1
            continue
            
        ok = activate_existing_account(acc["uid"], acc["password"], ingame_uid, region)
        if ok:
            success += 1
            print(f"""
{C.BLUE}╔══════════════════════════════════════════════════╗
{C.BLUE}║ {C.CYAN}ACCOUNT {i} ACTIVATED!{C.BLUE}
{C.BLUE}╠══════════════════════════════════════════════════╣
{C.BLUE}║ {C.WHITE}NAME        : {C.CYAN}{acc['name']}
{C.BLUE}║ {C.WHITE}UID         : {C.CYAN}{acc['uid']}
{C.BLUE}║ {C.WHITE}INGAME UID  : {C.CYAN}{ingame_uid}
{C.BLUE}║ {C.WHITE}STATUS      : {C.GREEN}ACTIVATED: YES
{C.BLUE}╚══════════════════════════════════════════════════╝{C.END}
""")
        else:
            failed += 1
            print(f"""
{C.BLUE}╔══════════════════════════════════════════════════╗
{C.BLUE}║ {C.DIM}ACCOUNT {i} ACTIVATION FAILED!{C.BLUE}
{C.BLUE}╠══════════════════════════════════════════════════╣
{C.BLUE}║ {C.WHITE}NAME        : {C.CYAN}{acc.get('name', 'Unknown')}
{C.BLUE}║ {C.WHITE}UID         : {C.CYAN}{acc['uid']}
{C.BLUE}║ {C.WHITE}STATUS      : {C.DIM}ACTIVATED: NO
{C.BLUE}╚══════════════════════════════════════════════════╝{C.END}
""")
    
    print(f"{C.DIM}─────────────────────────────────────────────────{C.END}")
    type_writer(f"✓ ACTIVATED: {success}", C.GREEN, 0.05)
    type_writer(f"✗ FAILED: {failed}", C.DIM, 0.05)

def view_saved_accounts_menu():
    accounts = load_accounts()
    if not accounts:
        print(f"{C.BLUE}[!] No accounts found in {Config.ACCOUNTS_FILE}{C.END}")
        return
    
    print(f"\n{C.BLUE}╔══════════════════════════════════════════════════╗{C.END}")
    print(f"{C.BLUE}║{C.CYAN}       PANZX TEAM SAVED ACCOUNTS ({len(accounts)})           {C.BLUE}║{C.END}")
    print(f"{C.BLUE}╠══════════════════════════════════════════════════╣{C.END}")
    for i, acc in enumerate(accounts, 1):
        name = acc.get("name", "Unknown")
        print(f"{C.BLUE}║{C.WHITE} {i:03d}. {C.CYAN}{name:<35}{C.BLUE}║{C.END}")
    print(f"{C.BLUE}╚══════════════════════════════════════════════════╝{C.END}\n")

def main():
    print_banner()
    
    while True:
        print(f"\n{C.BLUE}╔══════════════════════════════════════════════════╗{C.END}")
        print(f"{C.BLUE}║{C.CYAN}        PANZX TEAM x B10 TEAM FAST GENERATE         {C.BLUE}║{C.END}")
        print(f"{C.BLUE}╠══════════════════════════════════════════════════╣{C.END}")
        print(f"{C.BLUE}║{C.WHITE}  [1] {C.CYAN}GENERATE ACCOUNT                        {C.BLUE}║{C.END}")
        print(f"{C.BLUE}║{C.WHITE}  [2] {C.CYAN}LOAD & ACTIVATE                         {C.BLUE}║{C.END}")
        print(f"{C.BLUE}║{C.WHITE}  [3] {C.CYAN}VIEW SAVED ACCOUNTS                     {C.BLUE}║{C.END}")
        print(f"{C.BLUE}║{C.WHITE}  [0] {C.DIM}EXIT                                    {C.BLUE}║{C.END}")
        print(f"{C.BLUE}╚══════════════════════════════════════════════════╝{C.END}")
        
        choice = input(f"{C.BLUE}  ➤ {C.WHITE}Select Option (0-3): {C.CYAN}").strip()
        
        if choice == "1":
            generate_accounts_menu()
        elif choice == "2":
            load_and_activate_menu()
        elif choice == "3":
            view_saved_accounts_menu()
        elif choice == "0":
            print(f"\n{C.BLUE}  [!] Exiting...{C.END}")
            break
        else:
            print(f"{C.BLUE}  [!] Invalid Option!{C.END}")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n{C.BLUE}[!] Cancelled{C.END}")