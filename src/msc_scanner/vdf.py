"""Valve KeyValues text parser for libraryfolders.vdf and appmanifest_*.acf."""

from typing import Any

_ESCAPES = {"n": "\n", "t": "\t", "\\": "\\", '"': '"'}


def _tokenize(text: str) -> list[tuple[str, str, int]]:
    """Tokens as (kind, value, line); kind is 'str', '{' or '}'. Conditionals become 'cond'."""
    toks: list[tuple[str, str, int]] = []
    i, n, line = 0, len(text), 1
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            i += 1
        elif c.isspace():
            i += 1
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
        elif c in "{}":
            toks.append((c, c, line))
            i += 1
        elif c == '"':
            start_line = line
            i += 1
            buf: list[str] = []
            while True:
                if i >= n:
                    raise ValueError(f"line {start_line}: unterminated string")
                c = text[i]
                if c == "\\" and i + 1 < n:
                    buf.append(_ESCAPES.get(text[i + 1], "\\" + text[i + 1]))
                    i += 2
                    continue
                if c == '"':
                    i += 1
                    break
                if c == "\n":
                    line += 1
                buf.append(c)
                i += 1
            toks.append(("str", "".join(buf), start_line))
        else:
            start = i
            while i < n and not text[i].isspace() and text[i] not in '{}"':
                i += 1
            word = text[start:i]
            kind = "cond" if word.startswith("[") and word.endswith("]") else "str"
            toks.append((kind, word, line))
    return toks


def parse_vdf(text: str) -> dict[str, Any]:
    """Parse KeyValues text into nested dicts. Duplicate keys keep the last value."""
    toks = [t for t in _tokenize(text) if t[0] != "cond"]
    pos = 0

    def parse_pairs(closing: bool) -> dict[str, Any]:
        nonlocal pos
        out: dict[str, Any] = {}
        while pos < len(toks):
            kind, value, line = toks[pos]
            if kind == "}":
                if not closing:
                    raise ValueError(f"line {line}: unexpected '}}'")
                pos += 1
                return out
            if kind != "str":
                raise ValueError(f"line {line}: expected a key, got {value!r}")
            key = value
            pos += 1
            if pos >= len(toks):
                raise ValueError(f"line {line}: key {key!r} has no value")
            kind, value, line = toks[pos]
            if kind == "{":
                pos += 1
                out[key] = parse_pairs(closing=True)
            elif kind == "str":
                out[key] = value
                pos += 1
            else:
                raise ValueError(f"line {line}: unexpected {value!r} after key {key!r}")
        if closing:
            last = toks[-1][2] if toks else 1
            raise ValueError(f"line {last}: missing '}}'")
        return out

    return parse_pairs(closing=False)
