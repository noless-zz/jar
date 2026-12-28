"""The pendant's alerts and readouts: what needs someone, one alert each, quiet hours, the voice request,
and the two endpoints (worker/pendant.py)."""

import io
import json
import os
import tempfile
import unittest
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from worker import pendant, speech
from worker.family import Family
from worker.pendant import PendantConfig, Pendants, asked_to_read
from worker.taskstore import TaskStore

FAMILY_CFG = {
    "avi": {"name": "אבי", "role": "parent", "admin": True},
    "dana": {"name": "דנה", "role": "parent"},
    "yoni": {"name": "יוני", "role": "child"},
}
NOON = datetime(2026, 5, 10, 12, 0)


def tone(rate=22050, seconds=1.0, channels=1) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as f:
        f.setnchannels(channels)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(b"\x10\x20" * int(rate * seconds) * channels)
    return buf.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.data = Path(tempfile.mkdtemp()) / "data"
        self.fam = Family.from_config(FAMILY_CFG, "admin-token-123", self.data)
        self.store = TaskStore(self.data / "tasks.json", self.fam)
        self.avi, self.dana, self.yoni = (self.fam.get(i) for i in ("avi", "dana", "yoni"))
        self.p = Pendants(self.data, self.fam, self.store)
        clock = mock.patch.object(pendant.time, "time", lambda: self.epoch)
        self.epoch = 1_800_000_000.0
        clock.start()
        self.addCleanup(clock.stop)

    def poll(self, who=None, ack=0, now=NOON, device="jar-01", speaker=True):
        return self.p.poll(who or self.avi, device, ack, speaker, now)

    def lines(self, who, now=NOON):
        return [(i.kind, i.line) for i in self.p.items(who, now)]


class WhatNeedsSomeone(Base):
    def test_reminder_from_its_time_for_twelve_hours(self):
        t = self.store.add(self.avi, "להוציא כביסה", self.avi, due="2026-05-10T11:30")
        self.assertEqual(self.lines(self.avi), [("reminders", "תזכורת לשעה 11:30: להוציא כביסה.")])
        self.assertEqual(self.lines(self.avi, NOON - timedelta(hours=1)), [])
        self.assertEqual(self.lines(self.avi, NOON + timedelta(hours=12)), [])
        self.assertEqual(self.lines(self.dana), [])
        self.store.act(self.avi, t["id"], "done")
        self.assertEqual(self.lines(self.avi), [])

    def test_date_only_does_not_remind_but_a_snooze_to_a_date_does_at_eight(self):
        self.assertIsNone(pendant.alert_at({"due": "2026-05-10"}))
        self.assertEqual(pendant.alert_at({"due": "2026-05-09T10:00", "snoozed_until": "2026-05-10"}),
                         datetime(2026, 5, 10, 8, 0))

    def test_childs_request_waits_for_the_parent(self):
        t = self.store.add(self.yoni, "לקנות מחברת", self.avi)
        self.assertEqual(t["status"], "requested")
        self.assertEqual(self.lines(self.avi), [("approvals", "בקשה מיוני, מחכה לאישור: לקנות מחברת.")])
        self.assertEqual((self.lines(self.dana), self.lines(self.yoni)), ([], []))        # not theirs to see, or their own

    def test_handover_to_them(self):
        t = self.store.add(self.dana, "לשלם ארנונה", self.dana)
        self.store.act(self.dana, t["id"], "handover", fields={"to": "avi"})
        got = self.lines(self.avi)
        self.assertEqual(got, [("handovers", "העברת משימה מדנה, מחכה לתשובה: לשלם ארנונה.")])

    def test_question_until_it_is_answered(self):
        t = self.store.add(self.avi, "לסדר חדר", self.yoni)
        self.store.comment(self.yoni, t["id"], "גם את הארון? https://example.com/x 😀", ask=True)
        self.assertEqual(self.lines(self.avi), [("questions", "שאלה מיוני, על לסדר חדר: גם את הארון? קישור.")])
        self.store.comment(self.avi, t["id"], "כן")
        self.assertEqual(self.lines(self.avi), [])

    def test_failed_memo_for_whoever_recorded_it(self):
        now = datetime.now(timezone.utc)
        day = self.data / "memos" / f"{now:%Y-%m-%d}"
        day.mkdir(parents=True)
        for mid, status in (("a" * 16, "failed"), ("b" * 16, "done")):
            (day / f"{mid}.json").write_text(json.dumps({"id": mid, "status": status, "person": "yoni",
                                                         "recorded_at": f"{now:%Y-%m-%dT%H:%M:%SZ}"}), encoding="utf-8")
        self.assertEqual([k for k, _ in self.lines(self.yoni)], ["problems"])
        self.assertEqual(self.lines(self.avi), [])

    def test_ollama_only_for_the_admin_and_only_when_it_stays_down(self):
        def worker(waiting):
            (self.data / "worker.json").write_text(json.dumps({"ollama_waiting": waiting}), encoding="utf-8")
        self.data.mkdir(exist_ok=True)
        self.poll(), self.poll(self.dana)
        worker(True)
        self.assertEqual(self.poll()["alert"], 0)
        self.epoch += 301
        self.assertEqual(self.poll(self.dana)["alert"], 0)
        first = self.poll()["alert"]
        self.assertGreater(first, 0)
        self.assertEqual(self.poll(ack=first)["alert"], 0)
        worker(False)
        self.poll()
        worker(True)                                       # up and down again: not another alert right away
        self.poll()
        self.epoch += 301
        self.assertEqual(self.poll()["alert"], 0)


