import threading
import homer_config

HowManyMatch = 50
UnlimitedMatch = True

# How to sign in. isGuest reads account_id.json (uid + password) and asks
# Garena for a token. IsAccessToken skips that: it reads access_token.json,
# inspects the token to learn open_id and platform, and goes straight to
# MajorLogin. Turn on exactly one.
isGuest = True
IsAccessToken = False

# Play one match at a time and let each one finish before asking for the next,
# the way the real client does. With this off, lone wolf fires a new start the
# moment the notification lands, so several matches run at once.
Safe_Mode = False

# Safety pacing after mode select (menu or: python bot.py <mode> risk|safe).
#   "risk" - faster; Clash Squad settles in Risk_Cs_Delay seconds
#   "safe" - human-like Safe_Mode gaps (Safe_Mode_Gap_Min/Max)
Play_Safety = "risk"

# Clash Squad settle delay in risk mode (seconds).
Risk_Cs_Delay = 10.0

# In safe mode, stop the script once HowManyMatch is reached. Off means keep
# playing with no limit.
IsSafeModeSelected_numberofgames = False

# How long to sit in the lobby between matches in safe mode. A real player
# lands on the result screen, waits for it, and taps play again - rarely at
# the same speed twice. A fixed number plus jitter gives a hard floor and a
# flat spread, which is its own pattern; a range sampled toward the middle
# looks like someone playing rather than a timer firing.
Safe_Mode_Gap_Min = 8.0
Safe_Mode_Gap_Max = 19.0

# How long to wait for the end-of-match claim after the session ends. The
# claim runs on a timer inside the match code, so safe mode holds here until
# the XP has actually been asked for.
Claim_Wait = 45.0

Clash_Mode = 15
LoneWolf_Mode = 43
LoneWolf_MinLevel = 3

# Which mode to queue when the bot starts.
#   "clash"     - always Clash Squad (15)
#   "lone_wolf" - always Lone Wolf (43)
#   "default"   - auto: Lone Wolf at LoneWolf_MinLevel+, else Clash
# bot.py can override this at launch (menu or: python bot.py 1|2|3).
Play_Mode = "default"

Udp_Match_Timeout = 900.0
Shutdown_Delay = 30.0
Xp_Settle_Delay = 8.0

# How rarely GetPlayerPersonalShow may be asked for the name, level and xp.
# A supervisor wants a number every second; the server does not. This floor is
# what keeps the request rate at match pace no matter how often anything is
# watching - readers inside the gap get the last answer out of memory.
# Profile_Force_Gap is the shorter floor used right after a round ends, when a
# change is actually likely.
Profile_Min_Gap = 25.0
Profile_Force_Gap = 5.0

# How long before the login token expires to renew it. The renewal restarts
# the process in place, which is the only way to get a fresh MajorLogin, so it
# has to happen while the old token still works rather than after it stops.
Token_Renew_Margin = 300.0

# Rescue-walk: when a teammate is knocked, walk to them to revive. This CS
# path never sends revive packets, so walking there just parks the bot on the
# downed teammate in the open - keep it off. (Never chases knocked teammates.)
Rescue_Downed = False

# Obstacle passthrough: the bot has no collision code anyway; this disables the
# anti-stuck sidestep divert so the bot walks in a dead straight line toward its
# target even when the server reports no progress (e.g. it is wedged against an
# obstacle server-side). It passes through everything the server allows; it does
# NOT grant server-enforced noclip - if the server hard-blocks the character,
# the bot freezes into the wall instead of sidestepping around it.
# Confirmed live: straight-through phasing does not work on this server -
# disabled, bot sidesteps around obstacles again.
Passthrough_Obstacles = False

# BR-faithful movement stance (mirrors the working BR build): one movement
# packet every 1.5 s carrying the full interval of travel (~5.9-6.8k units per
# send), and no client-side snap-back on pacing mismatch (the gap vs the
# server's cmd-2001 echo is meaningless at this cadence). Round-boundary
# teleport detection/revival still triggers on >25k jumps. Big deltas phase
# straight through anything the server tolerates. If walking freezes (the
# server rejects the jumps), set Br_Pacing = False - no rebuild needed if you
# edit config.py in the tree.
# Confirmed live: the CS-rank server does not accept ~6k-unit packets -
# walking froze. Keep OFF; use the small-packet cadence instead.
Br_Pacing = False

# Shared BR/CS switches live in ../homer_config.py. This local switch may
# additionally disable CS casts. No candidate IDs or multi-command fallback.
Use_Skill = True
Fallback_Skill_Id = 5506
Homer_First_Delay = homer_config.FIRST_CAST_DELAY_SECONDS
Homer_Interval_Seconds = homer_config.CAST_INTERVAL_SECONDS
Anti_Afk_Jump_Every = 25

# Master switch for in-match movement (C2S cmd 2001 position uploads).
# True = bots move AND cast the Homer skill (Use_Skill above, homer_config.USE_SKILL).
# False = bots stand still; join, TCP/UDP lifecycle and Homer skill use are unchanged.
Movement_Enabled = True

AntiAFK = True
Buy_In_Prepare = True
Fire_In_Fight = True
Switch_Weapon = True
# Fire only once the bot has actually reached the latched enemy. Reach is the
# horizontal distance (game units) between our position and theirs; a real
# player camps someone at ~150 units, so a couple thousand units is a fair
# "close enough to shoot" band. Set Fire_Require_Reach = False to fire
# unconditionally whenever AntiAFK runs (pre-reach behavior).
Fire_Require_Reach = True
Fire_Reach_Distance = 2500.0

Action_Interval = 1.0
Fire_Burst_Ticks = 6
Buy_Items = [(25, 1), (33, 2), (305, 2)]

