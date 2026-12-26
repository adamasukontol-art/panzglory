"""Homer content schema from the supplied references/homersource.md.

Only content is built here. The current match transport owns the socket,
16-byte key, TEA codec, header mask, ACKs and reliable order sequence.
The reference's standalone fixed-header socket sender is not used.
"""
import operator

CMD_USE_ACTIVE_SKILL = 248
SKILL_HOMER = 5506
HOMER_CHARACTER = 102000037


def _integer(value, name, lower, upper):
    if isinstance(value, bool):
        raise TypeError(f"{name} must be an integer, not bool")
    try:
        value = operator.index(value)
    except TypeError:
        raise TypeError(f"{name} must be an integer") from None
    if not lower <= value <= upper:
        raise ValueError(f"{name} out of range")
    return value


def _uleb(value):
    out = bytearray()
    while value >= 0x80:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _zigzag(value):
    return _uleb((value << 1) ^ (value >> 63))


def build_homer_content(skill_id, target_uid, tick, x, y, z):
    """uleb(skill, target), then signed-64 zigzag(tick, x, y, z).

    Coordinates and tick keep the host movement controller's units. Callers
    pass the current self-position and target_uid=0, as in the source usage;
    an entity slot/full-id is NOT assumed to be an account UID.
    """
    skill_id = _integer(skill_id, "skill_id", 0, (1 << 64) - 1)
    target_uid = _integer(target_uid, "target_uid", 0, (1 << 64) - 1)
    values = [_integer(v, name, -(1 << 63), (1 << 63) - 1)
              for v, name in zip((tick, x, y, z), ("tick", "x", "y", "z"))]
    return _uleb(skill_id) + _uleb(target_uid) + b"".join(_zigzag(v) for v in values)


def homer_preset_fields():
    """Exact SelectPresetLoadout fields in homersource.md's role setup.

    The two large integers are copied from that reference, not inferred
    arrays/slots. A fresh dict is returned for each call.
    """
    return {
        "1": {"1": HOMER_CHARACTER},
        "2": {"1": HOMER_CHARACTER, "2": 50462976,
              "3": 414929892933512066, "4": 0},
        "6": {"1": {"1": 1, "2": HOMER_CHARACTER,
                    "3": {"1": 3, "2": SKILL_HOMER},
                    "6": "PRESET 1", "7": 1}},
        "11": 1,
    }