class Alerts(Base):
    def test_first_poll_is_silent_about_what_was_there(self):
        self.store.add(self.yoni, "לקנות מחברת", self.avi)
        self.assertEqual(self.poll(), {"alert": 0, "count": 0, "speak": None})
        self.store.add(self.yoni, "לקנות עיפרון", self.avi)
        self.assertEqual(self.poll()["count"], 1)

    def test_same_alert_until_the_pendant_confirms_it(self):
        self.poll()
        self.store.add(self.yoni, "לקנות מחברת", self.avi)
        a = self.poll()["alert"]
        self.assertGreater(a, 0)
        self.assertEqual(self.poll()["alert"], a)              # the answer got lost: the same one again
        self.assertEqual(self.poll(ack=a + 1)["alert"], a)
        self.assertEqual(self.poll(ack=a)["alert"], 0)
        self.assertEqual(self.poll(ack=a)["alert"], 0)
        self.store.add(self.yoni, "לקנות עיפרון", self.avi)
        self.assertNotIn(self.poll(ack=a)["alert"], (0, a))

    def test_dealt_with_before_it_was_delivered(self):
        self.poll()
        t = self.store.add(self.yoni, "לקנות מחברת", self.avi)
        self.poll()
        self.store.act(self.avi, t["id"], "accept")
        self.assertEqual(self.poll()["alert"], 0)

    def test_each_device_and_person_apart(self):
        self.poll(), self.poll(self.dana), self.poll(device="jar-02")
        self.store.add(self.yoni, "לקנות מחברת", [self.avi, self.dana])
        a = self.poll()["alert"]
        self.poll(ack=a)
        self.assertGreater(self.poll(self.dana)["alert"], 0)
        self.assertGreater(self.poll(device="jar-02")["alert"], 0)

    def test_quiet_hours_hold_all_but_reminders(self):
        night = datetime(2026, 5, 10, 23, 0)
        self.poll(now=night - timedelta(hours=2))
        self.store.add(self.yoni, "לקנות מחברת", self.avi)
        self.assertEqual(self.poll(now=night)["alert"], 0)
        self.store.add(self.avi, "לכבות את הדוד", self.avi, due="2026-05-10T22:45")
        self.assertEqual(self.poll(now=night)["count"], 1)
        self.assertEqual(self.poll(now=datetime(2026, 5, 11, 7, 0))["count"], 2)

    def test_config(self):
        c = PendantConfig.from_raw({"alerts": ["reminders", "nonsense"], "quiet": "", "language": "en-US"})
        self.assertEqual((c.alerts, c.language, c.is_quiet(datetime(2026, 1, 1, 3))), (("reminders",), "en", False))
        c = PendantConfig.from_raw({"quiet": "13:00-14:00"})
        self.assertEqual([c.is_quiet(NOON.replace(hour=h)) for h in (12, 13, 14)], [False, True, False])
        self.p.cfg = PendantConfig.from_raw({"alerts": []})
        self.poll()
        self.store.add(self.yoni, "לקנות מחברת", self.avi)
        self.assertEqual(self.poll()["alert"], 0)


