"""Battery polling cadence, settings retry and the battery log (v2.3.4).

There is no receiver here, so the watcher loop runs against a fake clock and scripted answers:
what is checked is *when* the battery is asked about (5 s while charging, 3 s retries after a
missing answer, 15 s otherwise), how rarely missing settings are re-read, and that the readings
the receiver gives end up in the log with a diagnosable shape.
"""
import re
import sys
import types
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
backend = SourceFileLoader("gravastar_battery_poll", str(ROOT / "gravastar-battery")).load_module()


# ---------------------------------------------------------------- pure scheduling helpers

def test_charging_is_polled_faster_than_discharging():
    assert backend.battery_poll_delay({"charging": "1"}, True, 0) == backend.BATTERY_POLL_CHARGING_SECONDS
    assert backend.battery_poll_delay({"charging": "0"}, True, 0) == backend.BATTERY_POLL_SECONDS
    assert backend.battery_poll_delay({"charging": "NA"}, True, 0) == backend.BATTERY_POLL_SECONDS
    assert backend.BATTERY_POLL_CHARGING_SECONDS < backend.BATTERY_POLL_SECONDS


def test_missing_answer_is_retried_quickly_but_not_forever():
    state = {"charging": "0"}
    delays = [backend.battery_poll_delay(state, False, misses) for misses in range(1, 8)]
    assert delays[:backend.BATTERY_RETRY_LIMIT - 1] == [backend.BATTERY_RETRY_SECONDS] * (backend.BATTERY_RETRY_LIMIT - 1)
    assert set(delays[backend.BATTERY_RETRY_LIMIT - 1:]) == {backend.BATTERY_POLL_SECONDS}


def test_settings_retry_slows_down_after_a_few_attempts():
    fast = backend.SETTINGS_RETRY_FAST_ATTEMPTS
    assert [backend.settings_retry_delay(n) for n in range(fast)] == [backend.SETTINGS_RETRY_SECONDS] * fast
    assert backend.settings_retry_delay(fast) == backend.SETTINGS_RETRY_SLOW_SECONDS
    assert backend.settings_retry_delay(fast + 10) == backend.SETTINGS_RETRY_SLOW_SECONDS


def test_known_settings_survive_a_failed_retry(monkeypatch):
    answers = {"report_rate": 1000, "motion_sync": None, "lod": None}
    monkeypatch.setattr(
        backend, "read_setting_field",
        lambda fd, field, fast=False, flush=True: next(
            (v for k, v in answers.items() if backend.CONTROL_FIELDS[k] == field), None),
    )
    state = {key: "-" for key in backend.SETTING_READ_KEYS}
    state["motion_sync"] = "1"            # read earlier
    backend.get_setting_values(None, state, keep_known=True)
    assert state["report_rate"] == "1000"
    assert state["motion_sync"] == "1"    # the silent answer did not blank it
    assert state["lod"] == "-"
    backend.get_setting_values(None, state)   # default behaviour is unchanged: blank on failure
    assert state["motion_sync"] == "-"


# ---------------------------------------------------------------- the battery log

def log_lines(path):
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def test_log_line_format():
    assert backend.battery_log_line((60, 1, 4100), "2026-11-26 10:00:00") == \
        "2026-11-26 10:00:00 pct=60 charging=1 mV=4100"
    assert backend.battery_log_line(None, "2026-11-26 10:00:00") == "2026-11-26 10:00:00 no-answer"


