"""Regression tests for LED control rendering and state confirmation."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QML = (ROOT / "package/contents/ui/main.qml").read_text(encoding="utf-8")
SELECTOR = (ROOT / "package/contents/ui/LightOptionSelector.qml").read_text(encoding="utf-8")
TOGGLE = (ROOT / "package/contents/ui/LightToggle.qml").read_text(encoding="utf-8")


def test_led_changes_are_shown_immediately_and_rolled_back_on_error():
    assert "function requestLightSetting(key, value)" in QML
    assert "root.setLightValue(key, requested)" in QML  # optimistic update on click
    assert "function finishLightCommandWithSuccess()" in QML
    assert "function finishLightCommandWithError()" in QML
    assert "root.setLightValue(key, root.lightConfirmed[key])" in QML  # rollback
    assert 'const hasSuccess = outputLines.some(line => line.startsWith("OK"))' in QML
    assert "sourceName === root.lightPendingSource" in QML


def test_led_commands_are_queued_not_blocked():
    assert "property var lightQueue" in QML
    assert "function nextLightCommand()" in QML
    assert "root.lightQueue = queue" in QML


def test_led_selectors_are_not_native_combo_boxes():
    assert "LightOptionSelector {" in QML
    assert "id: lightModeSelector" in QML
    assert "id: lightOffTimeSelector" in QML
    assert "lightModeCombo" not in QML
    assert "lightOffTimeCombo" not in QML
    assert "ComboBox" not in SELECTOR
    assert "ItemDelegate" not in SELECTOR
    assert "highlightedIndex" not in SELECTOR
    assert "index === control.currentIndex" in SELECTOR
    assert "MouseArea" in SELECTOR


def test_toggle_has_only_one_custom_thumb_and_no_control_style():
    assert "LightToggle {" in QML
    assert "lightMoveSwitchButton" not in QML
    assert "Button {" not in TOGGLE
    assert "Switch {" not in TOGGLE
    assert "Rectangle {" in TOGGLE
    assert "id: thumb" in TOGGLE
    assert "onClicked: control.toggled()" in TOGGLE
    assert TOGGLE.count("id: thumb") == 1


def test_cache_poll_does_not_overwrite_led_state_during_write_or_drag():
    assert 'if (fields.length >= 20 && root.lightCacheAcceptable())' in QML
    assert "!root.lightBusy && !root.lightDragging && Date.now() >= root.lightHoldUntil" in QML


def test_led_controls_are_not_greyed_out_during_write():
    assert "!root.lightCommandPending" not in QML
    assert QML.count("enabled: root.lightControlsEnabled") >= 6


def test_lighting_page_has_no_horizontal_scrollbar():
    assert "GsPageScroll {\n                                id: lightingScroll" in QML
    page_scroll = (ROOT / "package/contents/ui/GsPageScroll.qml").read_text(encoding="utf-8")
    assert "ScrollBar.horizontal.policy: ScrollBar.AlwaysOff" in page_scroll


if __name__ == "__main__":
    test_led_changes_are_shown_immediately_and_rolled_back_on_error()
    test_led_commands_are_queued_not_blocked()
    test_led_selectors_are_not_native_combo_boxes()
    test_toggle_has_only_one_custom_thumb_and_no_control_style()
    test_cache_poll_does_not_overwrite_led_state_during_write_or_drag()
    test_led_controls_are_not_greyed_out_during_write()
    test_lighting_page_has_no_horizontal_scrollbar()
    print("PASS: LED UI rendering and cache synchronization regression checks")
