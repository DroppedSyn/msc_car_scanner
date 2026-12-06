"""Build synthetic ES2 files (copied from Saver's tests). No real save bytes are committed."""

import struct

from msc_scanner import es2


def _7bit(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _str(s: str) -> bytes:
    b = s.encode("utf-8")
    return _7bit(len(b)) + b


class ES2Writer:
    def __init__(self) -> None:
        self._buf = bytearray()

    def raw(self, key: str, payload: bytes) -> ES2Writer:
        k = key.encode("utf-8")
        self._buf += bytes([es2.ENTRY_MARK, len(k)]) + k + struct.pack("<i", len(payload)) + payload
        return self

    def _scalar(self, key: str, h: bytes, value: bytes) -> ES2Writer:
        return self.raw(key, bytes([es2.SCALAR_MARK]) + h + value + bytes([es2.END_MARK]))

    def bool(self, key: str, v: bool) -> ES2Writer:
        return self._scalar(key, es2.HASH_BOOL, bytes([1 if v else 0]))

    def int(self, key: str, v: int) -> ES2Writer:
        return self._scalar(key, es2.HASH_INT, struct.pack("<i", v))

    def float(self, key: str, v: float) -> ES2Writer:
        return self._scalar(key, es2.HASH_FLOAT, struct.pack("<f", v))

    def string(self, key: str, v: str) -> ES2Writer:
        return self._scalar(key, es2.HASH_STRING, _str(v))

    def string_list(self, key: str, items: list[str]) -> ES2Writer:
        payload = (
            bytes([es2.LIST_MARK, es2.SCALAR_MARK])
            + es2.HASH_STRING
            + b"\x00"
            + struct.pack("<i", len(items))
            + b"".join(_str(s) for s in items)
            + bytes([es2.END_MARK])
        )
        return self.raw(key, payload)

    def blob(self, key: str, h: bytes, n: int) -> ES2Writer:
        return self._scalar(key, h, bytes(i % 251 for i in range(n)))

    def to_bytes(self) -> bytes:
        return bytes(self._buf)
