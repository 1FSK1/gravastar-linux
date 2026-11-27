"""The Macros page shows what is stored in the mouse and can take a macro off a button (v2.3.1).

No Qt is available, so the page is checked structurally; the part that talks to the mouse
(taking a macro off a button) runs against the fake flash memory of test_buttons_macros.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_buttons_macros import _macro_payload, backend, mouse  # noqa: F401  (mouse is a fixture)

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "package/contents/ui"
LOGIC = (UI / "Logic.js").read_text(encoding="utf-8")
PAGE = (UI / "MacrosPage.qml").read_text(encoding="utf-8")
I18N = (UI / "I18n.js").read_text(encoding="utf-8")

node = shutil.which("node")
needs_node = pytest.mark.skipif(node is None, reason="node is not installed")


def run_js(expression):
    script = LOGIC.replace(".pragma library", "", 1) + "\nconsole.log(JSON.stringify(" + expression + "))"
    result = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def function_body(name):
    start = PAGE.index(f"function {name}(")
    end = PAGE.index("\n    }\n", start)
    return PAGE[start:end]


# ---------------------------------------------------------------- factory functions

@needs_node
def test_factory_specs_are_the_daemon_defaults():
    for slot, function in enumerate(backend.BUTTON_DEFAULTS):
        spec = run_js(f"factorySpec({slot})")
        assert re.fullmatch(r"[A-Za-z0-9_+:.\-]+", spec)
        parsed = backend.parse_button_spec(spec)
        assert parsed[:3] == function, (slot, spec)


@needs_node
def test_factory_spec_of_a_missing_slot_is_empty():
    assert run_js("factorySpec(-1)") == "" and run_js("factorySpec(6)") == ""


def test_removing_a_macro_gives_the_button_its_factory_function_back(mouse):
    assert backend.set_mouse_setting(3, {}, 0x01, "macro_4", _macro_payload("key A")).startswith("OK")
    assert backend.read_buttons_info(3)["buttons"][4]["macro"] is not None
    result = backend.set_mouse_setting(3, {}, 0x01, "button_4", "mouse:forward")
    assert result.startswith("OK"), result
    info = backend.read_buttons_info(3)["buttons"][4]
    assert info["type"] == 1 and info["p1"] == 16 and info["macro"] is None
    assert info["spec"] == "mouse:forward"
    # the other buttons were not touched
    others = [b["spec"] for i, b in enumerate(backend.read_buttons_info(3)["buttons"]) if i != 4]
    assert others == ["mouse:left", "mouse:right", "mouse:middle", "mouse:back", "dpi:loop"]


def test_a_macro_on_the_left_button_can_be_taken_off_again(mouse):
    # Slot 0 refuses a macro only while it would remove the last left click; giving it back is allowed.
    assert backend.set_mouse_setting(3, {}, 0x01, "button_1", "mouse:left").startswith("OK")
    assert backend.set_mouse_setting(3, {}, 0x01, "macro_0", _macro_payload("key A")).startswith("OK")
    assert backend.set_mouse_setting(3, {}, 0x01, "button_0", "mouse:left").startswith("OK")
    assert backend.read_buttons_info(3)["buttons"][0]["macro"] is None


# ---------------------------------------------------------------- the page

def test_page_lists_the_macros_stored_in_the_mouse():
    assert "readonly property var storedMacros" in PAGE
    assert "if (infos[i].macro)" in PAGE
    assert 'GsCaption { text: page.tr("Stored in the mouse") }' in PAGE
    assert "model: page.storedMacros" in PAGE
    assert "number: storedRow.modelData.slot + 1" in PAGE          # same numbers as on the Buttons page
    assert "page.loadStored(storedRow.modelData)" in PAGE
    assert "page.removeStored(storedRow.modelData)" in PAGE


def test_page_says_so_when_nothing_is_stored_or_not_read_yet():
    assert 'page.tr("No macros are stored in the mouse.")' in PAGE
    assert 'page.tr("The buttons have not been read from the mouse yet.")' in PAGE
    assert "visible: page.storedMacros.length === 0" in PAGE


def test_remove_uses_the_factory_spec_of_that_button():
    body = function_body("removeStored")
    assert '"--set button_" + info.slot + " " + Logic.factorySpec(info.slot)' in body
    assert "host.macroBusy = true" in body and "host.macroBusy = false" in body
    assert "host.refreshButtons(true)" in body
    assert "host.macroMessage = reply.text" in body


def test_remove_button_is_disabled_while_the_mouse_is_busy():
    row = PAGE[PAGE.index('text: page.tr("Remove from the button")'):]
    assert "enabled: page.canWrite" in row[:200]


def test_choosing_a_button_loads_its_macro_unless_the_editor_has_changes():
    body = function_body("offerStored")
    assert "!info || !info.macro" in body                           # no macro: leave the editor alone
    assert "scriptArea.text.trim().length === 0 || scriptArea.text === page.loadedScript" in body
    assert "page.fillFrom(info)" in body
    assert 'page.tr("This button holds a macro, but the editor has changes' in body
    assert "onActivated: (selected) => page.selectSlot(selected)" in PAGE
    assert "page.offerStored(selected)" in function_body("selectSlot")


def test_the_page_offers_the_stored_macro_when_it_opens():
    assert "host.refreshButtons(false, function () { page.offerStored(page.slot) })" in PAGE


def test_loading_remembers_the_text_so_that_it_is_not_taken_for_a_change():
    assert "page.loadedScript = scriptArea.text" in function_body("fillFrom")
    assert PAGE.count("page.loadedScript = scriptArea.text") == 2   # also when a library entry is loaded
    # after "Save to the mouse" the typed script stays: the mouse returns it as down/up lines
    assert "loadedScript" not in function_body("saveToMouse")


def test_loading_from_the_mouse_still_reports_a_missing_macro():
    body = function_body("loadFromMouse")
    assert 'page.tr("ERR This button has no stored macro.")' in body
    assert "page.fillFrom(info)" in body


def test_new_texts_are_translated():
    for message in ("Stored in the mouse", "No macros are stored in the mouse.",
                    "The buttons have not been read from the mouse yet.",
                    "Macro “{name}” (×{repeat}, {events} events)", "Remove from the button",
                    "Removing the macro and restoring the factory function of the button…"):
        assert f'"{message}":' in I18N, message
