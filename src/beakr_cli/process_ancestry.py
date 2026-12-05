"""The names this process's ancestors run under, nearest first, read without a subprocess.

:mod:`beakr_cli.agent_session` walks them to find the coding agent that ran a
command when the environment names more than one (Codex started from a Claude
Code shell inherits Claude Code's session variable). This runs on every CLI
command and MCP server start, so it is built to be cheap and to never fail:

- **macOS**: ``proc_pidinfo`` (parent and kernel name), ``proc_pidpath`` (the
  executable) and ``sysctl(KERN_PROCARGS2)`` (``argv``), through ``ctypes``.
  The kernel name alone is not enough: Claude Code's native build runs as
  ``~/.local/share/claude/versions/2.1.337``, so its kernel name is
  ``2.1.337`` and only ``argv[0]`` says ``claude``. These calls are allowed
  inside Codex's and Antigravity's sandboxes, where ``/bin/ps`` is refused
  (measured 2026-12-05 with codex-cli 0.166.0 and agy 1.5.25 ``--sandbox``);
  a walk takes about a millisecond.
- **Linux**: ``/proc/<pid>/stat``, ``/proc/<pid>/exe`` and ``/proc/<pid>/cmdline``.
- **Anything else** (Windows): nothing is read, and the caller falls back.

A process that cannot be read ends the walk; whatever was read before it is
still returned. Every failure is swallowed: the caller treats "no ancestor
found" and "could not look" the same way.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from dataclasses import dataclass

#: Ancestors read at most; agents sit a few levels up, and a loop or a very deep
#: tree must not make a command slow.
MAX_ANCESTORS = 32

#: Interpreters whose script, not their own name, says what the process is: the
#: npm builds of Claude Code and Codex run as ``node .../bin/claude``.
_INTERPRETERS = frozenset({"node", "nodejs", "bun", "deno", "python", "python3"})

_SUFFIXES = (".exe", ".cmd", ".js", ".mjs", ".cjs")


def base_name(path: str) -> str:
    """``/usr/local/bin/Claude.exe`` -> ``claude``: lowercased, no directory or suffix.

    A login shell's leading ``-`` (``-zsh``) is dropped too.
    """
    name = path.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lstrip("-").lower()
    for suffix in _SUFFIXES:
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


@dataclass(frozen=True)
class Ancestor:
    """One ancestor process: its id, and what it can be recognised by."""

    pid: int
    #: Its kernel name, executable path and ``argv[0]`` (and the script an
    #: interpreter runs), lowercased.
    names: tuple[str, ...]


def _candidates(*, kernel_name: str, executable: str, argv: list[str]) -> tuple[str, ...]:
    """What one process can be recognised by: its names and paths, lowercased."""
    values = [kernel_name, executable]
    if argv:
        values.append(argv[0])
        if base_name(argv[0]) in _INTERPRETERS and len(argv) > 1:
            values.append(argv[1])
    return tuple(dict.fromkeys(value.lower() for value in values if value))


def ancestors() -> Iterator[Ancestor]:
    """Each ancestor, parent first; never raises."""
    try:
        if sys.platform == "darwin":
            walk = _darwin_ancestors
        elif sys.platform.startswith("linux"):
            walk = _linux_ancestors
        else:
            return
        yield from walk(os.getppid())
    except Exception:
        return


# --- macOS ------------------------------------------------------------------

#: ``proc_pidinfo`` flavor returning ``struct proc_bsdinfo`` (<sys/proc_info.h>).
_PROC_PIDTBSDINFO = 3
#: ``CTL_KERN`` / ``KERN_PROCARGS2`` (<sys/sysctl.h>): argc, the executable, argv.
_CTL_KERN = 1
_KERN_PROCARGS2 = 49
_PATH_MAX = 4096


def _darwin_ancestors(pid: int) -> Iterator[Ancestor]:
    import ctypes

    class ProcBsdInfo(ctypes.Structure):
        _fields_ = [
            ("pbi_flags", ctypes.c_uint32),
            ("pbi_status", ctypes.c_uint32),
            ("pbi_xstatus", ctypes.c_uint32),
            ("pbi_pid", ctypes.c_uint32),
            ("pbi_ppid", ctypes.c_uint32),
            ("pbi_uid", ctypes.c_uint32),
            ("pbi_gid", ctypes.c_uint32),
            ("pbi_ruid", ctypes.c_uint32),
            ("pbi_rgid", ctypes.c_uint32),
            ("pbi_svuid", ctypes.c_uint32),
            ("pbi_svgid", ctypes.c_uint32),
            ("rfu_1", ctypes.c_uint32),
            ("pbi_comm", ctypes.c_char * 16),
            ("pbi_name", ctypes.c_char * 32),
            ("pbi_nfiles", ctypes.c_uint32),
            ("pbi_pgid", ctypes.c_uint32),
            ("pbi_pjobc", ctypes.c_uint32),
            ("e_tdev", ctypes.c_uint32),
            ("e_tpgid", ctypes.c_uint32),
            ("pbi_nice", ctypes.c_int32),
            ("pbi_start_tvsec", ctypes.c_uint64),
            ("pbi_start_tvusec", ctypes.c_uint64),
        ]

    # libproc and sysctl are both part of libSystem, which every process loads.
    libproc = libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    libproc.proc_pidinfo.argtypes = [
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint64,
        ctypes.c_void_p,
        ctypes.c_int,
    ]
    libproc.proc_pidpath.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    libc.sysctl.argtypes = [
        ctypes.POINTER(ctypes.c_int),
        ctypes.c_uint,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_size_t),
        ctypes.c_void_p,
        ctypes.c_size_t,
    ]

    def argv_of(pid: int) -> list[str]:
        mib = (ctypes.c_int * 3)(_CTL_KERN, _KERN_PROCARGS2, pid)
        size = ctypes.c_size_t(0)
        if libc.sysctl(mib, 3, None, ctypes.byref(size), None, 0) != 0 or not size.value:
            return []
        buffer = ctypes.create_string_buffer(size.value)
        if libc.sysctl(mib, 3, buffer, ctypes.byref(size), None, 0) != 0:
            return []
        raw = buffer.raw[: size.value]
        argc = int.from_bytes(raw[:4], sys.byteorder)
        # After argc: the executable path, NUL padding, then argv's strings.
        _, _, rest = raw[4:].partition(b"\0")
        strings = rest.lstrip(b"\0").split(b"\0")[: max(argc, 0)]
        return [part.decode("utf-8", "replace") for part in strings]

    info = ProcBsdInfo()
    path = ctypes.create_string_buffer(_PATH_MAX)
    for _ in range(MAX_ANCESTORS):
        if pid <= 1:
            return
        read = libproc.proc_pidinfo(
            pid, _PROC_PIDTBSDINFO, 0, ctypes.byref(info), ctypes.sizeof(info)
        )
        if read != ctypes.sizeof(info):
            return
        executable = (
            path.value.decode("utf-8", "replace")
            if libproc.proc_pidpath(pid, path, _PATH_MAX) > 0
            else ""
        )
        kernel_name = (info.pbi_name or info.pbi_comm).decode("utf-8", "replace")
        names = _candidates(kernel_name=kernel_name, executable=executable, argv=argv_of(pid))
        yield Ancestor(pid=pid, names=names)
        pid = int(info.pbi_ppid)


# --- Linux ------------------------------------------------------------------


def _linux_ancestors(pid: int) -> Iterator[Ancestor]:
    for _ in range(MAX_ANCESTORS):
        if pid <= 1:
            return
        try:
            with open(f"/proc/{pid}/stat", "rb") as handle:
                stat = handle.read().decode("utf-8", "replace")
        except OSError:
            return
        # "pid (comm) state ppid ...": comm may itself hold spaces and parentheses.
        head, _, tail = stat.rpartition(")")
        fields = tail.split()
        if len(fields) < 2:
            return
        kernel_name = head.partition("(")[2]
        try:
            executable = os.readlink(f"/proc/{pid}/exe")
        except OSError:
            executable = ""
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as handle:
                argv = [
                    part.decode("utf-8", "replace") for part in handle.read().split(b"\0") if part
                ]
        except OSError:
            argv = []
        yield Ancestor(
            pid=pid, names=_candidates(kernel_name=kernel_name, executable=executable, argv=argv)
        )
        pid = int(fields[1])
