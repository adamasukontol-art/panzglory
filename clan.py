#!/usr/bin/env python3
# ============================================================
# ROCKS CLAN API CLIENT — OB55
# CLEAN CONTROL. ZERO CLUTTER.
#START_MATCH_INTERVAL = 3.0
NEW_MATCH_DELAY = 2.0
MAX_MATCH_DURATION = 1500      # 25 min (real BR is 15-20 min)

# --- Match idle: nilai di atas 10-20s agar tidak salah deteksi match end ---
MATCH_IDLE_TIMEOUT  = 35.0     # 25s idle tanpa paket UDP → match dianggap selesai

# --- Auto-restart kalau tidak dapat match ---
NO_MATCH_RESTART_ENABLED  = True       # set False untuk mematikan
NO_MATCH_RESTART_TIMEOUT  = 90.0       # 90 detik tanpa match → restart otomatis
NO_MATCH_RESTART_GRACE    = 60.0       # beri waktu bot login & cari match pertama

_accept_friend_request = True
DEBUG_ALL_PACKETS = False

TEAM_MODE = True
TEAM_SIZE = 4
TEAM_READY_DELAY = 5.0
TEAM_INVITE_WAIT = 2.5
CLAN_ID_DEFAULT = "3105331459"
# Token-first interactive client for ONLY the 24 clan endpoints
# supplied by the user. Endpoint payload schemas are not guessed;
# use the exact protobuf bytes as HEX when an endpoint needs data.
# ============================================================

import sys
import json
import base64
import time
import threading
import os
import re
from typing import Any, Dict, Optional

import requests
import urllib3

try:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import pad, unpad

    def _aes_encrypt(data: bytes, key: bytes, iv: bytes) -> bytes:
        cipher = AES.new(key, AES.MODE_CBC, iv)
        return cipher.encrypt(pad(data, AES.block_size))

    def _aes_decrypt(data: bytes, key: bytes, iv: bytes) -> bytes:
        cipher = AES.new(key, AES.MODE_CBC, iv)
        return unpad(cipher.decrypt(data), AES.block_size)

except ImportError:
    from cryptography.hazmat.primitives import padding as _crypto_padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    def _aes_encrypt(data: bytes, key: bytes, iv: bytes) -> bytes:
        p = _crypto_padding.PKCS7(algorithms.AES.block_size).padder()
        padded = p.update(data) + p.finalize()
        encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
        return encryptor.update(padded) + encryptor.finalize()

    def _aes_decrypt(data: bytes, key: bytes, iv: bytes) -> bytes:
        decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
        padded = decryptor.update(data) + decryptor.finalize()
        p = _crypto_padding.PKCS7(algorithms.AES.block_size).unpadder()
        return p.update(padded) + p.finalize()

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

APP_NAME = "ROCKS CLAN API"
VERSION = "2.2"
RELEASE_VERSION = "OB55"
UNITY_VERSION = "2018.4.12f1"
DEFAULT_REGION = "ID"
DEFAULT_TIMEOUT = 15

AES_KEY = b"Yg&tc%DEuh6%Zc^8"
AES_IV = b"6oyZDr22E3ychjM%"

# ───────────────────────────────────────────────────────────────────────────
# Region → Guild server URL (OB55)
#
#   clientbp.ppmainecoonghj.com   → ID, BD
#   clientbp.ggpolarbear.com      → VN, TH, SG, ME, PK (NEW for ME/PK)
#   client.ind.freefiremobile.com → IND
#   client.us.freefiremobile.com  → US, BR, NA, SAC
#
# NOTE:
#   • clientbp.ggblueshark.com  → permanently closed (old ME/PK host)
#   • clientbp.ggwhitehawk.com  → old BD host (still works, but primary
#                                 is now ppmainecoonghj)
# ───────────────────────────────────────────────────────────────────────────
REGION_HOSTS = {
    # ── OB55 primary hosts ──
    "ID":  "https://clientbp.ppmainecoonghj.com",   # Indonesia
    "BD":  "https://clientbp.ppmainecoonghj.com",   # Bangladesh

    "IND": "https://client.ind.freefiremobile.com", # India
    "IN":  "https://client.ind.freefiremobile.com", # India alias

    "ME":  "https://clientbp.ggpolarbear.com",      # Middle East (NEW host)
    "PK":  "https://clientbp.ggpolarbear.com",      # Pakistan (NEW host)

    "VN":  "https://clientbp.ggpolarbear.com",      # Vietnam
    "TH":  "https://clientbp.ggpolarbear.com",      # Thailand
    "SG":  "https://clientbp.ppmainecoonghj.com",      # Singapore
    "RU":  "https://clientbp.ggpolarbear.com",      # Russia / CIS
    "CIS": "https://clientbp.ggpolarbear.com",      # CIS alias
    "TW":  "https://clientbp.ggpolarbear.com",      # Taiwan fallback

    # ── US / BR / SAC ──
    "US":  "https://client.us.freefiremobile.com",
    "NA":  "https://client.us.freefiremobile.com",
    "BR":  "https://client.us.freefiremobile.com",
    "SAC": "https://client.us.freefiremobile.com",

    # ── Legacy / fallback ──
    "MY":  "https://clientbp.ggpolarbear.com",
    "PH":  "https://clientbp.ggpolarbear.com",
    "EG":  "https://clientbp.ggpolarbear.com",
}