class Readout(Base):
    def test_attention(self):
        self.assertEqual(self.p.text(self.avi, "attention", NOON)[0], "שום דבר לא מחכה לך.")
        self.store.add(self.yoni, "לקנות מחברת", self.avi)
        text, items = self.p.text(self.avi, "attention", NOON)
        self.assertEqual(text, "דבר אחד מחכה לך.\nבקשה מיוני, מחכה לאישור: לקנות מחברת.")
        self.assertEqual(len(items), 1)

    def test_long_lists_are_cut(self):
        for i in range(11):
            self.store.add(self.yoni, f"דבר {i} " + "ארוך " * 60, self.avi)
        lines = self.p.text(self.avi, "attention", NOON)[0].splitlines()
        self.assertEqual((len(lines), lines[0], lines[-1]), (10, "11 דברים מחכים לך.", "ועוד 3."))
        self.assertLess(max(map(len, lines)), 200)

    def test_today(self):
        self.assertEqual(self.p.text(self.avi, "today", NOON)[0], "אין לך משימות להיום.")
        for title, due in (("רופא", "2026-05-10T16:00"), ("חלב", "2026-05-10"), ("חשבון", "2026-05-08"),
                           ("מחר", "2026-05-11"), ("בלי תאריך", None)):
            self.store.add(self.avi, title, self.avi, due=due)
        self.store.add(self.dana, "של דנה", self.dana, due="2026-05-10")
        self.assertEqual(self.p.text(self.avi, "today", NOON)[0].splitlines(),
                         ["3 משימות להיום.", "באיחור: חשבון.", "בשעה 16:00: רופא.", "חלב."])

    def test_heard_is_not_alerted_again(self):
        self.poll()
        self.store.add(self.yoni, "לקנות מחברת", self.avi)
        self.p.heard(self.avi, "jar-01", self.p.text(self.avi, "attention", NOON)[1])
        self.assertEqual(self.poll()["alert"], 0)


class AskingByVoice(Base):
    ATTENTION = ["תקריא לי את ההתראות", "תקריאי לי את ההודעות החשובות שלי.", "ג'אר, תקריא לי את ההתראות בבקשה",
                 "תקריא את התזכורות", "מה מחכה לי?", "מה חשוב?", "יש לי התראות?", "יש משהו חשוב?", "מה ההתראות שלי",
                 "תקרא לי את הדברים החשובים", "Read me my alerts.", "Hey Jar, read my notifications please",
                 "Any alerts?", "Is there anything important?", "What’s waiting for me?", "Read me the important notices"]
    TODAY = ["מה יש לי היום?", "תגיד לי מה יש לי היום", "תקריא לי את המשימות שלי להיום", "מה המשימות שלי היום",
             "What's on today?", "Read me my tasks for today", "What do I have today?", "What are my tasks"]
    ORDINARY = ["תזכיר לי להקריא לילדים סיפור", "להקריא", "דברים", "משהו", "הודעות", "חשוב", "תגיד לדנה שיש לי פגישה היום",
                "מה יש לי היום בערב עם דנה", "תקרא לי מחר בבוקר", "יש לי תזכורות להכין לכיתה", "לקרוא את ההודעות של ועד הבית מחר",
                "Remind me to read a book", "Read", "Any", "Anything", "Today", "read the alerts chapter", "", None,
                "The important thing today is to call Dana", "יש לי רופא היום", "יש משהו", "לקנות מחברת"]

    def test_phrases(self):
        for text in self.ATTENTION:
            self.assertEqual(asked_to_read(text), "attention", text)
        for text in self.TODAY:
            self.assertEqual(asked_to_read(text), "today", text)
        for text in self.ORDINARY:
            self.assertIsNone(asked_to_read(text), text)

    def test_the_job_reaches_the_right_pendant_once(self):
        self.assertFalse(self.p.ask(self.avi, "jar-01", "today"))              # never seen
        self.poll(), self.poll(device="jar-02"), self.poll(self.dana, device="jar-03"), self.poll(device="mute", speaker=False)
        self.assertTrue(self.p.ask(self.avi, "jar-01", "today"))
        self.assertEqual([self.poll(device="jar-02")["speak"], self.poll(self.dana, device="jar-03")["speak"]], [None, None])
        job = self.poll()["speak"]
        self.assertEqual(job["what"], "today")
        self.assertEqual(self.poll()["speak"], job)
        self.p.fetched(self.avi, "jar-01", job["id"])
        self.assertIsNone(self.poll()["speak"])

    def test_from_the_phone_or_too_late(self):
        self.poll()
        self.assertTrue(self.p.ask(self.avi, "phone", "attention"))
        self.epoch += 181
        self.assertIsNone(self.poll()["speak"])                                 # nobody came for it
        self.epoch += 301
        self.assertFalse(self.p.ask(self.avi, "jar-01", "attention"))           # switched off or away

    def worker(self, minutes_ago=0, text="תקריא לי את ההתראות"):
        from worker.__main__ import Worker
        when = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
        memo = SimpleNamespace(meta={"device_id": "jar-01", "duration_ms": 2000}, saved={})
        memo.update = lambda **kw: memo.saved.update(kw)
        notes = mock.Mock()
        w = SimpleNamespace(tz=timezone.utc, pendants=self.p)
        return Worker.read_aloud(w, memo, notes, self.avi, text, when), memo.saved

    def test_worker(self):
        self.assertEqual(self.worker(), (False, {}))                            # no pendant: the AI gets the memo
        self.poll()
        self.assertEqual(self.worker(text="לקנות חלב"), (False, {}))
        done, saved = self.worker(minutes_ago=30)
        self.assertEqual((done, saved["status"], self.poll()["speak"]), (True, "done", None))
        done, saved = self.worker()
        self.assertEqual((done, saved["actions"][0]["tool"], self.poll()["speak"]["what"]), (True, "read_aloud", "attention"))


