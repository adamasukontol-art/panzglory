"""Shared Homer switches for app.py, BR and CS. No credentials belong here."""

# Master switch for the post-gen setup in homer_equip.py (X.py's request
# sequence). Disable this to leave the account's saved loadout and profile alone.
EQUIP_ENABLED = True

# Individual features of that setup (all on by default).
HOMER_EQUIP = True     # GiveAccountNewbieRoles + SelectPresetLoadout (Homer, character, PRESET 1)
AVATAR_CHANGE = True   # ClaimAvatarProficiencyAward + ChooseHeadPic
HELLO_EMOTE = True     # ChooseEmote (slot 1)
BIO_UPDATE = True      # UpdateSocialBasicInfo with BIO_TEXT (an empty BIO_TEXT skips it)

# Bio text sent by BIO_UPDATE (guest3.py's bio).
BIO_TEXT = "[b][c][FFFF00]Ⓥ[b][c][ffd319][FF0000]  Aryan+g107"

USE_SKILL = True

# Local scheduling policy, not a claim about the server's actual cooldown.
# 2 s matches the supplied skilluse.py Homer cast scheduler.
CAST_INTERVAL_SECONDS = 2.0
FIRST_CAST_DELAY_SECONDS = 0.8  # Retained from the supplied CS build.
MAX_POSITION_AGE_SECONDS = 5.0  # Matches the supplied BR stale-state guard.

# How cmd 248 (Homer cast) is framed on the wire.
#   "plain": sent unencrypted (flags 0), exactly like the cmd-2001 movement packets
#            that the server already accepts from this bot.
#   "tea":   sent encrypted with the join-phase UDP key (what skilluse.py does).
#            In the real-client capture, in-match reliable packets use a different
#            cipher, so this mode is expected to be dropped by the server.
# Flip this one word to compare the two on a live match.
CAST_MODE = "plain"
