"""MIDxCYBERZONE — standalone CS RANK backend + web panel launcher.

python app.py                      -> start the web panel
python app.py create_group G R N   -> job: 4 new IDs, guild request, N matches
python app.py guild_request G SEL  -> job: guild request from saved accounts
python app.py play_saved N SEL [G] -> job: N matches with already-created saved IDs (optional guild request first)
"""
import asyncio
import json
import os
import random
import subprocess
import sys
import shutil
import textwrap
import importlib
import importlib.metadata
import importlib.util
import hashlib
import uuid
from pathlib import Path
from device_profiles import PROFILES, DEFAULT_REPORTED_IP

os.environ.setdefault('PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION','python')
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)

# Distribution names and import names differ for some dependencies.
_REQUIREMENT_MODULES = {
    'httpx': 'httpx',
    'google-play-scraper': 'google_play_scraper',
    'pycryptodome': 'Crypto',
    'protobuf-decoder': 'protobuf_decoder',
    'protobuf': 'google.protobuf',
    'requests': 'requests',
    'aiohttp': 'aiohttp',
    'urllib3': 'urllib3',
}


def _missing_requirements(requirements_file):
    """Check the unpinned distributions listed in this project's requirements file."""
    missing = []
    for raw in requirements_file.read_text(encoding='utf-8').splitlines():
        name = raw.strip()
        if not name or name.startswith('#'):
            continue
        if name not in _REQUIREMENT_MODULES:
            raise ValueError(f'Unsupported requirement entry: {name}')
        try:
            importlib.metadata.version(name)
            spec = importlib.util.find_spec(_REQUIREMENT_MODULES[name])
        except (importlib.metadata.PackageNotFoundError, ImportError, ModuleNotFoundError, ValueError):
            spec = None
        if spec is None:
            missing.append(name)
    return missing


def ensure_requirements():
    requirements_file = ROOT / 'requirements.txt'
    missing = _missing_requirements(requirements_file)
    if not missing:
        return
    print('  Missing requirements: ' + ', '.join(missing), flush=True)
    print('  Installing requirements for this Python interpreter...', flush=True)
    subprocess.run([sys.executable, '-m', 'pip', 'install', '-r', str(requirements_file)], check=True)
    importlib.invalidate_caches()
    remaining = _missing_requirements(requirements_file)
    if remaining:
        raise RuntimeError('Requirements still unavailable after installation: ' + ', '.join(remaining))
    print('  Requirements installed. Starting MIDxCYBERZONE...', flush=True)


# Run before importing nggl_core, which depends on the third-party packages.
if __name__ == '__main__':
    try:
        ensure_requirements()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f'  Could not install/check requirements: {exc}', file=sys.stderr)
        print('  Install pip and check your internet connection, then retry.', file=sys.stderr)
        sys.exit(1)

from shared_accounts import load_accounts
import nggl_core as nggl
import homer_equip
import homer_config
from rank_config import BUILD_VERSION, MATCH_MODE, MODE_LABEL, WORKER_FILE, require_mode


DEVICE_ROTATION_FILE = ROOT / 'device_rotation.json'


def _rotation_key(rec):
    identity = str(rec.get('uid') or rec.get('access_token') or '')
    if not identity:
        raise ValueError('Account has no stable identity for device rotation')
    return hashlib.sha256(identity.encode()).hexdigest()


def _load_rotation():
    if not DEVICE_ROTATION_FILE.exists(): return {}
    data = json.loads(DEVICE_ROTATION_FILE.read_text(encoding='utf-8'))
    if not isinstance(data, dict): raise ValueError('Invalid device rotation file')
    return data


def _save_rotation(data):
    tmp = DEVICE_ROTATION_FILE.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, indent=2), encoding='utf-8')
    os.replace(tmp, DEVICE_ROTATION_FILE)


def match_device(rec):
    """Keep a device ID and one selected reported profile stable per account."""
    state = _load_rotation(); key = _rotation_key(rec)
    entry = state.get(key)
    changed = False
    if not entry or not entry.get('device_id'):
        entry = {'device_id': 'Google|' + str(uuid.uuid4())}
        state[key] = entry
        changed = True
    if not entry.get('profile_id'):
        entry['profile_id'] = random.choice(tuple(PROFILES))
        changed = True
    if not entry.get('reported_ip'):
        entry['reported_ip'] = DEFAULT_REPORTED_IP
        changed = True
    if entry['profile_id'] not in PROFILES:
        raise ValueError('Unknown stored device profile; restore device_rotation.json or check profiles')
    if changed: _save_rotation(state)
    return entry['device_id']


