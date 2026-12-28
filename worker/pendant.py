"""What the pendant tells its wearer without a screen: alerts, and readouts when they ask.

The pendant asks the server every few seconds (POST /v1/pendant/poll). When something new needs its wearer it
buzzes, and chimes if it has a speaker, once. It never reads anything aloud by itself. Two taps read what needs
them, three read today's tasks, and so does a memo that only asks for it ("תקריא לי את ההתראות", "what's on
today"): the worker spots that memo here, without the AI, and leaves the readout for the pendant's next poll.

What needs someone (each kind can be left out of [pendant] alerts in config.toml):
    reminders   a task of theirs with a time, from that time until 12 hours later
    approvals   something a child asked them for, waiting for their OK
    handovers   a task somebody wants to hand over to them
    questions   a question on a task that waits for their answer
    problems    a memo of theirs that failed; for the admin also Ollama being down while memos wait

data/pendant.json, per person and device: when it last asked, whether it has a speaker, which things it was
alerted to, the alert not yet confirmed, and the readout that waits for it.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .family import Family, Person
from .filelock import locked
from .taskstore import TaskStore, owners

KINDS = ("reminders", "approvals", "handovers", "questions", "problems")
READOUTS = ("attention", "today")
MISSED_HOURS = 12            # a reminder missed while the pendant was off still counts this long (as on the phone)
OLLAMA_GRACE_S = 5 * 60      # Jar opens Ollama again by itself; only a longer wait is worth an alert
REMEMBER_S = 6 * 3600        # something that comes and goes (Ollama) alerts at most this often
JOB_S = 3 * 60               # a readout nobody fetched by then is dropped: they have moved on
ONLINE_S = 5 * 60            # a pendant that asked this recently can read aloud
FORGET_S = 60 * 86400        # a pendant not seen for this long is forgotten
MAX_LINES = 8

TEXT = {
    "he": {"none": "שום דבר לא מחכה לך.", "one": "דבר אחד מחכה לך.", "many": "{n} דברים מחכים לך.",
           "reminder": "תזכורת לשעה {at}: {title}.", "approval": "בקשה מ{who}, מחכה לאישור: {title}.",
           "handover": "העברת משימה מ{who}, מחכה לתשובה: {title}.", "question": "שאלה מ{who}, על {title}: {text}.",
           "ollama": "הבינה המלאכותית של ג'אר לא עובדת, וההקלטות מחכות.",
           "failed": "הקלטה משעה {at} לא נקלטה.",
           "no_tasks": "אין לך משימות להיום.", "task": "משימה אחת להיום.", "tasks": "{n} משימות להיום.",
           "late": "באיחור: {title}.", "at": "בשעה {at}: {title}.", "more": "ועוד {n}.", "link": "קישור"},
    "en": {"none": "Nothing is waiting for you.", "one": "One thing needs you.", "many": "{n} things need you.",
           "reminder": "Reminder for {at}: {title}.", "approval": "{who} asks for your OK: {title}.",
           "handover": "{who} wants to hand you a task: {title}.", "question": "{who} asks about {title}: {text}.",
           "ollama": "Jar's AI is down, and memos are waiting.", "failed": "The memo from {at} could not be filed.",
           "no_tasks": "You have no tasks for today.", "task": "One task for today.", "tasks": "{n} tasks for today.",
           "late": "Overdue: {title}.", "at": "At {at}: {title}.", "more": "And {n} more.", "link": "link"},
}


@dataclass
class PendantConfig:
    alerts: tuple = KINDS
    quiet: str = "22:00-07:00"    # only reminders alert in these hours; "" = no quiet hours
    language: str = "he"          # the readouts' language: "he" or "en"
    voice: str = ""               # a voice's name, or part of it; "" = the first one for the language

    @classmethod
    def from_raw(cls, raw: dict | None) -> "PendantConfig":
        raw, d = raw or {}, cls()
        lang = str(raw.get("language", d.language)).lower()[:2]
        return cls(alerts=tuple(k for k in raw.get("alerts", d.alerts) if k in KINDS),
                   quiet=str(raw.get("quiet", d.quiet)), language=lang if lang in TEXT else "he",
                   voice=str(raw.get("voice", "")))

    def is_quiet(self, now: datetime) -> bool:
        m = re.fullmatch(r"\s*(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})\s*", self.quiet)
        if not m:
            return False
        start, end, t = m[1].zfill(5), m[2].zfill(5), now.strftime("%H:%M")
        return start <= t < end if start <= end else t >= start or t < end


@dataclass
class Item:
    key: str        # the same thing keeps the same key, so it alerts once
    kind: str
    line: str       # how it is read aloud


@dataclass
class Pendants:
    data_dir: Path
    family: Family
    tasks: TaskStore
    cfg: PendantConfig = field(default_factory=PendantConfig)

    # ---- what needs someone ----
    def items(self, p: Person, now: datetime | None = None, ollama_since: float = 0) -> list[Item]:
        now = now or self._now()
        say = TEXT[self.cfg.language]
        out: list[Item] = []
        for t in self.tasks.snapshot(p)["tasks"]:
            title, who = self._plain(t.get("title")), self._name(t.get("created_by"))
            at = alert_at(t)
            if at and _mine(t, p) and timedelta(0) <= now - at < timedelta(hours=MISSED_HOURS):
                out.append(Item(f"r:{t['id']}@{at:%Y-%m-%dT%H:%M}", "reminders",
                                say["reminder"].format(at=f"{at:%H:%M}", title=title)))
            if t.get("status") == "requested" and t.get("kind") != "idea" and p.is_parent and t.get("created_by") != p.id:
                out.append(Item(f"a:{t['id']}", "approvals", say["approval"].format(who=who, title=title)))
            ho = t.get("handover") or {}
            if ho.get("to") == p.id and ho.get("by") != p.id:
                out.append(Item(f"h:{t['id']}:{ho.get('at', '')}", "handovers",
                                say["handover"].format(who=self._name(ho.get("by")), title=title)))
            if t.get("waiting_on") == p.id and t.get("status") in ("open", "requested"):
                q = next((c for c in reversed(t.get("thread") or []) if c.get("ask")), None)
                if q:
                    out.append(Item(f"q:{t['id']}:{q['id']}", "questions", say["question"].format(
                        who=self._name(q.get("by")), title=title, text=self._plain(q.get("text")))))
        out += [Item(f"m:{mid}", "problems", say["failed"].format(at=at)) for mid, at in self._failed_memos(p)]
        if p.admin and ollama_since and time.time() - ollama_since >= OLLAMA_GRACE_S:
            out.append(Item("p:ollama", "problems", say["ollama"]))
        return sorted(out, key=lambda i: KINDS.index(i.kind))

    def text(self, p: Person, what: str, now: datetime | None = None) -> tuple[str, list[Item]]:
        """The words to read aloud, and the things they cover."""
        say = TEXT[self.cfg.language]
        if what == "today":
            lines, items = self._today(p, now or self._now()), []
            head = say["no_tasks"] if not lines else say["task"] if len(lines) == 1 else say["tasks"].format(n=len(lines))
        else:
            with self._locked():             # Windows can't replace a file while it's being read
                ollama_since = self._read().get("ollama_since", 0)
            items = self.items(p, now, ollama_since)
            lines = [i.line for i in items]
            head = say["none"] if not lines else say["one"] if len(lines) == 1 else say["many"].format(n=len(lines))
        rest = len(lines) - MAX_LINES
        return "\n".join([head, *lines[:MAX_LINES], *([say["more"].format(n=rest)] if rest > 0 else [])]), items

    def _today(self, p: Person, now: datetime) -> list[str]:
        """Their open tasks due today or earlier: overdue ones first, then today's by time."""
        say, today, rows = TEXT[self.cfg.language], f"{now:%Y-%m-%d}", []
        for t in self.tasks.snapshot(p)["tasks"]:
            when = t.get("snoozed_until") or t.get("due") or ""
            if not when or when[:10] > today or not _mine(t, p) or t.get("kind") == "idea":
                continue
            title = self._plain(t.get("title"))
            line = (say["late"].format(title=title) if when[:10] < today
                    else say["at"].format(at=when[11:16], title=title) if len(when) >= 16 else f"{title}.")
            rows.append((when[:10] == today, when[11:16] or "99", line))
        return [line for *_, line in sorted(rows)]

    # ---- the pendant asks ----
    def poll(self, p: Person, device: str, ack: int = 0, speaker: bool = False, now: datetime | None = None) -> dict:
        """What to do now: {"alert": a number, or 0, "count", "speak": {"id", "what"} or None}. The same alert
        comes back until the pendant sends its number as `ack`, so one lost on a bad connection isn't missed."""
        now, epoch = now or self._now(), time.time()
        with self._locked():
            data = self._read()
            data["ollama_since"] = self._ollama_since(data.get("ollama_since", 0), epoch)
            items = self.items(p, now, data["ollama_since"])
            d = data["devices"].setdefault(f"{p.id}/{device}", {"alerted": {i.key: epoch for i in items}})
            # (a pendant's first poll: what was already there is no news)
            d.update(person=p.id, device=device, seen=epoch, speaker=bool(speaker))
            waiting = d.get("alert") or {}
            if ack and ack == waiting.get("id"):
                d["alerted"].update({k: epoch for k in waiting["keys"]})
                waiting = {}
            current = {i.key for i in items}
            d["alerted"] = {k: at for k, at in d["alerted"].items() if k in current or epoch - at < REMEMBER_S}
            quiet = self.cfg.is_quiet(now)
            new = [i.key for i in items if i.key not in d["alerted"] and i.kind in self.cfg.alerts
                   and (not quiet or i.kind == "reminders")]
            if not new:
                waiting = {}
            elif set(new) - set(waiting.get("keys", [])):
                waiting = {"id": secrets.randbelow(2**31 - 1) + 1, "keys": new}
            d["alert"] = waiting
            job = d.get("job")
            if job and epoch - job["at"] > JOB_S:
                job = d["job"] = None
            data["devices"] = {k: v for k, v in data["devices"].items() if epoch - v.get("seen", 0) < FORGET_S}
            self._write(data)
        return {"alert": waiting.get("id", 0), "count": len(new),
                "speak": {"id": job["id"], "what": job["what"]} if job else None}

    def fetched(self, p: Person, device: str, job: int) -> None:
        """The pendant came for a readout: don't offer it again, whatever becomes of it."""
        with self._locked():
            data = self._read()
            d = data["devices"].get(f"{p.id}/{device}")
            if d and job and (d.get("job") or {}).get("id") == job:
                d["job"] = None
                self._write(data)

    def heard(self, p: Person, device: str, items: list[Item]) -> None:
        """They are hearing these now: no alert about them afterwards."""
        with self._locked():
            data = self._read()
            d = data["devices"].get(f"{p.id}/{device}")
            if d and items:
                d.setdefault("alerted", {}).update({i.key: time.time() for i in items})
                self._write(data)

    # ---- a memo asks ----
    def ask(self, p: Person, device: str, what: str) -> bool:
        """Leave a readout for the pendant that recorded the memo, or, for a memo from the phone, for the one this
        person wears. False if none with a speaker is around."""
        epoch = time.time()
        with self._locked():
            data = self._read()
            near = [d for d in data["devices"].values() if d.get("person") == p.id and d.get("speaker")
                    and epoch - d.get("seen", 0) < ONLINE_S]
            if not near:
                return False
            d = next((d for d in near if d["device"] == device), None) or max(near, key=lambda d: d["seen"])
            d["job"] = {"id": secrets.randbelow(2**31 - 1) + 1, "what": what, "at": epoch}
            self._write(data)
        return True

    # ---- helpers ----
    def _now(self) -> datetime:
        return datetime.now(self.tasks.tz).replace(tzinfo=None)

    def _name(self, pid: str | None) -> str:
        who = self.family.get(pid)
        return who.name if who else ("Home Assistant" if pid == self.family.home.id else str(pid or ""))

    def _plain(self, text: str | None) -> str:
        """Without what a voice can't say well: links, emoji, markdown, line breaks."""
        t = re.sub(r"https?://\S+", TEXT[self.cfg.language]["link"], text or "")
        t = re.sub(r"[\u200e\u200f\u2600-\u27bf\ufe0f\U0001f000-\U0001faff*_#`>|]", " ", t)
        t = " ".join(t.split()).rstrip(".")
        return t if len(t) <= 140 else t[:140].rsplit(" ", 1)[0]

    def _failed_memos(self, p: Person) -> list[tuple[str, str]]:
        """(id, local time) of this person's memos of today and yesterday that the worker gave up on."""
        first = f"{datetime.now(timezone.utc) - timedelta(days=1):%Y-%m-%d}"
        out = []
        for day in sorted((self.data_dir / "memos").glob("????-??-??")):
            for f in day.glob("*.json") if day.name >= first else ():
                try:
                    m = json.loads(f.read_text(encoding="utf-8"))
                    if m.get("status") != "failed" or (m.get("person") or self.family.admin.id) != p.id:
                        continue
                    at = datetime.fromisoformat((m.get("recorded_at") or m["received_at"]).replace("Z", "+00:00"))
                    out.append((m["id"], f"{at.astimezone(self.tasks.tz):%H:%M}"))
                except (OSError, ValueError, KeyError, AttributeError):
                    continue        # being written right now, or not a memo
        return out

    def _ollama_since(self, since: float, epoch: float) -> float:
        """Since when memos have been waiting for Ollama (0 = they aren't), from the worker's heartbeat."""
        try:
            hb = json.loads((self.data_dir / "worker.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return 0
        return (since or epoch) if hb.get("ollama_waiting") else 0

    @property
    def path(self) -> Path:
        return self.data_dir / "pendant.json"

    def _locked(self):
        return locked(self.path.with_suffix(".lock"))

    def _read(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            data = {}
        data.setdefault("devices", {})
        return data

    def _write(self, data: dict) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)


def _mine(t: dict, p: Person) -> bool:
    return t.get("status") == "open" and p.id in owners(t) and p.id not in (t.get("done_parts") or {})


def alert_at(t: dict) -> datetime | None:
    """When a task reminds (local time), as on the phone: its snooze, or its due date if that has a time."""
    when = t.get("snoozed_until") or t.get("due") or ""
    if len(when) == 10 and t.get("snoozed_until"):
        when += "T08:00"
    try:
        return datetime.fromisoformat(when) if len(when) >= 16 else None
    except ValueError:
        return None


# ---- memos that only ask for a readout ----
# The whole memo has to be the request: "תזכיר לי להקריא לילדים סיפור" is an ordinary memo.
_HEY = r"(?:(?:היי|הי|אוקיי|hey|hi|ok|okay) )?(?:(?:ג'?אר|jar) )?(?:(?:בבקשה|אפשר|please|can you|could you) )?"
_END = r"(?: (?:בבקשה|עכשיו|please|now))?"
_READ = r"(?:תקריאי?|הקריאי?|להקריא|תקראי?|לקרוא|תגידי?|תשמיעי?)(?: לי)?(?: את)?(?: כל)?"
_NOTICES = r"ה?(?:התראות|תזכורות|הודעות|עדכונים)(?: שלי)?"
_PRESSING = r"ה?(?:חשוב|חשובים|חשובות|דחוף|דחופים|דחופות)(?: שלי)?"
_ALERTS = r"(?:alerts?|notifications?|notices?|reminders?)"
_PATTERNS = {
    "attention": [
        rf"{_READ} (?:{_NOTICES}(?: {_PRESSING})?|ה?דברים {_PRESSING})",
        rf"(?:{_READ} )?מה (?:{_PRESSING}|מחכה לי|{_NOTICES}(?: {_PRESSING})?)",
        rf"(?:האם )?יש(?: לי)? (?:{_NOTICES}(?: (?:חדשות|חדשים|{_PRESSING}))?|(?:משהו|דברים) {_PRESSING})",
        rf"(?:read|tell|play)(?: me)?(?: all)?(?: my| the| any)?(?: new| important| urgent)? {_ALERTS}",
        rf"(?:do i have |are there |is there )?(?:any (?:new |important |urgent )?{_ALERTS}|anything (?:important|urgent))(?: for me)?",
        r"what(?:'s| is) (?:important|urgent|waiting for me)|what needs me",
    ],
    "today": [
        rf"(?:{_READ} )?מה (?:יש לי|יש|התוכניות(?: שלי)?|התוכנית(?: שלי)?|המשימות(?: שלי)?) (?:להיום|היום|של היום)",
        rf"{_READ} ה?(?:משימות|רשימה)(?: שלי)?(?: להיום| היום| של היום)?",
        r"(?:read|tell)(?: me)?(?: all)?(?: my| the) (?:tasks?|list|day|to-?do list)(?: for today| today)?",
        r"what(?:'s| is| do i have) (?:on |on my list |for |on for )?today|what are my tasks(?: for today| today)?",
    ],
}


def asked_to_read(text: str) -> str | None:
    """"attention", "today", or None for every other memo."""
    t = re.sub(r"[\u0591-\u05c7]", "", (text or "").lower())
    t = re.sub(r"[’׳`´]", "'", t)
    t = " ".join(re.sub(r"[^\w' -]", " ", t).split())
    for what, patterns in _PATTERNS.items():
        if len(t) <= 80 and any(re.fullmatch(_HEY + f"(?:{p})" + _END, t) for p in patterns):
            return what
    return None
