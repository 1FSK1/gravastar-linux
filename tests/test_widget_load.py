"""v2.7.1: the widget must stay light for plasmashell.

Every read the widget makes is a process started by plasmashell, on the thread that also draws the panel
and the volume OSD. Before 2.7.1 the widget started the whole Python daemon every 3 s (only to read the
language) and a `cat` every 1 s (every 0.12 s with the popup open); scrolling the volume on the panel and
opening the popup stuttered. These tests keep the number of processes small."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "package/contents/ui"
MAIN = (UI / "main.qml").read_text(encoding="utf-8")
APP = (ROOT / "app/qml/Main.qml").read_text(encoding="utf-8")
node = shutil.which("node")
needs_node = pytest.mark.skipif(node is None, reason="node is not installed")


def block(text, start, end):
    return text[text.index(start):text.index(end)]


def test_no_data_source_repeats_a_command_by_itself():
    """`interval: N` on an executable source re-runs the command forever; here every read is one-shot."""
    sources = re.findall(r"Plasma5Support\.DataSource \{(.*?)\n    \}\n", MAIN, flags=re.S)
    assert len(sources) == 5
    for source in sources:
        assert "interval: 0" in source, source[:80]
        assert "connectedSources" not in source, source[:80]


def test_the_battery_is_read_slowly_while_only_the_icon_is_shown():
    poll = block(MAIN, "id: cachePoll", "onExpandedChanged")
    idle, busy = re.search(r"interval: root\.watched \? (\d+) : (\d+)", poll).groups()
    assert int(idle) >= 250, "at most 4 reads a second even with the popup open"
    assert int(busy) >= 3000, "at most one read every 3 s while only the icon is shown"


def test_opening_the_popup_reads_at_once_and_the_gear_pauses_the_fast_rate():
    opened = block(MAIN, "onExpandedChanged", "// The language lives")
    assert "batterySource.poll()" in opened and "root.refreshLanguage()" in opened
    assert "!root.settingsLaunching" in MAIN[MAIN.index("readonly property bool watched"):][:160]
    assert "root.settingsLaunching = true" in MAIN       # openSettings() sets it, launchSource clears it


def test_the_language_is_not_read_by_a_python_start_every_few_seconds():
    language = block(MAIN, "id: languageRefresh", "// ---- end cache poll ----")
    idle = int(re.search(r"interval: root\.expanded \? (\d+) : (\d+)", language).group(2))
    opened = int(re.search(r"interval: root\.expanded \? (\d+) : (\d+)", language).group(1))
    assert opened >= 10000 and idle >= 60000
    assert "triggeredOnStart: true" in language          # the first read, as before, at the start
    source = MAIN[MAIN.index("id: languageSource"):]
    assert "languageSource.disconnectSource(sourceName)" in source          # one-shot: released at once
    assert "now - languageSource.startedAt < 5000" in source                # a slow answer is not asked twice


def test_the_app_keeps_none_of_the_widget_only_pollers():
    for name in ("cachePoll", "languageRefresh", "refreshLanguage", "onExpandedChanged", "readonly property bool watched"):
        assert name not in APP, name
    assert "function disconnectSource(source) { }" in APP[APP.index("id: languageSource"):][:300]


def test_pictures_of_your_own_are_decoded_off_the_gui_thread_and_not_at_full_size():
    popup = MAIN[MAIN.index("source: Qt.resolvedUrl(root.shownMouseImage)"):][:600]
    assert "asynchronous: true" in popup and "sourceSize.width: 240" in popup
    shot = (UI / "MouseShot.qml").read_text(encoding="utf-8")
    image = shot[shot.index("id: photo"):][:900]
    assert "asynchronous: true" in image
    assert "sourceSize.width: Photos.WIDTH * 2" in image and "sourceSize.height: Photos.HEIGHT * 2" in image


def extract_function(text, name):
    start = text.index(f"function {name}(")
    brace = text.index("{", start)
    depth = 0
    for index in range(brace, len(text)):
        depth += text[index] == "{"
        depth -= text[index] == "}"
        if depth == 0:
            return text[start:index + 1]
    raise AssertionError(name)


@needs_node
def test_a_quiet_poll_does_not_replace_the_confirmed_settings():
    """snapshotLightConfirmed() runs after every cache read: it must allocate only when a value changed."""
    script = """
var root = {
  lightConfirmed: {}, lightKeys: ["light_mode", "light_rgb"], assigned: 0,
  lightValueString: function (key) { return key === "light_mode" ? String(root.mode) : root.rgb },
  mode: 2, rgb: "1,2,3"
}
var name = "lightConfirmed"
Object.defineProperty(root, name, {
  get: function () { return root._confirmed }, set: function (value) { root._confirmed = value; root.assigned += 1 }
})
root._confirmed = {}
root.snapshotLightConfirmed = """ + extract_function(MAIN, "snapshotLightConfirmed").replace("function snapshotLightConfirmed(", "function (", 1) + """
root.snapshotLightConfirmed()
var first = root._confirmed
root.snapshotLightConfirmed(); root.snapshotLightConfirmed()
var same = root._confirmed === first
root.mode = 3
root.snapshotLightConfirmed()
console.log(JSON.stringify({ assigned: root.assigned, same: same, now: root._confirmed }))
"""
    result = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["assigned"] == 2 and data["same"] is True            # first fill, then only the real change
    assert data["now"] == {"light_mode": "3", "light_rgb": "1,2,3"}
