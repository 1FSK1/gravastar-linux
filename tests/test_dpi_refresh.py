"""How quickly and how reliably a DPI change reaches the cache file (v2.5.2).

There is no receiver here. The pieces are checked on their own (the schedule of follow-up reads, the
event handler, the retry) and the watcher loop runs against a fake clock and a scripted mouse:
a button press whose first answer is still the old value, a burst of presses, and a change that
never produced an event at all must all end with the right DPI in the cache.
"""
import os
import types
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
backend = SourceFileLoader("gravastar_battery_dpi", str(ROOT / "gravastar-battery")).load_module()
GRADES = backend.DPI_GRADES[0x01]


def event_report(event_id=backend.DPI_EVENT_ID):
    report = bytearray(backend.REPORT_SIZE)
    report[0] = 0x08
    report[1] = event_id
    report[16] = (0x4D - sum(report[1:16])) & 0xFF
    return bytes(report)


def reading(value):
    return GRADES.index(value), value


# ---------------------------------------------------------------- the schedule

def test_constants_make_the_follow_ups_quicker_than_a_second():
    assert backend.EVENT_DEBOUNCE_SECONDS <= 0.06
    assert 0 < backend.DPI_RECHECK_SECONDS <= 0.3
    assert backend.DPI_RECHECKS >= 2
    assert backend.DPI_POLL_SECONDS >= 5.0           # a safety net, not a second battery poll


def test_quiet_refresher_only_waits_for_the_periodic_read():
    refresher = backend.DpiRefresher(100.0)
    assert refresher.due_in(100.0) == backend.DPI_POLL_SECONDS
    assert refresher.due_in(100.0 + backend.DPI_POLL_SECONDS + 5) == 0.0
    assert refresher.take_due(100.0 + backend.DPI_POLL_SECONDS - 0.001) is False
    assert refresher.take_due(100.0 + backend.DPI_POLL_SECONDS) is True
    assert refresher.due_in(100.0 + backend.DPI_POLL_SECONDS) == backend.DPI_POLL_SECONDS


def test_an_event_schedules_follow_up_reads_and_nothing_more():
    refresher = backend.DpiRefresher(10.0)
    refresher.event(10.0)
    step = backend.DPI_RECHECK_SECONDS
    assert refresher.due_in(10.0) == pytest.approx(step)
    assert refresher.take_due(10.0 + step / 2) is False
    taken = []
    now = 10.0
    for _ in range(backend.DPI_RECHECKS + 3):
        now += step
        taken.append(refresher.take_due(now))
    assert taken[:backend.DPI_RECHECKS] == [True] * backend.DPI_RECHECKS
    assert not any(taken[backend.DPI_RECHECKS:])
    assert refresher.recheck_at is None


def test_a_new_event_restarts_the_follow_ups():
    refresher = backend.DpiRefresher(0.0)
    refresher.event(1.0)
    assert refresher.take_due(1.0 + backend.DPI_RECHECK_SECONDS)       # one of two used
    refresher.event(1.4)
    assert refresher.rechecks_left == backend.DPI_RECHECKS
    assert refresher.due_in(1.4) == pytest.approx(backend.DPI_RECHECK_SECONDS)


def test_every_read_pushes_the_periodic_read_back():
    refresher = backend.DpiRefresher(0.0)
    refresher.read_done(7.0)
    assert refresher.next_poll == 7.0 + backend.DPI_POLL_SECONDS


# ---------------------------------------------------------------- refresh_dpi