def test_log_writes_changes_and_heartbeats_only(tmp_path):
    path = tmp_path / "battery-log.txt"
    memo = {}
    write = lambda reading, now: backend.log_battery_sample(reading, memo, now=now, wall=0, path=path)

    assert write((60, 0, 3900), 0.0) is True            # first sample
    assert write((60, 0, 3902), 5.0) is False           # noise only
    assert write((60, 0, 3905), 10.0) is False
    assert write((60, 1, 3905), 15.0) is True           # charging flag changed
    assert write((60, 1, 3990), 20.0) is True           # voltage moved by more than the step
    assert write((60, 1, 3992), 25.0) is False
    assert write((61, 1, 3992), 30.0) is True           # percentage changed
    assert write(None, 35.0) is True                    # the answer went missing
    assert write(None, 40.0) is False                   # still missing: nothing new
    assert write((61, 1, 3992), 45.0) is True           # and came back
    assert write((61, 1, 3993), 45.0 + backend.BATTERY_LOG_HEARTBEAT) is True   # heartbeat
    lines = log_lines(path)
    assert len(lines) == 7
    assert all(re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d (pct=\d+ charging=[01] mV=\d+|no-answer)$", line)
               for line in lines)
    assert lines[2].endswith("pct=60 charging=1 mV=3990")
    assert lines[4].endswith("no-answer")


def test_log_voltage_step_is_measured_from_the_last_written_value(tmp_path):
    path = tmp_path / "log.txt"
    memo = {}
    step = backend.BATTERY_LOG_MV_STEP
    assert backend.log_battery_sample((50, 1, 4000), memo, now=0, wall=0, path=path)
    # Many small moves that never add up to a step against the last *written* value stay silent...
    assert not backend.log_battery_sample((50, 1, 4000 + step - 1), memo, now=1, wall=0, path=path)
    # ...a slow drift does get written once it is a full step away.
    assert backend.log_battery_sample((50, 1, 4000 + step), memo, now=2, wall=0, path=path)
    assert len(log_lines(path)) == 2


def test_log_is_trimmed_to_the_newest_lines(tmp_path, monkeypatch):
    path = tmp_path / "log.txt"
    monkeypatch.setattr(backend, "BATTERY_LOG_MAX_BYTES", 400)
    monkeypatch.setattr(backend, "BATTERY_LOG_KEEP", 5)
    memo = {}
    for index in range(60):
        backend.log_battery_sample((index % 100, 0, 3800), memo, now=float(index), wall=index, path=path)
    lines = log_lines(path)
    assert 1 <= len(lines) <= 12
    assert lines[-1].split()[2] == "pct=59"                 # the newest sample is never lost
    assert path.stat().st_size <= 400 + 80


