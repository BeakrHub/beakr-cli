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
hexadecimal token, a value encoded some other way. A person can read what is left before it is
sent (``beakr conversations upload``).
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from collections.abc import Mapping
from functools import partial
from typing import Any
from urllib.parse import quote, unquote

# Every pattern here must stay linear on long unbroken text (a picture in base64, one letter
# repeated): a repeat that can start anywhere and then fail needs a limit, or must not fail.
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
        ("GitLab token", r"\bglpat-[\w-]{16,}" + _REST),
        ("Slack token", r"\bxox[abeprs]-[A-Za-z0-9-]{10,}" + _REST),
        ("Google key", r"\bAIza[\w-]{30,}"),
        ("Stripe key", r"\b(?:[rsp]k_(?:live|test)|whsec)_\w{10,}"),
        ("basic sign-in", r"(?i)(?<=authorization: basic )[\w+/=-]{8,}"),
        ("bearer token", r"(?i)(?<=bearer )[\w.~+/=-]{12,}"),
        ("cookie", r"(?i)(?<=cookie: )[^\r\n\"]+"),
    )
]
#: Its last parts are optional so that a long run which is no token is passed over once.
_SIGNED = re.compile(r"\beyJ[\w-]{8,}(\.[\w-]{8,}\.[\w-]*)?")
#: The name may be empty (``redis://:pass@host``) and the password may hold ``@`` or ``/``; a
#: port before a path (``http://host:8080/a@b``) is neither.
_URL = re.compile(
    r"(?<=://)([^\s:/@\"'<>]{0,200}:)([^\s/\"'<>]{1,200}(?=@)|(?!\d{1,5}[/?#])[^\s@\"'<>]{1,200}(?=@))"
)
_SECRET = (
    r"(?:secret|token(?!s|iz)|passw(?:or)?d|passphrase|passcode|pwd|api[_-]?key|access[_-]?key"
    r"|private[_-]?key|credentials?)"
)
#: The one rule for a name that says its value is secret: in text, a JSON field, a variable.
_SECRET_NAME = re.compile(_SECRET, re.IGNORECASE)
_WORKING_FOLDER = {"PWD", "OLDPWD"}
#: From the secret's word in such a name (what is before it does not matter), then its value: all
#: of a quoted one, else up to a space. The quotes may be escaped, as in JSON inside a shell
#: command or a log line.
_NAMED = re.compile(
    rf"(?P<head>(?P<name>(?i:{_SECRET})[\w-]{{0,64}})"
    r"\\*[\"']?\s*(?:=>|:=|=|:)\s*)"
    r"(?:(?P<quote>\\*[\"'])(?P<quoted>(?:(?!(?P=quote))[^\r\n]){4,400})(?=(?P=quote))"
    r"|(?P<open>\\*[\"']?)(?P<plain>(?:[^\s\"',;\\]|\\(?![\"'\\])|,(?=[^\s\"'\\])){6,}))"
)
#: "the password for the lab server is X": up to six words between the name and the value.
_SAID = re.compile(
    r"(?i)(\b(?:password|passphrase|passcode|api key|secret key|access key|access token)\b"
    r"(?:[ \t]+[\w'-]+){0,6}?[ \t]*(?:\bis\b|:|=)[ \t]*[\"'`]?)([^\s\"'`,;]{6,})"
)
_FLAGS = [
    re.compile(r"(\b(?:mysql|mariadb)\w{0,20}\b[^\n|;&]{0,300}?\s-p[\"']?)([^\s\"']{4,})"),
    re.compile(r"(\bsshpass\b[^\n|;&]{0,100}?\s-p[ \t]*[\"']?)([^\s\"']{4,})"),
    re.compile(rf"(?i)((?<![\w-])--[\w-]{{0,64}}?{_SECRET}[ \t]+[\"']?)([^\s\"'-][^\s\"']{{5,}})"),
    re.compile(r"(\bcurl\b[^\n]{0,300}?\s(?:-u|--user)[ =]?[\"']?[^\s:\"']{1,100}:)([^\s\"']{4,})"),
]
_RANDOM = re.compile(r"[A-Za-z0-9+/_=-]{32,}")
#: Ids and hashes that a reader of the trace needs, and that open nothing.
_PLAIN_ID = re.compile(
    r"(?:[0-9a-f]{32}|[0-9a-f]{40}|[0-9a-f]{64}|[0-9a-f]{8}-[0-9a-f-]{27}"
    r"|(?:toolu|call|exec|msg|req|ctc|fc|srvtoolu)[_-][\w-]+)"
)
#: What stands where a value should, in code and docs: nothing to hide. The whole value must be
#: one of these: ``string-Horse7`` and ``$ecret99`` are passwords.
_NOT_A_VALUE = re.compile(
    r"(?:"
    r"\$[A-Z_][A-Z0-9_]*(?:/[\w./-]*)?|\$\{[^}]*\}?|\$\(.*|%[A-Z_][A-Z0-9_]*%|<[^<>]+>"
    r"|\{\{?[\w. -]+\}?\}|\[(?i:redacted|hidden|masked)\]|[*.]+"
    r"|(?i:none|null|true|false|undefined|required|optional|missing|invalid|string|str)"
    r"|(?i:your|example)[A-Za-z_-]*"
    r"|(?:os|self|process|settings|config)(?:\.[A-Za-z_]+)+[(\[]?"
    r"|[a-z_]+(?:\.[a-z_]+)*[(\[][\w.]*"
    r")[)\]}.:]*"
)
_NUMBER = re.compile(r"\d+[)\]}.]*")
#: A number under one of these is a password; under another name (``token_count``) it is a count.
_PASSWORD_NAME = re.compile(r"(?i)passw|passphrase|passcode|pwd|secret")
_LONGEST_PLACEHOLDER = 200
#: What stands before ``PWD`` when the variable is the shell's own folder, not a password.
_FOLDER_BEFORE = re.compile(r"(?:^|[^\w-]|\\[nrt])(?:OLD)?$")
_ADDRESS = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,5}")
#: Half of a character that UTF-16 writes in two parts, written as an escape in JSON or as it is.
_HALF = re.compile("[\ud800-\udfff]")
_MAY_HOLD_HALF = re.compile(r"\\u[dD][89a-fA-F]|[\ud800-\udfff]")
_MAY_HOLD_HALF_BYTES = re.compile(rb"\\u[dD][89a-fA-F]|\xed[\xa0-\xbf]")
_SHORTEST = 6  # nothing shorter can match a pattern
_MIN_REPEATED = 8