class Sound(unittest.TestCase):
    def test_any_wav_becomes_16k_mono(self):
        for rate, channels in ((22050, 1), (24000, 2), (16000, 1), (8000, 1)):
            out = speech.to_pendant(tone(rate, 1.0, channels))
            self.assertEqual((out[:4], out[36:40]), (b"RIFF", b"data"))         # the pendant skips exactly 44 bytes
            with wave.open(io.BytesIO(out)) as f:
                self.assertEqual((f.getnchannels(), f.getsampwidth(), f.getframerate()), (1, 2, 16000))
                self.assertAlmostEqual(f.getnframes(), 16000, delta=2)
                self.assertEqual(set(f.readframes(100)), {0x10, 0x20})

    def test_no_voice_is_said_plainly(self):
        with mock.patch.object(speech.sys, "platform", "linux"), mock.patch.object(speech.shutil, "which", lambda _: None):
            with self.assertRaisesRegex(speech.SpeechError, "no voice"):
                speech.speak("שלום")


class Api(Base):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("JAR_DEVICE_TOKEN", "admin-token-123")
        os.environ.setdefault("JAR_DATA_DIR", tempfile.mkdtemp())
        from fastapi.testclient import TestClient

        from server import server
        cls.server, cls.TestClient = server, TestClient

    def setUp(self):
        super().setUp()
        s = self.server
        old = {k: getattr(s, k) for k in ("FAMILY", "TASKS", "TOKEN", "DATA_ROOT")}
        self.addCleanup(lambda: [setattr(s, k, v) for k, v in old.items()])
        s.FAMILY, s.TASKS, s.TOKEN, s.DATA_ROOT = self.fam, self.store, "admin-token-123", self.data
        s._FAILS.clear()
        self.c = self.TestClient(s.app)
        self.said = []
        fake = mock.patch.object(s.speech, "speak", lambda text, *a: self.said.append(text) or speech.to_pendant(tone()))
        fake.start()
        self.addCleanup(fake.stop)

    def ask(self, token="admin-token-123", **body):
        return self.c.post("/v1/pendant/poll", json=body, headers={"Authorization": f"Bearer {token}", "X-Device-Id": "jar-01"})

    def listen(self, query="", token="admin-token-123"):
        return self.c.get("/v1/pendant/speech" + query, headers={"Authorization": f"Bearer {token}", "X-Device-Id": "jar-01"})

    def test_poll_and_listen(self):
        self.assertEqual(self.ask(speaker=True).json(), {"alert": 0, "count": 0, "speak": None})
        self.p.ask(self.avi, "jar-01", "today")
        job = self.ask(speaker=True).json()["speak"]
        r = self.listen(f"?what=today&job={job['id']}")
        self.assertEqual((r.status_code, r.headers["content-type"], int(r.headers["content-length"])), (200, "audio/wav", len(r.content)))
        self.assertEqual(self.said, ["אין לך משימות להיום."])
        self.assertIsNone(self.ask(speaker=True).json()["speak"])

    def test_refused(self):
        self.assertEqual(self.ask("wrong").status_code, 401)
        self.assertEqual(self.ask(self.fam.home_token()).status_code, 403)
        self.assertEqual(self.listen("?what=memos").status_code, 400)
        self.assertEqual(self.said, [])

    def test_no_voice(self):
        def broken(*a):
            raise speech.SpeechError("Windows has no Hebrew voice")
        with mock.patch.object(self.server.speech, "speak", broken), self.assertLogs("uvicorn.error", "WARNING"):
            r = self.listen()
        self.assertEqual((r.status_code, r.json()["detail"]), (503, "Windows has no Hebrew voice"))


if __name__ == "__main__":
    unittest.main()
