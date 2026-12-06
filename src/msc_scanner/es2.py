"""Tolerant, read-only Easy Save 2 (ES2) reader. Reading never raises on malformed input.

Copied from Saver (saver/es2.py) without its writers: the scanner never changes a save.

file    := entry*
entry   := 0x7E u8:key_len key i32le:payload_len payload
payload := scalar | list | dict            (ends with 0x7B)
scalar  := 0xFF type_hash[4] value 0x7B
list    := 0x53 0xFF elem_hash[4] 0x00 i32le:count elem* 0x7B
"""

import logging
import struct
from collections.abc import Iterator
from dataclasses import dataclass

log = logging.getLogger("msc_scanner.es2")

ENTRY_MARK = 0x7E
SCALAR_MARK = 0xFF
LIST_MARK = 0x53
DICT_MARK = 0x52
END_MARK = 0x7B

HASH_BOOL = bytes.fromhex("9c7c4dad")
HASH_INT = bytes.fromhex("5608a8e2")
HASH_FLOAT = bytes.fromhex("6bd73e6e")
HASH_STRING = bytes.fromhex("eef1e9fd")
HASH_VECTOR3 = bytes.fromhex("46dc66ec")
HASH_COLOR = bytes.fromhex("314bcf32")
HASH_TRANSFORM = bytes.fromhex("76fa7a09")
HASH_MESH = bytes.fromhex("dfe84890")

Scalar = bool | int | float | str


@dataclass(slots=True)
class ES2Entry:
    key: str
    payload: bytes
    offset: int = -1  # where the payload starts in the file data


def read_7bit_int(data: bytes, pos: int) -> tuple[int, int] | None:
    """Decode a .NET 7-bit encoded int at pos; return (value, new_pos) or None if malformed."""
    value = 0
    shift = 0
    while pos < len(data) and shift <= 28:
        b = data[pos]
        pos += 1
        value |= (b & 0x7F) << shift
        if not b & 0x80:
            return value, pos
        shift += 7
    return None


def iter_entries(data: bytes) -> Iterator[ES2Entry]:
    """Yield entries sequentially; stop cleanly at the first desync."""
    pos = 0
    n = len(data)
    while pos < n:
        if data[pos] != ENTRY_MARK or pos + 2 > n:
            log.debug("ES2 desync at offset %d", pos)
            return
        key_len = data[pos + 1]
        key_end = pos + 2 + key_len
        if key_end + 4 > n:
            log.debug("ES2 truncated key at offset %d", pos)
            return
        key = data[pos + 2 : key_end].decode("utf-8", "replace")
        (plen,) = struct.unpack_from("<i", data, key_end)
        start = key_end + 4
        if plen < 0 or start + plen > n:
            log.debug("ES2 bad payload length %d at offset %d", plen, pos)
            return
        yield ES2Entry(key, data[start : start + plen], start)
        pos = start + plen


def parses_completely(data: bytes) -> bool:
    """True if the entries cover the whole file (False: truncated or garbled, e.g. mid-save)."""
    end = 0
    for e in iter_entries(data):
        end = e.offset + len(e.payload)
    return end == len(data)


def parse_scalar(payload: bytes) -> Scalar | None:
    """Decode a bool/int/float/string scalar payload; None for other types or malformed data."""
    if len(payload) < 6 or payload[0] != SCALAR_MARK:
        return None
    h = payload[1:5]
    body = payload[5:]
    try:
        if h == HASH_BOOL and len(body) >= 1:
            return body[0] != 0
        if h == HASH_INT and len(body) >= 4:
            return struct.unpack_from("<i", body)[0]
        if h == HASH_FLOAT and len(body) >= 4:
            return struct.unpack_from("<f", body)[0]
        if h == HASH_STRING:
            r = read_7bit_int(body, 0)
            if r is None:
                return None
            length, p = r
            if p + length > len(body):
                return None
            return body[p : p + length].decode("utf-8", "replace")
    except struct.error:
        return None
    return None


def read_scalars(data: bytes) -> dict[str, Scalar]:
    """All bool/int/float/string scalar entries by key (later duplicates win)."""
    out: dict[str, Scalar] = {}
    for e in iter_entries(data):
        v = parse_scalar(e.payload)
        if v is not None:
            out[e.key] = v
    return out


def read_list_count(payload: bytes) -> int | None:
    """Element count of a list (0x53) payload, or None."""
    if len(payload) < 11 or payload[0] != LIST_MARK or payload[1] != SCALAR_MARK:
        return None
    count = struct.unpack_from("<i", payload, 7)[0]
    return count if count >= 0 else None


def read_string_list(payload: bytes) -> list[str] | None:
    """Items of a list-of-strings payload (e.g. a part's per-bolt list), or None if it isn't one."""
    if len(payload) < 11 or payload[0] != LIST_MARK or payload[1] != SCALAR_MARK:
        return None
    if payload[2:6] != HASH_STRING:
        return None
    count = struct.unpack_from("<i", payload, 7)[0]
    if count < 0:
        return None
    out: list[str] = []
    pos = 11
    for _ in range(count):
        r = read_7bit_int(payload, pos)
        if r is None:
            return None
        length, pos = r
        if pos + length > len(payload):
            return None
        out.append(payload[pos : pos + length].decode("utf-8", "replace"))
        pos += length
    return out


def find_entry(data: bytes, key: str) -> ES2Entry | None:
    """The last entry with this key, if any."""
    found = None
    for e in iter_entries(data):
        if e.key == key:
            found = e
    return found
