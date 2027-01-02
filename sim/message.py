"""The `tokens` radio message as proposed to erg (docs/design/2027-01-01-demo.md, section 4): a reference for both sides.

Written by an AI assistant (Claude Code), 2027-01-01.
"""
import struct
import zlib

MAGIC, VERSION, TYPE, MOST, SIZE = b"ERGM", 1, 0x21, 32, 156


def pack(sender, seq, t_ms, first, table, age_ms, tokens):
    """tokens: up to 32 rows of four numbers in [0, 1] (others are clipped)."""
    if not 32 <= sender <= 63:
        raise ValueError("room devices are senders 32 to 63")
    if not 1 <= len(tokens) <= MOST:
        raise ValueError("1 to 32 tokens in one message")
    body = bytes(int(min(max(v, 0.0), 1.0) * 255 + 0.5) for row in tokens for v in row)
    head = struct.pack("<4sBBBBIIBBHHH", MAGIC, VERSION, TYPE, sender, 0, seq & 0xFFFFFFFF, t_ms & 0xFFFFFFFF, len(tokens), first, table, min(int(age_ms), 65535), 0)
    data = head + body.ljust(4 * MOST, b"\0")
    return data + struct.pack("<I", zlib.crc32(data))


def unpack(data, table):
    """The message as a dictionary, or None for one that a receiver drops: wrong length, magic, version, type, sender, checksum,
    count, or another table of patches than the receiver's."""
    if len(data) != SIZE or struct.unpack("<I", data[-4:])[0] != zlib.crc32(data[:-4]):
        return None
    magic, version, kind, sender, _, seq, t_ms, count, first, theirs, age_ms, _ = struct.unpack("<4sBBBBIIBBHHH", data[:24])
    if (magic, version, kind) != (MAGIC, VERSION, TYPE) or not 32 <= sender <= 63 or not 1 <= count <= MOST or theirs != table:
        return None
    v = data[24:24 + 4 * count]
    return {"sender": sender, "seq": seq, "t_ms": t_ms, "first": first, "age_ms": age_ms, "tokens": [[b / 255 for b in v[k:k + 4]] for k in range(0, len(v), 4)]}