def load_json(raw: str | bytes) -> Any:
    """``json.loads``, with half of a character replaced by U+FFFD.

    A tool that cuts its output in the middle of an emoji leaves one half. JSON can hold it, but
    it cannot be written as UTF-8, so nothing with it could be measured or sent.
    """
    value = json.loads(raw)
    may_hold = _MAY_HOLD_HALF if isinstance(raw, str) else _MAY_HOLD_HALF_BYTES
    if may_hold.search(raw):  # type: ignore[arg-type]
        text = json.dumps(value, ensure_ascii=False)
        if _HALF.search(text):
            return json.loads(_HALF.sub("\ufffd", text))
    return value


def _looks_random(word: str) -> bool:
    """Whether ``word`` changes between capitals, small letters and digits as a key does.

    A random key changes at more than half of its characters; a long file name, a path or a
    ``camelCase`` name, which a reader needs, at about one in five.
    """
    kinds = ["9" if c.isdigit() else "A" if c.isupper() else "a" for c in word if c.isalnum()]
    changes = sum(1 for before, after in zip(kinds, kinds[1:], strict=False) if before != after)
    return len(set(kinds)) == 3 and changes > 0.4 * len(kinds)


def _secret_name(name: str) -> bool:
    return name not in _WORKING_FOLDER and _SECRET_NAME.search(name) is not None


def _hides_nothing(name: str, value: str) -> bool:
    if len(value) > _LONGEST_PLACEHOLDER:
        return False
    if _NUMBER.fullmatch(value):
        return _PASSWORD_NAME.search(name) is None
    return _NOT_A_VALUE.fullmatch(value) is not None


def _written_forms(value: str) -> set[str]:
    """``value`` as it may be written elsewhere: plain, inside JSON (once or twice), in a URL."""
    once = json.dumps(value)[1:-1]
    raw = json.dumps(value, ensure_ascii=False)[1:-1]
    return {value, once, raw, json.dumps(once)[1:-1], quote(value, safe=""), unquote(value)}