def test_log_never_raises_when_the_disk_misbehaves(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    memo = {}
    assert backend.log_battery_sample((60, 0, 3900), memo, now=0, wall=0, path=blocker / "log.txt") is False
    assert backend.log_battery_note("usb-add", path=blocker / "log.txt") is False
    assert memo == {}        # a failed write is retried at the next poll


def test_log_note_marks_usb_events(tmp_path):
    path = tmp_path / "log.txt"
    assert backend.log_battery_note("usb-add", wall=0, path=path) is True
    assert log_lines(path)[0].endswith(" event=usb-add")


def test_battery_log_command_prints_the_file(tmp_path, monkeypatch, capsys):
    path = tmp_path / "log.txt"
    monkeypatch.setattr(backend, "BATTERY_LOG", path)
    assert backend.battery_log_command() == 1
    assert "No battery log yet" in capsys.readouterr().out
    path.write_text("2026-11-26 10:00:00 pct=60 charging=1 mV=4100\n", encoding="utf-8")
    assert backend.battery_log_command() == 0
    assert capsys.readouterr().out.strip() == "2026-11-26 10:00:00 pct=60 charging=1 mV=4100"
    monkeypatch.setattr(sys, "argv", ["gravastar-battery", "--battery-log"])
    assert backend.main() == 0
    assert "pct=60" in capsys.readouterr().out


def test_battery_log_message_has_a_polish_translation():
    english = "No battery log yet. It fills in while the monitor service runs."
    assert english in backend.TRANSLATIONS["pl"]


# ---------------------------------------------------------------- the watcher loop on a fake clock

class StopLoop(Exception):
    pass


class FakeWorld:
    """Fake clock + scripted receiver. select() advances the clock by its timeout."""

    def __init__(self, battery, settings_ok=True, limit=400.0):
        self.now = 1000.0
        self.start = self.now
        self.limit = limit
        self.battery = battery          # callable(t) -> reading tuple or None
        self.settings_ok = settings_ok
        self.battery_polls = []         # times of the periodic (fast) queries
        self.settings_calls = []        # times of every get_setting_values call

    def monotonic(self):
        return self.now

    def select(self, read, write, other, timeout=None):
        self.now += 1.0 if timeout is None else timeout
        if self.now - self.start > self.limit:
            raise StopLoop()
        return [], [], []

    def read_battery(self, fd, fast=False, flush=True):
        reading = self.battery(self.now - self.start)
        if fast:
            self.battery_polls.append(self.now - self.start)
        if reading is None:
            if fast:
                return None
            raise RuntimeError("no answer")
        return reading

    def get_setting_values(self, fd, state, fast=True, keep_known=False):
        self.settings_calls.append(self.now - self.start)
        for key in backend.SETTING_READ_KEYS:
            state[key] = "1" if self.settings_ok else "-"


def run_watcher(monkeypatch, tmp_path, world):
    receiver = tmp_path / "hidraw-fake"
    receiver.write_bytes(b"")
    fake_time = types.SimpleNamespace(
        monotonic=world.monotonic, sleep=lambda s: None,
        time=lambda: 1_700_000_000.0 + (world.now - world.start),
        strftime=backend.time.strftime, localtime=backend.time.localtime)
    monkeypatch.setattr(backend, "time", fake_time)
    monkeypatch.setattr(backend, "BATTERY_SHOWN_FILE", tmp_path / "battery-shown.json")
    monkeypatch.setattr(backend.select, "select", world.select)
    monkeypatch.setattr(backend, "BATTERY_LOG", tmp_path / "battery-log.txt")
    monkeypatch.setattr(backend, "identify_mouse", lambda fd, fast=False: (0x12, 0x01))
    monkeypatch.setattr(backend, "read_current_dpi", lambda *a, **k: None)
    monkeypatch.setattr(backend, "read_battery", world.read_battery)
    monkeypatch.setattr(backend, "get_setting_values", world.get_setting_values)
    monkeypatch.setattr(backend, "get_light_settings", lambda *a, **k: None)
    monkeypatch.setattr(backend, "write_state", lambda state: None)

    def no_uevents():
        raise OSError("not in tests")
    monkeypatch.setattr(backend, "open_uevent_monitor", no_uevents)
    state = backend.initial_state()
    with pytest.raises(StopLoop):
        backend.watch_one_receiver(receiver, "f548", state)
    return state


def gaps(times):
    return [round(b - a, 3) for a, b in zip(times, times[1:])]


def test_watcher_polls_every_five_seconds_while_charging(monkeypatch, tmp_path):
    world = FakeWorld(lambda t: (60, 1, 4100), limit=60.0)
    run_watcher(monkeypatch, tmp_path, world)
    assert len(world.battery_polls) >= 8
    assert set(gaps(world.battery_polls)) == {backend.BATTERY_POLL_CHARGING_SECONDS}


def test_watcher_polls_every_fifteen_seconds_on_battery(monkeypatch, tmp_path):
    world = FakeWorld(lambda t: (60, 0, 3900), limit=120.0)
    run_watcher(monkeypatch, tmp_path, world)
    assert len(world.battery_polls) >= 6
    assert set(gaps(world.battery_polls)) == {backend.BATTERY_POLL_SECONDS}


def test_watcher_speeds_up_when_the_cable_goes_in_and_slows_down_when_it_comes_out(monkeypatch, tmp_path):
    def battery(t):
        return (60, 1 if 40 <= t < 100 else 0, 4000)
    world = FakeWorld(battery, limit=180.0)
    run_watcher(monkeypatch, tmp_path, world)
    # While charging (polls decided from a charging reading) the gap is 5 s, afterwards 15 s again.
    during = [b - a for a, b in zip(world.battery_polls, world.battery_polls[1:]) if 45 <= a < 100]
    after = [b - a for a, b in zip(world.battery_polls, world.battery_polls[1:]) if a >= 110]
    assert during and set(during) == {backend.BATTERY_POLL_CHARGING_SECONDS}
    assert after and set(after) == {backend.BATTERY_POLL_SECONDS}


def test_watcher_retries_a_missing_answer_quickly_then_backs_off(monkeypatch, tmp_path):
    world = FakeWorld(lambda t: None, limit=120.0)
    run_watcher(monkeypatch, tmp_path, world)
    retry = backend.BATTERY_RETRY_SECONDS
    # the start-up read already counted as the first miss, so (limit - 1) quick retries follow
    quick = backend.BATTERY_RETRY_LIMIT - 1
    assert world.battery_polls[0] == retry
    assert gaps(world.battery_polls)[:quick - 1] == [retry] * (quick - 1)
    assert gaps(world.battery_polls)[quick - 1:quick + 2] == [backend.BATTERY_POLL_SECONDS] * 3


def test_watcher_returns_to_fast_polling_after_the_mouse_wakes_up(monkeypatch, tmp_path):
    world = FakeWorld(lambda t: None if t < 20 else (50, 0, 3800), limit=80.0)
    run_watcher(monkeypatch, tmp_path, world)
    answered = [t for t in world.battery_polls if t >= 20]
    assert answered
    assert set(gaps(answered)) <= {backend.BATTERY_POLL_SECONDS}


def test_watcher_rereads_unknown_settings_rarely(monkeypatch, tmp_path):
    world = FakeWorld(lambda t: (60, 0, 3900), settings_ok=False, limit=260.0)
    run_watcher(monkeypatch, tmp_path, world)
    retries = world.settings_calls[1:]          # the first call is the start-up read
    assert retries[0] == backend.SETTINGS_RETRY_SECONDS
    fast = backend.SETTINGS_RETRY_FAST_ATTEMPTS
    assert gaps(retries)[:fast - 1] == [backend.SETTINGS_RETRY_SECONDS] * (fast - 1)
    assert gaps(retries)[fast - 1] == backend.SETTINGS_RETRY_SLOW_SECONDS
    # far fewer attempts than the 17 a fixed 15 s cadence would make in 260 s
    assert len(retries) <= 7


def test_watcher_does_not_reread_known_settings(monkeypatch, tmp_path):
    world = FakeWorld(lambda t: (60, 0, 3900), settings_ok=True, limit=120.0)
    run_watcher(monkeypatch, tmp_path, world)
    assert world.settings_calls == [0.0]


def test_watcher_logs_what_the_receiver_reports(monkeypatch, tmp_path):
    def battery(t):
        if t < 30:
            return (60, 0, 3900)
        return (60, 1, 4150) if t < 60 else (66, 0, 4000)
    world = FakeWorld(battery, limit=90.0)
    run_watcher(monkeypatch, tmp_path, world)
    lines = log_lines(tmp_path / "battery-log.txt")
    text = "\n".join(lines)
    assert "pct=60 charging=0 mV=3900" in text
    assert "pct=60 charging=1 mV=4150" in text
    assert "pct=66 charging=0 mV=4000" in text
    # one line per change, not one per poll
    assert len(lines) < len(world.battery_polls)


# ---------------------------------------------------------------- source wiring

def test_watcher_source_uses_the_adaptive_helpers():
    source = (ROOT / "gravastar-battery").read_text(encoding="utf-8")
    loop = source.split("def watch_one_receiver", 1)[1].split("def watch_main", 1)[0]
    assert "battery_poll_delay(" in loop
    assert "log_battery_sample(" in loop
    assert "settings_retry_delay(" in loop
    assert "log_battery_note(" in loop
    assert "next_battery_poll = time.monotonic() + BATTERY_POLL_SECONDS" not in loop


def test_battery_reading_path_is_unchanged_since_v1_11():
    """The charging complaint was checked against v1.11.10: the report parsing stays as it was."""
    source = (ROOT / "gravastar-battery").read_text(encoding="utf-8")
    body = source.split("def read_battery", 1)[1].split("STATE_KEYS", 1)[0]
    assert "percentage = response[6]" in body
    assert "charging = response[7]" in body
    assert "voltage_mv = (response[8] << 8) | response[9]" in body
    assert "timeout=0.14 if fast else 0.9" in body
