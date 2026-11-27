"""v2.5.1: the vendor's battery smoothing (HIDUsb.dll) ported into the daemon.

The vendor DLL does not show the receiver's percentage as it is. A timer moves the shown value
towards a level derived from the voltage: +1 point per 10 s while charging (and per 300 s once the
level is 95+ and 85 is shown), -1 per 10 s on battery, 100 only after the receiver reports 100.
These tests replay the real log of the user's M1 Pro and check the numbers worked out by hand
from the disassembly.
"""
import json
import re
import shutil
import subprocess
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "gravastar-battery"
backend = SourceFileLoader("gravastar_battery_optimizer", str(BACKEND)).load_module()
SOURCE = BACKEND.read_text(encoding="utf-8")
UI = ROOT / "package/contents/ui"
PACKAGE_MAIN = (UI / "main.qml").read_text(encoding="utf-8")
APP_MAIN = (ROOT / "app/qml/Main.qml").read_text(encoding="utf-8")
LOGIC = (UI / "Logic.js").read_text(encoding="utf-8")

node = shutil.which("node")
needs_node = pytest.mark.skipif(node is None, reason="node is not installed")

TABLE = backend.BATTERY_TABLES[0x01]
# (pct, charging, mV) exactly as the receiver reported them in ~/.cache/gravastar-battery/battery-log.txt
USER_LOG = [
    (80, 0, 4017), (80, 0, 4017), (75, 0, 4009),                 # on battery
    (95, 1, 4118), (95, 1, 4130), (95, 1, 4143), (95, 1, 4155),   # cable in: percentage frozen at 95
    (95, 1, 4164), (95, 1, 4172), (95, 1, 4176), (95, 1, 4172), (95, 1, 4176),
]


def run(optimizer, reports, end):
    """Feed (seconds, reading) pairs and tick exactly when the timer is due; return {seconds: shown}."""
    pending = sorted(reports, key=lambda item: item[0])
    timeline = {}
    t = 0.0
    index = 0
    while t <= end:
        while index < len(pending) and pending[index][0] <= t:
            optimizer.update(pending[index][1], t)
            index += 1
        optimizer.tick(t)
        timeline[t] = optimizer.shown
        next_tick = optimizer.last_tick + optimizer.interval if optimizer.armed else float("inf")
        next_report = pending[index][0] if index < len(pending) else float("inf")
        following = min(next_tick, next_report)
        if following == float("inf"):
            break
        t = following
    return timeline


def at_next_tick(optimizer):
    """Run the timer function at the exact moment it is due; return that moment."""
    moment = optimizer.last_tick + optimizer.interval
    optimizer.tick(moment)
    return moment


# ------------------------------------------------------------------ voltage -> level

def test_the_tables_are_the_config_ini_ones():
    assert backend.BATTERY_TABLES[0x02] == backend.BATTERY_TABLE_M2
    assert backend.BATTERY_TABLES[0x02][1:4] == (3420, 3480, 3540)           # Config.ini [Drive1] = MID 02
    for mid in (0x01, 0x03, 0x04, 0x05):
        assert backend.BATTERY_TABLES[mid][1:4] == (3170, 3230, 3300)        # [Drive2..5]
    for table in backend.BATTERY_TABLES.values():
        assert len(table) == 21 and list(table) == sorted(table)
        assert table[0] == 3050 and table[20] == 4110


@pytest.mark.parametrize("mv,expected", [
    (4017, 79), (4009, 77), (4000, 75), (4019, 79), (4020, 80),
    (3050, 1), (3049, 1), (3600, 20), (3300, 16),   # 3300 would be 15; the vendor turns 15 into 16
    (3170, 5), (3230, 10), (4109, 99),
])
def test_level_from_voltage_matches_the_vendor_formula(mv, expected):
    assert backend.battery_level_from_voltage(TABLE, mv, 0) == expected


def test_full_voltage_is_100_unless_charging():
    assert backend.battery_level_from_voltage(TABLE, 4110, 0) == 100
    assert backend.battery_level_from_voltage(TABLE, 4300, 0) == 100
    assert backend.battery_level_from_voltage(TABLE, 4110, 1) == 99
    assert backend.battery_level_from_voltage(TABLE, 4176, 1) == 99
    assert backend.battery_level_from_voltage(TABLE, 4176, 2) == 100      # only the flag value 1 counts


