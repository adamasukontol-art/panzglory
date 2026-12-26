"""Run Anugl's interactive guest generator in its own protobuf process."""
import os, sys
from pathlib import Path
os.environ.setdefault('PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION', 'python')
from cs_engine import generate_accounts_interactive
if __name__ == '__main__':
    made=generate_accounts_interactive()
    print(f'\n  Generated {len(made)} account(s). Guilds are not joined automatically.')
