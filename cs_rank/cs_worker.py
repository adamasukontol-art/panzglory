"""Run CS RANK squad matches in a separate interpreter to isolate protobuf descriptors.

The only input is a single JSON line containing already-authenticated NGGL
account data, transferred through a private stdin pipe, never via arguments.
"""
import asyncio
import json
import os
import sys
import time
import traceback
from pathlib import Path

os.environ.setdefault('PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION', 'python')
import cs_engine as br
from rank_config import BUILD_VERSION, require_mode


def _safe_int(v, fallback=0):
    try:
        return int(v) if v not in (None,'') else int(fallback)
    except Exception:
        return int(fallback)

def convert(ad):
    key=bytes.fromhex(ad['aes_key_hex']); iv=bytes.fromhex(ad['aes_iv_hex'])
    if len(key)!=16 or len(iv)!=16:
        raise ValueError('NGGL login did not return a valid AES key and IV')
    if not ad.get('functional_addrs') or not ad.get('token'):
        raise ValueError('NGGL login did not return the functional TCP address or token')
    reg=(ad.get('region') or 'IND').upper()
    account = {'uid':ad.get('uid',''), 'ingame_id':_safe_int(ad.get('account_id'), _safe_int(ad.get('uid'),0)),
            'open_id':ad.get('open_id',''), 'access_token':ad.get('access_token',''),
            'jwt':ad['token'], 'key':key, 'iv':iv, 'ts':_safe_int(ad.get('server_time'), int(time.time())) or int(time.time()),
            'game_server':ad['functional_addrs'], 'chat_server':ad.get('informational_addrs',''),
            'server_url':ad.get('server_url',''), 'release_version':ad.get('release_version',''),
            'name':ad.get('nickname','?'), 'level':ad.get('level'), 'honor':ad.get('honor'),
            'cfg':{'remote_version':ad.get('client_version') or br._PLAY_VERSION}, 'region':reg}
    return account

async def run(payload):
    print(f'  BUILD_VERSION={BUILD_VERSION}', flush=True)
    mode= require_mode(payload.get('match_mode'))
    batch=[convert(ad) for ad in payload['accounts']]
    for x in batch:
        print(f"  [ELIGIBILITY] {x['name']} level={x.get('level')} honor={x.get('honor')} mode_id=15 ranked=6", flush=True)
    if not 2 <= len(batch) <= 4:
        raise ValueError('A squad needs 2–4 accounts')
    if len({x['ingame_id'] for x in batch})!=len(batch):
        raise ValueError('Duplicate in-game accounts')
    async def nggl_login(rec, cfg, tag):
        print(f'  {tag} session reuse (no second MajorLogin in worker)', flush=True)
        return dict(rec, tag=tag)
    br.login_account=nggl_login
    return await br.run_one_squad(batch, match_mode=mode)

if __name__ == '__main__':
    try:
        payload=json.loads(sys.stdin.readline())
        success=asyncio.run(run(payload))
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:
        print(f'Match worker error: {type(exc).__name__}: {exc}',flush=True); traceback.print_exc()
        sys.exit(1)
