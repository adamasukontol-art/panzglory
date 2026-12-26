"""Post-generation account setup: emote, avatar, bio, Homer and character equip.

Ported from X.py. After an account logs in, the same six game-API requests
from X.py are sent with that account's JWT, in the same order:

    1. /GiveAccountNewbieRoles       AUTO Homer equip (newbie roles, group 3)
    2. /ClaimAvatarProficiencyAward  Avatar (claims Homer's proficiency award)
    3. /ChooseHeadPic                Avatar change (head pic 902034026)
    4. /SelectPresetLoadout          Character equip (Homer + skills, PRESET 1)
    5. /ChooseEmote                  Hello emote equip (slot 1, emote 909000001)
    6. /UpdateSocialBasicInfo        Bio update (guest3.py's bio request, text from homer_config.BIO_TEXT)

Requests 1-5 are the fixed AES ciphertexts captured in X.py, sent byte for
byte. Request 6 is built at runtime from the bio text, with the field layout,
headers and retry of guest3.py's bio setter (X.py's bio request got HTTP 400). Each feature can be
switched off in homer_config.py. HTTP status, profile check and activation stay
separate; no bodies or tokens are logged.
"""
import asyncio
import hashlib
import json
import os
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

import homer_config
from homer_source import HOMER_CHARACTER, SKILL_HOMER

# Game API AES key/IV, same as X.py (not a match UDP key).
AES_KEY = b'4>!?DMF*4U+:T$.4'
AES_IV = b'tru1*eN!tIC.b}j~'
HOMER_ID = HOMER_CHARACTER
HOMER_SKILL = SKILL_HOMER

# Payloads built from user-supplied exact protobuf fields (2026-12-23) and
# encrypted at runtime with the OB56 GEN key. The old X.py fixed ciphertexts
# were encrypted with a different key: server could not decrypt -> HTTP 500.
def _packed(field, values):
    raw = b''.join(_varint(v) for v in values)
    return _varint((field << 3) | 2) + _varint(len(raw)) + raw


def _msg(field, body):
    return _varint((field << 3) | 2) + _varint(len(body)) + body


_SKILLS = [706, 5506, 4806, 4106]


def build_roles_wire():
    return _field_varint(1, 3)


def build_avatar_award_wire():
    return _field_varint(1, HOMER_ID) + _field_varint(2, 1)


def build_head_pic_wire():
    return _field_varint(1, 902034026)


def build_emote_wire():
    return _msg(6, _field_varint(1, 1) + _field_varint(2, 909000001))


def build_preset_wire():
    inner2 = (_field_varint(1, HOMER_ID)
              + _field_string(2, bytes([0, 1, 2, 3]))
              + _packed(3, _SKILLS)
              + _field_string(4, bytes(4)))
    skills = b''.join((
        _msg(3, _field_varint(2, 706)),
        _msg(3, _field_varint(1, 1) + _field_varint(2, 5506)),
        _msg(3, _field_varint(1, 2) + _field_varint(2, 4806)),
        _msg(3, _field_varint(1, 3) + _field_varint(2, 4106)),
    ))
    entry1 = _msg(1, _field_varint(1, 1) + _field_varint(2, HOMER_ID) + skills)
    return b''.join((
        _msg(1, _field_varint(1, HOMER_ID)),
        _msg(2, inner2),
        _packed(3, _SKILLS),
        _field_string(4, bytes(4)),
        _msg(6, entry1),
        _field_string(6, b'PRESET 1'),
        _field_varint(11, 1),
    ))


def build_preset_wire_v2():
    """homer_source reference shape: field6{1:{1,2,3:{1:3,2:5506},6:PRESET,7:1}},
    field2 varints (2=50462976, 3=414929892933512066, 4=0), no top field3/4."""
    entry = _msg(6, _msg(1, b"".join((
        _field_varint(1, 1), _field_varint(2, HOMER_ID),
        _msg(3, _field_varint(1, 3) + _field_varint(2, 5506)),
        _field_string(6, b"PRESET 1"), _field_varint(7, 1)))))
    return b"".join((
        _msg(1, _field_varint(1, HOMER_ID)),
        _msg(2, b"".join((_field_varint(1, HOMER_ID),
                          _field_varint(2, 50462976),
                          _field_varint(3, 414929892933512066),
                          _field_varint(4, 0)))),
        entry, _field_varint(11, 1)))