def test_the_vendor_never_returns_0_or_15():
    levels = {backend.battery_level_from_voltage(TABLE, mv, 0) for mv in range(2500, 4300)}
    assert 0 not in levels and 15 not in levels
    assert 16 in levels and 1 in levels


def test_the_m2_table_differs_in_the_low_range_only():
    m2 = backend.BATTERY_TABLES[0x02]
    assert backend.battery_level_from_voltage(m2, 3500, 0) == 11           # 5*2 + (3500-3480)//12
    assert backend.battery_level_from_voltage(TABLE, 3500, 0) == 18        # 5*3 + (3500-3300)//60
    for mv in range(3600, 4130):
        assert backend.battery_level_from_voltage(m2, mv, 0) == backend.battery_level_from_voltage(TABLE, mv, 0)


# ------------------------------------------------------------------ charging

def test_charging_rises_one_point_every_ten_seconds_then_every_five_minutes():
    # the user's real case: 75 % shown, the receiver jumps to 95 and stays there, voltage 4118+ mV
    optimizer = backend.BatteryOptimizer(TABLE)
    optimizer.shown = 75
    reports = [(float(t), (95, 1, 4118 + t // 20)) for t in range(0, 4200, 5)]
    timeline = run(optimizer, reports, end=4100.0)
    assert optimizer.target == 99                    # 4118 mV or more while charging
    assert timeline[0.0] == 76                       # the first tick follows the first report at once
    assert timeline[10.0] == 77 and timeline[50.0] == 81
    assert timeline[90.0] == 85                      # +1 per 10 s while the level is more than 10 ahead
    assert timeline[100.0] == 86                     # 85 shown and level 99: the slow regime starts
    assert timeline[395.0] == 86 and timeline[400.0] == 87      # then +1 per 300 s
    assert timeline[700.0] == 88
    values = [timeline[t] for t in sorted(timeline)]
    assert values == sorted(values)


def test_charging_climbs_to_99_and_stops_there_without_a_100_report():
    optimizer = backend.BatteryOptimizer(TABLE)
    optimizer.shown = 97
    optimizer.update((95, 1, 4176), 0.0)
    for _ in range(40):
        at_next_tick(optimizer)
    assert optimizer.shown == 99
    assert optimizer.target == 99


def test_100_is_shown_only_after_ten_ticks_of_a_100_report():
    optimizer = backend.BatteryOptimizer(TABLE)
    optimizer.shown = 99
    optimizer.update((100, 1, 4176), 0.0)
    assert optimizer.armed and optimizer.interval == backend.OPTIMIZER_FULL_TICK_SECONDS
    seen = []
    for _ in range(12):
        at_next_tick(optimizer)
        seen.append(optimizer.shown)
        if optimizer.shown == 100:
            break
    assert seen == [99] * 9 + [100]                  # the 10th tick publishes 100
    assert optimizer.full_ticks == 0
    assert optimizer.interval == backend.OPTIMIZER_SLOW_SECONDS


def test_a_report_below_100_resets_the_full_counter():
    optimizer = backend.BatteryOptimizer(TABLE)
    optimizer.shown = 99
    optimizer.update((100, 1, 4176), 0.0)
    for _ in range(5):
        at_next_tick(optimizer)
    assert optimizer.full_ticks == 5
    optimizer.update((95, 1, 4176), 1.0)
    at_next_tick(optimizer)
    assert optimizer.full_ticks == 0 and optimizer.shown == 99


# ------------------------------------------------------------------ on battery

def test_on_battery_the_shown_value_falls_one_point_per_ten_seconds_towards_the_voltage_level():
    optimizer = backend.BatteryOptimizer(TABLE)
    optimizer.shown = 90
    timeline = run(optimizer, [(0.0, (80, 0, 4017)), (200.0, (80, 0, 4017))], end=250.0)
    assert optimizer.target == 79                    # the level of 4017 mV (the receiver said 80)
    assert timeline[0.0] == 89 and timeline[10.0] == 88
    assert timeline[100.0] == 79
    assert timeline[200.0] == 79                     # stops at the level of the voltage


def test_on_battery_the_shown_value_never_rises():
    optimizer = backend.BatteryOptimizer(TABLE)
    optimizer.shown = 60
    optimizer.update((80, 0, 4017), 0.0)             # level 79, but only a fall is allowed
    for _ in range(20):
        at_next_tick(optimizer)
    assert optimizer.shown == 60


def test_low_battery_clamps_at_once_and_zero_shows_zero():
    optimizer = backend.BatteryOptimizer(TABLE)
    optimizer.shown = 40
    optimizer.update((12, 0, 3400), 0.0)
    assert optimizer.shown == 15
    optimizer.update((0, 0, 3300), 1.0)
    assert optimizer.shown == 0


# ------------------------------------------------------------------ the timer

def test_a_silent_mouse_stops_the_timer_until_it_answers_again():
    optimizer = backend.BatteryOptimizer(TABLE)
    optimizer.shown = 90
    optimizer.update((80, 0, 4017), 0.0)
    optimizer.lost()
    assert optimizer.due_in(5.0) is None
    assert optimizer.tick(500.0) is False and optimizer.shown == 90
    optimizer.update((80, 0, 4017), 600.0)
    assert optimizer.armed and optimizer.due_in(600.0) == 0.0


def test_the_first_tick_comes_straight_after_the_first_report():
    optimizer = backend.BatteryOptimizer(TABLE)
    optimizer.update((80, 1, 4000), 5.0)
    assert optimizer.due_in(5.0) == 0.0


def test_the_tick_intervals_are_the_vendors():
    assert backend.OPTIMIZER_STEP_SECONDS == 10.0          # 0x2710 ms
    assert backend.OPTIMIZER_SLOW_SECONDS == 300.0         # 0x493E0 ms
    assert backend.OPTIMIZER_FULL_TICK_SECONDS == 0.1
    assert backend.OPTIMIZER_FULL_TICKS == 10


def test_without_a_voltage_the_raw_percentage_is_the_target():
    optimizer = backend.BatteryOptimizer(TABLE)
    optimizer.update((64, 0, 0), 0.0)
    assert optimizer.target == 64 and optimizer.shown == 64


# ------------------------------------------------------------------ start-up value

@pytest.mark.parametrize("saved,elapsed,target,expected", [
    (80, 10, 60, 80),         # saved less than a minute ago: used as it is
    (80, 59, 100, 80),
    (80, 1801, 60, 60),       # saved over half an hour ago: the voltage level
    (80, -5, 60, 60),         # a clock that went back is not trusted
    (80, 600, 100, 96),       # allowed rise: 600 s * 0.028 = 16 points
    (80, 600, 50, 72),        # allowed fall: 600 s * 0.014 = 8 points
    (80, 600, 85, 80),        # inside the bounds: the saved value stays
    (95, 1200, 100, 95),      # inside the bounds [79, 100]: the saved value stays
])
def test_start_up_value(saved, elapsed, target, expected):
    assert backend.BatteryOptimizer.restored_level(saved, elapsed, target) == expected


def test_no_saved_value_means_the_voltage_level():
    assert backend.BatteryOptimizer.restored_level(None, None, 77) == 77


def test_the_shown_value_survives_a_restart(tmp_path):
    path = tmp_path / "shown.json"
    assert backend.load_shown_battery(path) is None
    assert backend.save_shown_battery(83, wall=1000.0, path=path)
    assert backend.load_shown_battery(path, wall=1030.0) == (83, 30)
    path.write_text("{broken", encoding="utf-8")
    assert backend.load_shown_battery(path) is None
    path.write_text(json.dumps({"percent": 400, "time": 1}), encoding="utf-8")
    assert backend.load_shown_battery(path) is None
    optimizer = backend.BatteryOptimizer(TABLE)
    optimizer.shown = 70
    memo = {}
    assert backend.remember_shown_battery(optimizer, memo, wall=5.0, path=path)
    assert not backend.remember_shown_battery(optimizer, memo, wall=6.0, path=path)   # unchanged
    optimizer.shown = 71
    assert backend.remember_shown_battery(optimizer, memo, wall=7.0, path=path)
    assert backend.load_shown_battery(path, wall=7.0) == (71, 0)
    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a folder", encoding="utf-8")
    assert backend.save_shown_battery(1, path=blocker / "x.json") is False


def test_the_first_update_restores_from_the_saved_value():
    optimizer = backend.BatteryOptimizer(TABLE)
    assert optimizer.update((80, 0, 4017), 0.0, saved=(83, 20)) == 83


# ------------------------------------------------------------------ replaying the real log

def test_user_log_replay_follows_the_vendor_algorithm():
    optimizer = backend.BatteryOptimizer(TABLE)
    timeline = []
    t = 0.0
    for raw, charging, mv in USER_LOG:
        t += 15.0 if not charging else 5.0
        optimizer.update((raw, charging, mv), t)
        optimizer.tick(t)
        timeline.append(optimizer.shown)
    on_battery, charging = timeline[:3], timeline[3:]
    assert on_battery[0] == 79                    # voltage level of 4017 mV (the receiver said 80)
    assert on_battery[-1] <= 79 and all(b <= a for a, b in zip(on_battery, on_battery[1:]))
    assert charging == sorted(charging)           # never goes backwards
    assert charging[-1] >= charging[0]            # and it climbs
    assert all(value <= 99 for value in charging)


def test_charging_does_not_show_the_receivers_false_jump():
    # the receiver says 95 at once; the vendor shows the old level and climbs from there
    optimizer = backend.BatteryOptimizer(TABLE)
    optimizer.update((75, 0, 4009), 0.0)
    before = optimizer.shown
    optimizer.update((95, 1, 4118), 5.0)
    assert optimizer.shown == before and optimizer.shown < 90


# ------------------------------------------------------------------ wiring

def test_apply_battery_state_publishes_the_smoothed_value_and_the_raw_flags():
    state = backend.initial_state()
    optimizer = backend.BatteryOptimizer(TABLE)
    optimizer.shown = 75
    backend.apply_battery_state(state, (95, 1, 4118), optimizer, now=0.0)
    assert state["pct"] == "75" and state["charging"] == "1" and state["voltage"] == "4118"


def test_apply_battery_state_without_an_optimizer_is_the_raw_report():
    state = backend.initial_state()
    backend.apply_battery_state(state, (95, 1, 4118))
    assert state["pct"] == "95"
    backend.apply_battery_state(state, None)
    assert state["pct"] == "95"


def test_a_missing_report_stops_the_optimizer_timer():
    state = backend.initial_state()
    optimizer = backend.BatteryOptimizer(TABLE)
    backend.apply_battery_state(state, (80, 0, 4017), optimizer, now=0.0)
    assert optimizer.armed
    backend.apply_battery_state(state, None, optimizer)
    assert not optimizer.armed


def test_the_log_line_can_carry_the_shown_value():
    assert backend.battery_log_line((95, 1, 4118), "T", shown=75) == "T pct=95 charging=1 mV=4118 shown=75"
    assert backend.battery_log_line((95, 1, 4118), "T") == "T pct=95 charging=1 mV=4118"
    assert backend.battery_log_line(None, "T", shown=75) == "T no-answer"


def test_the_watch_loop_uses_the_optimizer():
    loop = SOURCE.split("def watch_one_receiver", 1)[1].split("def watch_main", 1)[0]
    for needle in ("BatteryOptimizer.for_mid(mid)", "optimizer.due_in(now)", "optimizer.tick(",
                   "optimizer.lost()", "remember_shown_battery(", "load_shown_battery()",
                   "shown=optimizer.shown"):
        assert needle in loop, needle


# ------------------------------------------------------------------ the widget just shows it

def test_the_widget_no_longer_estimates_the_charge():
    for source in (PACKAGE_MAIN, APP_MAIN):
        assert "chargingProgress" not in source
        assert "chargeStart" not in source and "lastDischargingPercent" not in source
        assert 'root.batteryText = pct + "%"' in source
    assert "chargingProgress" not in LOGIC and "CHARGE_STEP" not in LOGIC and "FULL_CHARGE_MV" not in LOGIC


# ------------------------------------------------------------------ the watcher loop on a fake clock

import types


class StopLoop(Exception):
    pass


class World:
    """Fake clock + scripted receiver; select() advances the clock by its timeout."""

    def __init__(self, battery, limit):
        self.now = 1000.0
        self.start = self.now
        self.limit = limit
        self.battery = battery
        self.published = []             # (seconds, pct) at every write_state

    def monotonic(self):
        return self.now

    def select(self, read, write, other, timeout=None):
        self.now += 1.0 if timeout is None else timeout
        if self.now - self.start > self.limit:
            raise StopLoop()
        return [], [], []

    def read_battery(self, fd, fast=False, flush=True):
        reading = self.battery(self.now - self.start)
        if reading is None:
            if fast:
                return None
            raise RuntimeError("no answer")
        return reading


def watch(monkeypatch, tmp_path, battery, limit, saved=None, mid=0x01):
    world = World(battery, limit)
    receiver = tmp_path / "hidraw-fake"
    receiver.write_bytes(b"")
    fake_time = types.SimpleNamespace(
        monotonic=world.monotonic, sleep=lambda s: None,
        time=lambda: 1_700_000_000.0 + (world.now - world.start),
        strftime=backend.time.strftime, localtime=backend.time.localtime)
    monkeypatch.setattr(backend, "time", fake_time)
    monkeypatch.setattr(backend.select, "select", world.select)
    monkeypatch.setattr(backend, "BATTERY_LOG", tmp_path / "battery-log.txt")
    monkeypatch.setattr(backend, "BATTERY_SHOWN_FILE", tmp_path / "battery-shown.json")
    if saved is not None:
        backend.save_shown_battery(saved, wall=1_700_000_000.0 - 5, path=tmp_path / "battery-shown.json")
    monkeypatch.setattr(backend, "identify_mouse", lambda fd, fast=False: (0x12, mid))
    monkeypatch.setattr(backend, "read_current_dpi", lambda *a, **k: None)
    monkeypatch.setattr(backend, "read_battery", world.read_battery)
    monkeypatch.setattr(backend, "get_setting_values", lambda *a, **k: None)
    monkeypatch.setattr(backend, "get_light_settings", lambda *a, **k: None)
    monkeypatch.setattr(backend, "write_state",
                        lambda state: world.published.append((world.now - world.start, state["pct"])))

    def no_uevents():
        raise OSError("not in tests")
    monkeypatch.setattr(backend, "open_uevent_monitor", no_uevents)
    state = backend.initial_state()
    with pytest.raises(StopLoop):
        backend.watch_one_receiver(receiver, "f548", state)
    return world, state


def pct_at(world, seconds):
    return int([pct for t, pct in world.published if t <= seconds][-1])


def test_watcher_shows_the_vendor_value_while_charging_not_the_receivers_false_95(monkeypatch, tmp_path):
    world, state = watch(monkeypatch, tmp_path, lambda t: (95, 1, 4118 + int(t // 30)), limit=130.0, saved=75)
    assert pct_at(world, 0.0) == 76
    assert pct_at(world, 50.0) == 81 and pct_at(world, 90.0) == 85
    assert pct_at(world, 125.0) == 86
    assert all(int(pct) < 95 for _, pct in world.published)
    assert state["charging"] == "1"


def test_watcher_lets_the_shown_value_fall_towards_the_voltage_on_battery(monkeypatch, tmp_path):
    world, state = watch(monkeypatch, tmp_path, lambda t: (80, 0, 4017), limit=130.0, saved=90)
    assert pct_at(world, 0.0) == 89
    assert pct_at(world, 100.0) == 79 and pct_at(world, 125.0) == 79


def test_watcher_freezes_the_shown_value_while_the_mouse_is_silent(monkeypatch, tmp_path):
    def battery(t):
        return None if 30 <= t < 90 else (95, 1, 4118)
    world, _ = watch(monkeypatch, tmp_path, battery, limit=170.0, saved=75)
    frozen = [int(pct) for t, pct in world.published if 32 <= t < 90]
    assert frozen and len(set(frozen)) == 1             # no tick while no answer
    assert pct_at(world, 169.0) > frozen[0]             # the timer runs again after the mouse is back


def test_watcher_writes_the_shown_value_to_the_log_and_remembers_it(monkeypatch, tmp_path):
    world, _ = watch(monkeypatch, tmp_path, lambda t: (95, 1, 4118), limit=60.0, saved=75)
    log = (tmp_path / "battery-log.txt").read_text(encoding="utf-8")
    lines = log.splitlines()
    assert lines[0].endswith("pct=95 charging=1 mV=4118 shown=75")     # the start-up read, before the first tick
    assert lines[-1].endswith("pct=95 charging=1 mV=4118 shown=81")    # the heartbeat after 60 s
    saved = backend.load_shown_battery(tmp_path / "battery-shown.json", wall=1_700_000_000.0 + 60)
    assert saved is not None and saved[0] >= 80


def test_watcher_uses_the_models_voltage_table(monkeypatch, tmp_path):
    # 3500 mV is 11 % on the M2 table and 18 % on the others; nothing is saved, so the level is shown
    (tmp_path / "m2").mkdir()
    (tmp_path / "m1").mkdir()
    _, m2 = watch(monkeypatch, tmp_path / "m2", lambda t: (20, 0, 3500), limit=5.0, mid=0x02)
    assert m2["pct"] == "11"
    _, m1 = watch(monkeypatch, tmp_path / "m1", lambda t: (20, 0, 3500), limit=5.0, mid=0x01)
    assert m1["pct"] == "18"