def match_profile(rec):
    state = _load_rotation()
    return PROFILES[state[_rotation_key(rec)]['profile_id']]


def match_reported_ip(rec):
    return _load_rotation()[_rotation_key(rec)]['reported_ip']


class LoginFailure(RuntimeError):
    pass


async def login(rec, device_id=None, device_profile=None, reported_ip=None, force_fresh=False):
    region=(rec.get('region') or 'IND').upper()
    if rec.get('uid') and (rec.get('pass') or rec.get('password')):
        if device_id is None and device_profile is None and reported_ip is None and not force_fresh:
            ad=await nggl.process_account_uid_pass(str(rec['uid']),rec.get('pass') or rec.get('password'),region)
        else:
            ad=await nggl.process_account_uid_pass(str(rec['uid']),rec.get('pass') or rec.get('password'),region,device_id=device_id,device_profile=device_profile,reported_ip=reported_ip,force_fresh=force_fresh)
    elif rec.get('access_token'):
        if device_id is None and device_profile is None and reported_ip is None and not force_fresh:
            ad=await nggl.process_account_token(rec['access_token'],region)
        else:
            ad=await nggl.process_account_token(rec['access_token'],region,device_id=device_id,device_profile=device_profile,reported_ip=reported_ip,force_fresh=force_fresh)
    else:
        raise ValueError('Account needs guest UID and password or access token')
    if not ad:
        raise LoginFailure('NGGL login failed; check the stage and HTTP status above')
    return ad


async def prepare_homer(ad):
    """Run X.py's setup (emote, avatar, bio, Homer, character equip) before matchmaking."""
    if not homer_config.EQUIP_ENABLED:
        print('  [HOMER] Equip disabled; saved loadout left unchanged.')
        return None
    try:
        url = ad.get('server_url') or nggl._get_region_url(ad.get('region') or 'IND')
        result = await homer_equip.equip_homer(ad, url)
        if result.get('level'): ad['level'] = result['level']
        if result.get('honor') is not None: ad['honor'] = result['honor']
        steps = '; '.join(f'{path} HTTP={code}' for path, code in result['steps'].items())
        if result.get('cached'):
            print('  [HOMER] equip cached; quick profile check only')
        else:
            print(f"  [HOMER] {steps or 'no setup request needed'}")
        if result['homer_checked']:
            print(f"  [HOMER] profile HTTP={result['profile_http']}; "
                  f"Homer={result['homer_character']}; skill 5506={result['homer_skill']}")
        for stage, error_type in result['errors'].items():
            print(f'  [HOMER] {stage}: {error_type}; no HTTP response.')
        failed = [p for p, code in result['steps'].items()
                  if code != 200 and p not in result.get('claimed', [])]
        for path in failed:
            print(f"  [HOMER] {path} refused (HTTP {result['steps'][path]}): "
                  f"{result['bodies'].get(path, 'no reply body')}")
        homer_ok = (not result['homer_checked']) or (
            result['profile_verified'] and result['homer_character'] and result['homer_skill'])
        if not homer_ok:
            print('  [HOMER] Equip not verified; match will continue. Activation is unverified.')
        elif failed:
            print('  [HOMER] Homer equip verified; failed step(s) above did not stop the match.')
        return result
    except Exception as exc:
        print(f'  [HOMER] Equip failed: {type(exc).__name__}; match will continue unverified.')
        return None


def bridge_data(ad):
    def keyhex(name):
        k=ad.get(name)
        if isinstance(k,(bytes,bytearray)): return bytes(k).hex()
        if isinstance(k,str): return k
        raise ValueError(f'NGGL login did not return {name}')
    data = {'uid':str(ad.get('uid','')), 'account_id':ad.get('account_id') or ad.get('uid'),
            'open_id':ad.get('open_id',''), 'access_token':ad.get('access_token',''),
            'token':ad['token'], 'server_time':ad.get('server_time') or __import__('time').time(),
            'aes_key_hex':keyhex('aes_ak'), 'aes_iv_hex':keyhex('iv_i'),
            'functional_addrs':ad['functional_addrs'],
            'informational_addrs':ad.get('informational_addrs',''),
            'region':ad.get('region','IND'), 'nickname':ad.get('nickname','?'),
            'clan_id':ad.get('clan_id',0), 'clan_compiled_data':ad.get('clan_compiled_data',''),
            'client_version':ad.get('client_version',''),
            'release_version':ad.get('release_version',''), 'server_url':ad.get('server_url',''),
            'level':ad.get('level'), 'exp':ad.get('exp'), 'honor':ad.get('honor')}
    return data