# Fallback list per region (dipakai kalau host utama gagal)
REGION_HOSTS_FALLBACK = {
    "ID": ["https://clientbp.ppmainecoonghj.com",
           "https://clientbp.ggpolarbear.com"],
    "BD": ["https://clientbp.ppmainecoonghj.com",
           "https://clientbp.ggpolarbear.com"],
    "ME": ["https://clientbp.ggpolarbear.com",
           "https://clientbp.common.ggbluefox.com"],
    "PK": ["https://clientbp.ggpolarbear.com",
           "https://clientbp.common.ggbluefox.com"],
}

# Exact 24 endpoints supplied by the user.
ENDPOINTS = [
    ("Req Clan", "RequestJoinClan"),
    ("Leave Guild", "QuitClan"),
    ("Send Mail", "InviteToClan"),
    ("Get Clan Members", "GetClanMembers"),
    ("Get Clan Applications And Invitations", "GetClanApplicationsAndInvitations"),
    ("Batch Get Clan Info By Clan IDs", "BatchGetClanInfoByClanIDs"),
    ("Get Clan Info By Clan ID", "GetClanInfoByClanID"),
    ("Get Clan Area Leaderboard Desc", "GetClanAreaLeaderboardDesc"),
    ("Create Clan", "CreateClan"),
    ("Fuzzy Search Clan By Name", "FuzzySearchClanByName"),
    ("Get Clan Main Page Info", "GetClanMainPageInfo"),
    ("Get Clan Trend", "GetClanTrend"),
    ("Get Random Clan List", "GetRandomClanList"),
    ("Get Clan Lucky Bags Info", "GetClanLuckyBagsInfo"),
    ("Get Clan Personal Activeness Info", "GetClanPersonalActivenessInfo"),
    ("Get Clan Week Leaderboard Info", "GetClanWeekLeaderboardInfo"),
    ("Claim Clan Act Award", "ClaimClanActAward"),
    ("Read Clan Applications List", "ReadClanApplicationsList"),
    ("Get Clan Area Leaderboard Info", "GetClanAreaLeaderboardInfo"),
    ("Approve Join Clan Application", "ApproveJoinClanApplication"),
    ("Modify Clan Info", "ModifyClanInfo"),
    ("Clan Privilege Records", "ClanPrivilegeRecords"),
    ("Remove Clan Member", "RemoveClanMember"),
    ("Get Claimed Clan Act Award", "GetClaimedClanActAward"),
]

ENDPOINT_BY_PATH = {path: name for name, path in ENDPOINTS}
ENDPOINT_INDEX = {i: item for i, item in enumerate(ENDPOINTS, 1)}

_thread_local = threading.local()


def banner() -> None:
    print()
    print("╔" + "═" * 66 + "╗")
    print("║" + " ROCKS CLAN API".center(66) + "║")
    print("║" + " CLEAN CONTROL. ZERO CLUTTER.".center(66) + "║")
    print("║" + f" v{VERSION} • {RELEASE_VERSION} • TOKEN-FIRST • 24 ENDPOINTS".center(66) + "║")
    print("╚" + "═" * 66 + "╝")


def line() -> None:
    print("─" * 68)


def pause() -> None:
    input("\nPress Enter to continue...")


