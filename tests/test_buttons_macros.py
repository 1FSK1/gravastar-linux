"""Hardware-free tests for the v1.12 button, shortcut, macro and performance code.

A fake flash memory implements the receiver's 17-byte Feature write (`08 07 00
hi lo n data… chk`) and the `08 08` read so every write path is round-tripped
through the real encoders, chunking and checksum code.
"""
import json
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "gravastar-battery"
backend = SourceFileLoader("gravastar_battery_v112", str(BACKEND)).load_module()


class FakeMouse:
    """Byte-addressable flash with the vendor write/read protocol."""

    def __init__(self):
        self.mem = {}
        self.writes = []          # (address, bytes) per feature report
        self.fail_after = None    # raise OSError after N reports
        self.drop_writes = False  # accept reports but do not store them
        for index, function in enumerate(backend.BUTTON_DEFAULTS):
            self.put(backend.KEY_SLOT_ADDRESS + 4 * index, backend.make_key_slot_bytes(*function))

    def put(self, address, data):
        for offset, byte in enumerate(data):
            self.mem[address + offset] = byte

    def get(self, address, length):
        return bytes(self.mem.get(address + i, 0xFF) for i in range(length))

    def send_feature(self, fd, report):
        report = bytes(report)
        assert len(report) == 17 and report[0] == 0x08 and report[1] == 0x07
        assert report[16] == (0x55 - sum(report[:16])) & 0xFF, "bad report checksum"
        address = (report[3] << 8) | report[4]
        count = report[5]
        assert 1 <= count <= 10
        if self.fail_after is not None and len(self.writes) >= self.fail_after:
            raise OSError(5, "Input/output error")
        self.writes.append((address, report[6:6 + count]))
        if not self.drop_writes:
            self.put(address, report[6:6 + count])

    def read_flash(self, fd, address, length=1, fast=False, flush=True):
        assert 1 <= length <= 10
        return self.get(address, length)


