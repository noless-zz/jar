"""The Ollama watch: opens Ollama when it's down on this PC, once, and never in a tight loop."""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from server import ollama_watch as ow

ROOT = Path(__file__).resolve().parent.parent
APP = [r"C:\Users\Avi\AppData\Local\Programs\Ollama\ollama app.exe", "hidden"]


class Watch(unittest.TestCase):
    def setUp(self):
        self.now = 1_000_000.0
        self.on, self.url = True, ow.DEFAULT_URL
        self.up, self.procs, self.found = False, [], APP
        self.opened = []
        self.after_open = lambda: None

        def open_fn(cmd):
            self.opened.append((self.now, cmd))
            self.after_open()
        self.w = ow.OllamaWatch(lambda: (self.on, self.url), answers_fn=lambda host, port: self.up,
                                running_fn=lambda: self.procs, find_fn=lambda: self.found, open_fn=open_fn,
                                now_fn=lambda: self.now, windows=True)

    def run_for(self, minutes):
        for _ in range(int(minutes * 2)):
            self.now += 30
            self.w.check()
        return self.w.status

    def comes_up(self):
        self.up, self.procs = True, ["ollama app.exe", "ollama.exe"]

    def quits(self):
        self.up, self.procs = False, []

    def test_up_is_left_alone(self):
        self.comes_up()
        self.assertEqual((self.run_for(60)["up"], self.opened), (True, []))

    def test_down_is_opened_once_and_comes_back(self):
        self.after_open = self.comes_up
        st = self.run_for(10)
        self.assertEqual([cmd for _, cmd in self.opened], [APP])
        self.assertEqual((st["up"], st["opened"], st.get("problem")), (True, 1, None))

    def test_after_login_windows_gets_two_minutes_to_open_it(self):
        self.run_for(1.5)
        self.assertEqual(self.opened, [])
        self.comes_up()
        self.run_for(5)
        self.assertEqual(self.opened, [])

    def test_one_refusal_is_not_enough(self):
        self.comes_up()
        self.run_for(10)
        self.quits()
        self.run_for(0.5)
        self.assertEqual(self.opened, [])                  # e.g. ollama-tuning.ps1 restarting it
        self.run_for(0.5)
        self.assertEqual(len(self.opened), 1)

    def test_slow_to_start_is_not_opened_twice(self):
        self.after_open = lambda: self.procs.append("ollama app.exe")
        self.assertIn("starting", self.run_for(6)["problem"])
        self.assertIn("quit it", self.run_for(30)["problem"])   # it never answers: say so, don't touch it
        self.assertEqual(len(self.opened), 1)

    def test_updating_is_left_alone(self):
        self.procs = ["OllamaSetup.exe"]
        self.run_for(10)
        self.assertEqual(self.opened, [])

    def test_slow_to_answer_is_not_down(self):
        self.up = None
        self.assertIn("slow", self.run_for(10)["problem"])
        self.assertEqual(self.opened, [])

    def test_keeps_closing_waits_longer_each_time(self):
        self.assertIn("didn't stay open", self.run_for(4 * 60)["problem"])
        at = [t for t, _ in self.opened]
        self.assertEqual([round((b - a) / 60) for a, b in zip(at, at[1:])], [5, 10, 20, 40, 60, 60])

    def test_staying_up_starts_the_waiting_over(self):
        self.run_for(20)                                   # opened at 2, 7 and 17 minutes
        self.assertEqual(len(self.opened), 3)
        self.comes_up()
        self.run_for(11)
        self.quits()
        self.run_for(1)
        self.assertEqual(len(self.opened), 4)

    def test_up_for_a_moment_does_not_start_the_waiting_over(self):
        self.after_open = self.comes_up
        for _ in range(60):                                # crashes a minute after every start
            self.run_for(1)
            self.quits()
        self.assertLessEqual(len(self.opened), 4)

    def test_off_means_off_and_is_read_again_every_time(self):
        self.on = False
        self.assertEqual(self.run_for(30)["watching"], False)
        self.assertEqual(self.opened, [])
        self.on = True
        self.run_for(1)
        self.assertEqual(len(self.opened), 1)

    def test_another_computer_is_not_ours_to_start(self):
        self.url = "http://192.168.1.20:11434"
        self.assertEqual(self.run_for(30)["watching"], False)
        self.assertEqual(self.opened, [])

    def test_only_on_windows(self):
        self.w.windows = False
        self.assertEqual(self.run_for(30)["watching"], False)

    def test_not_installed(self):
        self.found = None
        self.assertIn("isn't installed", self.run_for(10)["problem"])

    def test_failing_to_open_is_a_status_and_waits_too(self):
        def boom():
            raise OSError("access denied")
        self.after_open = boom
        self.assertIn("access denied", self.run_for(2)["problem"])
        self.assertEqual(self.w.status["opened"], 0)
        self.run_for(4)
        self.assertEqual(len(self.opened), 1)

    def test_cannot_list_processes_opens_nothing(self):
        def boom():
            raise OSError("tasklist failed (1)")
        self.w.running_fn = boom
        self.assertIn("tasklist failed", self.run_for(10)["problem"])
        self.assertEqual(self.opened, [])

    def test_checks_run_on_their_own_thread_every_30_seconds(self):
        with mock.patch.object(ow.threading, "Thread") as t:
            for _ in range(30):                            # the supervisor comes by every 2 seconds
                self.w.maybe_check()
                self.now += 2
        self.assertEqual(t.call_count, 2)


