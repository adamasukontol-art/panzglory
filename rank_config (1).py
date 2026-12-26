"""Fixed standalone queue. Changing this file does not add the other engine."""
MATCH_MODE = 'CS'
MODE_LABEL = 'CS RANK'
WORKER_FILE = 'cs_worker.py'
ENGINE_MODULE = 'cs_engine'
MODE_ALIASES = ('2', 'CS', 'CS RANK', 'CS_RANK', 'CS-RANK', 'CSRANK')


def require_mode(value=None):
    mode = MATCH_MODE if value is None else str(value).strip().upper()
    if mode not in MODE_ALIASES:
        raise ValueError('This standalone build only supports ' + MODE_LABEL)
    return MATCH_MODE


# User-supplied OB56 config (2026-12-24) - verified against utilities.
DEFAULT_RELEASE_VERSION = "OB56"
REGISTER_CLIENT_VERSION = "1.135.3"
CLIENT_VERSION_GLOBAL = "1.135.3"
CLIENT_VERSION_INDIA = "1.135.3"
CLIENT_VERSION_CODE_GLOBAL = "2019121489"
CLIENT_VERSION_CODE_INDIA = "2019121489"
GLOBAL_SERVER_URL = "https://loginbp.ppmainecoonghj.com"
INDIA_SERVER_URL = "https://clientbp.freefireind.in"
REGISTER_URL = "https://100067.connect.garena.com/api/v2/oauth/guest:register"
OAUTH_URL = "https://100067.connect.garena.com/api/v2/oauth/guest/token:grant"
MAJOR_REGISTER_URL = "https://loginbp.ppmainecoonghj.com/MajorRegister"

BUILD_VERSION = '2026-12-24.0200-trust-frame-uid-jwt-logonly'