def get_session() -> requests.Session:
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = requests.Session()
        session.verify = False
        adapter = requests.adapters.HTTPAdapter(
            pool_connections=10,
            pool_maxsize=10,
            max_retries=0,
        )
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        _thread_local.session = session
    return session


# ------------------------------
# Protobuf helpers
# ------------------------------

def encode_varint(value: int) -> bytes:
    if value < 0:
        raise ValueError("varint cannot be negative")
    out = bytearray()
    while value > 0x7F:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def decode_varint(data: bytes, offset: int = 0):
    result = 0
    shift = 0
    while offset < len(data):
        byte = data[offset]
        offset += 1
        result |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            return result, offset
        shift += 7
        if shift >= 70:
            raise ValueError("varint too long")
    raise ValueError("truncated varint")


def skip_field(data: bytes, offset: int, wire_type: int) -> int:
    if wire_type == 0:
        _, offset = decode_varint(data, offset)
        return offset
    if wire_type == 1:
        if offset + 8 > len(data):
            raise ValueError("truncated fixed64")
        return offset + 8
    if wire_type == 2:
        length, offset = decode_varint(data, offset)
        if offset + length > len(data):
            raise ValueError("truncated bytes field")
        return offset + length
    if wire_type == 5:
        if offset + 4 > len(data):
            raise ValueError("truncated fixed32")
        return offset + 4
    raise ValueError(f"unsupported protobuf wire type {wire_type}")


def parse_proto(data: bytes) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    offset = 0
    while offset < len(data):
        tag, offset = decode_varint(data, offset)
        field = tag >> 3
        wire_type = tag & 7
        if field <= 0:
            raise ValueError("invalid protobuf field")

        if wire_type == 0:
            value, offset = decode_varint(data, offset)
            result[str(field)] = value
        elif wire_type == 1:
            if offset + 8 > len(data):
                raise ValueError("truncated fixed64")
            result[str(field)] = {"wire_type": 1, "hex": data[offset:offset + 8].hex()}
            offset += 8
        elif wire_type == 2:
            length, offset = decode_varint(data, offset)
            if offset + length > len(data):
                raise ValueError("truncated bytes field")
            raw = data[offset:offset + length]
            offset += length
            item: Dict[str, Any] = {
                "wire_type": 2,
                "length": length,
                "hex": raw.hex(),
            }
            try:
                text_value = raw.decode("utf-8")
                if text_value.isprintable():
                    item["text"] = text_value
            except UnicodeDecodeError:
                pass
            if raw:
                try:
                    nested = parse_proto(raw)
                    if nested:
                        item["nested"] = nested
                except Exception:
                    pass
            result[str(field)] = item
        elif wire_type == 5:
            if offset + 4 > len(data):
                raise ValueError("truncated fixed32")
            result[str(field)] = {"wire_type": 5, "hex": data[offset:offset + 4].hex()}
            offset += 4
        else:
            offset = skip_field(data, offset, wire_type)
    return result


# ------------------------------
# AES / JWT
# ------------------------------

def encrypt_data(data: bytes) -> bytes:
    return _aes_encrypt(data, AES_KEY, AES_IV)


def decrypt_data(data: bytes) -> bytes:
    return _aes_decrypt(data, AES_KEY, AES_IV)


def decode_jwt(token: str) -> Dict[str, Any]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return {}
        payload = parts[1] + "=" * (-len(parts[1]) % 4)
        raw = base64.urlsafe_b64decode(payload)
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return {}


def sender_info(token: str):
    payload = decode_jwt(token)

    try:
        account_id = int(payload.get("account_id") or payload.get("uid") or 0)
    except Exception:
        account_id = 0

    region = (
        payload.get("noti_region")
        or payload.get("country_code")
        or payload.get("lock_region")
        or DEFAULT_REGION
    )
    region = str(region).upper().strip()
    if region not in REGION_HOSTS:
        region = DEFAULT_REGION
    return account_id, region, payload


def jwt_summary(token: str) -> Dict[str, Any]:
    account_id, region, payload = sender_info(token)
    return {
        "account_id": account_id or "?",
        "region": region,
        "keys": list(payload.keys())[:20],
        "valid_shape": len(token.split(".")) == 3,
    }


# ------------------------------
# HTTP / response handling
# ------------------------------

