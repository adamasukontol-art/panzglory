"""Generate guest IDs without prompts (runs in its own interpreter).

Input: one JSON line on stdin:
    {"region": "IND", "count": 4, "name_prefix": "vai"}

New accounts are appended to accs.txt by cs_engine.create_one_account. When
done, the worker prints one marker line with the new UIDs so app.py can pick
exactly those accounts:
    @@NEW_UIDS@@ ["123", "456", ...]
"""
import json
import os
import sys
import time

os.environ.setdefault('PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION', 'python')
import cs_engine as br

MARKER = '@@NEW_UIDS@@ '


def generate(count, region, name_prefix):
    br.REGION = region
    br.LANG_CODE = br.REGION_LANG.get(region, 'en')
    cfg = br.build_region_cfg(region)
    try:
        fresh = br.fetch_ver_config(br.get_play_store_version(), region=region, lang=br.LANG_CODE)
        for k, v in fresh.items():
            if v and k != 'remote_version':
                cfg[k] = v
    except Exception as exc:
        print(f"  ! Version config unavailable; using bundled config: {type(exc).__name__}: {exc}", flush=True)

    accounts = []
    attempts = 0
    while len(accounts) < count and attempts < count * 3:
        attempts += 1
        acc = br.create_one_account(len(accounts) + 1, count, cfg, name_prefix)
        if acc:
            accounts.append(acc)
            print(f"  Gen => {acc['name']}", flush=True)
        time.sleep(0.5)
    return accounts


if __name__ == '__main__':
    try:
        payload = json.loads(sys.stdin.readline())
        region = str(payload.get('region') or 'IND').upper()
        count = int(payload.get('count') or 4)
        prefix = (payload.get('name_prefix') or 'vai').strip() or 'vai'
        made = generate(count, region, prefix)
        print('\n' + MARKER + json.dumps([str(a['uid']) for a in made]), flush=True)
        sys.exit(0 if len(made) == count else 1)
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:
        print(f'Generator error: {type(exc).__name__}: {exc}', flush=True)
        sys.exit(1)
