"""
Match session: a layered rewrite of the follow bot.

Four layers:
    MatchState       the only source of truth.
    MovementPlanner  pure logic. Given a snapshot it returns the next position.
    PacketRouter     a table of command -> handler.
    MatchSession     owns the socket and the lifecycle.

Wire-level details stay in ff_udp - this module is about behaviour, not bytes.

PLANE PHASE:
    Free Fire real match flow:
      1. Waiting lobby (30s)   -> movement BLOCKED
      2. Plane flight (30s)    -> movement BLOCKED, bot flies at 36000 height
      3. Jump (1.5s)           -> movement BLOCKED
      4. Parachute (glide)     -> movement BLOCKED, bot steers to landing target
      5. Landed (Y <= 500)     -> movement ALLOWED
"""

import math
import random
import socket
import threading
import time

import ff_udp
import homer_config
from homer_source import CMD_USE_ACTIVE_SKILL, SKILL_HOMER, build_homer_content

try:
    import match_api
except ImportError:
    match_api = None

try:
    import config
except ImportError:
    class config(object):
        Chat_CommandUdp = True
        AutoSafeZone = True
        AutoXp = True
        Use_Plane_Phase = True
        WAIT_LOBBY_TIME = 30.0
        PLANE_DURATION = 30.0
        PLANE_START_HEIGHT = 36000.0
        PLANE_JUMP_HEIGHT = 28000.0
        LAND_HEIGHT = 500.0
        PARACHUTE_DESCENT = 2000.0
        PARACHUTE_STEER = 3000.0
        PLANE_SPEED = 8000.0
        LANDING_TARGET = (0.0, 0.0)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Server-safe run profile: one small step per packet at the real client's
# cadence. The previous 1.5 s BR-style pacing (5-6k units per packet) broke
# movement on CS-rank: the local position outran the server's cmd-2001 echo by
# more than BLOCK_DIST (1500) within seconds, blocked_ticks hit BLOCK_TICKS,
# and the client snapped my_pos back to the server's stale position forever.
# Keeping every packet inside the echo-tolerance band is what keeps the walk
# continuous. 30 Hz x 360 = 10800 units/s (user-requested cadence).
SEND_HZ = 30.0
MOVE_INTERVAL = 1.0 / SEND_HZ
WALK_SPEED = 10800.0
STEP_PER_TICK = WALK_SPEED / SEND_HZ
SERVER_TICK_HZ = 30.0
# BR-faithful pacing (mirrors br_engine MOVEMENT_*_INTERVAL + speed jitter):
# one packet every 1.5 s carrying the full interval of travel. ~5.9-6.8k units
# per send at 6000 u/s - big deltas phase straight through anything the server
# tolerates, exactly like the working BR build.
MOVE_SEND_INTERVAL = 1.5
SPEED_JITTER = (0.65, 0.75)

CMD_PLAYER_JOIN = 101
CMD_MATCH_END = 103
CMD_DEAD = 107
CMD_SAFE_ZONE = 117
CMD_KNOCK_DOWN = 139
CMD_KNOCK_REVIVE = 140
CMD_START_RESCUE = 142
CMD_STOP_RESCUE = 143
CMD_PENDING_REVIVE = 256
CMD_REVIVE = 393
CMD_SHOW_MATCH_RESULT = 407
CMD_QUICK_CHAT = 551
CMD_GRI_SYNC = 1901
CMD_SERVER_TIME = 2000
CMD_MY_STATE = 2001
CMD_OTHER_STATES = 2012

POSE_KNOCKDOWN = 8

REVIVE_RANGE = 3000.0
REVIVE_TIMEOUT = 12.0
REVIVE_RETRY = 1.5

PHASE_PREPARE = 1
PHASE_FIGHT = 3
PHASE_ROUND_END = 5
PHASE_NAMES = {1: "PREPARE", 2: "phase2", 3: "FIGHT", 4: "phase4",
               5: "ROUND_END"}

MATCH_RESULT_DELAY = 6.45
POST_RESULT_LINGER = 6.7
JOIN_TIMEOUT = 8.0

FOLLOW_TRIGGERS = (1, 2)
CHAT_NAMES = {1: "follow me", 2: "help me"}

POSE_STANDING = 0
POSE_DASHING = 2

ZONE_RADIUS_SCALE = 1000.0
ZONE_DANGER_FRACTION = 0.75

RESYNC_DIST = 2500.0

BLOCK_DIST = 1500.0
BLOCK_TICKS = 5
SLIDE_ANGLE = 65.0
SLIDE_HOLD = 1.5

# ═══════════════════════════════════════════════════════════════════════
# PLANE PHASE CONSTANTS
# ═══════════════════════════════════════════════════════════════════════

PLANE_PHASE_NONE = "none"
PLANE_PHASE_WAITING = "waiting"
PLANE_PHASE_PLANE = "plane"
PLANE_PHASE_JUMP = "jump"
PLANE_PHASE_PARACHUTE = "parachute"
PLANE_PHASE_LANDED = "landed"


class Snapshot(object):
    """An immutable copy of the state."""
    __slots__ = ("my_id", "my_short", "my_pos", "target_short", "target_pos",
                 "target_vel", "target_seen_at", "target_yrot", "target_aim_y",
                 "target_aim_xz", "target_state", "target_pose", "server_tick",
                 "tick_local", "tick_rate", "zone_center", "zone_radius",
                 "server_pos", "blocked_ticks", "phase", "round_no", "alive",
                 "phase_set_at", "position_seen_at",
                 "downed", "rescuing", "rescue_started", "joined_at",
                 "plane_phase", "plane_pos", "plane_started", "jumped_at")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))