def build_headers(token: str) -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "X-GA": "v1 1",
        "ReleaseVersion": RELEASE_VERSION,
        "Content-Type": "application/x-www-form-urlencoded",
        "User-Agent": (
            f"UnityPlayer/{UNITY_VERSION} "
            "(UnityWebRequest/1.0, libcurl/8.5.0-DEV)"
        ),
        "X-Unity-Version": UNITY_VERSION,
        "Accept": "*/*",
        "Accept-Encoding": "deflate, gzip",
    }


def parse_response(raw: bytes) -> Dict[str, Any]:
    if not raw:
        return {"type": "empty", "data": None}

    try:
        return {"type": "json", "data": json.loads(raw.decode("utf-8"))}
    except Exception:
        pass

    try:
        decrypted = decrypt_data(raw)
        try:
            text_value = decrypted.decode("utf-8")
            try:
                return {"type": "encrypted-json", "data": json.loads(text_value)}
            except Exception:
                pass
        except Exception:
            pass

        return {
            "type": "encrypted-protobuf",
            "data": parse_proto(decrypted),
            "_decrypted_hex": decrypted.hex(),
        }
    except Exception:
        pass

    try:
        return {"type": "protobuf", "data": parse_proto(raw)}
    except Exception:
        return {
            "type": "raw",
            "data": {"hex": raw[:4096].hex(), "length": len(raw)},
        }


def _hosts_for(region: str):
    region = (region or DEFAULT_REGION).upper()
    return REGION_HOSTS_FALLBACK.get(region) or [REGION_HOSTS.get(region, REGION_HOSTS[DEFAULT_REGION])]


def send_request(
    token: str,
    endpoint: str,
    region: str,
    payload: bytes,
    debug: bool = False,
):
    hosts = _hosts_for(region)
    last_err = None
    last_status = 0
    last_headers: Dict[str, Any] = {}
    last_body: Optional[bytes] = None
    last_url = None

    for host in hosts:
        url = f"{host}/{endpoint}"
        try:
            encrypted = encrypt_data(payload)

            if debug:
                print(f"\n[DBG] URL        : {url}")
                print(f"[DBG] Plain HEX  : {payload.hex() or '<empty>'}")
                print(f"[DBG] Body bytes : {len(encrypted)}")

            response = get_session().post(
                url,
                headers=build_headers(token),
                data=encrypted,
                timeout=DEFAULT_TIMEOUT,
            )

            last_status = response.status_code
            last_headers = dict(response.headers)
            last_body = response.content
            last_url = url

            if response.status_code == 200:
                return {
                    "http": 200,
                    "headers": last_headers,
                    "response": parse_response(last_body),
                    "url": url,
                }
        except requests.Timeout:
            last_err = "request timeout"
            last_url = url
            continue
        except requests.RequestException as exc:
            last_err = str(exc)[:240]
            last_url = url
            continue
        except Exception as exc:
            last_err = str(exc)[:240]
            last_url = url
            continue

    if last_body is not None:
        return {
            "http": last_status,
            "headers": last_headers,
            "response": parse_response(last_body),
            "url": last_url,
        }

    return {"http": 0, "error": last_err or "all hosts failed", "url": last_url}


# ------------------------------
# Accounts / JWT / input helpers
# ------------------------------

JWT_API_URL = "https://ob55-jwt-delta.vercel.app/token"