async def launch_worker(data, match_mode=MATCH_MODE):
    match_mode = require_mode(match_mode)
    proc = await asyncio.create_subprocess_exec(sys.executable, '-u', str(ROOT / WORKER_FILE), cwd=str(ROOT), stdin=asyncio.subprocess.PIPE)
    try:
        proc.stdin.write((json.dumps({'accounts': data, 'match_mode': match_mode}) + '\n').encode())
        await proc.stdin.drain()
        proc.stdin.close()
        await proc.stdin.wait_closed()
        return await proc.wait()
    except BaseException:
        if proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), 5)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
        raise


REQUEUE_MIN_DELAY = 1.0
REQUEUE_MAX_DELAY = 15.0
FAILED_RETRY_DELAY = 5.0

def next_requeue_delay(rng=random, match_mode=MATCH_MODE):
    require_mode(match_mode)
    return rng.uniform(REQUEUE_MIN_DELAY, REQUEUE_MAX_DELAY)


def split_squads(accounts):
    """Keep all saved accounts, with 2–4 per squad and no singletons."""
    if len(accounts) < 2:
        return []
    squads = []
    i = 0
    while len(accounts) - i > 4:
        size = 3 if len(accounts) - i == 5 else 4
        squads.append(accounts[i:i + size])
        i += size
    squads.append(accounts[i:])
    return squads


REGIONS = ('IND', 'ID', 'TH', 'ME', 'EUROPE', 'VN', 'BD', 'PK', 'TW', 'RU', 'NA', 'SAC', 'BR', 'SG', 'US')
GEN_MARKER = '@@NEW_UIDS@@ '


def _label(rec):
    return rec.get('name') or rec.get('uid')


async def send_guild_requests(accounts, guild):
    """Send a guild join request from each account (same NGGL login path as before)."""
    print(f'  Sending guild join requests to guild {guild}; a successful HTTP response is not proof of membership.', flush=True)
    sent = 0
    for rec in accounts:
        try:
            ad = await login(rec)
            ok = await nggl.join_clan(ad['token'], guild)
            print(f"  {_label(rec)}: {'request accepted' if ok else 'not confirmed'}", flush=True)
            sent += 1 if ok else 0
        except Exception as exc:
            print(f"  {_label(rec)}: {type(exc).__name__}", flush=True)
    print(f'  Guild requests accepted: {sent}/{len(accounts)}', flush=True)
    return sent


async def generate_ids(region, count):
    """Run gen_worker.py in its own process and return the UIDs it created."""
    proc = await asyncio.create_subprocess_exec(
        sys.executable, '-u', str(ROOT / 'gen_worker.py'), cwd=str(ROOT),
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT)
    uids = []
    try:
        payload = {'region': region, 'count': count, 'name_prefix': 'aryan'}
        proc.stdin.write((json.dumps(payload) + '\n').encode())
        await proc.stdin.drain()
        proc.stdin.close()
        await proc.stdin.wait_closed()
        while True:
            raw = await proc.stdout.readline()
            if not raw:
                break
            line = raw.decode('utf-8', errors='replace').rstrip()
            if line.startswith(GEN_MARKER):
                try:
                    uids = [str(x) for x in json.loads(line[len(GEN_MARKER):])]
                except ValueError:
                    uids = []
            else:
                print(line, flush=True)
        await proc.wait()
    except BaseException:
        if proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), 5)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
        raise
    return uids


