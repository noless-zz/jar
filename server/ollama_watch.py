"""Keeps Ollama open: when nothing answers at [llm] ollama_url on this PC, opens the Ollama app, so memos don't
wait for someone to do it. Ollama's own app starts at login, but nothing brings it back once it is closed.

Checked every 30 seconds on its own thread, so it never holds up the supervisor. It opens Ollama only when:
- the address is this PC (Jar can't start Ollama on another computer), and the connection is refused twice in a row.
  Slow isn't down, and neither is an answer with an error in it;
- Jar has been up for two minutes: right after login, Windows opens Ollama by itself;
- no Ollama process is running. One that is still starting, or updating itself, is left alone, never doubled.
If it closes again, Jar waits longer each time: 5, 10, 20, 40, then 60 minutes, until it has stayed up for 10.
It never closes or restarts an Ollama that is running.

Off with [supervisor] start_ollama = false. The result goes into data/supervisor.json ("ollama") and the log.
"""

from __future__ import annotations

import csv
import logging
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

log = logging.getLogger("jar.supervise")
WIN = sys.platform == "win32"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DEFAULT_URL = "http://localhost:11434"
STUCK = 300           # running but silent for this long: tell the user, it won't fix itself

JUST_OPENED = "Jar just opened Ollama; it can take a minute or two"


def local_address(url: str) -> tuple[str, int] | None:
    """(host, port) when the url points at this PC, else None."""
    try:
        u = urlsplit(url)
        host, port = (u.hostname or "").lower(), u.port or (443 if u.scheme == "https" else 80)
    except ValueError:
        return None
    if host == "0.0.0.0":
        host = "127.0.0.1"
    return (host, port) if host in ("localhost", "::1") or host.startswith("127.") else None


def answers(host: str, port: int, timeout: float = 10) -> bool | None:
    """True: something listens there. False: refused, so nothing does. None: can't tell (too slow…).
    The timeout is long because Windows itself retries for about two seconds before it reports a refusal."""
    try:
        with socket.create_connection((host, port), timeout=timeout, all_errors=True):
            return True
    except ExceptionGroup as e:                   # "localhost" is two addresses, IPv6 and IPv4: one error each
        slow = any(isinstance(x, TimeoutError) for x in e.exceptions)
        return False if not slow and any(isinstance(x, ConnectionRefusedError) for x in e.exceptions) else None
    except OSError:
        return None


def parse_tasklist(text: str) -> list[str]:
    """Image names from `tasklist /FO CSV /NH`. With no match it prints a sentence in Windows' own language."""
    rows = csv.reader(ln for ln in text.splitlines() if ln.startswith('"'))
    return [r[0] for r in rows if r and r[0].lower().startswith("ollama")]


def running() -> list[str]:
    """Ollama's processes: the app, its server, and its installer while it updates (OllamaSetup)."""
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq ollama*", "/FO", "CSV", "/NH"], capture_output=True,
                       timeout=30, creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise OSError(f"tasklist failed ({r.returncode})")
    return parse_tasklist(r.stdout.decode(errors="replace"))


def find_ollama() -> list[str] | None:
    """How to start Ollama: its app (hidden = no window, like at login), or `ollama serve` when only that is here."""
    exe = shutil.which("ollama")
    folders = [Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama"]
    if exe:
        folders.append(Path(exe).parent)          # installed somewhere else
    for d in folders:
        if (d / "ollama app.exe").exists():
            return [str(d / "ollama app.exe"), "hidden"]
    return [exe, "serve"] if exe else None


def user_settings() -> dict[str, str]:
    """OLLAMA_* as Windows has them saved now (tools/ollama-tuning.ps1 writes some). Jar's own copy of the
    environment dates from when it started."""
    if not WIN:
        return {}
    import winreg
    out = {}
    for root, key in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                      (winreg.HKEY_CURRENT_USER, "Environment")):          # the user's own value wins
        try:
            with winreg.OpenKey(root, key) as k:
                for i in range(winreg.QueryInfoKey(k)[1]):
                    name, value, _ = winreg.EnumValue(k, i)
                    if name.upper().startswith("OLLAMA_"):
                        out[name.upper()] = winreg.ExpandEnvironmentStrings(str(value))
        except OSError:
            continue
    return out


