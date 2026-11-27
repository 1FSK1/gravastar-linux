"""Reading a macro back from the mouse gives a readable script (v2.3.2).

The mouse stores press/release events, never the text. macro_events_to_script rebuilds the
commands (type / key / click / delay) that make exactly those events; the property that
matters is the round trip: compile(decompile(events)) == events.
"""
import random

import pytest

from test_buttons_macros import backend  # noqa: F401  (the daemon module)

compile_script = backend.compile_macro_script
to_script = backend.macro_events_to_script


def roundtrip(script):
    events = compile_script(script)
    text = to_script(events)
    assert compile_script(text) == events, (script, text)
    return text


# ---------------------------------------------------------------- readable output

def test_the_test_macro_comes_back_as_it_was_typed():
    script = "type Hello\ndelay 300\nkey ENTER\ntype 123"
    assert roundtrip(script) == script


@pytest.mark.parametrize("script", [
    "key CTRL+C",
    "key CTRL+SHIFT+T",
    "key ALT+F4",
    "key F5",
    "key ENTER",
    "key RCTRL+RALT+DELETE",
    "click left",
    "click right\ndelay 50",
    "click forward",
    "down SHIFT\nclick left\nup SHIFT",
    "mdown left\ndelay 500\nmup left",
    "type Hello World!",
    "type user@example.com",
    "type 1234567890",
    "type fox: [over] 100% # ok",
    "key CTRL+A\nkey CTRL+C\ndelay 100\nkey ALT+TAB",
])
def test_scripts_without_ambiguity_come_back_unchanged(script):
    assert roundtrip(script) == script


def test_a_run_of_letters_becomes_type_and_a_single_key_stays_a_key():
    assert roundtrip("key A\nkey B") == "type ab"     # same events either way
    assert roundtrip("type a") == "key A"
    assert roundtrip("type H") == "key SHIFT+H"


def test_a_delay_ends_a_typed_run_and_is_kept_after_it():
    assert roundtrip("type abc\ndelay 40\ntype def") == "type abc\ndelay 40\ntype def"


def test_the_same_events_read_back_in_their_shortest_form():
    # Pressing CTRL, A, then releasing is the very same event stream as `key CTRL+A`.
    assert roundtrip("down CTRL\nkey A\nup CTRL") == "key CTRL+A"
    # A space between typed words is part of the text.
    assert roundtrip("type ab\nkey SPACE\ntype cd") == "type ab cd"


def test_spaces_at_the_ends_of_typed_text_are_never_inside_type():
    # The type command trims its text, so a space at the edge has to be a key of its own.
    assert roundtrip("key SPACE\ntype ab") == "key SPACE\ntype ab"
    assert roundtrip("type ab\nkey SPACE") == "type ab\nkey SPACE"
    assert roundtrip("type ab\nkey SPACE\ndelay 70\ntype cd") == "type ab\nkey SPACE\ndelay 70\ntype cd"


def test_keys_held_at_the_end_are_released_by_the_compiler_and_still_round_trip():
    text = roundtrip("down SHIFT\ntype ab")
    assert compile_script(text) == compile_script("down SHIFT\ntype ab")


def test_default_delays_are_not_written():
    assert "delay" not in roundtrip("type Hello\nkey ENTER")
    assert roundtrip("key A\ndelay 10") == "key A"          # 10 ms is the default


# ---------------------------------------------------------------- the property

KEYS = ["A", "Z", "0", "9", "F1", "F12", "ENTER", "ESC", "TAB", "SPACE", "BACKSPACE", "UP", "KP_5", "HOME"]
MODS = ["CTRL", "SHIFT", "ALT", "WIN", "RCTRL", "RSHIFT", "RALT", "RWIN"]
WORDS = ["Hello", "a", "ab", "Test 1", "x y z", "A", "Mixed Case 42", "!?", "(a)", "end ", " start", "w w"]
BUTTONS = ["left", "right", "middle", "back", "forward"]


