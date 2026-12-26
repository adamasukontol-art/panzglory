"""Anugl UDP lifecycle with the supplied CS planner, movement and Homer packet.
Input is private JSON on stdin; credentials are not passed on command line.
"""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Use cs.zip's modules for gameplay; anugl module only supplies match transport.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config
import toolsudp
import match_api
import anugl_match_engine as anugl

# --- CS RANK compact cmd-448 join body -------------------------------------
# Ported from the reference "CS RANK UDP CONNECTION" solo start script. Decoding
# csranksolostaft.pcap / csranksquadstart.pcap shows the live OB55 match-found
# (opcode 0300) frame carries ONLY match_id / server / udp_key / JWT as field5
# subfields: it does NOT expose the UDP header mask, the game mode, or the ranked
# type as protobuf fields. The reference therefore signals CS RANK with constants
# - GameMode 15 (clash squad) + ranked MatchMode 6 + default header mask "30412" -
# and emits a compact cmd-448 body instead of the long JoinMatchReqInfo.
# These are protocol/device constants only; no capture credentials, account ids,
# IP addresses, fingerprints, or session identifiers are embedded here.
_M448_A = bytes.fromhex("01000000000000010202010104494e0002030001000004")
_M448_B_HEAD = bytes.fromhex(
    "0000000000000001000000000000000000000000010000000000010000000003")
_M448_B_TAIL = b"\x02\x00"
_CS_UDP_DEVICE_ID = "2019118527"
_CS_UDP_CLIENT_IP = "127.0.0.1"
_CS_UDP_DEVICE_HASH = (
    "8996cc6627ec7b44200f36c3d439dbd750b489f43023837aa412c1b43ab05e48")
_CS_GAME_MODE = 0x0F      # 15 = clash squad game mode
_CS_RANK_MODE = 6         # ranked match mode (CS RANK)
_CS_DEFAULT_MASK = "30412"
_CS_TOKEN_SPLIT = 1060


def _varint(n):
    n = int(n)
    if n < 0:
        n &= (1 << 64) - 1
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


def _zigzag_str(s):
    if isinstance(s, str):
        s = s.encode()
    n = len(s) << 1
    out = bytearray()
    while n > 0x7F:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    out.append(n)
    return bytes(out) + s


def _csrank_compact_448_body(player_id, match_id, token_tail, client_version,
                             session=0, country="BD"):
    """Compact C2S_RUDP_JoinMatchPost (cmd 448) body for a CS RANK join.

    Byte-for-byte the reference script's pkt_auth448 body: GameMode 15 + ranked
    MatchMode 6, with the JWT tail (token[1060:]) as the final field.
    """
    return (b""
            + _varint(player_id)
            + _varint(match_id)
            + bytes([0x01, _CS_GAME_MODE & 0xFF])
            + _varint(match_id)
            # _M448_A hard-coded country "IN"; capture is BD and assignment
            # region must match, else server drops join with no ack.
            + _M448_A.replace(b"\x04IN\x00", _zigzag_str(str(country).upper()[:2]) + b"\x00", 1)
            + _zigzag_str(client_version)
            + _zigzag_str(_CS_UDP_DEVICE_ID)
            + _M448_B_HEAD
            + bytes([_CS_RANK_MODE & 0xFF, 0x00])
            + _varint(session)
            + _M448_B_TAIL
            + _zigzag_str(_CS_UDP_CLIENT_IP)
            + _zigzag_str(_CS_UDP_DEVICE_HASH)
            + _zigzag_str(token_tail))