class MatchState(object):
    """Everything the session knows, behind one lock."""

    def __init__(self):
        self._lock = threading.Lock()
        self.my_id = None
        self.my_short = None
        self.my_pos = None
        self.roster = {}
        self.target_short = None
        self.target_pos = None
        self.target_vel = (0.0, 0.0)
        self.target_seen_at = None
        self.target_yrot = 0
        self.target_aim_y = 0
        self.target_aim_xz = 0
        self.target_state = 0
        self.target_pose = 0
        self.server_tick = None
        self.tick_local = None
        self.tick_rate = SERVER_TICK_HZ
        self.zone_center = None
        self.zone_radius = 0.0
        self.server_pos = None
        self.position_seen_at = None
        self.blocked_ticks = 0
        self.phase = None
        self.round_no = None
        self.phase_set_at = 0.0
        self.alive = True
        self.downed = {}
        self.rescuing = None
        self.rescue_started = 0.0
        self.joined_at = None
        self.squad_mates = set()
        self.spawn_mates = set()
        self.spawn_pos = None
        self.spawn_time = 0.0
        # Id space used by the S2C cmd-2001 own-state echo: (1 << 24) | slot.
        # Carried separately so death/revive matching works even when cmd 101
        # captured an identity from a different id space first.
        self.echo_id = None
        # ── Plane phase state ──
        self.plane_phase = PLANE_PHASE_NONE
        self.plane_pos = None
        self.plane_started = None
        self.jumped_at = None

    def teammates(self):
        with self._lock:
            # Mates come from the squad slot bus and the roster team byte
            # only. The old spawn-distance heuristic (everyone within 18k of
            # spawn = teammate, added forever) swallowed the ENTIRE enemy team
            # on CS-size maps, so no enemy was ever a chase candidate and the
            # bots just zone-walked: "enemy isn't working". Spawn_mates is
            # deliberately kept out of the mate set.
            mates = set(self.squad_mates)
            if self.my_id is not None and self.roster:
                my_team = (self.my_id >> 24) & 0xFF
                teams = {(full >> 24) & 0xFF for full, _ in self.roster.values()}
                if len(teams) >= 2 or (my_team != 0 and len(self.roster) <= 4):
                    mates |= {short for short, (full, _) in self.roster.items()
                              if (full >> 24) & 0xFF == my_team}
            if self.my_short is not None:
                mates.discard(self.my_short)
            return mates

    def add_squad_mate(self, short_id):
        if short_id is None:
            return
        short_id = int(short_id)
        with self._lock:
            if short_id != self.my_short:
                self.squad_mates.add(short_id)

    def add_spawn_mate(self, short_id):
        if short_id is None:
            return
        short_id = int(short_id)
        with self._lock:
            if short_id != self.my_short:
                self.spawn_mates.add(short_id)

    # NOTE: output is intentionally no longer used by teammates(). Kept for
    # API compatibility; distance is not a team indicator.
    def classify_spawn_players(self, players, now):
        if not players:
            return
        with self._lock:
            if self.spawn_pos is None or self.my_short is None:
                return
            age = now - (self.spawn_time or now)
            in_prepare = (self.phase == PHASE_PREPARE)
            if not in_prepare and age > 22.0:
                return
            sx, _, sz = self.spawn_pos
            dists = {}
            max_d = 0.0
            for short, info in players.items():
                if short == self.my_short:
                    continue
                pos = info.get("pos")
                if not pos:
                    continue
                d = math.hypot(pos[0] - sx, pos[2] - sz)
                dists[short] = d
                if d > max_d:
                    max_d = d
            if not dists:
                return
            # In CS Rank, teammates spawn 3k..12k apart while enemies spawn 45k..100k away.
            if in_prepare or age <= 8.0 or max_d > 28000.0:
                cutoff = 18000.0 if (in_prepare or age <= 8.0) else 15000.0
                for short, d in dists.items():
                    if d <= cutoff:
                        self.spawn_mates.add(short)

    def full_id_of(self, short_id):
        with self._lock:
            entry = self.roster.get(short_id)
            return entry[0] if entry else None

    def set_downed(self, downed):
        with self._lock:
            self.downed = downed

    def mark_down(self, short_id, pos=None):
        with self._lock:
            if pos is not None or short_id not in self.downed:
                self.downed[short_id] = pos

    def clear_down(self, short_id):
        with self._lock:
            self.downed.pop(short_id, None)

    def begin_rescue(self, full_id, now):
        with self._lock:
            if self.rescuing is not None:
                return False
            self.rescuing = full_id
            self.rescue_started = now
            return True

    def end_rescue(self, full_id=None):
        with self._lock:
            if full_id is not None and self.rescuing != full_id:
                return None
            done = self.rescuing
            self.rescuing = None
            self.rescue_started = 0.0
            return done

    def snapshot(self):
        with self._lock:
            return Snapshot(
                my_id=self.my_id, my_short=self.my_short, my_pos=self.my_pos,
                target_short=self.target_short, target_pos=self.target_pos,
                target_vel=self.target_vel, target_seen_at=self.target_seen_at,
                target_yrot=self.target_yrot, target_aim_y=self.target_aim_y,
                target_aim_xz=self.target_aim_xz,
                target_state=self.target_state, target_pose=self.target_pose,
                server_tick=self.server_tick, tick_local=self.tick_local,
                tick_rate=self.tick_rate, zone_center=self.zone_center,
                zone_radius=self.zone_radius, server_pos=self.server_pos,
                blocked_ticks=self.blocked_ticks, phase=self.phase,
                phase_set_at=self.phase_set_at, position_seen_at=self.position_seen_at,
                round_no=self.round_no, alive=self.alive,
                downed=dict(self.downed), rescuing=self.rescuing,
                rescue_started=self.rescue_started,
                joined_at=self.joined_at,
                plane_phase=self.plane_phase, plane_pos=self.plane_pos,
                plane_started=self.plane_started, jumped_at=self.jumped_at)

    def set_alive(self, alive):
        with self._lock:
            changed = alive != self.alive
            self.alive = alive
            return changed

    def set_phase(self, phase, round_no):
        with self._lock:
            changed = phase != self.phase
            self.phase = phase
            if changed:
                self.phase_set_at = time.time()
            if round_no is not None:
                self.round_no = round_no
            if changed and phase == PHASE_PREPARE:
                self.spawn_time = time.time()
                if self.server_pos is not None:
                    self.spawn_pos = self.server_pos
            return changed, self.round_no

    def set_zone(self, center, radius):
        with self._lock:
            self.zone_center = center
            self.zone_radius = radius

    def set_identity(self, full_id):
        with self._lock:
            self.my_id = full_id
            self.my_short = full_id & 0xFF
            if self.joined_at is None:
                self.joined_at = time.time()

    def set_echo_identity(self, full_id):
        with self._lock:
            self.echo_id = full_id
            if self.my_id is None:
                self.my_id = full_id
                self.my_short = full_id & 0xFF
                if self.joined_at is None:
                    self.joined_at = time.time()

    def add_player(self, full_id, name):
        with self._lock:
            self.roster[full_id & 0xFF] = (full_id, name)

    def name_of(self, short_id):
        with self._lock:
            return self.roster.get(short_id, (0, "?"))[1]

    def set_my_pos(self, pos):
        with self._lock:
            # ALWAYS cast to int — float positions break varint encoding
            self.my_pos = (int(pos[0]), int(pos[1]), int(pos[2]))

    def seed_my_pos(self, pos):
        with self._lock:
            pos = (int(pos[0]), int(pos[1]), int(pos[2]))
            self.server_pos = pos
            self.position_seen_at = time.time()
            if self.my_pos is None:
                self.my_pos = pos
                self.spawn_pos = pos
                self.spawn_time = time.time()
                self.blocked_ticks = 0
                return
            dx = pos[0] - self.my_pos[0]
            dz = pos[2] - self.my_pos[2]
            gap = math.sqrt(dx * dx + dz * dz)
            br_pacing = getattr(config, "Br_Pacing", False)
            if gap > RESYNC_DIST:
                if br_pacing and gap <= 25000.0:
                    # Normal BR-pacing mismatch (big per-send deltas vs a
                    # lagging echo): the gap is meaningless at this cadence, so
                    # keep our local position instead of snapping back.
                    self.blocked_ticks += 1
                else:
                    # A huge jump is the round-boundary respawn (CS teams
                    # re-teleport to their base each round); the new round
                    # always starts with everyone alive. Reviving here
                    # unblocks movement even if no GRI/knock packet ever
                    # reaches us.
                    self.my_pos = pos
                    self.spawn_pos = pos
                    self.spawn_time = time.time()
                    self.blocked_ticks = 0
                    self.alive = True
                    self.downed = {}
            elif gap > BLOCK_DIST:
                self.blocked_ticks += 1
                if self.blocked_ticks >= BLOCK_TICKS and not br_pacing:
                    self.my_pos = pos
            else:
                self.blocked_ticks = 0

    def set_target(self, short_id):
        with self._lock:
            if self.my_short is not None and short_id == self.my_short:
                return False
            if short_id != self.target_short:
                self.target_pos = None
            self.target_vel = (0.0, 0.0)
            self.target_seen_at = None
            self.target_short = short_id
            return True

    def update_target(self, info, now):
        with self._lock:
            prev_pos, prev_seen = self.target_pos, self.target_seen_at
            self.target_pos = info["pos"]
            self.target_seen_at = now
            if prev_pos is not None and prev_seen is not None:
                dt = now - prev_seen
                if 0.01 < dt < 2.0:
                    vx = (info["pos"][0] - prev_pos[0]) / dt
                    vz = (info["pos"][2] - prev_pos[2]) / dt
                    if abs(vx) < 30000 and abs(vz) < 30000:
                        self.target_vel = (vx, vz)
            self.target_yrot = info.get("yrot", self.target_yrot)
            self.target_aim_y = info.get("aim_y", self.target_aim_y)
            self.target_aim_xz = info.get("aim_xz", self.target_aim_xz)
            self.target_state = info.get("physx_state", self.target_state)
            self.target_pose = info.get("physx_pose", self.target_pose)

    def sync_clock(self, tick, now):
        with self._lock:
            if self.server_tick is not None and self.tick_local is not None:
                dt = now - self.tick_local
                dtick = tick - self.server_tick
                if dt > 0.5 and 0 < dtick < 10000:
                    self.tick_rate = self.tick_rate * 0.7 + (dtick / dt) * 0.3
            self.server_tick = tick
            self.tick_local = now

    # ── Plane phase setters ──
    def set_plane_phase(self, phase, now=None):
        with self._lock:
            old = self.plane_phase
            self.plane_phase = phase
            if phase == PLANE_PHASE_WAITING and self.plane_started is None:
                self.plane_started = now or time.time()
            elif phase == PLANE_PHASE_PLANE and old != PLANE_PHASE_PLANE:
                self.plane_started = now or time.time()
            elif phase == PLANE_PHASE_JUMP:
                self.jumped_at = now or time.time()
            return old != phase

    def set_plane_pos(self, pos):
        with self._lock:
            # ALWAYS cast to int — float positions break varint encoding
            pos = (int(pos[0]), int(pos[1]), int(pos[2]))
            self.plane_pos = pos
            self.my_pos = pos

    def is_on_ground(self):
        """True when bot is on ground (Y <= LAND_HEIGHT)."""
        with self._lock:
            if self.my_pos is None:
                return False
            return self.my_pos[1] <= getattr(config, "LAND_HEIGHT", 500.0)

    def is_plane_phase_done(self):
        """True when plane phase is complete (landed)."""
        with self._lock:
            return self.plane_phase == PLANE_PHASE_LANDED


