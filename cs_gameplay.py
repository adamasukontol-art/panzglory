"""CS-rank movement + Homer actions attached to the Anugl UDP lifecycle.

The Anugl CS-rank path owns the socket and the receive loop (`play_game_idle`),
so the `MatchSession._sender` thread is not running there. This module is the
movement driver for that path: every tick it reads the live match state, lets the
session's own capture-derived `MovementPlanner` choose the next position, uploads
it as a C2S player-state (Cmd 2001) through `ff_udp.send_position`, and fires the
Homer active skill on its own interval via `ActiveSession.use_skill`.

This replaces the earlier "controlled idle experiment" stub that sent nothing.
Framing/encryption stays in ff_udp so the join (447/448) and movement share one
encode path; the planner/send_position semantics are the ones already validated
against real WinDivert captures in ff_match/ff_udp.
"""
import ff_match
import ff_udp
import config


# Movement-controller profile adapted to this project's existing Cmd-2001 sender.
# Keep the controller's 8-way direction and sprint/pose state, but do not use its
# standalone packet builder: this project obtains entity identity from own_fields
# and encrypts/fragments through ff_udp.
import math


class _CSMovementController:
    RUN_SPEED = 5150
    SPRINT_SPEED = 5150
    POSE_STANDING = 0
    POSE_DASHING = 2

    def __init__(self):
        self.direction = 0
        self.speed_mode = "sprint"
        self.phase = "idle"

    def update(self, dx, dz):
        if abs(dx) < 1 and abs(dz) < 1:
            self.phase = "idle"
            return self.POSE_STANDING, 0.0
        # Eight-way direction from the new controller's Direction enum order.
        angle = math.atan2(dx, dz)
        self.direction = int(round((angle % (2.0 * math.pi)) / (math.pi / 4.0))) % 8
        self.speed_mode = "sprint"
        self.phase = "sprinting"
        return self.POSE_DASHING, self.SPRINT_SPEED


JOIN_HOLD_SECONDS = 0.0
MOVE_INTERVAL_SECONDS = (ff_match.MOVE_SEND_INTERVAL
                         if bool(getattr(config, "Br_Pacing", False))
                         else ff_match.MOVE_INTERVAL)
HOMER_SKILL_ID = 5506