class SecretRemover:
    """Cleans text, counting what it took out by kind in ``removed``."""

    def __init__(self, environ: Mapping[str, str] | None = None) -> None:
        self.removed: Counter[str] = Counter()
        self._values: set[str] = set()
        self._plain_keys: set[str] = set()  # field names already found to hold no secret
        for name, value in (os.environ if environ is None else environ).items():
            if _secret_name(name):
                self._learn(value)

    def _learn(self, value: str) -> None:
        # Short or word-like values would blank ordinary text everywhere.
        if len(value) >= _MIN_REPEATED and re.search(r"\d", value) and "/" not in value[:2]:
            self._values.update(_written_forms(value))

    def _take(self, kind: str) -> str:
        self.removed[kind] += 1
        return f"[removed: {kind}]"

    def _shape(self, kind: str, _match: re.Match[str]) -> str:
        return self._take(kind)

    def _signed(self, match: re.Match[str]) -> str:
        return self._take("signed token") if match[1] else match[0]

    def _in_url(self, match: re.Match[str]) -> str:
        self._learn(match[2])
        return self._take("password in a URL")

    def _named(self, match: re.Match[str]) -> str:
        value = match["quoted"] or match["plain"]
        name = match["name"]
        folder = name == "PWD" and _FOLDER_BEFORE.search(
            match.string[max(0, match.start() - 5) : match.start()]
        )
        if folder or value.startswith("[removed") or _hides_nothing(name, value):
            return match[0]
        self._learn(value)
        # What follows a comma or a written-out line end may be the next setting, not the value.
        self._learn(re.split(r",|\\[nrt]", value, maxsplit=1)[0])
        return match["head"] + (match["quote"] or match["open"] or "") + self._take("named secret")

    def _said(self, match: re.Match[str]) -> str:
        value = match[2]
        if value.startswith("[removed") or _hides_nothing("password", value):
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
        if len(text) < _SHORTEST:
            return text
        text = _URL.sub(self._in_url, text)
        text = _SIGNED.sub(self._signed, text)
        for kind, pattern in _SHAPES:
            text = pattern.sub(partial(self._shape, kind), text)
        text = _NAMED.sub(self._named, text)
        for pattern in (_SAID, *_FLAGS):
            text = pattern.sub(self._said, text)
        return _RANDOM.sub(self._random, text)

    def clean_data(self, value: Any, field: str = "") -> Any:
        """``clean`` for every string in decoded JSON, by its field's name too.

        Everything under a field with a secret's name is taken out, however deep.
        """
        secret = _secret_name(field)
        if isinstance(value, str):
            if secret and value and not _hides_nothing(field, value):
                self._learn(value)
                return self._take("named secret")
            if value[:1] in "{[":
                try:
                    inner = load_json(value)
                except ValueError:
                    pass
                else:
                    return json.dumps(self.clean_data(inner), ensure_ascii=False)
            return self.clean(value)
        if isinstance(value, list):
            return [self.clean_data(item, field) for item in value]
        if isinstance(value, dict):
            cleaned: dict[str, Any] = {}
            for key, item in value.items():
                name = str(key)
                if name not in self._plain_keys:
                    name = self.clean(name)
                    if name == key:
                        self._plain_keys.add(name)
                while name in cleaned:  # two keys that were both secrets
                    name += "'"
                cleaned[name] = self.clean_data(item, field if secret else str(key))
            return cleaned
        if secret and isinstance(value, int | float) and not isinstance(value, bool):
            return value if _hides_nothing(field, str(value)) else self._take("named secret")
        return value

    def clean_addresses(self, text: str) -> str:
        """Take email addresses out: for what the host adds, which names the person signed in."""
        return _ADDRESS.sub(lambda _match: self._take("email address"), text)

    def clean_repeats(self, value: Any) -> Any:
        """Take out the values already learnt, wherever else they appear in text or decoded JSON.

        Run it once everything was cleaned, and before any text is cut: a cut can leave half of one.
        """
        return self._repeats(value, sorted(self._values, key=len, reverse=True))

    def _repeats(self, value: Any, learnt: list[str]) -> Any:
        if isinstance(value, str):
            for known in learnt:
                if known in value:
                    self.removed["repeat of a secret"] += value.count(known)
                    value = value.replace(known, "[removed: repeat of a secret]")
            return value
        if isinstance(value, list):
            return [self._repeats(item, learnt) for item in value]
        if isinstance(value, dict):
            return {self._repeats(k, learnt): self._repeats(v, learnt) for k, v in value.items()}
        return value