class MovementPlanner(object):
    """Decides where to be next. Pure: no I/O, no shared state, no clock."""

    def __init__(self, step=STEP_PER_TICK, max_step=STEP_PER_TICK * 1.5,
                 stick_dist=150.0, far_dist=8000.0, lead=0.2,
                 climb_rate=0.35, coast_limit=3.0, auto_zone=True,
                 fixed_step=None, turn_degrees=0.0, move_in_prepare=True,
                 orbit_fraction=0.55, orbit_speed=6.0, dodge=500.0,
                 roam_radius=6000.0, roam_min_leg=1500.0, rescue_enabled=True,
                 enemy_circle_radius=350.0, orbit_start_dist=500.0,
                 enemy_orbit_speed=3.0):
        self.step = float(step)
        self.max_step = float(max_step)
        self.stick_dist = float(stick_dist)
        self.far_dist = float(far_dist)
        self.lead = float(lead)
        self.climb_rate = float(climb_rate)
        self.coast_limit = float(coast_limit)
        self.auto_zone = bool(auto_zone)
        self.fixed_step = fixed_step
        self.turn_degrees = float(turn_degrees)
        self.move_in_prepare = bool(move_in_prepare)
        self.orbit_fraction = float(orbit_fraction)
        self.orbit_speed = float(orbit_speed)
        self._orbit_angle = 0.0
        self._yaw = 0.0
        self._slide_sign = 1.0
        self._slide_until = 0.0
        self._retreat_until = 0.0
        self._retreat_tries = 0
        # skilluse.py orbit state: ORBIT_ANGLE advanced by ORBIT_SPEED
        # rad/s while the enemy is inside ORBIT_START_DIST.
        self._enemy_orbit_angle = random.uniform(0.0, 2.0 * math.pi)
        self.enemy_circle_radius = float(enemy_circle_radius)
        self.orbit_start_dist = float(orbit_start_dist)
        self.enemy_orbit_speed = float(enemy_orbit_speed)
        self.dodge = float(dodge)
        self._dodge_tries = 1
        # css3-style roam (AUTO_MOVE_RADIUS / AUTO_MOVE_MIN_LEG). CS-rank has no
        # safezone and often no visible enemy, so without a wander target the
        # planner returns "standing" and the bot only turns in place - the live
        # "camera/player direction changes but it never walks" symptom.
        self.roam_radius = float(roam_radius)
        self.roam_min_leg = float(roam_min_leg)
        # Rescue-walk toggle. The CS-rank path never sends revive packets, so
        # walking to a downed teammate just parks the bot on the corpse in the
        # open. Default keeps the old behaviour for callers that pass nothing;
        # MatchSession flips it off per config.Rescue_Downed.
        self.rescue_enabled = bool(rescue_enabled)
        self._roam_anchor = None
        self._roam_target = None
        self._roam_rng = random.Random()

    def _roam_point(self, snap, now):
        """Pick/keep a wander target around the spawn anchor so the bot walks
        when there is no enemy to chase and no zone to hold (CS-rank). Mirrors
        css3's auto_move_loop: a random point within roam_radius of the anchor,
        at least roam_min_leg away, re-picked once we arrive."""
        my = snap.my_pos
        if self._roam_anchor is None:
            self._roam_anchor = (my[0], my[1], my[2])
        elif math.hypot(my[0] - self._roam_anchor[0],
                        my[2] - self._roam_anchor[2]) > self.roam_radius:
            # Round-boundary respawn teleported us across the map: re-anchor
            # the roam yard to where we actually are. Otherwise a bot with no
            # visible enemy walks ~the whole map back to the old spawn.
            self._roam_anchor = (my[0], my[1], my[2])
            self._roam_target = None
        if self._roam_target is None:
            reached = True
        else:
            rdx = self._roam_target[0] - my[0]
            rdz = self._roam_target[2] - my[2]
            reached = math.sqrt(rdx * rdx + rdz * rdz) <= self.stick_dist
        if reached:
            ax, _ay, az = self._roam_anchor
            cand = None
            for _ in range(10):
                ang = self._roam_rng.uniform(-math.pi, math.pi)
                dist = self._roam_rng.uniform(0.0, self.roam_radius)
                cx = ax + math.sin(ang) * dist
                cz = az + math.cos(ang) * dist
                if math.hypot(cx - my[0], cz - my[2]) >= self.roam_min_leg:
                    cand = (int(cx), int(my[1]), int(cz))
                    break
            if cand is None:
                cand = (int(ax + self.roam_min_leg), int(my[1]), int(az))
            self._roam_target = cand
        return self._roam_target

    def next_yaw(self):
        if self.turn_degrees:
            self._yaw = (self._yaw + self.turn_degrees) % 360.0
        return self._yaw

    def orbit_point(self, snap, now):
        if snap.zone_center is None or snap.zone_radius <= 0:
            return None
        cx, cz = snap.zone_center[0], snap.zone_center[-1]
        r = snap.zone_radius * self.orbit_fraction
        if r <= 1:
            return None
        stride = float(self.fixed_step) if self.fixed_step else self.step
        max_deg = math.degrees(stride / r) * 0.85
        self._orbit_angle = (self._orbit_angle
                             + min(self.orbit_speed, max_deg)) % 360.0
        rad = math.radians(self._orbit_angle)
        y = snap.my_pos[1] if snap.my_pos else 0
        return (cx + r * math.cos(rad), y, cz + r * math.sin(rad))

    def aim_point(self, snap, now):
        target = None
        if snap.target_pos is not None:
            if snap.target_seen_at is None:
                target = snap.target_pos
            else:
                gap = now - snap.target_seen_at
                if gap <= 0.05 or gap > self.coast_limit:
                    target = snap.target_pos
                else:
                    vx, vz = snap.target_vel
                    target = (snap.target_pos[0] + vx * gap,
                              snap.target_pos[1],
                              snap.target_pos[2] + vz * gap)
        if getattr(self, "rescue_enabled", True):
            rescue = self.rescue_point(snap)
            if rescue is not None:
                return rescue
        zone = self.zone_point(snap)
        if target is None:
            if zone is not None:
                return zone
            # CS-rank: no safezone and no enemy in view -> wander, so the bot
            # actually walks instead of returning "standing" and only turning.
            return self._roam_point(snap, now)
        # A live enemy chase always wins. Before this, a target that dropped
        # outside the zone circle made the bot abandon the hunt and walk back
        # to the zone instead - strolling into the area the enemy holds and
        # getting eliminated there. The zone is only consulted with no target.
        return target

    def rescue_point(self, snap):
        if snap.rescuing is not None:
            return snap.my_pos
        if not snap.downed or snap.my_pos is None:
            return None
        best = None
        best_dist = None
        for pos in snap.downed.values():
            if pos is None:
                continue
            dx = pos[0] - snap.my_pos[0]
            dz = pos[2] - snap.my_pos[2]
            dist = math.sqrt(dx * dx + dz * dz)
            if best_dist is None or dist < best_dist:
                best = pos
                best_dist = dist
        return best

    def zone_point(self, snap):
        if not self.auto_zone or snap.zone_center is None or snap.zone_radius <= 0:
            return None
        cx, cz = snap.zone_center[0], snap.zone_center[-1]
        y = snap.my_pos[1] if snap.my_pos else 0
        ring = snap.zone_radius * self.orbit_fraction
        if snap.my_pos is not None:
            dx = snap.my_pos[0] - cx
            dz = snap.my_pos[2] - cz
            here = math.sqrt(dx * dx + dz * dz)
            if here <= ring * 1.15:
                if here > 1:
                    self._orbit_angle = math.degrees(math.atan2(dz, dx))
                orbit = self.orbit_point(snap, 0)
                if orbit is not None:
                    return orbit
        return (cx, y, cz)

    def outside_zone(self, snap, point):
        if snap.zone_center is None or snap.zone_radius <= 0:
            return False
        cx, cz = snap.zone_center[0], snap.zone_center[-1]
        dx = point[0] - cx
        dz = point[2] - cz
        return math.sqrt(dx * dx + dz * dz) > snap.zone_radius * ZONE_DANGER_FRACTION

    def plan(self, snap, now, dt=None):
        if snap.my_pos is None or snap.my_id is None:
            return None
        my = snap.my_pos
        stale_round_end = False
        if snap.phase == PHASE_ROUND_END:
            # A stale ROUND_END with no follow-up GRI would freeze the bot
            # forever. If we've been at round end too long (the new round is
            # already live and its teleport already happened), fall through and
            # keep planning instead of standing still.
            entered = getattr(snap, "phase_set_at", 0.0) or 0.0
            if entered and (now - entered) > 8.0:
                stale_round_end = True
            else:
                return my, 0.0, False
        if snap.phase is not None and not stale_round_end:
            moving_phases = (PHASE_FIGHT,)
            if self.move_in_prepare:
                moving_phases = (PHASE_FIGHT, PHASE_PREPARE, 2, 9)
            if snap.phase not in moving_phases:
                return my, 0.0, False

        aim = self.aim_point(snap, now)
        if aim is None:
            return my, 0.0, False

        dx = aim[0] - my[0]
        dz = aim[2] - my[2]
        dist = math.sqrt(dx * dx + dz * dz)

        ty = aim[1] if len(aim) > 2 else my[1]
        new_y = int(my[1] + (ty - my[1]) * self.climb_rate)

        if dist > self.far_dist:
            vx, vz = snap.target_vel
            dx += vx * self.lead
            dz += vz * self.lead
            dist = math.sqrt(dx * dx + dz * dz)

        # skilluse.py ORBIT, verbatim semantics: while the enemy is inside
        # ORBIT_START_DIST (500), advance ORBIT_ANGLE by ORBIT_SPEED (3.0
        # rad/s) and walk toward the orbit point (radius 350 around the
        # enemy) instead of into the enemy. Runs BEFORE the stick_dist
        # stand-still return so point-blank bots orbit instead of freezing.
        if getattr(config, "Circle_Enemy", False) and snap.target_pos is not None \
                and dist <= self.orbit_start_dist:
            stride = float(self.fixed_step) if self.fixed_step else self.step
            max_step = stride * 1.5
            dt_orb = dt if (dt and dt > 0.0) else (1.0 / SEND_HZ)
            self._enemy_orbit_angle = (self._enemy_orbit_angle
                                       + self.enemy_orbit_speed * dt_orb) % (2.0 * math.pi)
            ox = snap.target_pos[0] + self.enemy_circle_radius * math.cos(self._enemy_orbit_angle)
            oz = snap.target_pos[2] + self.enemy_circle_radius * math.sin(self._enemy_orbit_angle)
            odx = ox - my[0]
            odz = oz - my[2]
            odist = math.hypot(odx, odz)
            if odist > 1.0:
                mv = min(max_step, odist)
                nx = my[0] + odx / odist * mv
                nz = my[2] + odz / odist * mv
                self._yaw = math.degrees(math.atan2(odz, odx)) % 360.0
                return (int(nx), new_y, int(nz)), dist, True
            return (int(my[0]), new_y, int(my[2])), dist, False

        if dist <= self.stick_dist or dist < 1e-6:
            return (my[0], new_y, my[2]), dist, False

        if not getattr(config, "Passthrough_Obstacles", False) and \
                snap.blocked_ticks >= BLOCK_TICKS:
            ux, uz = dx / dist, dz / dist
            step_now = float(self.fixed_step) if self.fixed_step else self.step
            # Unstick (v2): the sidestep below fails head-on against a long
            # wall. A pure straight-back retreat only shuttled the bot
            # forward/backward at the wall forever - it never rounded the
            # edge. Instead back off ALONG THE WALL for ~2.5 s: a committed
            # diagonal toward the chosen side (sign held for the whole window,
            # escalating to purely sideways), sliding the bot around the
            # corner into open space the server accepts.
            if snap.blocked_ticks >= BLOCK_TICKS * 2:
                if now >= self._retreat_until:
                    self._retreat_until = now + 2.5
                    self._retreat_tries = min(self._retreat_tries + 1, 3)
                px, pz = -uz * self._slide_sign, ux * self._slide_sign
                if snap.zone_center is not None and self.outside_zone(
                        snap, (my[0] + px * step_now, new_y, my[2] + pz * step_now)):
                    px, pz = -px, -pz
                    self._slide_sign = -self._slide_sign
                t = self._retreat_tries
                back_w = max(0.15, 0.7 - 0.3 * t)     # round 1: mostly back, later: pure slide
                side_w = 1.0 - back_w * 0.4
                bx = -ux * back_w + px * side_w
                bz = -uz * back_w + pz * side_w
                blen = math.hypot(bx, bz) or 1.0
                det = (my[0] + bx / blen * step_now,
                       new_y,
                       my[2] + bz / blen * step_now)
                return (int(det[0]), new_y, int(det[2])), dist, True
            else:
                self._retreat_until = 0.0
                self._retreat_tries = 0
            if now > self._slide_until:
                self._slide_sign = -self._slide_sign
                self._slide_until = now + SLIDE_HOLD
                self._dodge_tries = min(self._dodge_tries + 1, 6)
            reach = self.dodge * self._dodge_tries
            px, pz = -uz * self._slide_sign, ux * self._slide_sign
            side = (my[0] + px * reach, new_y, my[2] + pz * reach)
            if snap.zone_center is not None and self.outside_zone(snap, side):
                px, pz = -px, -pz
                self._slide_sign = -self._slide_sign
                side = (my[0] + px * reach, new_y, my[2] + pz * reach)
            return (int(side[0]), new_y, int(side[2])), dist, True
        self._dodge_tries = 1

        step = float(self.fixed_step) if self.fixed_step else (
            self.max_step if dist > self.far_dist else self.step)
        if dt is not None and dt > 0.0 and getattr(config, "Br_Pacing", False):
            # BR build semantics: travel the whole elapsed interval at run
            # speed with the captured speed-scale jitter (0.65-0.75).
            step = WALK_SPEED * dt * random.uniform(SPEED_JITTER[0], SPEED_JITTER[1])
        move = step if dist > step else dist
        # Smooth yaw tracking toward current heading (NHX turn-per-tick style)
        target_yaw = math.degrees(math.atan2(dx, dz)) % 360.0
        diff = ((target_yaw - self._yaw + 540.0) % 360.0) - 180.0
        turn_cap = 25.0
        if abs(diff) > turn_cap:
            self._yaw = (self._yaw + math.copysign(turn_cap, diff)) % 360.0
        else:
            self._yaw = target_yaw
        nx = my[0] + dx / dist * move
        nz = my[2] + dz / dist * move
        return (int(nx), new_y, int(nz)), dist, True

    def server_time(self, snap, now):
        if snap.server_tick is None:
            if snap.joined_at is None:
                return 0
            return int((now - snap.joined_at) * 1000.0) & 0xFFFFFFFF
        elapsed = now - snap.tick_local
        ticks = snap.server_tick + elapsed * snap.tick_rate
        return int(ticks * 1000.0 / snap.tick_rate) & 0xFFFFFFFF