async def run(data):
    parsed = urlsplit(str(data['server_url']))
    allowed = ('.ggwhitehawk.com', '.ppmainecoonghj.com', '.freefiremobile.com', '.ggpolarbear.com', '.freefireind.in')
    if parsed.scheme != 'https' or not parsed.hostname or not parsed.hostname.lower().endswith(allowed) or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('Untrusted game API host')
    match_api.set_base_url(data['server_url'])
    region = str(data.get('region') or 'IND').upper()
    config.LIVE.set_login(region=region, country=region, client_host=parsed.hostname)
    config.LIVE.set_versions(client=data.get('client_version'), release=data.get('release_version'))
    config.Auth_Region = 0x14 if region == 'IND' else (0x19 if region == 'BD' else 0x15)
    config.AutoXp = False  # Anugl owns end-of-match processing.
    # The live match-found frame does not carry the UDP header mask as a field;
    # fall back to the reference default mask when the assignment lacks a valid one.
    mask = str(data.get('match_code') or '').strip()
    if sorted(mask) != sorted('01234'):
        mask = _CS_DEFAULT_MASK
    data['match_code'] = mask
    host, port = data['server_ip_port'].rsplit(':', 1)
    session = toolsudp.ActiveSession(host, int(port), int(data['account_id']), data['udp_key'],
                data['join_token'], mask, suffix='0',
                api_token=data.get('access_token') or None,
                match_id=int(data.get('match_id') or 0), verbose=False)
    session.skill_id = 5506
    safe_host = "".join(c if c.isalnum() or c in "._-" else "_" for c in str(host))
    session.squad_bus_path = os.path.join(
        tempfile.gettempdir(),
        f"cs_rank_squad_{int(data.get('match_id') or 0)}_{safe_host}_{int(port)}.json"
    )
    # CS RANK join: compact cmd-448 body (ranked type 6) encoded with the Anugl
    # framer. cmd 448 only - the 447 prepare packet is built by neither path here
    # and is not sent (HELLO/ACK lifecycle is owned by play_game_idle).
    token = data['join_token'].strip()
    account_id = int(data['account_id'])
    match_id = int(data.get('match_id') or 0)
    udp_key_b = bytes.fromhex(data['udp_key'])
    layout = [int(c) for c in mask]
    # CS RANK join is a two-part handshake. The live JWT (~3.3 KB) is split: cmd 447
    # (RUDP_JOIN_MATCH_PREPARE) carries token[:1060] and cmd 448 (RUDP_JOIN_MATCH_POST)
    # carries token[1060:]. The server needs BOTH halves to authenticate; 448-only
    # leaves it with an incomplete token and the client stuck in matchmaking (seen on
    # a live OB55 run). Both packets mirror the reference CS-rank script byte-for-byte.
    prepare_pkts = []
    if len(token) > _CS_TOKEN_SPLIT * 2:
        head = token[:-_CS_TOKEN_SPLIT]
        tail = token[-_CS_TOKEN_SPLIT:]
        chunks = [head[i:i + _CS_TOKEN_SPLIT] for i in range(0, len(head), _CS_TOKEN_SPLIT)]
    else:
        chunks = [token[:_CS_TOKEN_SPLIT]]
        tail = token[_CS_TOKEN_SPLIT:]
    for idx, chunk in enumerate(chunks):
        prepare_body = _zigzag_str(chunk)
        prepare_pkts.append(
            (await anugl.build_packet(0x5E, layout, 2, 447, idx, 1, prepare_body, udp_key_b)).hex()
        )
    post_oid = len(prepare_pkts)
    body = _csrank_compact_448_body(
        account_id, match_id, tail,
        data.get('client_version') or '2.133.21', country=region)
    post = (await anugl.build_packet(0x5A, layout, 2, 448, post_oid, 1, body, udp_key_b)).hex()
    session.c2s_order_id = post_oid + 1
    import base64 as _b64, hashlib as _hl
    _jwt_ok = False
    try:
        _pl = json.loads(_b64.urlsafe_b64decode(token.split('.')[1] + '=='))
        _jwt_ok = str(account_id) in json.dumps(_pl)
    except Exception:
        pass
    print(f"  [CS] {data.get('tag', '[CS]')} CS-rank join: cmd 447 prepare ({len(prepare_pkts)} part(s)) + compact 448 (ranked type 6) country={region} mask={mask} dest={data['server_ip_port']} jwt_uid_match={_jwt_ok} token_hash={_hl.sha256(token.encode()).hexdigest()[:8]} key_hash={_hl.sha256(data['udp_key'].encode()).hexdigest()[:8]}", flush=True)
    done = {'total': 1, 'event': asyncio.Event()}
    await anugl.play_game_idle(data['server_ip_port'], prepare_pkts, post, data['udp_key'],
        mask, int(data['account_id']), region, data.get('client_version') or '',
        tag=data.get('tag', '[CS]'), account_jwt=data['join_token'],
        squad_done=done, squad_ids=[int(data['account_id'])], cs_session=session)
    reason = done.get('reasons', {}).get(data.get('tag', '[CS]'), 'unknown')
    return 0 if reason == 'match_end_103' else 1

if __name__ == '__main__':
    try:
        raise SystemExit(asyncio.run(run(json.loads(sys.stdin.readline()))))
    except KeyboardInterrupt:
        raise SystemExit(130)
    except Exception as exc:
        print(f'  [CS] Worker failed: {type(exc).__name__}; match unconfirmed', flush=True)
        raise SystemExit(1)