def random_script(rng):
    lines = []
    held_keys, held_buttons = [], []
    for _ in range(rng.randint(1, 12)):
        pick = rng.random()
        if pick < 0.25:
            lines.append("type " + rng.choice(WORDS))
        elif pick < 0.45:
            combo = rng.sample(MODS, rng.randint(0, 2)) + [rng.choice(KEYS)]
            lines.append("key " + "+".join(combo))
        elif pick < 0.55:
            lines.append("click " + rng.choice(BUTTONS))
        elif pick < 0.65:
            name = rng.choice(MODS + KEYS)
            if name not in held_keys:
                held_keys.append(name)
                lines.append("down " + name)
        elif pick < 0.72 and held_keys:
            lines.append("up " + held_keys.pop())
        elif pick < 0.78:
            name = rng.choice(BUTTONS)
            if name not in held_buttons:
                held_buttons.append(name)
                lines.append("mdown " + name)
        elif pick < 0.84 and held_buttons:
            lines.append("mup " + held_buttons.pop())
        elif lines and not lines[-1].startswith("delay"):
            lines.append("delay " + str(rng.choice([0, 1, 10, 11, 50, 300, 1000, 65535])))
    return "\n".join(lines)


def test_round_trip_property_on_many_random_scripts():
    rng = random.Random(20261126)
    checked = 0
    for _ in range(1500):
        script = random_script(rng)
        try:
            events = compile_script(script)
        except ValueError:
            continue            # e.g. too many events or a duplicate key in one combo
        text = to_script(events)
        assert compile_script(text) == events, (script, text)
        checked += 1
    assert checked > 1000


def test_every_named_key_round_trips():
    for name in backend.KEY_NAME_LIST:
        for script in (f"key {name}", f"down {name}\nup {name}", f"key CTRL+{name}"):
            try:
                events = compile_script(script)
            except ValueError:
                continue        # a name that is not allowed in a combo
            assert compile_script(to_script(events)) == events, script


def test_every_modifier_and_mouse_button_round_trips():
    for name in backend.MODIFIER_MASKS:
        roundtrip(f"down {name}\nup {name}")
        roundtrip(f"key {name}+A")
    for name in BUTTONS:
        roundtrip(f"click {name}")
        roundtrip(f"mdown {name}\nmup {name}")


def test_every_character_the_type_command_knows_round_trips():
    characters = ("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
                  " -=[]\\;'`,./!@#$%^&*()_+{}|:\"~<>?")
    for char in characters:
        roundtrip(f"type x{char}x")
    # a long mixed run that still fits the 70 events limit
    roundtrip("type Hello, World! 42")


def test_unknown_events_stay_raw_and_round_trip():
    events = [(0x80, 2, 0x05, 0x00, 10), (0x40, 2, 0x05, 0x00, 25), (0x80, 1, 0x04, 0x07, 10)]
    text = to_script(events)
    assert text.splitlines() == ["raw 0x82 0x05 0x00", "raw 0x42 0x05 0x00", "delay 25", "raw 0x81 0x04 0x07"]
    assert compile_script(text) == events


def test_odd_streams_never_crash_the_reader():
    # A stream from a macro that was not written by this program may not be well formed
    # (release without press, a usage out of range, a delay on every event); reading it must
    # still produce text. It may not compile, and that is shown to the person by the check.
    rng = random.Random(7)
    for _ in range(300):
        events = [(rng.choice([0x80, 0x40, 0x00, 0xC0]), rng.choice([0, 1, 2, 4, 5]), rng.randint(0, 255),
                   rng.choice([0, 0, 0, 3]), rng.choice([10, 10, 20, 500, 65535]))
                  for _ in range(rng.randint(1, 30))]
        assert isinstance(to_script(events), str)


def test_the_script_read_from_the_mouse_is_what_the_page_shows(tmp_path):
    # read_buttons_info() puts macro_events_to_script() into the "script" field the page loads
    text = to_script(compile_script("type Hello\ndelay 300\nkey ENTER\ntype 123"))
    block = backend.make_macro_block("Test", compile_script(text))
    name, events = backend.decode_macro_block(block)
    assert name == "Test"
    assert to_script(events) == "type Hello\ndelay 300\nkey ENTER\ntype 123"