class PacketRouter(object):
    """Dispatch table: command id -> handler."""

    def __init__(self, session):
        self.session = session
        self.handlers = {
            CMD_PLAYER_JOIN: session.on_player_join,
            CMD_MATCH_END: session.on_match_end,
            CMD_DEAD: session.on_down,
            CMD_KNOCK_DOWN: session.on_down,
            CMD_KNOCK_REVIVE: session.on_revive_done,
            CMD_START_RESCUE: session.on_rescue_started,
            CMD_STOP_RESCUE: session.on_rescue_stopped,
            CMD_PENDING_REVIVE: session.on_down,
            CMD_REVIVE: session.on_revive,
            CMD_GRI_SYNC: session.on_gri,
            CMD_SERVER_TIME: session.on_server_time,
            CMD_MY_STATE: session.on_my_state,
            CMD_OTHER_STATES: session.on_other_states,
            CMD_QUICK_CHAT: session.on_quick_chat,
            CMD_SAFE_ZONE: session.on_safe_zone,
        }

    # cmd 250 = skill state, 538 = autoflight bomb create, 1090 = bombs. The
    # command id sits in the packet header, so it is readable even when the
    # body cannot be decrypted. The server also sends these for OTHER players'
    # skills, so seeing one is an observation, not proof that our cast landed.
    HOMER_TRAFFIC_CMDS = (250, 538, 1090)

    def dispatch(self, cmd, body, now):
        if cmd in self.HOMER_TRAFFIC_CMDS:
            try:
                self.session.note_homer_traffic(cmd, now)
            except Exception:
                pass
        handler = self.handlers.get(cmd)
        if handler is None:
            if self.session.state.snapshot().my_id is None:
                self.session.say("    <- %s (%d) %s"
                                 % (ff_udp.cmd_name(cmd) or "unknown", cmd,
                                    body.hex()[:80] if body else "<empty>"))
            return
        if body is None:
            return
        try:
            handler(body, now)
        except Exception as exc:
            self.session.log_error("handler for cmd %d: %r" % (cmd, exc))


