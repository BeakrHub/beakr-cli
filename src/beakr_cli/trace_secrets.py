"""Take what looks like a secret out of a session's text before any of it is sent.

It works on decoded strings, so an escape in the file cannot hide a value. Three passes:

1. shapes that are secrets wherever they appear (key prefixes, private keys, JWTs, the
   password in a URL, a bearer token, a cookie), and long mixed-case random text;
2. a value next to a name that says what it is (``API_KEY=...``, "the password for it is ...",
   ``mysql -p...``, a JSON field called ``password``);
3. every value found by the second pass, and every secret-looking variable of this shell's own
   environment, wherever else it appears. A plain hexadecimal token looks exactly like a commit
   id, so only this finds a second copy of one.

It misses things: a password written in a sentence with nothing that names it, a bare
hexadecimal token, a value encoded some other way. The person reads what is left before it is
sent (``beakr conversations send-trace``).
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from collections.abc import Mapping
from functools import partial
from typing import Any

_REST = r"(?:\\?\r?\n[A-Za-z0-9_-]{8,}(?![\w-]| ))?"  # the token's own second line
_SHAPES = [
    (label, re.compile(pattern, re.DOTALL))
    for label, pattern in (
        (
            "private key",
            r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)",
        ),
        ("AWS key", r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
        ("GitHub token", r"\b(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{12,}" + _REST),
        ("API key", r"\b(?:sk|bk_live|bk_test)[-_][A-Za-z0-9_-]{16,}" + _REST),
        ("Slack token", r"\bxox[abeprs]-[A-Za-z0-9-]{10,}" + _REST),
        ("Google key", r"\bAIza[\w-]{30,}"),
        ("Stripe key", r"\b(?:[rsp]k_(?:live|test)|whsec)_\w{10,}"),
        ("signed token", r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*"),
        ("password in a URL", r"(?<=://)[^\s:/@]+:[^\s@/]+(?=@)"),
        ("bearer token", r"(?i)(?<=bearer )[\w.~+/=-]{12,}"),
        ("cookie", r"(?i)(?<=cookie: )[^\r\n\"]+"),
    )
]
_SECRET = (
    r"(?:secret|token(?!s)|passw(?:or)?d|passphrase|pwd|api[_-]?key|access[_-]?key|private[_-]?key"
    r"|credentials?)"
)
_NAMED = re.compile(
    rf"((?:(?<![A-Za-z])|(?<=[_-])|(?<=[a-z])(?=[A-Z]))(?i:[\w-]*{_SECRET}[\w-]*)[\"']?\s*(?:=|:)\s*[\"']?)"
    r"([^\s\"',;]{6,})"
)
#: "the password for the lab server is X": up to six words between the name and the value.
_SAID = re.compile(
    r"(?i)(\b(?:password|passphrase|passcode|api key|secret key|access key|access token)\b"
    r"(?:[ \t]+[\w'-]+){0,6}?[ \t]*(?:\bis\b|:|=)[ \t]*[\"'`]?)([^\s\"'`,;]{6,})"
)
_FLAGS = [
    re.compile(r"(\b(?:mysql\w*|mariadb\w*|sshpass)\b[^\n|;&]*?\s-p[\"']?)([^\s\"']{4,})"),
    re.compile(rf"(?i)(--[\w-]*{_SECRET}[ \t]+[\"']?)([^\s\"'-][^\s\"']{{5,}})"),
    re.compile(r"(\bcurl\b[^\n]*?\s(?:-u|--user)[ =]?[\"']?[^\s:\"']+:)([^\s\"']{4,})"),
]
_SECRET_FIELD = re.compile(
    r"(?i)(?:secret|passw|passphrase|api[_-]?key|access[_-]?key|private[_-]?key|credential"
    r"|(?:^|[_-])token$|(?:auth|access|refresh|bearer|session)token$)"
)
_RANDOM = re.compile(r"[A-Za-z0-9+/_=-]{32,}")
#: Ids and hashes that a reader of the trace needs, and that open nothing.
_PLAIN_ID = re.compile(
    r"(?:[0-9a-f]{32}|[0-9a-f]{40}|[0-9a-f]{64}|[0-9a-f]{8}-[0-9a-f-]{27}"
    r"|(?:toolu|call|exec|msg|req|ctc|fc|srvtoolu)[_-][\w-]+)"
)
#: What stands where a value should, in code and docs: nothing to hide.
_NOT_A_VALUE = re.compile(
    r"[$<{(\[%*.]|(?:none|null|true|false|undefined|required|missing|invalid|string|str"
    r"|os\.|self\.|process\.|settings\.|config\.|get_|your|example|\d+(?:$|[)}\]]))",
    re.IGNORECASE,
)
_MIN_REPEATED = 8


def _looks_random(word: str) -> bool:
    """Whether ``word`` changes between capitals, small letters and digits as a key does.

    A random key changes at more than half of its characters; a long file name, a path or a
    ``camelCase`` name, which a reader needs, at about one in five.
    """
    kinds = ["9" if c.isdigit() else "A" if c.isupper() else "a" for c in word if c.isalnum()]
    changes = sum(1 for before, after in zip(kinds, kinds[1:], strict=False) if before != after)
    return len(set(kinds)) == 3 and changes > 0.4 * len(kinds)


class SecretRemover:
    """Cleans text, counting what it took out by kind in ``removed``."""

    def __init__(self, environ: Mapping[str, str] | None = None) -> None:
        self.removed: Counter[str] = Counter()
        self._values: set[str] = set()
        for name, value in (os.environ if environ is None else environ).items():
            if _SECRET_FIELD.search(name):
                self._learn(value)

    def _learn(self, value: str) -> None:
        # Short or word-like values would blank ordinary text everywhere.
        if len(value) >= _MIN_REPEATED and re.search(r"\d", value) and "/" not in value[:2]:
            self._values.add(value)

    def _take(self, kind: str) -> str:
        self.removed[kind] += 1
        return f"[removed: {kind}]"

    def _shape(self, kind: str, _match: re.Match[str]) -> str:
        return self._take(kind)

    def _named(self, match: re.Match[str]) -> str:
        value = match[2]
        if value.startswith("[removed") or _NOT_A_VALUE.match(value):
            return match[0]
        self._learn(value)
        return match[1] + self._take("named secret")

    def _random(self, match: re.Match[str]) -> str:
        word = match[0]
        if _PLAIN_ID.fullmatch(word) or not _looks_random(word):
            return word
        return self._take("random text")

    def clean(self, text: str) -> str:
        """``text`` with secrets replaced by ``[removed: <kind>]``."""
        for kind, pattern in _SHAPES:
            text = pattern.sub(partial(self._shape, kind), text)
        for pattern in (_NAMED, _SAID, *_FLAGS):
            text = pattern.sub(self._named, text)
        return _RANDOM.sub(self._random, text)

    def clean_data(self, value: Any, field: str = "") -> Any:
        """``clean`` for every string in decoded JSON, by its field's name too."""
        if isinstance(value, str):
            if _SECRET_FIELD.search(field) and len(value) >= 4:
                self._learn(value)
                return self._take("named secret")
            if value[:1] in "{[":
                try:
                    inner = json.loads(value)
                except ValueError:
                    pass
                else:
                    return json.dumps(self.clean_data(inner), ensure_ascii=False)
            return self.clean(value)
        if isinstance(value, list):
            return [self.clean_data(item, field) for item in value]
        if isinstance(value, dict):
            return {key: self.clean_data(item, str(key)) for key, item in value.items()}
        return value

    def clean_repeats(self, text: str) -> str:
        """Take out the values already learnt, wherever else they appear. Run it last."""
        for value in self._values:
            if value in text:
                self.removed["repeat of a secret"] += text.count(value)
                text = text.replace(value, "[removed: repeat of a secret]")
        return text