class Parts(unittest.TestCase):
    def test_local_address(self):
        self.assertEqual(ow.local_address("http://localhost:11434"), ("localhost", 11434))
        self.assertEqual(ow.local_address("http://127.0.0.1:11434/"), ("127.0.0.1", 11434))
        self.assertEqual(ow.local_address("http://[::1]:11434"), ("::1", 11434))
        self.assertEqual(ow.local_address("http://0.0.0.0:11434"), ("127.0.0.1", 11434))
        for url in ("http://gaming-pc:11434", "https://ollama.example.com", "http://localhost:x", ""):
            self.assertIsNone(ow.local_address(url), url)

    def test_answers_on_a_real_port(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            port = s.getsockname()[1]
            self.assertIs(ow.answers("127.0.0.1", port), True)
            self.assertIs(ow.answers("localhost", port), True)
        self.assertIs(ow.answers("127.0.0.1", port), False)
        self.assertIs(ow.answers("localhost", port), False)

    def test_a_timeout_is_not_a_refusal(self):
        for errors, want in (([TimeoutError()], None), ([ConnectionRefusedError(), TimeoutError()], None),
                             ([ConnectionRefusedError(), OSError("no IPv6")], False)):
            with mock.patch.object(ow.socket, "create_connection", side_effect=ExceptionGroup("x", errors)):
                self.assertIs(ow.answers("localhost", 1), want)

    def test_tasklist_output(self):
        self.assertEqual(ow.parse_tasklist('"ollama app.exe","4242","Console","1","61,000 K"\r\n'
                                           '"ollama.exe","4243","Console","1","1,061,000 K"\r\n'
                                           '"OllamaSetup.exe","4244","Console","1","9,000 K"\r\n'),
                         ["ollama app.exe", "ollama.exe", "OllamaSetup.exe"])
        self.assertEqual(ow.parse_tasklist("INFO: No tasks are running which match the specified criteria.\r\n"), [])
        self.assertEqual(ow.parse_tasklist("מידע: אין משימות פעילות התואמות לקריטריונים שצוינו.\r\n"), [])

    def test_finds_the_app_first_then_the_command(self):
        tmp = Path(tempfile.mkdtemp())
        home, other = tmp / "Programs" / "Ollama", tmp / "other"
        home.mkdir(parents=True)
        other.mkdir()
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": str(tmp)}):
            with mock.patch.object(ow.shutil, "which", return_value=None):
                self.assertIsNone(ow.find_ollama())
            with mock.patch.object(ow.shutil, "which", return_value=str(other / "ollama.exe")):
                self.assertEqual(ow.find_ollama(), [str(other / "ollama.exe"), "serve"])
                (other / "ollama app.exe").touch()
                self.assertEqual(ow.find_ollama(), [str(other / "ollama app.exe"), "hidden"])
                (home / "ollama app.exe").touch()
                self.assertEqual(ow.find_ollama(), [str(home / "ollama app.exe"), "hidden"])

    def test_ollama_gets_the_settings_windows_has_now(self):
        env = ow.environment({"Path": "x", "OLLAMA_KV_CACHE_TYPE": "f16", "OLLAMA_OLD": "1", "HOME": "h"},
                             {"OLLAMA_KV_CACHE_TYPE": "q8_0"}, "ollama-dir")
        self.assertEqual(env, {"Path": "ollama-dir" + os.pathsep + "x", "OLLAMA_KV_CACHE_TYPE": "q8_0", "HOME": "h"})

    def test_opened_through_start_so_it_is_not_jars_child(self):
        with mock.patch.object(ow.subprocess, "run") as run, mock.patch.dict(os.environ, {"COMSPEC": "cmd.exe"}):
            ow.open_ollama(["/apps/Ollama/ollama app.exe", "hidden"])
        args, kw = run.call_args
        self.assertEqual(ow.subprocess.list2cmdline(args[0]),
                         'cmd.exe /d /c start "" /b "/apps/Ollama/ollama app.exe" hidden')
        self.assertEqual(kw["cwd"], "/apps/Ollama".replace("/", os.sep))


class InTheSupervisor(unittest.TestCase):
    def test_settings_come_from_config_and_status_reaches_the_dashboard(self):
        import json

        from server import supervise
        tmp = Path(tempfile.mkdtemp())
        (tmp / "data").mkdir()
        (tmp / "config.toml").write_text('[llm]\nollama_url = "http://localhost:5000"\n')
        with mock.patch.object(supervise, "ROOT", tmp):
            s = supervise.Supervisor()
            self.assertEqual(s.ollama.settings(), (True, "http://localhost:5000"))      # on unless turned off
            (tmp / "config.toml").write_text("[supervisor]\nstart_ollama = false\n")
            s.cfg = supervise.load_config()
            self.assertEqual(s.ollama.settings(), (False, ow.DEFAULT_URL))
            s.ollama.status = {"watching": True, "up": False, "problem": "Ollama is starting"}
            s.heartbeat()
            for _ in range(100):
                if (tmp / "data" / "supervisor.json").exists() and not s._writing.is_set():
                    break
                time.sleep(0.02)
            hb = json.loads((tmp / "data" / "supervisor.json").read_text())
        self.assertEqual(hb["ollama"]["problem"], "Ollama is starting")


@unittest.skipUnless(ow.WIN, "real Windows processes")
class OnWindows(unittest.TestCase):
    """The parts only Windows can answer for, with a stand-in program (never the real Ollama)."""

    NAME = "ollama-jar-test.exe"

    def kill(self):
        subprocess.run(["taskkill", "/IM", self.NAME, "/F"], capture_output=True)

    def test_ollama_survives_when_jar_is_stopped(self):
        folder = Path(tempfile.mkdtemp()) / "with space"
        folder.mkdir()
        shutil.copy(Path(os.environ["SystemRoot"]) / "System32" / "ping.exe", folder / self.NAME)
        self.addCleanup(self.kill)
        jar = subprocess.Popen([sys.executable, "-c", "import sys, time; from server import ollama_watch as ow; "
                                "ow.open_ollama(sys.argv[1:]); print('opened', flush=True); time.sleep(60)",
                                str(folder / self.NAME), "-n", "60", "127.0.0.1"], cwd=ROOT, stdout=subprocess.PIPE)
        self.assertEqual(jar.stdout.readline().strip(), b"opened")
        self.assertIn(self.NAME, ow.running())
        subprocess.run(["taskkill", "/PID", str(jar.pid), "/T", "/F"], capture_output=True, check=True)
        jar.communicate(timeout=30)
        self.assertIn(self.NAME, ow.running())
        self.kill()
        for _ in range(20):
            if self.NAME not in ow.running():
                break
            time.sleep(0.25)
        self.assertNotIn(self.NAME, ow.running())

    def test_reads_the_users_ollama_settings(self):
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "OLLAMA_JAR_TEST", 0, winreg.REG_SZ, "q8_0")
            try:
                self.assertEqual(ow.user_settings().get("OLLAMA_JAR_TEST"), "q8_0")
            finally:
                winreg.DeleteValue(k, "OLLAMA_JAR_TEST")

    def test_start_jar_script_has_no_syntax_errors(self):
        script = "$e = $null; [void][System.Management.Automation.Language.Parser]::ParseFile("\
                 f"'{ROOT / 'start-jar.ps1'}', [ref]$null, [ref]$e); $e | Out-String; exit $e.Count"
        r = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