def build_preset_wire_v3():
    """User fields, unpacked skills, PRESET inside field6.1.6, field6 single msg."""
    inner2 = (_field_varint(1, HOMER_ID) + _field_string(2, bytes([0,1,2,3]))
              + b"".join(_field_varint(3, v) for v in _SKILLS)
              + _field_string(4, bytes(4)))
    skills = b"".join((
        _msg(3, _field_varint(2, 706)),
        _msg(3, _field_varint(1, 1) + _field_varint(2, 5506)),
        _msg(3, _field_varint(1, 2) + _field_varint(2, 4806)),
        _msg(3, _field_varint(1, 3) + _field_varint(2, 4106))))
    entry1 = _msg(1, _field_varint(1, 1) + _field_varint(2, HOMER_ID) + skills
                  + _field_string(6, b"PRESET 1"))
    return b"".join((
        _msg(1, _field_varint(1, HOMER_ID)), _msg(2, inner2),
        b"".join(_field_varint(3, v) for v in _SKILLS),
        _field_string(4, bytes(4)), _msg(6, entry1), _field_varint(11, 1)))

PRESET_VARIANTS = (("v2-source", build_preset_wire_v2),
                   ("v1-user-packed", build_preset_wire),
                   ("v3-unpacked", build_preset_wire_v3))

_BUILDERS = {
    'GiveAccountNewbieRoles': build_roles_wire,
    'ClaimAvatarProficiencyAward': build_avatar_award_wire,
    'ChooseHeadPic': build_head_pic_wire,
    'SelectPresetLoadout': build_preset_wire,
    'ChooseEmote': build_emote_wire,
}

# (feature, endpoint, payload hex; None = built at runtime). X.py's order.
_STEPS = (
    ('homer',  'GiveAccountNewbieRoles',      None),
    ('avatar', 'ClaimAvatarProficiencyAward', None),
    ('avatar', 'ChooseHeadPic',               None),
    ('homer',  'SelectPresetLoadout',         None),
    ('emote',  'ChooseEmote',                 None),
    ('bio',    'UpdateSocialBasicInfo',       None),
)
_COSMETIC = frozenset(('avatar', 'emote', 'bio'))

# Accounts whose avatar/emote/bio steps all returned 200 in this process. They
# are not repeated every round; Homer is still re-equipped on every login.
_COSMETIC_DONE = set()
# Persistent equip-verified cache: account_id hash -> verified timestamp.
# Screenshot flow repeated all 6 steps every login (ClaimAvatar 400 CLAIMED
# also blocked cosmetic-done), so 4 sequential accounts took minutes before
# TCP/team. Cached accounts now do ONE quick profile check only.
_VERIFIED_FILE = Path(__file__).resolve().parent / 'homer_verified.json'
_VERIFIED_MEMO = None

def _verified_key(uid):
    return hashlib.sha256(str(uid).encode()).hexdigest()

def _load_verified():
    global _VERIFIED_MEMO
    if _VERIFIED_MEMO is None:
        try:
            data = json.loads(_VERIFIED_FILE.read_text(encoding='utf-8'))
            _VERIFIED_MEMO = data if isinstance(data, dict) else {}
        except Exception:
            _VERIFIED_MEMO = {}
    return _VERIFIED_MEMO

def _mark_verified(uid):
    data = _load_verified()
    data[_verified_key(uid)] = int(time.time())
    try:
        tmp = _VERIFIED_FILE.with_suffix('.tmp')
        tmp.write_text(json.dumps(data), encoding='utf-8')
        os.replace(tmp, _VERIFIED_FILE)
    except Exception:
        pass

def _is_verified_cached(uid):
    return _verified_key(uid) in _load_verified()


# ---------------------------------------------------------------------------
# Protobuf encoding (from X.py)
# ---------------------------------------------------------------------------
def _varint(n):
    n = int(n)
    if n < 0:
        raise ValueError('negative varint')
    out = bytearray()
    while True:
        byte = n & 0x7F
        n >>= 7
        if n:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _field_varint(field, value):
    return _varint(field << 3) + _varint(value)


def _field_string(field, value):
    raw = value.encode('utf-8') if isinstance(value, str) else bytes(value)
    return _varint((field << 3) | 2) + _varint(len(raw)) + raw