class MatchSession(object):
    """Owns the socket and runs the match."""

    def __init__(self, ip, port, account_id, secret, udp_jwt, udp_mask,
                 suffix="0", verbose=True, api_token=None, match_id=0):
        self.addr = (ip, int(port))
        self.account_id = int(account_id)
        self.secret = secret
        self.key = bytes.fromhex(secret)
        if len(self.key) != 16:
            raise ValueError("MatchSession requires a 16-byte live match UDP key")
        self.order = ff_udp.parse_udp_mask(udp_mask)
        self.jwt = udp_jwt
        self.match_id = int(match_id or 0)
        self.api_token = api_token
        self.suffix = suffix
        self.verbose = verbose

        self.state = MatchState()
        self.planner = MovementPlanner(
            rescue_enabled=bool(getattr(config, "Rescue_Downed", False)),
            auto_zone=config.AutoSafeZone,
            fixed_step=getattr(config, "Boot_movement_amount", None),
            turn_degrees=getattr(config, "Boot_turn_degrees", 0.0),
            move_in_prepare=getattr(config, "Boot_move_in_prepare", True),
            orbit_fraction=getattr(config, "Boot_orbit_fraction", 0.55),
            orbit_speed=getattr(config, "Boot_orbit_speed", 6.0),
            enemy_circle_radius=getattr(config, "Circle_Radius", 350.0),
            orbit_start_dist=getattr(config, "Orbit_Start_Dist", 500.0),
            enemy_orbit_speed=getattr(config, "Orbit_Speed", 3.0),
            dodge=getattr(config, "Boot_dodge_amount", 500.0))
        self.router = PacketRouter(self)
        self.sock = None
        self._stop = threading.Event()
        self._threads = []
        self.errors = 0
        self.match_over = False
        self._stopped = False
        self.packets_in = 0
        self.decoded_in = 0
        self._last_rescue_send = 0.0
        self._next_skill = 0.0          # time to fire next USE_ACTIVE_SKILL
        self._homer_cast_at = None      # when cmd 248 last went out
        self._homer_cast_mode = None
        self._homer_seen_cmds = set()
        self._skill_interval = float(getattr(config, "Homer_Interval_Seconds", homer_config.CAST_INTERVAL_SECONDS))
        self.c2s_order_id = 2
        self.ack_next = None
        self.ack_pending = False
        self._send_lock = threading.Lock()

    def say(self, msg):
        if self.verbose:
            print(msg)

    def log_error(self, msg):
        self.errors += 1
        if self.verbose and self.errors <= 20:
            print("[warn] %s" % msg)

    # ═══════════════════════════════════════════════════════════════════
    # PLANE PHASE HANDLER
    # ═══════════════════════════════════════════════════════════════════
    #
    # Returns True if movement should be BLOCKED (still in waiting/plane/
    # jump/parachute phase). Returns False when bot is on ground and normal
    # movement should start.

    def _plane_phase_handler(self, snap, now):
        """Handle plane phase. Returns True if movement should be BLOCKED."""
        if not getattr(config, "Use_Plane_Phase", True):
            return False

        phase = snap.plane_phase

        # ── Not started ──
        if phase == PLANE_PHASE_NONE:
            self.state.set_plane_phase(PLANE_PHASE_WAITING, now)
            self.say("plane: waiting lobby started (%.0fs)"
                     % getattr(config, "WAIT_LOBBY_TIME", 30.0))
            return True

        # ── Waiting lobby ──
        if phase == PLANE_PHASE_WAITING:
            elapsed = now - (snap.plane_started or now)
            wait_time = getattr(config, "WAIT_LOBBY_TIME", 30.0)
            if elapsed < wait_time:
                return True
            self.state.set_plane_phase(PLANE_PHASE_PLANE, now)
            self.say("plane: plane phase started (%.0fs)"
                     % getattr(config, "PLANE_DURATION", 30.0))
            return True

        # ── Plane flight ──
        if phase == PLANE_PHASE_PLANE:
            elapsed = now - (snap.plane_started or now)
            plane_duration = getattr(config, "PLANE_DURATION", 30.0)
            start_height = getattr(config, "PLANE_START_HEIGHT", 36000.0)
            jump_height = getattr(config, "PLANE_JUMP_HEIGHT", 28000.0)
            plane_speed = getattr(config, "PLANE_SPEED", 8000.0)
            target_x, target_z = getattr(config, "LANDING_TARGET", (0.0, 0.0))

            # Use zone center if available, else config default
            if snap.zone_center:
                target_x, target_z = snap.zone_center[0], snap.zone_center[-1]

            # Plane moves along X axis toward landing target
            plane_x = target_x - plane_speed * (plane_duration - elapsed)
            plane_z = target_z

            # Height descends from start to jump height
            progress = min(elapsed / plane_duration, 1.0)
            plane_y = start_height - (start_height - jump_height) * progress

            self.state.set_plane_pos((int(plane_x), int(plane_y), int(plane_z)))

            # Jump when we reach jump height
            if plane_y <= jump_height:
                self.state.set_plane_phase(PLANE_PHASE_JUMP, now)
                self.say("plane: JUMP at height %.0f" % plane_y)

            return True

        # ── Jump (free fall) ──
        if phase == PLANE_PHASE_JUMP:
            elapsed = now - (snap.jumped_at or now)
            if elapsed > 1.5:
                self.state.set_plane_phase(PLANE_PHASE_PARACHUTE, now)
                self.say("plane: parachute opening")
            return True

        # ── Parachute (glide to landing) ──
        if phase == PLANE_PHASE_PARACHUTE:
            plane_x, plane_y, plane_z = snap.plane_pos or (0, 0, 0)
            target_x, target_z = getattr(config, "LANDING_TARGET", (0.0, 0.0))
            if snap.zone_center:
                target_x, target_z = snap.zone_center[0], snap.zone_center[-1]
            descent = getattr(config, "PARACHUTE_DESCENT", 2000.0)
            steer = getattr(config, "PARACHUTE_STEER", 3000.0)
            land_height = getattr(config, "LAND_HEIGHT", 500.0)

            # Steer toward landing target
            dx = target_x - plane_x
            dz = target_z - plane_z
            dist = math.sqrt(dx * dx + dz * dz)

            if dist > 100:
                steer_amount = min(steer * 0.1, dist)
                new_x = plane_x + dx / dist * steer_amount
                new_z = plane_z + dz / dist * steer_amount
            else:
                new_x, new_z = target_x, target_z

            # Descend
            new_y = plane_y - descent * 0.1

            self.state.set_plane_pos((int(new_x), int(new_y), int(new_z)))

            # Land when we reach land height
            if new_y <= land_height:
                self.state.set_plane_pos((int(new_x), int(land_height), int(new_z)))
                self.state.set_plane_phase(PLANE_PHASE_LANDED, now)
                self.say("plane: *** LANDED *** at (%d, %d)"
                         % (int(new_x), int(new_z)))
                return False  # movement allowed!

            return True

        # ── Landed — normal movement ──
        if phase == PLANE_PHASE_LANDED:
            return False

        return False  # fallback — allow movement

    # -- packet handlers -------------------------------------------------

    def on_player_join(self, body, now):
        info = ff_udp.parse_player_join(body)
        if info is None:
            return
        uid, full_id, name = info
        self.state.add_player(full_id, name)
        self.say("join: short=%-3d id=0x%08X %s" % (full_id & 0xFF, full_id, name))
        if uid == self.account_id:
            self.state.set_identity(full_id)
            self.say(">>> that is us: 0x%08X (short %d)" % (full_id, full_id & 0xFF))

    def on_match_end(self, body, now):
        if self.match_over:
            return
        self.match_over = True
        rank = body[1] if len(body) > 1 else 0
        if not config.AutoXp:
            self.say("match end (rank ~%d) - AutoXp off, not claiming" % rank)
            return
        self.say("match end (rank ~%d) - claiming result in %.1fs"
                 % (rank, MATCH_RESULT_DELAY))
        threading.Timer(MATCH_RESULT_DELAY, self._claim_result).start()

    def _claim_result(self):
        try:
            self.say("requesting match result")
            self.send(CMD_SHOW_MATCH_RESULT, b"",
                      send_option=ff_udp.SENDOPTION_RELIABLE)
        except Exception as exc:
            self.log_error("claim result: %r" % exc)
        if match_api is not None and self.api_token:
            try:
                match_api.claim_match_rewards(self.api_token,
                                              verbose=self.verbose)
            except Exception as exc:
                self.log_error("lobby calls: %r" % exc)

        def finish():
            self.say("match complete - leaving")
            self._stop.set()
        threading.Timer(POST_RESULT_LINGER, finish).start()

    def on_down(self, body, now):
        if not body:
            return
        pid, _ = ff_udp._rd_varint(body, 0)
        snap = self.state.snapshot()
        echo_id = getattr(self.state, "echo_id", None)
        if (snap.my_id is not None and pid == snap.my_id) or (
                echo_id is not None and pid == echo_id):
            if self.state.set_alive(False):
                self.say("we are down - holding position updates")
            return
        short = pid & 0xFF
        if short in self.state.teammates():
            self.state.mark_down(short)
            self.say("teammate 0x%08X is down" % pid)

    def on_revive(self, body, now):
        if not body:
            return
        pid, _ = ff_udp._rd_varint(body, 0)
        snap = self.state.snapshot()
        echo_id = getattr(self.state, "echo_id", None)
        if (snap.my_id is not None and pid == snap.my_id) or (
                echo_id is not None and pid == echo_id):
            if self.state.set_alive(True):
                self.say("revived - resuming")

    def on_rescue_started(self, body, now):
        if not body:
            return
        success = body[0] != 0
        try:
            player_id, pos = ff_udp._rd_varint(body, 1)
            target_id, pos = ff_udp._rd_varint(body, pos)
            start_time, pos = ff_udp._rd_varint(body, pos)
            stop_time, pos = ff_udp._rd_varint(body, pos)
        except Exception:
            return
        if success:
            self.say("reviving 0x%08X - server holds it for %d ticks"
                     % (target_id, stop_time - start_time))
            return
        reason = body[pos] if pos < len(body) else 0
        if self.state.end_rescue(target_id) is not None:
            self.say("revive of 0x%08X refused (reason %d)"
                     % (target_id, reason))

    def on_rescue_stopped(self, body, now):
        if not body:
            return
        try:
            player_id, pos = ff_udp._rd_varint(body, 0)
            target_id, pos = ff_udp._rd_varint(body, pos)
        except Exception:
            return
        self.state.end_rescue(target_id)

    def on_revive_done(self, body, now):
        if not body:
            return
        try:
            target_id, pos = ff_udp._rd_varint(body, 0)
        except Exception:
            return
        if self.state.end_rescue(target_id) is not None:
            self.say("revived 0x%08X" % target_id)

    def on_gri(self, body, now):
        parsed = ff_udp.get_match_phase(body)
        if parsed is None:
            return
        phase, round_no, start, end = parsed
        changed, current_round = self.state.set_phase(phase, round_no)
        if changed:
            if phase in (PHASE_PREPARE, PHASE_FIGHT) and hasattr(self, "_skill_ready"):
                self._skill_ready = 0.0
            # CS Rank death only lasts the round: players respawn when the
            # next round's PREPARE/FIGHT phase opens. Without this reset the
            # alive flag stayed False forever for every bot knocked in an
            # earlier round and the bot never sent movement again.
            if phase in (PHASE_PREPARE, PHASE_FIGHT):
                try:
                    self.state.set_downed({})
                except Exception:
                    pass
                self.state.set_alive(True)
            self.say("round %s: %s (%d -> %d)"
                     % (current_round if current_round is not None else 1,
                        PHASE_NAMES.get(phase, "phase%d" % phase), start, end))

    def on_server_time(self, body, now):
        parsed = ff_udp.decode_server_time(body)
        if parsed is None:
            return
        tick = parsed[0] if isinstance(parsed, tuple) else parsed
        self.state.sync_clock(tick, now)
        self.send(CMD_SERVER_TIME, ff_udp.build_server_time_ack(tick), flags=0)

    def on_my_state(self, body, now):
        if len(body) < 4:
            return
        _mt, p = ff_udp._rd_varint(body, 0)
        _count, p = ff_udp._rd_varint(body, p)
        p += 1
        x, p = ff_udp._rd_varint(body, p)
        y, p = ff_udp._rd_varint(body, p)
        z, p = ff_udp._rd_varint(body, p)
        # Only update from server if we are NOT in plane phase
        # (plane phase position is authoritative from our own plane handler)
        snap = self.state.snapshot()
        if snap.plane_phase in (PLANE_PHASE_NONE, PLANE_PHASE_LANDED):
            self.state.seed_my_pos((ff_udp._zag(x), ff_udp._zag(y), ff_udp._zag(z)))

    def on_other_states(self, body, now):
        players = ff_udp.decode_players_v2(body)
        snap = self.state.snapshot()
        mates = self.state.teammates()
        for short, info in players.items():
            if short not in mates:
                continue
            if info.get("physx_pose") == POSE_KNOCKDOWN:
                self.state.mark_down(short, info["pos"])
            elif short in snap.downed:
                self.state.clear_down(short)
        if snap.target_short is None:
            return
        info = players.get(snap.target_short)
        if info is not None:
            self.state.update_target(info, now)

    def on_quick_chat(self, body, now):
        if not config.Chat_CommandUdp:
            return
        parsed = ff_udp.decode_quick_chat(body)
        if parsed is None:
            return
        chat_id, short_id, raw, team = parsed
        if chat_id not in FOLLOW_TRIGGERS:
            return
        if self.state.set_target(short_id):
            self.say("'%s' from 0x%08X -> following %d (%s)"
                     % (CHAT_NAMES.get(chat_id, chat_id), raw, short_id,
                        self.state.name_of(short_id)))

    def on_safe_zone(self, body, now):
        zone = ff_udp.decode_safezone(body)
        if zone is None:
            return
        center = zone.get("inner_center") or zone.get("outer_center")
        radius = zone.get("inner_radius") or zone.get("outer_radius") or 0
        if not center or radius <= 0:
            return
        self.state.set_zone(center, radius * ZONE_RADIUS_SCALE)
        snap = self.state.snapshot()
        if snap.my_pos is not None:
            dx = snap.my_pos[0] - center[0]
            dz = snap.my_pos[2] - center[-1]
            dist = math.sqrt(dx * dx + dz * dz)
            self.say("zone: centre=%s radius=%d (we are %.0f away, %s)"
                     % (center, radius, dist,
                        "inside" if dist <= radius * ZONE_RADIUS_SCALE else "OUTSIDE"))
        else:
            self.say("zone: centre=%s radius=%d" % (center, radius))

    def note_homer_traffic(self, cmd, now):
        """Log server skill/bomb traffic that arrives right after our cast."""
        cast_at = getattr(self, "_homer_cast_at", None)
        if cast_at is None or not 0.0 <= now - cast_at <= 1.0:
            return
        if cmd in self._homer_seen_cmds:
            return
        self._homer_seen_cmds.add(cmd)
        self.say("[HOMER] server sent cmd %d %.2fs after our cast (mode=%s); "
                 "seen for other players too, so not proof by itself"
                 % (cmd, now - cast_at, self._homer_cast_mode))

    def use_skill(self, snap, now):
        """Cast Homer's active skill using the live CS slot identity.

        CS gameplay movement is keyed by (team << 24) | own_fields['slot'];
        cmd-101 can expose a different identity space. Use the same slot-based
        player id for the skill body, matching the CS movement sender.
        """
        if (not homer_config.USE_SKILL or not getattr(config, "Use_Skill", True)
                or self.match_over or self._stop.is_set()):
            return False
        if not snap.alive or snap.my_pos is None:
            return False
        if snap.joined_at is None or snap.phase == PHASE_ROUND_END:
            return False

        # The Anugl CS path's authoritative player identity is the slot from
        # the plaintext own-state echo (same ID space as cmd-2001 movement).
        own_fields = getattr(self, "own_fields", None)
        slot = own_fields.get("slot") if isinstance(own_fields, dict) else None
        # Own team comes from the same echo (capture: own id 0x2000008 = team 2,
        # slot 8). Falls back to team 1 only if the echo has no valid team.
        try:
            my_team = (int(own_fields.get("team") or 1)
                       if isinstance(own_fields, dict) else 1)
        except (TypeError, ValueError):
            my_team = 1
        if not 1 <= my_team <= 8:
            my_team = 1
        try:
            player_id = (((my_team << 24) | int(slot)) if slot is not None
                         else int(snap.my_id))
        except (TypeError, ValueError):
            return False
        if player_id <= 0:
            return False

        own_age = (None if snap.position_seen_at is None
                   else now - snap.position_seen_at)
        if (own_age is None or
                not 0.0 <= own_age <= homer_config.MAX_POSITION_AGE_SECONDS):
            return False

        # Homer aims at the nearest live enemy selected by _cs_feed_target.
        target_short = getattr(snap, "target_short", None)
        target_pos = getattr(snap, "target_pos", None)
        target_seen = getattr(snap, "target_seen_at", None)
        if target_short is None or target_pos is None or target_seen is None:
            return False
        target_age = now - target_seen
        if not 0.0 <= target_age <= 5.0:
            return False

        try:
            target_record = self.state.roster.get(int(target_short))
            target_id = int(target_record[0]) if target_record else 0
        except (TypeError, ValueError, IndexError):
            target_id = 0
        # Match the supplied skilluse.py fallback when cmd-101 roster data for
        # a visible enemy has not arrived yet: enemy full ID = team 1 + short id.
        if target_id <= 0:
            # Enemy is on the other team: team 2 when we are team 1, else team 1.
            enemy_team = 2 if my_team == 1 else 1
            try:
                target_id = (enemy_team << 24) | (int(target_short) & 0xFF)
            except (TypeError, ValueError):
                return False

        first_delay = float(getattr(
            config, "Homer_First_Delay",
            homer_config.FIRST_CAST_DELAY_SECONDS))
        if now - snap.joined_at < first_delay or now < self._next_skill:
            return False
        interval = float(self._skill_interval)
        if not math.isfinite(interval) or interval <= 0:
            interval = float(homer_config.CAST_INTERVAL_SECONDS)
        if not math.isfinite(interval) or interval <= 0:
            return False

        # Captured/reference cmd-248 body: player id, skill id, enemy aim XYZ,
        # three zero sint16s, enemy full PlayerID, CRC16 trailer.
        content = ff_udp.build_cs_homer_cast_body(
            player_id, int(SKILL_HOMER),
            *(int(round(v)) for v in target_pos),
            int(target_id))
        # decoded_csr_match.json (real client, CS-R match): cmd 248 goes out
        # ALONE as a RELIABLE frame (send option 2, msg_key 0x5d, flags 5 =
        # encrypted + piggybacked ack). cmds 1412/1414/250 are never sent by
        # the client (250 is server->client only), so no extra cmds here.
        # In that capture every in-match reliable packet (this one included)
        # fails the join-phase TEA key, i.e. it uses a secondary cipher.
        mode = str(getattr(config, "Homer_Cast_Mode",
                           homer_config.CAST_MODE)).strip().lower()
        if mode not in ("plain", "tea"):
            mode = "plain"
        # "plain" = flags 0 like the cmd-2001 movement the server accepts;
        # "tea"   = join-phase TEA key (see homer_config.CAST_MODE).
        cast_flags = 0 if mode == "plain" else ff_udp.FLAG_ENCRYPTED
        sent = self.send(
            CMD_USE_ACTIVE_SKILL, content,
            send_option=ff_udp.SENDOPTION_RELIABLE,
            flags=cast_flags)
        if sent:
            self._next_skill = now + interval
            self._homer_cast_at = now
            self._homer_cast_mode = mode
            self._homer_seen_cmds = set()
            self.say("[HOMER] cmd248 sent mode=%s skill=%s player=%s target=%s cooldown=%.1fs"
                     % (mode, SKILL_HOMER, player_id, target_id, interval))
        return sent

    # -- socket ----------------------------------------------------------

    def send(self, cmd, body, send_option=None, flags=None, ack_order=None,
             msg_key=None):
        if self.sock is None:
            return False
        if send_option is None:
            send_option = ff_udp.SENDOPTION_NONE
        if flags is None:
            flags = ff_udp.FLAG_ENCRYPTED
        try:
            with self._send_lock:
                oid = 0
                if ff_udp.is_reliable(cmd, send_option):
                    oid = self.c2s_order_id & 0xFFFF
                    self.c2s_order_id = (self.c2s_order_id + 1) & 0xFFFF
                if ack_order is None and self.ack_pending and self.ack_next is not None and cmd != ff_udp.CMD_ACK:
                    ack_order = self.ack_next
                    self.ack_pending = False
                # Keep order allocation, frame construction and send serialized.
                pkt = ff_udp.encode_packet(cmd, send_option, oid, flags,
                                           body, self.key, self.order,
                                           ack_order=ack_order, msg_key=msg_key)
                self.sock.sendto(pkt, self.addr)
                return True
        except Exception as exc:
            self.log_error("send cmd %d: %r" % (cmd, exc))
            return False

    # -- threads ---------------------------------------------------------

    def _receiver(self):
        while not self._stop.is_set():
            try:
                try:
                    data, _ = self.sock.recvfrom(4096)
                except socket.timeout:
                    continue
                now = time.time()
                self.packets_in += 1
                dec = ff_udp.decode_packet(data, self.key, self.order)
                if dec is None:
                    continue
                self.decoded_in += 1
                if dec["reliable"]:
                    req = (dec["OrderID"] + 1) & 0xFFFF
                    self.send(ff_udp.CMD_ACK, ff_udp.build_ack_body(req))
                self.router.dispatch(dec["Cmd"], dec["body"], now)
            except Exception as exc:
                self.log_error("receiver: %r" % exc)
                time.sleep(0.01)

    def _sender(self):
        next_tick = time.time()
        next_ping = time.time()
        while not self._stop.is_set():
            try:
                now = time.time()
                if now >= next_ping:
                    ff_udp.send_ping(self.sock, self.addr, self.key, self.order)
                    next_ping = now + ff_udp.PING_INTERVAL
                if now < next_tick:
                    time.sleep(min(0.02, next_tick - now))
                    continue
                next_tick += MOVE_INTERVAL
                if next_tick < now:
                    next_tick = now + MOVE_INTERVAL

                snap = self.state.snapshot()
                if not snap.alive:
                    continue

                # ═══════════════════════════════════════════════════════
                # PLANE PHASE CHECK — MOVEMENT BLOCKED
                # ═══════════════════════════════════════════════════════
                # If still in plane phase (waiting/plane/jump/parachute),
                # movement is COMPLETELY BLOCKED.
                # Position sync only — bot sends its CURRENT position.
                if self._plane_phase_handler(snap, now):
                    # Plane phase — send current position, no movement
                    if snap.my_pos and snap.my_id:
                        pos = (int(snap.my_pos[0]),
                               int(snap.my_pos[1]),
                               int(snap.my_pos[2]))
                        ff_udp.send_position(
                            self.sock, self.addr, self.key, self.order,
                            snap.my_id, pos, pos,   # same pos = no movement
                            self.planner.server_time(snap, now),
                            aim_yaw=0)
                    continue

                # ═══════════════════════════════════════════════════════
                # NORMAL MOVEMENT (on ground + fight phase)
                # ═══════════════════════════════════════════════════════
                self._tend_downed(snap, now)
                planned = self.planner.plan(snap, now)
                if planned is None:
                    continue
                new_pos, dist, moving = planned
                old_pos = snap.my_pos
                self.state.set_my_pos(new_pos)
                yaw = self.planner.next_yaw()
                ff_udp.send_position(
                    self.sock, self.addr, self.key, self.order,
                    snap.my_id, old_pos, new_pos,
                    self.planner.server_time(snap, now),
                    aim_yaw=yaw,
                    target_yrot=snap.target_yrot,
                    target_aim_y=snap.target_aim_y,
                    target_aim_xz=snap.target_aim_xz,
                    copy_state=snap.target_state,
                    copy_pose=snap.target_pose)

                # The same content sender is used by ActiveSession/CSGameplay.
                self.use_skill(self.state.snapshot(), now)
            except Exception as exc:
                self.log_error("sender: %r" % exc)
                time.sleep(MOVE_INTERVAL)

    # -- lifecycle -------------------------------------------------------

    def _tend_downed(self, snap, now):
        if snap.rescuing is not None:
            if now - snap.rescue_started > REVIVE_TIMEOUT:
                abandoned = self.state.end_rescue()
                if abandoned is not None:
                    self.say("revive of 0x%08X timed out" % abandoned)
            elif now - self._last_rescue_send >= REVIVE_RETRY:
                self._last_rescue_send = now
                self.send(CMD_START_RESCUE,
                          ff_udp.build_start_rescue_body(
                              snap.rescuing,
                              self.planner.server_time(snap, now)),
                          send_option=ff_udp.SENDOPTION_RELIABLE)
            return
        if not snap.downed or snap.my_pos is None:
            return
        short = self._nearest_downed(snap)
        if short is None:
            return
        full_id = self.state.full_id_of(short)
        if full_id is None or full_id == snap.my_id:
            return
        if not self.state.begin_rescue(full_id, now):
            return
        self._last_rescue_send = now
        self.send(CMD_START_RESCUE,
                  ff_udp.build_start_rescue_body(
                      full_id, self.planner.server_time(snap, now)),
                  send_option=ff_udp.SENDOPTION_RELIABLE)
        self.say("reviving 0x%08X (short %d)" % (full_id, short))

    def _nearest_downed(self, snap):
        best = None
        best_dist = REVIVE_RANGE
        for short, pos in snap.downed.items():
            if pos is None:
                if best is None:
                    best = short
                continue
            dx = pos[0] - snap.my_pos[0]
            dz = pos[2] - snap.my_pos[2]
            dist = math.sqrt(dx * dx + dz * dz)
            if dist <= best_dist:
                best = short
                best_dist = dist
        return best

    def run(self, game_mode=15, map_id=1, match_mode=1, sleep_ms=0,
            timeout=3.0):
        """Auth datagram (optional), handshake, join, then run until stopped."""
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(0.2)
        self.say("=== match session -> %s:%d ===" % self.addr)

        auth_token = self.api_token or self.jwt
        if getattr(config, "Use_Auth_Packet", False) and auth_token:
            pkt = ff_udp.send_auth_packet(
                self.sock, self.addr, auth_token, self.account_id)
            if pkt is not None:
                self.say("auth: sent raw AES datagram (%d bytes) cmd=0x%02x "
                         "region=0x%02x account=%d"
                         % (len(pkt),
                            getattr(config, "Auth_Cmd", 0x65),
                            getattr(config, "Auth_Region", 0x15),
                            self.account_id))
            else:
                self.say("auth: packet not sent (missing token or send failed)")

        if not self._handshake(timeout):
            self.say("handshake failed")
            return False

        for fn in (self._receiver, self._sender):
            th = threading.Thread(target=fn, daemon=True)
            th.start()
            self._threads.append(th)

        self._join(game_mode, map_id, match_mode, sleep_ms)
        self.say("running - press Ctrl+C to stop")
        threading.Timer(JOIN_TIMEOUT, self._check_joined).start()
        try:
            while not self._stop.is_set():
                time.sleep(0.5)
        except KeyboardInterrupt:
            self.say("stopping")
        finally:
            self.stop()
        return True

    def _check_joined(self):
        if self._stop.is_set():
            return
        snap = self.state.snapshot()
        if snap.my_id is not None:
            return
        self.say("no join after %.0fs - the match server did not accept us"
                 % JOIN_TIMEOUT)
        self.say("    packets in: %d, decoded: %d"
                 % (self.packets_in, self.decoded_in))
        if self.packets_in == 0:
            self.say("    nothing arrived at all - wrong address, or the "
                     "match was already gone")
        elif self.decoded_in == 0:
            self.say("    packets arrived but none decrypted - wrong secret "
                     "or mask")
        else:
            self.say("    traffic decodes but no Cmd 101 - the join token was "
                     "refused (expired, or the slot is taken)")
        self._stop.set()

    def _handshake(self, timeout):
        hello = ff_udp.build_hello_body(self.account_id, self.suffix)
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.send(ff_udp.CMD_HELLO, hello,
                      send_option=ff_udp.SENDOPTION_HELLO)
            try:
                data, _ = self.sock.recvfrom(4096)
            except socket.timeout:
                continue
            dec = ff_udp.decode_packet(data, self.key, self.order)
            if dec is not None and dec["Cmd"] == ff_udp.CMD_HELLO:
                req = (dec["OrderID"] + 1) & 0xFFFF
                self.send(ff_udp.CMD_ACK, ff_udp.build_ack_body(req))
                return True
        return False

    def _join(self, game_mode, map_id, match_mode, sleep_ms):
        part1, part2 = ff_udp.split_token(self.jwt)
        time.sleep(sleep_ms / 1000.0)
        pkt = ff_udp.encode_packet(447, ff_udp.SENDOPTION_RELIABLE, 0,
                                   ff_udp.FLAG_ENCRYPTED,
                                   ff_udp.build_join_prepare_body(part1),
                                   self.key, self.order)
        try:
            self.sock.sendto(pkt, self.addr)
        except Exception as exc:
            self.log_error("send 447: %r" % exc)
        time.sleep(sleep_ms / 1000.0)
        body = ff_udp.build_join_post_body(self.account_id, part2,
                                           game_mode=game_mode, map_id=map_id,
                                           match_mode=match_mode,
                                           match_id=self.match_id)
        pkt = ff_udp.encode_packet(448, ff_udp.SENDOPTION_RELIABLE, 1,
                                   ff_udp.FLAG_ENCRYPTED, body,
                                   self.key, self.order)
        try:
            self.sock.sendto(pkt, self.addr)
            self.say("    -> 448 join: match_id=%d mode=%d map=%d (%d bytes)"
                     % (self.match_id, game_mode, map_id, len(body)))
        except Exception as exc:
            self.log_error("send 448: %r" % exc)

    def stop(self):
        if self._stopped:
            return
        self._stopped = True
        self._stop.set()
        for th in self._threads:
            if th is not threading.current_thread():
                th.join(timeout=1.0)
        if self.sock is not None:
            try:
                self.sock.close()
            except Exception:
                pass
        self.say("stopped (%d warnings)" % self.errors)


def run_match(ip, port, account_id, secret, udp_jwt, udp_mask, suffix="0",
              game_mode=15, map_id=1, match_mode=1, sleep_ms=0, timeout=3.0,
              api_token=None, match_id=0, verbose=True):
    """Entry point matching the old handler_full signature."""
    session = MatchSession(ip, port, account_id, secret, udp_jwt, udp_mask,
                           suffix=suffix, api_token=api_token,
                           match_id=match_id, verbose=verbose)
    return session.run(game_mode=game_mode, map_id=map_id,
                       match_mode=match_mode, sleep_ms=sleep_ms,
                       timeout=timeout)