Restart_Delay = 6.0
Retry_Delay = 10.0
Match_Wait = 180.0

Ping_Interval = 3.0
Socket_Timeout = 30.0
Reconnect_Cap = 8.0
Http_Timeout = 20.0

Show_Match = True
Show_Replies = False
Show_Counter = True
Show_Login = True

# Local sends and parsed cmd-250 state observations are diagnostics only.
# Neither proves visible Homer activation or general server acceptance.
# Keys, tokens and raw skill packet contents are not printed by this path.
Live_Action_Log = True
Live_Move_Log_Every = 60  # every 60th send at 30 Hz = ~2s per bot

# Planner step used by the CS-rank path: 360 per 33 ms tick = 10800 u/s,
# sent at 30 Hz. NOTE: 350/packet (10500 u/s) was tried live and broke
# movement (ids stuck / spinning). Keep an eye on live movement.
Boot_movement_amount = 360
Boot_turn_degrees = 0
Boot_move_in_prepare = True
Boot_orbit_fraction = 0.55
Boot_orbit_speed = 6.0
Boot_dodge_amount = 500


LAND_HEIGHT = 500.0
Movement_Only_In_Fight = True
Movement_Only_On_Ground = True



# ── Plane / Jump / Landing Phase ──
Use_Plane_Phase = False
WAIT_LOBBY_TIME = 30.0
PLANE_DURATION = 30.0
PLANE_START_HEIGHT = 36000.0
PLANE_JUMP_HEIGHT = 28000.0
LAND_HEIGHT = 500.0
PARACHUTE_DESCENT = 2000.0
PARACHUTE_STEER = 3000.0
PLANE_SPEED = 8000.0
LANDING_TARGET = (0.0, 0.0)


AutoSafeZone = True
AutoXp = True
Chat_CommandUdp = False

# Raw AES auth datagram, sent once to the match UDP host BEFORE the TEA
# HELLO. Layout from a live capture:
#   [cmd u8][region u8][account_id u64be][kts u32be][watermark u32be?]
#   [data_len i32be][AES-CBC(login JWT)]
# Off means the old HELLO-only path runs unchanged.
Use_Auth_Packet = True

# Fixed cmd from the capture range 0x65..0x96. Randomising it every match
# looks like a probe and can get the address rate-limited.
Auth_Cmd = 0x65

# Region byte in the auth header. Capture used 0x15 with region ME.
# Override if your account is locked to another region.
Auth_Region = 0x15

# Watermark = crc32(ip_be || port_be || key). Captures often have it off;
# turn both on only if the server starts refusing joins without it.
Auth_Need_Watermark = False
Auth_Watermark_Enabled = False
Auth_Watermark_Key = None

Fallback_Region = "BD"
Fallback_Skill_Cooldown = 1.0
Fallback_Client_Version = "1.135.3"
Fallback_Release_Version = "OB56"


class Live:
    """Everything the server tells us, discovered at runtime.

    The region arrives in MajorLogin field 3, the country in 4, the anti-cheat
    host list in 16, and the character skill with its exact cooldown in the
    in-match Cmd 250. Hard-coding any of them was a guess that happened to fit
    one account on one day: an account locked to another region, or a character
    with a different skill, silently sent wrong values and the server refused
    or ignored the request.

    Nothing here starts with a real value. A caller that reads before the
    server has spoken gets the matching Fallback_ constant, so the guess is at
    least visible in one place instead of scattered through the code.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._region = ""
        self._country = ""
        self._anticheat = ()
        self._client_host = ""
        self._client_version = ""
        self._release_version = ""
        self._skill_id = 0
        self._skill_cooldown = 0.0

    def set_login(self, region=None, country=None, anticheat=None,
                  client_host=None):
        with self._lock:
            if region:
                self._region = str(region)
            if country:
                self._country = str(country)
            if anticheat:
                if isinstance(anticheat, str):
                    parts = [h for h in anticheat.split(";") if h]
                else:
                    parts = [h for h in anticheat if h]
                self._anticheat = tuple(parts)
            if client_host:
                self._client_host = str(client_host)

    def set_versions(self, client=None, release=None):
        with self._lock:
            if client:
                self._client_version = str(client)
            if release:
                self._release_version = str(release)

    def set_skill(self, skill_id=None, cooldown=None):
        with self._lock:
            if skill_id:
                self._skill_id = int(skill_id)
            if cooldown and cooldown > 0:
                self._skill_cooldown = float(cooldown)

    def get_region(self):
        with self._lock:
            return self._region or Fallback_Region

    def get_skill_id(self):
        with self._lock:
            return self._skill_id

    def get_skill_cooldown(self):
        with self._lock:
            if self._skill_cooldown > 0:
                return self._skill_cooldown
        return Fallback_Skill_Cooldown

    def anticheat_hosts(self):
        with self._lock:
            return list(self._anticheat)

    @property
    def country(self):
        with self._lock:
            return self._country

    @property
    def client_host(self):
        with self._lock:
            return self._client_host

    @property
    def client_version(self):
        with self._lock:
            return self._client_version or Fallback_Client_Version

    @property
    def release_version(self):
        with self._lock:
            return self._release_version or Fallback_Release_Version


LIVE = Live()

# Circle-strafe around a locked enemy, verbatim skilluse.py ORBIT semantics:
# straight-line chase beyond 500 u; inside 500 u the bot orbits at 350 u
# radius, advancing ORBIT_ANGLE by 3.0 rad/s and walking toward the orbit
# point (max_step = 1.5x step).
Circle_Enemy = True
Circle_Radius = 350.0        # reference ORBIT_RADIUS
Orbit_Start_Dist = 500.0     # reference ORBIT_START_DIST
Orbit_Speed = 3.0            # reference ORBIT_SPEED (rad/s)