@pytest.fixture
def mouse(monkeypatch, tmp_path):
    fake = FakeMouse()
    monkeypatch.setattr(backend, "send_feature_report", fake.send_feature)
    monkeypatch.setattr(backend, "read_flash_data", fake.read_flash)
    monkeypatch.setattr(backend.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(backend, "CONFIG_DIR", tmp_path / "cfg")
    monkeypatch.setattr(backend, "MACRO_LIBRARY_FILE", tmp_path / "cfg" / "macros.json")
    monkeypatch.setattr(backend, "BUTTON_BACKUP_FILE", tmp_path / "cfg" / "buttons-backup.json")
    monkeypatch.setattr(backend, "BUTTON_ORIGINAL_BACKUP_FILE",
                        tmp_path / "cfg" / "buttons-backup-original.json")
    backend.backup_buttons.done = False
    return fake


# ------------------------------------------------------------ checksums

def test_data_checksum_is_0x55_minus_sum():
    assert backend.data_checksum([1, 1, 0]) == 0x53
    assert backend.data_checksum([]) == 0x55
    assert backend.data_checksum([0xFF, 0xFF]) == (0x55 - 0x1FE) & 0xFF


def test_key_slot_bytes():
    assert backend.make_key_slot_bytes(1, 1, 0) == bytes([1, 1, 0, 0x53])
    assert backend.make_key_slot_bytes(2, 1, 0) == bytes([2, 1, 0, 0x52])
    with pytest.raises(ValueError):
        backend.make_key_slot_bytes(1, 256, 0)


def test_flash_write_reports_chunk_in_tens():
    data = bytes(range(25))
    reports = backend.make_flash_write_reports(0x0300, data)
    assert [r[5] for r in reports] == [10, 10, 5]
    assert [(r[3] << 8) | r[4] for r in reports] == [0x300, 0x30A, 0x314]
    assert reports[0][6:16] == data[:10]
    assert reports[2][6:11] == data[20:25] and reports[2][11:16] == bytes(5)
    for report in reports:
        assert len(report) == 17
        assert report[16] == (0x55 - sum(report[:16])) & 0xFF


# ------------------------------------------------------------- shortcuts

def test_shortcut_ctrl_a_wire_format():
    spec = backend.parse_button_spec("key:CTRL+A")
    assert spec[:3] == (5, 0, 0)
    buf = spec[3]
    # N=4: press Ctrl, press A, release A, release Ctrl, checksum
    assert buf[:13] == bytes([4, 0x80, 0x01, 0, 0x81, 0x04, 0, 0x41, 0x04, 0, 0x40, 0x01, 0])
    assert buf[13] == (0x55 - sum(buf[:13])) & 0xFF
    assert len(buf) == 14


def test_shortcut_three_items_and_limit():
    buf = backend.parse_button_spec("key:CTRL+SHIFT+ESC")[3]
    assert buf[0] == 6 and len(buf) == 20
    with pytest.raises(ValueError):
        backend.parse_button_spec("key:CTRL+SHIFT+ALT+A")
    with pytest.raises(ValueError):
        backend.parse_button_spec("key:RCTRL+A")        # right modifiers: macros only
    with pytest.raises(ValueError):
        backend.parse_button_spec("key:A+A")
    with pytest.raises(ValueError):
        backend.parse_button_spec("key:NOPE")


def test_media_key_matches_vendor_constants():
    """0xCD play/pause is stored as consumer entries 02 CD 00 (see Buttoninterface)."""
    typ, p1, p2, buf = backend.parse_button_spec("media:play_pause")
    assert (typ, p1, p2) == (5, 0, 0)
    assert buf[:7] == bytes([2, 0x82, 0xCD, 0x00, 0x42, 0xCD, 0x00])
    assert buf[7] == (0x55 - sum(buf[:7])) & 0xFF
    # a two-byte usage keeps its high byte in b3
    buf = backend.parse_button_spec("media:calculator")[3]
    assert buf[1:4] == bytes([0x82, 0x92, 0x01])
    assert backend.CONSUMER_BY_ID["browser_refresh"] == 0x227


def test_shortcut_decode_roundtrip():
    for spec in ("key:CTRL+A", "key:ALT+F4", "key:WIN+D", "key:ESC", "key:CTRL+SHIFT+T",
                 "media:mute", "media:volume_up"):
        buf = backend.parse_button_spec(spec)[3]
        items = backend.decode_shortcut_buffer(buf)
        assert backend.shortcut_items_to_spec(items) == spec
    broken = bytearray(backend.parse_button_spec("key:CTRL+A")[3])
    broken[-1] ^= 1
    assert backend.decode_shortcut_buffer(bytes(broken)) is None


# ------------------------------------------------------------ button specs

@pytest.mark.parametrize("spec,expected", [
    ("off", (0, 0, 0)), ("mouse:left", (1, 1, 0)), ("mouse:right", (1, 2, 0)),
    ("mouse:middle", (1, 4, 0)), ("mouse:back", (1, 8, 0)), ("mouse:forward", (1, 16, 0)),
    ("dpi:loop", (2, 1, 0)), ("scroll:left", (3, 1, 0)), ("scroll:right", (3, 2, 0)),
    ("scroll:up", (11, 1, 0)), ("scroll:down", (11, 2, 0)), ("fire:2:40", (4, 2, 40)),
    ("rate", (7, 0, 0)), ("profile", (9, 0, 0)), ("light:all", (8, 0, 0)),
    ("light:dpi", (8, 1, 0)), ("light:logo", (8, 3, 0)), ("light:strip", (8, 4, 0)),
])
def test_button_spec_types(spec, expected):
    assert backend.parse_button_spec(spec)[:3] == expected


@pytest.mark.parametrize("spec", ["mouse:x", "fire:9:40", "fire:1:5", "fire:1:300",
                                  "fire:1", "bogus", "dpi:sideways", "light:x", "media:nope"])
def test_button_spec_rejects(spec):
    with pytest.raises(ValueError):
        backend.parse_button_spec(spec)


def test_left_click_guard():
    slots = [{"type": t, "p1": a, "p2": b, "valid": True} for t, a, b in backend.BUTTON_DEFAULTS]
    assert backend.left_click_guard(slots, 1, (0, 0, 0)) is None
    assert backend.left_click_guard(slots, 0, (0, 0, 0)) is not None
    slots[3] = {"type": 1, "p1": 1, "p2": 0, "valid": True}      # second left button
    assert backend.left_click_guard(slots, 0, (0, 0, 0)) is None


# ------------------------------------------------------------ device I/O

def test_set_button_roundtrip_and_backup(mouse):
    result = backend.set_mouse_setting(3, {}, 0x01, "button_3", "key:CTRL+SHIFT+T")
    assert result.startswith("OK"), result
    assert mouse.get(0x100 + 0x20 * 3, 1)[0] == 6
    assert mouse.get(0x60 + 12, 4) == backend.make_key_slot_bytes(5, 0, 0)
    info = backend.read_buttons_info(3)
    button = info["buttons"][3]
    assert button["spec"] == "key:CTRL+SHIFT+T" and button["type"] == 5
    assert "CTRL+SHIFT+T" in button["text"]
    assert backend.BUTTON_ORIGINAL_BACKUP_FILE.exists()
    original = json.loads(backend.BUTTON_ORIGINAL_BACKUP_FILE.read_text())
    assert bytes.fromhex(original["slots"]) == b"".join(
        backend.make_key_slot_bytes(*f) for f in backend.BUTTON_DEFAULTS)


def test_set_button_data_is_written_before_slot(mouse):
    backend.set_mouse_setting(3, {}, 0x01, "button_4", "media:mute")
    addresses = [address for address, _ in mouse.writes]
    assert addresses.index(0x100 + 0x20 * 4) < addresses.index(0x60 + 16)


def test_left_click_cannot_be_removed(mouse):
    result = backend.set_mouse_setting(3, {}, 0x01, "button_0", "off")
    assert result.startswith("ERR") and "left mouse button" in result
    assert mouse.get(0x60, 4) == backend.make_key_slot_bytes(1, 1, 0)
    assert mouse.writes == []                                   # nothing was written
    # …but moving the left click to another button first makes it legal
    assert backend.set_mouse_setting(3, {}, 0x01, "button_4", "mouse:left").startswith("OK")
    assert backend.set_mouse_setting(3, {}, 0x01, "button_0", "off").startswith("OK")


def test_failed_verification_reports_error(mouse):
    mouse.drop_writes = True
    result = backend.set_mouse_setting(3, {}, 0x01, "button_1", "mouse:left")
    assert result.startswith("ERR")


def test_usb_error_reports_error(mouse):
    mouse.fail_after = 0
    result = backend.set_mouse_setting(3, {}, 0x01, "button_2", "dpi:loop")
    assert result.startswith("ERR") and "errno 5" in result


def test_bad_slot_and_spec_rejected(mouse):
    assert backend.set_mouse_setting(3, {}, 0x01, "button_9", "off").startswith("ERR")
    assert backend.set_mouse_setting(3, {}, 0x01, "button_x", "off").startswith("ERR")
    assert backend.set_mouse_setting(3, {}, 0x01, "button_2", "wat").startswith("ERR")
    assert mouse.writes == []


def test_defaults_restore(mouse):
    backend.set_mouse_setting(3, {}, 0x01, "button_2", "dpi:loop")
    backend.set_mouse_setting(3, {}, 0x01, "button_3", "key:CTRL+C")
    result = backend.set_mouse_setting(3, {}, 0x01, "buttons_defaults", "all")
    assert result.startswith("OK"), result
    for index, function in enumerate(backend.BUTTON_DEFAULTS):
        assert mouse.get(0x60 + 4 * index, 4) == backend.make_key_slot_bytes(*function)


def test_restore_from_original_backup(mouse):
    backend.set_mouse_setting(3, {}, 0x01, "button_3", "key:CTRL+C")
    backend.set_mouse_setting(3, {}, 0x01, "button_2", "scroll:up")
    result = backend.set_mouse_setting(3, {}, 0x01, "buttons_restore", "original")
    assert result.startswith("OK"), result
    info = backend.read_buttons_info(3)
    assert [(b["type"], b["p1"], b["p2"]) for b in info["buttons"]] == list(backend.BUTTON_DEFAULTS)
    assert backend.set_mouse_setting(3, {}, 0x01, "buttons_restore", "bogus").startswith("ERR")


# ---------------------------------------------------------------- macros

def test_macro_script_compiles_key_and_click():
    events = backend.compile_macro_script("key CTRL+C\nclick left\ndelay 250")
    assert [(e[0], e[1], e[2]) for e in events] == [
        (0x80, 0, 1), (0x80, 1, 0x06), (0x40, 1, 0x06), (0x40, 0, 1),
        (0x80, 4, 1), (0x40, 4, 1)]
    assert events[-1][4] == 250 and events[0][4] == backend.MACRO_DEFAULT_DELAY_MS


def test_macro_type_command():
    events = backend.compile_macro_script("type Hi 1")
    keys = [(e[0], e[1], e[2]) for e in events]
    assert keys[:4] == [(0x80, 0, 2), (0x80, 1, 0x0B), (0x40, 1, 0x0B), (0x40, 0, 2)]  # Shift+H
    assert keys[4:6] == [(0x80, 1, 0x0C), (0x40, 1, 0x0C)]                              # i
    assert keys[6:8] == [(0x80, 1, 0x2C), (0x40, 1, 0x2C)]                              # space
    assert keys[8:] == [(0x80, 1, 0x1E), (0x40, 1, 0x1E)]                               # 1
    assert backend.compile_macro_script("type #!")        # '#' is text, not a comment


def test_macro_hold_and_auto_release():
    events = backend.compile_macro_script("down SHIFT\nkey A")
    assert (events[-1][0], events[-1][2]) == (0x40, 2)    # Shift released automatically
    with pytest.raises(ValueError, match="line 1"):
        backend.compile_macro_script("up A")
    with pytest.raises(ValueError, match="line 2"):
        backend.compile_macro_script("key A\nbogus")
    with pytest.raises(ValueError, match="line 1"):
        backend.compile_macro_script("delay 5")
    with pytest.raises(ValueError):
        backend.compile_macro_script("# only a comment")
    with pytest.raises(ValueError, match="at most"):
        backend.compile_macro_script("\n".join(["key A"] * 36))      # 72 events
    assert len(backend.compile_macro_script("\n".join(["key A"] * 35))) == 70
    with pytest.raises(ValueError):
        backend.compile_macro_script("type zażółć")


def test_macro_block_layout():
    events = backend.compile_macro_script("key A\ndelay 300")
    block = backend.make_macro_block("Zażółć test", events)
    assert block[0] == len("Zazoc test") and block[1:11] == b"Zazoc test"
    assert block[11:31] == b"\xFF" * 20
    assert block[0x1F] == 2
    assert block[0x20:0x25] == bytes([0x80 | 1, 0x04, 0, 0, 10])
    assert block[0x25:0x2A] == bytes([0x40 | 1, 0x04, 0, 0x01, 0x2C])   # 300 ms big-endian
    assert block[0x2A] == (0x55 - sum(block[0x1F:0x2A])) & 0xFF
    assert len(block) == backend.macro_block_length(2) == 0x21 + 10
    assert backend.decode_macro_block(block)[0] == "Zazoc test"


def test_macro_script_roundtrip_through_block():
    script = "key CTRL+SHIFT+T\nclick left\ndelay 120\nmdown right\ndelay 50\nmup right"
    events = backend.compile_macro_script(script)
    name, decoded = backend.decode_macro_block(backend.make_macro_block("m", events))
    assert [tuple(e) for e in decoded] == [tuple(e) for e in events]
    again = backend.compile_macro_script(backend.macro_events_to_script(decoded))
    assert [tuple(e) for e in again] == [tuple(e) for e in events]


def test_macro_max_block_fits_slot():
    events = backend.compile_macro_script("\n".join(["key A"] * 35))
    assert backend.macro_block_length(len(events)) <= backend.MACRO_STRIDE


def _macro_payload(script, name="Test", repeat=1):
    return json.dumps({"name": name, "script": script, "repeat": repeat}).encode().hex()


def test_set_macro_writes_data_and_binds_button(mouse):
    result = backend.set_mouse_setting(3, {}, 0x01, "macro_4", _macro_payload("key CTRL+C", repeat=3))
    assert result.startswith("OK"), result
    assert mouse.get(0x60 + 16, 4) == backend.make_key_slot_bytes(6, 4, 3)
    info = backend.read_buttons_info(3)["buttons"][4]
    assert info["type"] == 6 and info["macro"]["name"] == "Test"
    assert info["macro"]["script"] == "key CTRL+C"
    assert info["macro"]["events"] == 4
    # macro data is written before the button is pointed at it
    addresses = [address for address, _ in mouse.writes]
    assert addresses.index(0x300 + 0x180 * 4) < addresses.index(0x60 + 16)


def test_set_macro_validation(mouse):
    assert backend.set_mouse_setting(3, {}, 0x01, "macro_1", "zz").startswith("ERR")
    assert backend.set_mouse_setting(3, {}, 0x01, "macro_1", _macro_payload("bogus")).startswith("ERR")
    assert backend.set_mouse_setting(3, {}, 0x01, "macro_1", _macro_payload("key A", repeat=0)).startswith("ERR")
    assert backend.set_mouse_setting(3, {}, 0x01, "macro_0", _macro_payload("key A")).startswith("ERR")  # would remove left click
    assert mouse.writes == []


def test_macro_library_cli(mouse, capsys):
    name, script = b"Kopiuj".hex(), b"key CTRL+C".hex()
    assert backend.macro_library_command(["--macro-lib-save", name, script, "2"]) == 0
    assert backend.macro_library_command(["--macro-lib-save", name, b"zle".hex(), "1"]) == 1
    assert backend.macro_library_command(["--macro-lib"]) == 0
    out = capsys.readouterr().out
    listing = [l for l in out.splitlines() if l.startswith("OK {")][-1]
    macros = json.loads(listing[3:])["macros"]
    assert macros == [{"name": "Kopiuj", "script": "key CTRL+C", "repeat": 2}]
    assert backend.macro_library_command(["--macro-check", script]) == 0
    assert backend.macro_library_command(["--macro-check", b"nope".hex()]) == 1
    assert backend.macro_library_command(["--macro-lib-delete", name]) == 0
    assert backend.load_macro_library() == []


# -------------------------------------------------- performance settings

class PerfMouse:
    def __init__(self):
        self.mem = {}

    def send(self, fd, report):
        assert report[16] == (0x55 - sum(report[:16])) & 0xFF
        assert report[5] == 2 and report[7] == (0x55 - report[6]) & 0xFF
        self.mem[(report[3] << 8) | report[4]] = report[6]

    def read(self, fd, address, length=1, fast=False, flush=True):
        return bytes([self.mem.get(address, 0)])


@pytest.fixture
def perf(monkeypatch):
    fake = PerfMouse()
    monkeypatch.setattr(backend, "send_feature_report", fake.send)
    monkeypatch.setattr(backend, "read_flash_data", fake.read)
    monkeypatch.setattr(backend.time, "sleep", lambda s: None)
    monkeypatch.setattr(backend, "write_state", lambda state: None)
    return fake


@pytest.mark.parametrize("key,value,selector,raw,mid", [
    ("lod", "3", 0x0A, 3, 0x03), ("lod", "1", 0x0A, 1, 0x01), ("debounce", "4", 0xA9, 4, 0x01),
    ("sensor_mode", "1", 0xB9, 1, 0x01), ("sleep_switch", "1", 0xB5, 1, 0x01),
    ("sleep_time", "30", 0xB7, 30, 0x01), ("sleep_time", "240", 0xB7, 240, 0x01),
])
def test_performance_writes_use_vendor_selectors(perf, key, value, selector, raw, mid):
    state = {}
    result = backend.set_mouse_setting(3, state, mid, key, value)
    assert result.startswith("OK"), result
    assert perf.mem[selector] == raw and state[key] == str(raw)


@pytest.mark.parametrize("key,value", [
    ("lod", "0"), ("lod", "4"), ("lod", "x"), ("debounce", "-1"), ("debounce", "99"),
    ("sensor_mode", "2"), ("sleep_switch", "2"), ("sleep_time", "5"), ("sleep_time", "7"),
])
def test_performance_validation(perf, key, value):
    assert backend.set_mouse_setting(3, {}, 0x01, key, value).startswith("ERR")
    assert perf.mem == {}


def test_state_line_appends_performance_fields_last():
    state = backend.initial_state()
    state.update(pct="55", lod="2", debounce="3", sensor_mode="1",
                 sleep_switch="0", sleep_time="60")
    fields = backend.state_line(state).split()
    assert len(fields) == 25
    assert fields[0] == "55" and fields[19] == "-"      # old positions unchanged
    assert fields[20:] == ["2", "3", "1", "0", "60"]


def test_get_setting_values_reads_performance(perf):
    perf.mem.update({0x0A: 2, 0xA9: 5, 0xB9: 1, 0xB5: 1, 0xB7: 90,
                     0x00: 1, 0xAB: 1, 0xAF: 0, 0xB1: 1})
    state = backend.initial_state()
    backend.get_setting_values(3, state)
    assert (state["lod"], state["debounce"], state["sensor_mode"],
            state["sleep_switch"], state["sleep_time"]) == ("2", "5", "1", "1", "90")


# ----------------------------------------------------- control protocol

def test_control_request_dispatch(mouse):
    reply = backend.handle_control_request(3, {}, 0x01, "get buttons")
    assert reply.startswith("OK ")
    data = json.loads(reply[3:])
    assert len(data["buttons"]) == 6 and data["buttons"][5]["spec"] == "dpi:loop"
    assert backend.handle_control_request(3, {}, 0x02, "get buttons").startswith("OK ")     # v2.5.0: all models
    assert backend.handle_control_request(3, {}, 0x06, "get buttons").startswith("ERR")     # unknown profile
    assert backend.handle_control_request(3, {}, 0x01, "nonsense").startswith("ERR")
    assert backend.handle_control_request(3, {}, 0x01, "set button_1 mouse:right").startswith("OK")


# ------------------------------------------- real UNIX-socket round trip

def test_control_socket_end_to_end(mouse, monkeypatch, capsys):
    """CLI client <-> handle_control_connection over a real AF_UNIX socket."""
    import socket
    import tempfile
    import threading

    directory = tempfile.mkdtemp(prefix="gs")
    path = Path(directory) / "c.sock"
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(path))
    server.listen(2)
    monkeypatch.setattr(backend, "CONTROL_SOCKET", path)
    state = {}

    def serve(count):
        for _ in range(count):
            backend.handle_control_connection(server, 3, state, 0x01)

    thread = threading.Thread(target=serve, args=(3,), daemon=True)
    thread.start()
    try:
        assert backend.send_control_line("get buttons") == 0
        listing = capsys.readouterr().out.strip().splitlines()[-1]
        assert listing.startswith("OK {") and len(json.loads(listing[3:])["buttons"]) == 6

        long_script = "\n".join(["key A"] * 35)                      # ~3 KB of hex
        assert backend.send_control_request("macro_4", _macro_payload(long_script)) == 0
        assert "OK" in capsys.readouterr().out

        assert backend.send_control_request("button_1", "bogus") == 1
        assert "ERR" in capsys.readouterr().out
    finally:
        thread.join(timeout=5)
        server.close()
    assert mouse.get(0x60 + 16, 4) == backend.make_key_slot_bytes(6, 4, 1)
    block = mouse.get(0x300 + 0x180 * 4, backend.macro_block_length(70))
    assert backend.decode_macro_block(block)[1][0][:3] == (0x80, 1, 0x04)