class Answers:
    """read_current_dpi stand-in that answers from a list (None = silent mouse)."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = 0

    def __call__(self, fd, mid, fast=False, flush=True):
        self.calls += 1
        return self.answers.pop(0) if self.answers else None


@pytest.fixture
def writes(monkeypatch):
    seen = []
    monkeypatch.setattr(backend, "write_state", lambda state: seen.append(state.get("dpi")))
    return seen


def test_refresh_retries_once_when_the_first_answer_is_missing(monkeypatch, writes):
    monkeypatch.setattr(backend, "read_current_dpi", Answers(None, reading(1600)))
    state = {"dpi": "800"}
    assert backend.refresh_dpi(0, state, 1, attempts=2) is True
    assert state["dpi"] == "1600" and writes == ["1600"]


def test_refresh_with_one_attempt_gives_up_and_keeps_the_old_value(monkeypatch, writes):
    answers = Answers(None, reading(1600))
    monkeypatch.setattr(backend, "read_current_dpi", answers)
    state = {"dpi": "800"}
    assert backend.refresh_dpi(0, state, 1, attempts=1) is False
    assert state["dpi"] == "800" and writes == [] and answers.calls == 1


def test_the_cache_is_rewritten_for_a_change_but_not_for_a_repeat(monkeypatch, writes):
    monkeypatch.setattr(backend, "read_current_dpi", lambda *a, **k: reading(1600))
    state = {"dpi": "1600"}
    backend.refresh_dpi(0, state, 1)
    assert writes == []                               # same value: nothing to publish
    backend.refresh_dpi(0, state, 1, force_write=True)
    assert writes == ["1600"]                         # an event always publishes
    state["dpi"] = "800"
    backend.refresh_dpi(0, state, 1)
    assert writes == ["1600", "1600"]                 # a change does


def test_the_change_is_announced_in_the_log(monkeypatch, writes, capsys):
    monkeypatch.setattr(backend, "read_current_dpi", lambda *a, **k: reading(3200))
    backend.refresh_dpi(0, {"dpi": "1600"}, 1)
    assert "1600 -> 3200 DPI" in capsys.readouterr().out


# ---------------------------------------------------------------- the event handler

def test_event_reads_at_once_and_schedules_the_follow_ups(monkeypatch, writes):
    monkeypatch.setattr(backend, "read_current_dpi", Answers(reading(3200)))
    refresher = backend.DpiRefresher(0.0)
    state = {"dpi": "1600"}
    last = backend.handle_hid_data_report(event_report(), state, 0, 1, 0.0, refresher)
    assert state["dpi"] == "3200" and writes == ["3200"]
    assert last > 0.0                                   # the debounce clock moved on
    assert refresher.recheck_at is not None and refresher.rechecks_left == backend.DPI_RECHECKS


def test_a_press_inside_the_debounce_is_not_lost(monkeypatch, writes):
    answers = Answers(reading(3200))
    monkeypatch.setattr(backend, "read_current_dpi", answers)
    refresher = backend.DpiRefresher(0.0)
    state = {"dpi": "1600"}
    now = backend.time.monotonic()
    last = backend.handle_hid_data_report(event_report(), state, 0, 1, now, refresher)   # just handled one
    assert last == now and answers.calls == 0          # skipped by the debounce...
    assert refresher.recheck_at is not None            # ...but a follow-up read is booked
    assert refresher.rechecks_left == backend.DPI_RECHECKS


def test_other_reports_are_ignored(monkeypatch, writes):
    answers = Answers(reading(3200))
    monkeypatch.setattr(backend, "read_current_dpi", answers)
    refresher = backend.DpiRefresher(0.0)
    for report in (event_report(0x0B), event_report()[:10], b"", bytes(17)):
        assert backend.handle_hid_data_report(report, {"dpi": "1600"}, 0, 1, 5.0, refresher) == 5.0
    broken = bytearray(event_report())
    broken[16] ^= 0xFF
    assert backend.handle_hid_data_report(bytes(broken), {"dpi": "1600"}, 0, 1, 5.0, refresher) == 5.0
    assert answers.calls == 0 and refresher.recheck_at is None


def test_handler_still_works_without_a_refresher(monkeypatch, writes):
    monkeypatch.setattr(backend, "read_current_dpi", Answers(reading(2400)))
    state = {"dpi": "800"}
    backend.handle_hid_data_report(event_report(), state, 0, 1, 0.0)
    assert state["dpi"] == "2400"


# ---------------------------------------------------------------- the watcher loop on a fake clock

class StopLoop(Exception):
    pass


class MouseWorld:
    """Fake clock, scripted mouse. `register(t)` is the DPI the mouse answers with at time t."""

    def __init__(self, register, events=(), limit=60.0):
        self.now = 1000.0
        self.start = self.now
        self.register = register
        self.events = sorted(events)         # times at which an 08 0A report is waiting
        self.limit = limit
        self.fd = None
        self.reads = []                      # times of every DPI register read
        self.published = []                  # (time, dpi) for every write_state

    def t(self):
        return self.now - self.start

    def monotonic(self):
        return self.now

    def select(self, read, write, other, timeout=None):
        self.fd = read[0]
        if self.events and self.events[0] <= self.t() + 1e-9:
            self.events.pop(0)
            return [self.fd], [], []
        step = 1.0 if timeout is None else timeout
        if self.events:
            step = min(step, max(0.0, self.events[0] - self.t()))
        self.now += step
        if self.t() > self.limit:
            raise StopLoop()
        return [], [], []

    def read_current_dpi(self, fd, mid, fast=False, flush=True):
        self.reads.append(round(self.t(), 3))
        return reading(self.register(self.t()))


def run_mouse(monkeypatch, tmp_path, world):
    receiver = tmp_path / "hidraw-fake"
    receiver.write_bytes(b"")
    fake_time = types.SimpleNamespace(
        monotonic=world.monotonic, sleep=lambda s: None,
        time=lambda: 1_700_000_000.0 + world.t(),
        strftime=backend.time.strftime, localtime=backend.time.localtime)
    real_read = os.read
    opened = []

    def fake_read(fd, size):
        if opened and fd == opened[0]:
            return event_report()
        return real_read(fd, size)

    real_open = os.open

    def fake_open(path, flags, *args, **kwargs):
        fd = real_open(path, flags, *args, **kwargs)
        if str(path) == str(receiver):
            opened.append(fd)
        return fd

    monkeypatch.setattr(backend, "time", fake_time)
    monkeypatch.setattr(backend.os, "read", fake_read)
    monkeypatch.setattr(backend.os, "open", fake_open)
    monkeypatch.setattr(backend, "BATTERY_SHOWN_FILE", tmp_path / "battery-shown.json")
    monkeypatch.setattr(backend, "BATTERY_LOG", tmp_path / "battery-log.txt")
    monkeypatch.setattr(backend.select, "select", world.select)
    monkeypatch.setattr(backend, "identify_mouse", lambda fd, fast=False: (0x12, 0x01))
    monkeypatch.setattr(backend, "read_current_dpi", world.read_current_dpi)
    monkeypatch.setattr(backend, "read_battery", lambda fd, fast=False, flush=True: (60, 0, 3900))
    monkeypatch.setattr(backend, "get_setting_values",
                        lambda fd, state, fast=True, keep_known=False:
                        state.update({key: "1" for key in backend.SETTING_READ_KEYS}))
    monkeypatch.setattr(backend, "get_light_settings", lambda *a, **k: None)
    monkeypatch.setattr(backend, "write_state",
                        lambda state: world.published.append((round(world.t(), 3), state.get("dpi"))))
    monkeypatch.setattr(backend, "open_uevent_monitor", lambda: (_ for _ in ()).throw(OSError("not in tests")))
    state = backend.initial_state()
    try:
        with pytest.raises(StopLoop):
            backend.watch_one_receiver(receiver, "f548", state)
    finally:
        for fd in opened:
            try:
                os.close(fd)
            except OSError:
                pass
    return state


def test_a_press_is_published_at_the_moment_it_happens(monkeypatch, tmp_path):
    world = MouseWorld(lambda t: 1600 if t < 5.0 else 3200, events=[5.0], limit=12.0)
    state = run_mouse(monkeypatch, tmp_path, world)
    assert state["dpi"] == "3200"
    assert (5.0, "3200") in world.published            # same instant as the event, no polling delay


def test_a_late_answer_is_corrected_by_the_follow_up_read(monkeypatch, tmp_path):
    # the mouse still reports the old level right after the press and settles 0.1 s later
    world = MouseWorld(lambda t: 1600 if t < 5.1 else 3200, events=[5.0], limit=12.0)
    state = run_mouse(monkeypatch, tmp_path, world)
    assert state["dpi"] == "3200"
    published = [dpi for t, dpi in world.published if t >= 5.0]
    assert published[0] == "1600" and "3200" in published
    first_good = min(t for t, dpi in world.published if t >= 5.0 and dpi == "3200")
    assert first_good - 5.0 <= backend.DPI_RECHECK_SECONDS + 0.01


def test_a_burst_of_presses_ends_on_the_last_level(monkeypatch, tmp_path):
    steps = [(0.0, 800), (5.00, 1200), (5.03, 1600), (5.06, 2400)]

    def register(t):
        return [value for start, value in steps if t >= start][-1]

    # the events are closer together than the debounce: the later ones get no read of their own
    world = MouseWorld(register, events=[5.0, 5.03, 5.06], limit=12.0)
    state = run_mouse(monkeypatch, tmp_path, world)
    assert state["dpi"] == "2400"
    assert [dpi for t, dpi in world.published if t > 5.06][-1] == "2400"


def test_a_change_without_any_event_is_found_by_the_periodic_read(monkeypatch, tmp_path):
    world = MouseWorld(lambda t: 800 if t < 20.0 else 1200, events=[], limit=60.0)
    state = run_mouse(monkeypatch, tmp_path, world)
    assert state["dpi"] == "1200"
    seen = min(t for t, dpi in world.published if dpi == "1200")
    assert 20.0 <= seen <= 20.0 + backend.DPI_POLL_SECONDS + 0.5


def test_a_quiet_mouse_is_not_polled_more_than_the_period_allows(monkeypatch, tmp_path):
    world = MouseWorld(lambda t: 800, events=[], limit=100.0)
    run_mouse(monkeypatch, tmp_path, world)
    periodic = [t for t in world.reads if t > 0.0]
    assert periodic, "the safety read never ran"
    gaps = [round(b - a, 2) for a, b in zip(periodic, periodic[1:])]
    assert min(gaps) >= backend.DPI_POLL_SECONDS - 0.01
    assert len(periodic) <= 100 / backend.DPI_POLL_SECONDS + 1


# ---------------------------------------------------------------- the cache file

def test_state_file_is_replaced_atomically_without_waiting_for_the_disk(tmp_path, monkeypatch):
    monkeypatch.setattr(backend, "STATE_DIR", tmp_path)
    monkeypatch.setattr(backend, "STATE_FILE", tmp_path / "state.txt")

    def no_fsync(fd):
        raise AssertionError("write_state must not fsync: it only delays the widget")
    monkeypatch.setattr(backend.os, "fsync", no_fsync)
    state = backend.initial_state()
    state["dpi"] = "3200"
    backend.write_state(state)
    text = (tmp_path / "state.txt").read_text(encoding="utf-8")
    assert text.endswith("\n") and text.split()[5] == "3200"
    assert [p.name for p in tmp_path.iterdir()] == ["state.txt"]       # no temporary file is left


# ---------------------------------------------------------------- how the widget and the app read it

UI = ROOT / "package/contents/ui"


def test_widget_reads_the_cache_with_a_one_shot_cat_not_the_python_client():
    main = (UI / "main.qml").read_text(encoding="utf-8")
    block = main[main.index("id: batterySource"):main.index("id: commandSource")]
    assert "gravastar-battery --cached" not in block      # a Python start per poll was the slow part
    assert 'cat \\"$HOME/.cache/gravastar-battery/state.txt\\"' in block
    assert 'echo \\"ERR no-cache\\"' in block
    assert "interval: 0" in block                         # one-shot reads, started by the timer
    assert "batterySource.finished(sourceName)" in block
    # every read has its own command text, so the engine can never hand back an old answer
    assert "batterySource.serial" in block and '" # " + batterySource.serial' in block
    # a lost answer must not stop the polling for good
    assert "now - batterySource.startedAt < 2000" in block


def test_widget_polls_fast_only_while_somebody_is_looking():
    main = (UI / "main.qml").read_text(encoding="utf-8")
    block = main[main.index("// ---- cache poll"):main.index("// ---- end cache poll ----")]
    # v2.7.1: 0.3 s while the popup (or the built-in window) is open, 5 s while only the icon is shown
    assert "(root.expanded && !root.settingsLaunching) || settingsWindow.visible" in block
    timer = block[block.index("id: cachePoll"):]
    assert "interval: root.watched ? 300 : 5000" in timer
    assert "repeat: true" in timer and "triggeredOnStart: true" in timer and "running: true" in timer
    assert "onTriggered: batterySource.poll()" in timer


def test_the_app_has_no_widget_only_poller_and_reads_the_file_every_tenth_of_a_second():
    app = (ROOT / "app/qml/Main.qml").read_text(encoding="utf-8")
    assert "cachePoll" not in app and "batterySource.poll" not in app
    assert "function finished(sourceName) { }" in app     # the stand-in for the handler's first call
    shim = SourceFileLoader("gravastar_settings_dpi", str(ROOT / "app/gravastar_settings.py")).load_module()
    assert shim.CACHE_POLL_MS == 100