class CSGameplay:
    def __init__(self, session, sock, remote):
        self.session, self.sock, self.remote = session, sock, remote
        self.next_move = 0.0
        self._last_step_at = None
        self.movement_count = self.skill_attempts = 0
        self._last_move_target = None
        self.movement_controller = _CSMovementController()
        # Homer's active skill id for the CS loadout (preset written at equip).
        try:
            self.session.skill_id = HOMER_SKILL_ID
        except Exception:
            pass
        # CS-rank (Clash Squad) spawn-to-zone behavior: when no enemy is
        # visible yet (they spawn far, cmd-2012 has nothing), the bot walks
        # toward the shrinking zone instead of idling/spinning - that is the
        # only safe direction and keeps it alive until contact. As soon as an
        # enemy IS visible, the locked chase always wins (see aim_point).
        try:
            self.session.planner.auto_zone = True
        except Exception:
            pass

    def tick(self, now):
        session = self.session
        state = getattr(session, "state", None)
        if state is None:
            return
        snap = state.snapshot()
        # Our in-match slot arrives in the plaintext S2C cmd-2001 own-state echo
        # and is captured onto the session by the Anugl receive loop. css3 gates
        # movement on exactly this (state.slot + state.server_pos), NOT on a
        # cmd-101 identity - the encrypted join never yields a usable id, which is
        # what stalled the old `snap.my_id is None` gate forever (no movement, no
        # Homer). The receive loop also derives my_id = (1 << 24) | slot from this
        # same echo so the planner's own gate is satisfied.
        own_fields = getattr(session, "own_fields", None)
        slot = own_fields.get("slot") if own_fields else None
        if slot is None or snap.my_pos is None:
            return
        # Dead/knocked: hold position and skills until we are back in the fight.
        if not snap.alive:
            return

        # MatchSession owns the homersource cooldown, enable and freshness
        # gates. Checking every movement tick does not send every tick.
        try:
            if session.use_skill(snap, now):
                self.skill_attempts += 1  # Local datagrams, not activations.
        except Exception as exc:
            session.log_error("use_skill: %r" % (exc,))

        # Movement can be switched off globally (config.Movement_Enabled = False);
        # the Homer skill above is cast either way.
        if not getattr(config, "Movement_Enabled", True):
            return

        # ── Movement (C2S 2001), existing configured cadence ──
        if now < self.next_move:
            return
        self.next_move = now + MOVE_INTERVAL_SECONDS

        dt = ((now - self._last_step_at)
              if self._last_step_at is not None
              else MOVE_INTERVAL_SECONDS)
        self._last_step_at = now
        planned = session.planner.plan(snap, now, dt=dt)
        if planned is None:
            return
        planned_pos, _dist, _moving = planned
        old_pos = snap.my_pos
        # Limit each position update to the controller's verified run/sprint
        # speed for the elapsed tick, instead of the old planner-only step.
        dx = float(planned_pos[0]) - float(old_pos[0])
        dz = float(planned_pos[2]) - float(old_pos[2])
        horizontal = math.hypot(dx, dz)
        pose, speed = self.movement_controller.update(dx, dz)
        max_step = speed * max(0.0, min(float(dt), 0.25))
        if horizontal > max_step > 0:
            scale = max_step / horizontal
            dx *= scale
            dz *= scale
        new_pos = (int(round(old_pos[0] + dx)),
                   int(round(planned_pos[1])),
                   int(round(old_pos[2] + dz)))
        try:
            state.set_my_pos(new_pos)
        except Exception:
            pass
        yaw = (math.degrees(math.atan2(dx, dz)) % 360.0
               if abs(dx) + abs(dz) >= 1 else session.planner.next_yaw())
        ack_order = None
        try:
            if getattr(session, "ack_pending", False) and getattr(session, "ack_next", None) is not None:
                ack_order = session.ack_next
                session.ack_pending = False
        except Exception:
            ack_order = None
        # Movement keeps the original team-1 entity id: that is what this
        # bot's cmd-2001 packets were accepted with. (Only the Homer cast
        # builds its id from the echo's team, see MatchSession.use_skill.)
        jump_every = int(getattr(config, "Anti_Afk_Jump_Every", 25) or 0)
        pose_override = pose
        if jump_every > 0 and (self.movement_count + 1) % jump_every == 0:
            # Keep the existing anti-AFK trigger without introducing the
            # unverified airborne PhysX state from the standalone sample.
            pose_override = 2
        try:
            ff_udp.send_cs_movement(
                self.sock, self.remote, session.key, session.order,
                slot, old_pos, new_pos,
                session.planner.server_time(snap, now),
                speed=(speed or self.movement_controller.RUN_SPEED),
                aim_yaw=yaw, pose=pose_override, physx_state=1,
                ack_order=ack_order)
            self.movement_count += 1
            # Live ground truth for movement (C2S cmd 2001). Throttled to every
            # Nth send, but always emitted when the chase target changes so the
            # log shows the bot acquiring/switching enemies. The offline pcap
            # confirms these 2001 bodies are plaintext and decode to real
            # positions; this log confirms the bot is actually emitting them.
            tgt = getattr(snap, "target_short", None)
            every = getattr(config, "Live_Move_Log_Every", 20) or 20
            if getattr(config, "Live_Action_Log", True) and (
                    tgt != self._last_move_target
                    or self.movement_count % every == 0):
                self._last_move_target = tgt
                print("[MOVE] cmd2001 #%d my_id=%s pos=%s yaw=%.1f target=%s"
                      % (self.movement_count, snap.my_id,
                         tuple(int(v) for v in new_pos), yaw, tgt), flush=True)
        except Exception as exc:
            session.log_error("send_position: %r" % (exc,))