def _is_jwt(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    value = value.strip()
    parts = value.split(".")
    return len(parts) == 3 and all(parts)


def jwt_from_api(uid: str, password: str) -> str:
    params = {"uid": uid, "password": password}

    try:
        response = requests.get(
            JWT_API_URL,
            params=params,
            timeout=DEFAULT_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise RuntimeError(f"JWT API request failed: {exc}") from exc

    try:
        data = response.json()
    except ValueError:
        raise RuntimeError(
            f"JWT API returned non-JSON: {response.text.strip()[:180]}"
        )

    if not response.ok:
        detail = str(data)[:180] if data is not None else "request rejected"
        raise RuntimeError(f"JWT API HTTP {response.status_code}: {detail}")

    # Hanya ambil field "token"
    token = data.get("token") if isinstance(data, dict) else None

    if not token or not isinstance(token, str):
        raise RuntimeError("JWT API response has no 'token' field")

    token = token.strip()

    if not _is_jwt(token):
        raise RuntimeError("JWT API 'token' field is not a valid 3-segment JWT")

    return token


def generate_all_jwts(accounts: list) -> list:
    sessions = []
    print("\nGENERATING JWTs FOR ALL ACCOUNTS")
    line()
    for i, account in enumerate(accounts, 1):
        uid = account["uid"]
        print(f"[{i:02}] {uid} ...", end=" ", flush=True)
        try:
            token = jwt_from_api(uid, account["password"])
            account_id, region, _ = sender_info(token)
            sessions.append({"uid": uid, "token": token, "region": region})
            print(f"OK  region={region} account={account_id or uid}")
        except Exception as exc:
            print(f"FAILED: {str(exc)[:160]}")
    print(f"\nJWTs ready: {len(sessions)}/{len(accounts)}")
    return sessions


def read_accounts_first() -> list:
    print("\nACCOUNTS")
    line()
    print(" [1] Load accounts JSON")
    print(" [2] Use accounts.json")
    while True:
        choice = input("\nChoose [1/2]: ").strip() or "2"
        if choice == "1":
            path = input("Accounts file path: ").strip().strip('"').strip("'")
        elif choice == "2":
            path = "accounts.json"
        else:
            print("Invalid choice.")
            continue
        if not os.path.isfile(path):
            print(f"File not found: {path}")
            continue
        try:
            accounts = load_accounts(path)
            print(f"Loaded {len(accounts)} accounts from {path}")
            return accounts
        except Exception as exc:
            print(f"Could not load accounts: {exc}")


def choose_endpoint() -> Optional[str]:
    print()
    line()
    print("ROCKS • CLAN REQUEST MENU — 24 OPTIONS")
    line()
    for i, (name, endpoint) in enumerate(ENDPOINTS, 1):
        print(f" [{i:02}] {name}")
    print(" [R] Refresh JWTs")
    print(" [D] Toggle debug")
    print(" [0] Exit")
    while True:
        value = input("\nChoose option: ").strip().upper()
        if value == "0":
            return None
        if value in {"R", "D"}:
            return value
        if value.isdigit() and 1 <= int(value) <= len(ENDPOINTS):
            return ENDPOINTS[int(value) - 1][1]
        print("Invalid option.")


def choose_region(jwt_region: str) -> Optional[str]:
    print()
    print("REGION")
    line()
    print(f" [A] AUTO — JWT region ({jwt_region})")
    regions = list(REGION_HOSTS)
    for i in range(0, len(regions), 4):
        row = regions[i:i + 4]
        print("  " + "   ".join(f"{j}:{r}" for j, r in enumerate(row, i + 1)))
    value = input("\nRegion: ").strip().upper()
    if value in {"", "A"}:
        return jwt_region
    if value in REGION_HOSTS:
        return value
    if value.isdigit() and 1 <= int(value) <= len(regions):
        return regions[int(value) - 1]
    print("Invalid region.")
    return None


def build_endpoint_payload(endpoint: str) -> Optional[bytes]:
    # RequestJoinClan: field 1 = clan_id, field 2 = 1
    if endpoint == "RequestJoinClan":
        print("\nREQUEST JOIN CLAN")
        line()
        guild_id = input("Guild ID: ").strip()
        if not guild_id.isdigit() or int(guild_id) <= 0:
            print("Invalid Guild ID.")
            return None
        gid = int(guild_id)
        return (
            encode_varint((1 << 3) | 0)
            + encode_varint(gid)
            + encode_varint((2 << 3) | 0)
            + encode_varint(1)
        )

    # QuitClan / Leave Guild: field 1 = clan_id
    if endpoint == "QuitClan":
        print("\nLEAVE GUILD")
        line()
        guild_id = input("Guild ID: ").strip()
        if not guild_id.isdigit() or int(guild_id) <= 0:
            print("Invalid Guild ID.")
            return None
        gid = int(guild_id)
        return (
            encode_varint((1 << 3) | 0)
            + encode_varint(gid)
        )

    return b""


def status_text(http: int, error: Optional[str] = None) -> str:
    if http == 200:
        return "OK"
    if http == 400:
        return "400 — bad request/payload"
    if http == 401:
        return "401 — token rejected/expired"
    if http == 403:
        return "403 — forbidden"
    if http == 404:
        return "404 — endpoint unavailable"
    if http == 429:
        return "429 — rate limited"
    if http >= 500:
        return f"{http} — server error"
    if http == 0:
        return f"ERROR — {error or 'request failed'}"
    return f"HTTP {http}"


def pretty_response(result: Dict[str, Any], debug: bool = False) -> None:
    http = result.get("http", 0)
    print(f"\nSTATUS : {status_text(http, result.get('error'))}")
    if debug and result.get("url"):
        print(f"URL    : {result['url']}")

    if "response" in result:
        response = result["response"]
        print(f"TYPE   : {response.get('type')}")
        print("DATA   :")
        try:
            print(json.dumps(response.get("data"), indent=2, ensure_ascii=False))
        except Exception:
            print(repr(response.get("data")))

        if debug and response.get("_decrypted_hex"):
            print("\nDECRYPTED HEX:")
            print(response["_decrypted_hex"])

    if debug and "headers" in result:
        print("\nHEADERS:")
        print(json.dumps(result["headers"], indent=2, ensure_ascii=False))


def endpoint_panel(sessions: list, endpoint: str, debug: bool) -> str:
    name = ENDPOINT_BY_PATH.get(endpoint, endpoint)
    print()
    line()
    print(f"ROCKS • {name}")
    print(f"PATH: /{endpoint}")
    print(f"ACCOUNTS: {len(sessions)}")
    line()

    if not sessions:
        print("No JWT sessions available.")
        pause()
        return "back"

    payload = build_endpoint_payload(endpoint)
    if payload is None:
        return "back"

    region = choose_region(sessions[0]["region"])
    if region is None:
        return "back"

    print()
    line()
    print("SEND REQ")
    print(f"Endpoint : /{endpoint}")
    print(f"Region   : {region}")
    print(f"Hosts    : {', '.join(_hosts_for(region))}")
    print(f"Accounts : {len(sessions)}")
    print(f"Payload  : {len(payload)} bytes")
    if endpoint not in {"RequestJoinClan", "QuitClan"}:
        print("Schema   : endpoint-specific protobuf schema was not supplied")
        print("Action   : request is not sent until its exact payload schema is provided")
    line()

    if endpoint not in {"RequestJoinClan", "QuitClan"}:
        pause()
        return "back"

    confirm = input("Send request to ALL loaded accounts? [Y/n]: ").strip().lower()
    if confirm not in {"", "y", "yes"}:
        print("Request cancelled.")
        return "back"

    for i, session in enumerate(sessions, 1):
        print(f"\n[{i:02}/{len(sessions):02}] {session['uid']} — sending...")
        started = time.monotonic()
        result = send_request(session["token"], endpoint, region, payload, debug)
        print(f"Elapsed : {time.monotonic() - started:.2f}s")
        pretty_response(result, debug)
    pause()
    return "done"


def main() -> None:
    banner()
    accounts = read_accounts_first()
    sessions = generate_all_jwts(accounts)
    if not sessions:
        print("No JWTs were generated successfully.")
        return

    debug = False
    while True:
        print()
        print(f"ACCOUNTS LOADED : {len(accounts)}")
        print(f"JWTs READY      : {len(sessions)}")
        endpoint = choose_endpoint()
        if endpoint is None:
            break
        if endpoint == "R":
            sessions = generate_all_jwts(accounts)
            continue
        if endpoint == "D":
            debug = not debug
            print(f"\nDebug mode: {'ON' if debug else 'OFF'}")
            continue
        endpoint_panel(sessions, endpoint, debug)

    print("\nROCKS — closed.")


def load_accounts(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, dict):
        if isinstance(data.get("accounts"), list):
            data = data["accounts"]
        else:
            data = [data]

    if not isinstance(data, list):
        raise ValueError("Accounts JSON must contain a list of accounts.")

    accounts = []

    for i, item in enumerate(data, 1):
        if not isinstance(item, dict):
            continue

        uid = str(item.get("uid", "")).strip()
        password = str(
            item.get("password")
            or item.get("pwd")
            or item.get("pass")
            or ""
        ).strip()

        if uid and password:
            accounts.append({
                "uid": uid,
                "password": password
            })

    if not accounts:
        raise ValueError("No valid uid/password accounts found.")

    return accounts


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nROCKS — stopped by user.")
        sys.exit(130)
    except Exception as exc:
        print(f"\nFatal error: {exc}")
        sys.exit(1)