def build_bio_wire(bio):
    """/UpdateSocialBasicInfo protobuf, same field layout as guest3.py's bio setter."""
    return b''.join((
        _field_varint(2, 17),
        _field_string(5, ''),
        _field_string(6, ''),
        _field_string(8, bio),
        _field_varint(9, 1),
        _field_string(11, ''),
        _field_string(12, ''),
    ))


def _encrypt(wire):
    return AES.new(AES_KEY, AES.MODE_CBC, AES_IV).encrypt(pad(wire, 16))


# ---------------------------------------------------------------------------
# Profile read (non-mutating) used to verify Homer is equipped
# ---------------------------------------------------------------------------
def _decode(data, depth=0):
    if depth > 6:
        return {}
    out = {}
    i = 0

    def read():
        nonlocal i
        v = 0
        shift = 0
        while i < len(data) and shift < 70:
            b = data[i]
            i += 1
            v |= (b & 127) << shift
            if not b & 128:
                return v
            shift += 7
        raise ValueError('truncated varint')

    try:
        while i < len(data):
            tag = read()
            field, wt = tag >> 3, tag & 7
            if not field:
                break
            if wt == 0:
                val = read()
            elif wt == 2:
                ln = read()
                if i + ln > len(data):
                    break
                chunk = data[i:i + ln]
                i += ln
                try:
                    text = chunk.decode('utf-8')
                    if not text or not all(c.isprintable() or c in '\n\r\t' for c in text):
                        raise ValueError()
                    val = text
                except (ValueError, UnicodeDecodeError):
                    val = _decode(chunk, depth + 1) or chunk.hex()
            else:
                break
            k = str(field)
            if k in out:
                if not isinstance(out[k], list):
                    out[k] = [out[k]]
                out[k].append(val)
            else:
                out[k] = val
    except ValueError:
        pass
    return out


def _preview(reply):
    """Short printable view of a server error reply, to see why a step was refused."""
    head = bytes(reply[:60])
    text = ''.join(chr(c) if 32 <= c < 127 else '.' for c in head)
    return f'{len(reply)} bytes, hex {head[:24].hex()}, text "{text}"'


def _enabled_steps(account_id):
    """X.py's steps, in order, minus switched-off features and finished cosmetics."""
    bio = str(homer_config.BIO_TEXT or '')
    on = {
        'homer': homer_config.HOMER_EQUIP,
        'avatar': homer_config.AVATAR_CHANGE,
        'emote': homer_config.HELLO_EMOTE,
        'bio': homer_config.BIO_UPDATE and bool(bio.strip()),
    }
    skip_cosmetic = account_id in _COSMETIC_DONE
    return [(feature, path, payload) for feature, path, payload in _STEPS
            if on[feature] and not (skip_cosmetic and feature in _COSMETIC)]