def environment(base: dict[str, str], saved: dict[str, str], folder: str) -> dict[str, str]:
    env = {k: v for k, v in base.items() if not k.upper().startswith("OLLAMA_")}
    env.update(saved)
    path = next((k for k in env if k.upper() == "PATH"), "PATH")
    env[path] = folder + os.pathsep + env.get(path, "")       # the app looks for ollama.exe on the PATH
    return env


def open_ollama(cmd: list[str]) -> None:
    """Through `cmd /c start`, which exits at once: Ollama is then nobody's child, so stopping or restarting Jar
    (taskkill /T, the whole tree) doesn't close it."""
    folder = str(Path(cmd[0]).parent)
    subprocess.run([os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", "start", "", "/b", *cmd], cwd=folder,
                   env=environment(dict(os.environ), user_settings(), folder), stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW, timeout=30,
                   check=True)


class OllamaWatch:
    def __init__(self, settings: Callable[[], tuple[bool, str]], every: float = 30, grace: float = 120,
                 answers_fn=answers, running_fn=running, find_fn=find_ollama, open_fn=open_ollama,
                 now_fn=time.time, windows: bool = WIN):
        self.settings = settings                  # () -> (start_ollama, ollama_url), read again at every check
        self.every, self.now, self.windows = every, now_fn, windows
        self.answers_fn, self.running_fn, self.find_fn, self.open_fn = answers_fn, running_fn, find_fn, open_fn
        self.not_before = now_fn() + grace        # the earliest Jar may open Ollama
        self.next_at = 0.0
        self.misses = 0
        self.down_since = self.up_since = 0.0
        self.tries = 0                            # opened this many times without it staying up
        self.opened_at = 0.0
        self.opened = 0                           # in total, for the dashboard
        self.status: dict = {"watching": False}
        self._busy = threading.Lock()

    # -- called from the supervisor loop every couple of seconds --
    def maybe_check(self) -> None:
        now = self.now()
        if now < self.next_at or self._busy.locked():
            return
        self.next_at = now + self.every
        threading.Thread(target=self.check, daemon=True).start()

    def check(self) -> dict:
        with self._busy:
            try:
                st = self._check()
            except Exception as e:  # noqa: BLE001
                st = {"watching": True, "up": False, "problem": f"Jar couldn't open Ollama: {type(e).__name__}: {e}"}
            if st.get("problem") and st["problem"] != self.status.get("problem"):
                log.warning("ollama: %s", st["problem"])
            elif st.get("up") and self.status.get("up") is False:
                log.info("ollama: answers again")
            self.status = {**st, "checked": self.now(), "opened": self.opened}
            return self.status

    def _check(self) -> dict:
        on, url = self.settings()
        where = local_address(url)
        if not (on and self.windows and where):
            self.misses = 0
            return {"watching": False}
        now, up = self.now(), self.answers_fn(*where)
        if up:
            self.misses, self.down_since = 0, 0.0
            self.up_since = self.up_since or now
            if now - self.up_since >= 600:
                self.tries, self.not_before = 0, 0.0      # it stayed up: the next time starts over
            return {"watching": True, "up": True}
        self.up_since = 0.0
        self.down_since = self.down_since or now
        down = {"watching": True, "up": False}
        if up is None:
            self.misses = 0
            return {**down, "problem": "Ollama is slow to answer"}
        self.misses += 1
        if self.misses < 2 or (now < self.not_before and not self.tries):
            return {**down, "problem": "Ollama isn't open; Jar opens it if it stays that way"}
        if self.running_fn():
            return {**down, "problem": "Ollama is running but doesn't answer: quit it from the icon by the clock and "
                                       "Jar opens it again" if now - self.down_since > STUCK else "Ollama is starting"}
        if now - self.opened_at < 120:
            return {**down, "problem": JUST_OPENED}
        if now < self.not_before:
            again = time.strftime("%H:%M", time.localtime(self.not_before))
            return {**down, "problem": f"Ollama didn't stay open; Jar tries again at {again}"}
        cmd = self.find_fn()
        if not cmd:
            return {**down, "problem": "Ollama isn't installed here (ollama.com), or not where Jar looks for it"}
        # Counted before it opens: a start that fails waits its turn too.
        self.not_before = now + 60 * min(60, 5 * 2 ** min(self.tries, 4))
        self.tries += 1
        self.opened_at = self.down_since = now
        log.info("ollama: down, opening it (%s)", " ".join(cmd))
        self.open_fn(cmd)
        self.opened += 1
        return {**down, "problem": JUST_OPENED}