_SESSION_LOCKS = {}
async def play_matches(accounts, rounds, match_mode=MATCH_MODE):
    """Put the given accounts into CS RANK matches (squads of 2-4, one squad at a time)."""
    match_mode = require_mode(match_mode)
    by_region = {}
    for account in accounts:
        region = str(account.get('region') or 'IND').upper()
        by_region.setdefault(region, []).append(account)
    singletons = [r for r, rows in by_region.items() if len(rows) == 1]
    if singletons:
        print('  Each region needs at least two accounts; add another for: ' + ', '.join(singletons), flush=True)
        return False
    _seen=set(); accounts=[a for a in accounts if not (str(a.get('uid')) in _seen or _seen.add(str(a.get('uid'))))]
    squads = [squad for rows in by_region.values() for squad in split_squads(rows)]
    if not squads:
        print('  At least two accounts are required for a match.', flush=True)
        return False
    print(f'  Using {len(accounts)} account(s) in {len(squads)} squad(s), {rounds} match(es) per squad.', flush=True)
    for round_no in range(1, rounds + 1):
        for squad_no, squad in enumerate(squads, 1):
            while True:
                print(f'\n  === Round {round_no}/{rounds}, squad {squad_no}/{len(squads)} ({len(squad)} accounts) ===', flush=True)
                code = 1
                try:
                    # Parallel login+equip for all 4 (was sequential: each
                    # account login + 6 Homer steps before next started,
                    # so bots looked offline for minutes).
                    async def _auth_one(rec):
                        # Single session per account: one MajorLogin, same
                        # JWT/key/iv/ts for Homer equip HTTP + TCP auth.
                        # Duplicate/parallel login same account kicks gateway.
                        lock = _SESSION_LOCKS.setdefault(str(rec.get('uid')), asyncio.Lock())
                        async with lock:
                            print(f"  [LOGIN] {_label(rec)} ...", flush=True)
                            ad = await login(rec, force_fresh=True)
                            print(f"  Online => {ad.get('nickname') or _label(rec)}", flush=True)
                            await prepare_homer(ad)
                            _lv, _hn = ad.get('level'), ad.get('honor')
                            print(f"  [ELIGIBILITY] {ad.get('nickname')} level={_lv} honor={_hn}", flush=True)
                            data = bridge_data(ad)
                            print(f"  [SESSION] {_label(rec)} single MajorLogin; equip+TCP reuse same jwt/key/ts", flush=True)
                            return data
                    authenticated = list(await asyncio.gather(
                        *(_auth_one(rec) for rec in squad)))
                    print(f'  Online {len(authenticated)}/{len(squad)}; leader team create...', flush=True)
                    confirmed_regions = {str(a.get('region') or '').upper() for a in authenticated}
                    if len(confirmed_regions) != 1 or not next(iter(confirmed_regions)):
                        print('  Accounts reported different or missing regions; no team started. Check account regions.', flush=True)
                        return False
                    code = await launch_worker(authenticated, match_mode=match_mode)
                except asyncio.CancelledError:
                    raise
                except LoginFailure as exc:
                    print(f'  Login failed: {exc}. Automatic retries stopped; no match was started.', flush=True)
                    return False
                except Exception as exc:
                    print(f'  Match attempt failed: {type(exc).__name__}: {exc}', flush=True)
                if code == 0:
                    break
                if code == 2:
                    print('  Ineligible account(s) for CS ranked; stopping, no retry.', flush=True)
                    return False
                print('  Match attempt did not complete; retrying the same squad.', flush=True)
                print('  Waiting 5 seconds; server match end may be unconfirmed.', flush=True)
                await asyncio.sleep(FAILED_RETRY_DELAY)
            if round_no < rounds or squad_no < len(squads):
                delay = next_requeue_delay(match_mode=match_mode)
                print(f'  Waiting {delay:.1f} seconds after local sessions close. Server match end may be unconfirmed.', flush=True)
                await asyncio.sleep(delay)
    print('  Requested rounds finished locally.', flush=True)
    return True


async def job_create_group(guild, region, rounds):
    """4 new IDs -> guild request from each -> the new group goes into the game."""
    print(f'  [1/3] Generating 4 new IDs ({region})...', flush=True)
    uids = await generate_ids(region, 4)
    if len(uids) < 4:
        print(f'  Only {len(uids)}/4 IDs were generated; stopping.', flush=True)
        return 1
    wanted = set(uids)
    new_accounts = [a for a in load_accounts(str(ROOT / 'accs.txt')) if str(a.get('uid')) in wanted]
    if len(new_accounts) != 4:
        print('  Generated IDs were not found in accs.txt; stopping.', flush=True)
        return 1
    print('\n  [2/3] Guild request', flush=True)
    await send_guild_requests(new_accounts, guild)
    print('\n  [3/3] Entering the game with the new group', flush=True)
    return 0 if await play_matches(new_accounts, rounds) else 1