async def equip_homer(ad, server_url, client_factory=httpx.AsyncClient):
    """Run X.py's setup sequence for one logged-in account, then read the profile.

    TLS verification stays enabled. No redirects. A failed request does not stop
    the rest, as in X.py. Returns per-endpoint HTTP status codes in 'steps'
    (0 means no HTTP response, not HTTP success or account denial).
    """
    parsed = urlsplit(server_url)
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username
            or parsed.password or parsed.query or parsed.fragment):
        raise ValueError('Homer equip requires an HTTPS game API URL')
    server_url = server_url.rstrip('/')
    token = ad['token']
    uid = int(ad['account_id'])
    release = str(ad.get('release_version') or 'OB56')
    headers = {
        'authorization': f'Bearer {token}',
        'host': parsed.netloc,
        'x-ga': 'v1 1',
        'x-ga-sv': str(int(time.time())),
        'content-type': 'application/x-www-form-urlencoded',
        'accept-encoding': 'deflate, gzip',
        'releaseversion': release,
        'user-agent': 'UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)',
        'accept': '*/*',
        'x-unity-version': '2018.4.12f1',
    }
    bio_headers = {
        'authorization': f'Bearer {token}',
        'host': parsed.netloc,
        'expect': '100-continue',
        'x-unity-version': '2018.4.11f1',
        'x-ga': 'v1 1',
        'releaseversion': release,
        'content-type': 'application/x-www-form-urlencoded',
        'user-agent': 'Dalvik/2.1.0 (Linux; U; Android 11; SM-A305F Build/RP1A.200720.012)',
        'connection': 'Keep-Alive',
        'accept-encoding': 'gzip',
    }
    result = {'steps': {}, 'errors': {}, 'bodies': {}, 'requests_ok': False,
              'homer_checked': False, 'profile_http': 0, 'profile_verified': False, 'level': None, 'honor': None,
              'homer_character': False, 'homer_skill': False, 'cached': False, 'claimed': []}
    cached = _is_verified_cached(uid)
    result['cached'] = cached
    steps = [] if cached else _enabled_steps(uid)

    async with client_factory(verify=True, timeout=4.0, follow_redirects=False) as client:
        async def post(path, body, send_headers):
            try:
                response = await client.post(server_url + '/' + path,
                                             headers=send_headers, content=body)
                return response.status_code, response.content
            except (httpx.HTTPError, OSError) as exc:
                result['errors'][path] = type(exc).__name__
                return 0, b''

        for n, (feature, path, payload) in enumerate(steps):
            if n:
                await asyncio.sleep(0.15)
            if path == 'UpdateSocialBasicInfo':
                body = _encrypt(build_bio_wire(str(homer_config.BIO_TEXT)))
                send_headers, tries = bio_headers, 2   # guest3.py retries the bio once
            else:
                body = _encrypt(_BUILDERS[path]())
                send_headers, tries = headers, 2
            if path == 'SelectPresetLoadout':
                # HTTP400 invalid body on v1: try encoding variants in order
                for _vname, _vbuild in PRESET_VARIANTS:
                    code, reply = await post(path, _encrypt(_vbuild()), send_headers)
                    print(f"  [HOMER] SelectPresetLoadout {_vname} HTTP={code}")
                    if code == 200:
                        break
                    await asyncio.sleep(0.3)
            else:
                for attempt in range(tries):
                    code, reply = await post(path, body, send_headers)
                    if code == 200 or (code == 400 and b'CLAIMED' in reply):
                        if code == 400:
                            result['claimed'].append(path)
                        break
                    if attempt + 1 < tries:
                        await asyncio.sleep(0.3 * (attempt + 1))
            result['steps'][path] = code
            if code != 200 and reply:
                result['bodies'][path] = _preview(reply)

        code, content = 0, b''
        if homer_config.HOMER_EQUIP:
            result['homer_checked'] = True
            code, content = await post('GetPlayerPersonalShow',
                                       _encrypt(_field_varint(1, uid)), headers)
            result['profile_http'] = code

    result['requests_ok'] = all(status == 200 for status in result['steps'].values())
    cosmetic_paths = [p for f, p, _ in steps if f in _COSMETIC]
    if cosmetic_paths and all(result['steps'].get(p) == 200 or p in result['claimed']
                              for p in cosmetic_paths):
        _COSMETIC_DONE.add(uid)

    if code == 200 and content:
        raw = content
        if len(content) % 16 == 0:
            try:
                raw = unpad(AES.new(AES_KEY, AES.MODE_CBC, AES_IV).decrypt(content), 16)
            except ValueError:
                pass
        parsed_profile = _decode(raw)
        try:
            _info = parsed_profile.get('1', {})
            if isinstance(_info, dict) and isinstance(_info.get('6'), int):
                result['level'] = _info['6']
            _credit = parsed_profile.get('11', {})
            if isinstance(_credit, dict) and isinstance(_credit.get('1'), int) and 0 <= _credit['1'] <= 200:
                result['honor'] = _credit['1']
        except Exception:
            pass
        role = parsed_profile.get('2', {})
        if isinstance(role, dict) and role:
            items = role.get('5', [])
            items = items if isinstance(items, list) else [items]
            result['profile_verified'] = True
            result['homer_character'] = role.get('1') == HOMER_ID
            result['homer_skill'] = any(isinstance(x, dict) and x.get('2') == HOMER_SKILL
                                        for x in items)
    if result['profile_verified'] and result['homer_character'] and result['homer_skill']:
        _mark_verified(uid)
        _COSMETIC_DONE.add(uid)
    elif cached:
        # Profile no longer shows Homer: drop cache so next login re-equips.
        _load_verified().pop(_verified_key(uid), None)
        try:
            tmp = _VERIFIED_FILE.with_suffix('.tmp')
            tmp.write_text(json.dumps(_load_verified()), encoding='utf-8')
            os.replace(tmp, _VERIFIED_FILE)
        except Exception:
            pass
    return result