# ------------------------------------------------- slot order (regression, v2.0.2)
# v2.0.0-2.0.1 labelled slot 3 "Do przodu" and slot 4 "Wstecz". A real M1 Pro that the user
# had not touched reads back slot 3 = mask 8 (Back) and slot 4 = mask 16 (Forward), so the
# rows appeared swapped ("Do przodu → Wstecz"). Factory defaults must match the labels.

MOUSE_SPEC_LABEL = {"mouse:left": "Left", "mouse:right": "Right", "mouse:middle": "Middle",
                    "mouse:back": "Back", "mouse:forward": "Forward"}


def test_slot_labels_match_their_factory_function():
    assert backend.BUTTON_LABELS == ("Left", "Right", "Middle", "Back", "Forward", "DPI")
    for index in range(5):
        ftype, mask, _p2 = backend.BUTTON_DEFAULTS[index]
        assert ftype == backend.KT_MOUSE
        assert MOUSE_SPEC_LABEL["mouse:" + backend.MOUSE_BUTTON_NAMES[mask]] == backend.BUTTON_LABELS[index]
    assert backend.BUTTON_DEFAULTS[5][0] == backend.KT_DPI


def test_untouched_mouse_shows_each_row_with_its_own_function(mouse):
    # exactly what the user's M1 Pro returned: slot 3 -> mask 8, slot 4 -> mask 16
    mouse.put(0x60 + 4 * 3, backend.make_key_slot_bytes(1, 8, 0))
    mouse.put(0x60 + 4 * 4, backend.make_key_slot_bytes(1, 16, 0))
    buttons = backend.read_buttons_info(3)["buttons"]
    assert buttons[3]["label"] == "Back" and buttons[3]["spec"] == "mouse:back"
    assert buttons[4]["label"] == "Forward" and buttons[4]["spec"] == "mouse:forward"
    for index in range(5):
        assert MOUSE_SPEC_LABEL[buttons[index]["spec"]] == buttons[index]["label"]


def test_invalid_slot_falls_back_to_the_right_default(mouse):
    mouse.put(0x60 + 4 * 3, bytes([1, 16, 0, 0x00]))     # bad checksum
    button = backend.read_buttons_info(3)["buttons"][3]
    assert button["spec"] == "mouse:back"


def test_factory_restore_keeps_back_and_forward_on_their_own_slots(mouse):
    backend.set_mouse_setting(3, {}, 0x01, "button_3", "mouse:left")
    backend.set_mouse_setting(3, {}, 0x01, "button_4", "mouse:left")
    assert backend.set_mouse_setting(3, {}, 0x01, "buttons_defaults", "all").startswith("OK")
    assert mouse.get(0x60 + 4 * 3, 4) == backend.make_key_slot_bytes(1, 8, 0)
    assert mouse.get(0x60 + 4 * 4, 4) == backend.make_key_slot_bytes(1, 16, 0)


def test_macros_page_labels_follow_the_daemon_order():
    import re
    page = (Path(__file__).resolve().parents[1] / "package/contents/ui/MacrosPage.qml").read_text(encoding="utf-8")
    labels = re.search(r"plainLabels: (\[[^\]]*\])", page).group(1)
    assert json.loads(labels) == list(backend.BUTTON_LABELS)