async def job_guild_request(guild, selection):
    """Guild request from saved accounts: 'all' or comma-separated 1-based numbers."""
    accounts = load_accounts(str(ROOT / 'accs.txt'))
    if not accounts:
        print('  No saved accounts. Create a group first.', flush=True)
        return 1
    if selection == 'all':
        chosen = accounts
    else:
        indices = [int(x) for x in selection.split(',')]
        if not indices or len(indices) != len(set(indices)) or any(i < 1 or i > len(accounts) for i in indices):
            print('  Invalid account selection.', flush=True)
            return 1
        chosen = [accounts[i - 1] for i in indices]
    return 0 if await send_guild_requests(chosen, guild) else 1


async def job_play_saved(rounds, selection, guild=None):
    """Already-created IDs from accs.txt -> optional guild request -> CS RANK matches.

    selection: 'all' or comma-separated 1-based numbers (same numbering as the panel).
    """
    accounts = load_accounts(str(ROOT / 'accs.txt'))
    if not accounts:
        print('  No saved accounts. Create a group first.', flush=True)
        return 1
    if selection == 'all':
        chosen = accounts
    else:
        try:
            indices = [int(x) for x in selection.split(',')]
        except ValueError:
            print('  Invalid account selection.', flush=True)
            return 1
        if not indices or len(indices) != len(set(indices)) or any(i < 1 or i > len(accounts) for i in indices):
            print('  Invalid account selection.', flush=True)
            return 1
        chosen = [accounts[i - 1] for i in indices]
    if len(chosen) < 2:
        print('  Pick at least two saved accounts for a squad.', flush=True)
        return 1
    print(f'  Saved IDs selected: {len(chosen)}', flush=True)
    for n, rec in enumerate(chosen, 1):
        print(f"    {n}. {_label(rec)} ({rec.get('uid')}, {(rec.get('region') or 'IND').upper()})", flush=True)
    if guild:
        print('\n  [1/2] Guild request', flush=True)
        await send_guild_requests(chosen, guild)
        print('\n  [2/2] Entering the game with the saved IDs', flush=True)
    else:
        print('\n  Entering the game with the saved IDs', flush=True)
    return 0 if await play_matches(chosen, rounds) else 1


async def run_job(args):
    print(f'  BUILD_VERSION={BUILD_VERSION}', flush=True)
    try:
        if len(args) == 4 and args[0] == 'create_group':
            guild, region, rounds = args[1], args[2].upper(), int(args[3])
            if not guild.isdigit() or region not in REGIONS or not 1 <= rounds <= 10000:
                print('  Invalid guild ID, region or match count.', flush=True)
                return 2
            return await job_create_group(guild, region, rounds)
        if len(args) == 3 and args[0] == 'guild_request':
            if not args[1].isdigit():
                print('  Invalid guild ID.', flush=True)
                return 2
            return await job_guild_request(args[1], args[2])
        if len(args) in (3, 4) and args[0] == 'play_saved':
            guild = args[3] if len(args) == 4 else None
            if not args[1].isdigit() or not 1 <= int(args[1]) <= 10000:
                print('  Invalid match count.', flush=True)
                return 2
            if guild is not None and not guild.isdigit():
                print('  Invalid guild ID.', flush=True)
                return 2
            return await job_play_saved(int(args[1]), args[2], guild)
        print('  Usage: python app.py [create_group GUILD REGION MATCHES | guild_request GUILD all|1,2,3 | play_saved MATCHES all|1,2,3 [GUILD]]', flush=True)
        return 2
    finally:
        try:
            await nggl.client.aclose()
        except Exception:
            pass


if __name__ == '__main__':
    try:
        if len(sys.argv) == 1:
            print(f'  BUILD_VERSION={BUILD_VERSION}', flush=True)
            import web_panel
            web_panel.serve()
        else:
            sys.exit(asyncio.run(run_job(sys.argv[1:])))
    except KeyboardInterrupt:
        print('\n  Stopped.')
