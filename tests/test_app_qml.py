"""Static and node-based checks of the generated standalone-app QML.

No Qt is available in the test environment, so these tests guard what can be guarded:
the generated files match the widget's QML, every name the QML uses on the theme, the
model and the backend actually exists, and the job stand-ins behave like the
Plasma data sources they replace.
"""
import importlib.util
import json
import re
import shutil
import subprocess
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / "app/qml"
UI = ROOT / "package/contents/ui"
spec = importlib.util.spec_from_file_location("build_app_qml", ROOT / "tools/build_app_qml.py")
generator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generator)

FILES = ["Main.qml"] + list(generator.PAGE_FILES)
TEXT = {name: (QML / name).read_text(encoding="utf-8") for name in FILES}
MAIN = TEXT["Main.qml"]

node = shutil.which("node")
needs_node = pytest.mark.skipif(node is None, reason="node is not installed")


def strip_noise(text):
    """Remove comments and string literals so braces can be counted."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r'"(?:\\.|[^"\\\n])*"', '""', text)
    text = re.sub(r"'(?:\\.|[^'\\\n])*'", "''", text)
    return re.sub(r"/(?:\\.|[^/\\\n])+/[gimsuy]*(?=[.,;)\s])", "/r/", text)


def test_generated_files_match_widget_sources():
    for name, content in generator.build().items():
        expected = content if isinstance(content, bytes) else content.encode("utf-8")
        assert (QML / name).read_bytes() == expected, f"{name} is stale: run tools/build_app_qml.py"


def test_generator_check_flag(capsys):
    assert generator.main(["--check"]) == 0


@pytest.mark.parametrize("name", FILES)
def test_braces_and_parentheses_balance(name):
    clean = strip_noise(TEXT[name])
    for open_, close in ("{}", "()", "[]"):
        assert clean.count(open_) == clean.count(close), (name, open_)


@pytest.mark.parametrize("name", FILES)
def test_imports_are_portable(name):
    imports = re.findall(r"^import\s+(.+)$", TEXT[name], flags=re.M)
    assert imports
    for line in imports:
        assert (line.startswith("Qt") or line.startswith('"Logic.js"') or
                line.startswith('"I18n.js"') or line.startswith('"GsTheme.js"') or
                line.startswith('"Photos.js"')), (name, line)
    code = re.sub(r"//[^\n]*", "", TEXT[name])
    for forbidden in ("org.kde", "Plasma", "Kirigami", "i18n("):
        assert forbidden not in code, (name, forbidden)


def test_no_theme_directory_is_shipped_any_more():
    assert not (QML / "theme").exists()


def model_members():
    start = MAIN.index("        id: root\n")
    end = MAIN.index("    // ---- Plasma5Support.DataSource stand-ins")
    block = MAIN[start:end]
    names = set(re.findall(r"(?:property\s+\w+|readonly property\s+\w+)\s+(\w+)", block))
    names |= set(re.findall(r"^\s+function\s+(\w+)\(", block, flags=re.M))
    return names


def test_pages_only_use_existing_host_members():
    members = model_members()
    for name in ("ButtonsPage.qml", "MacrosPage.qml"):
        used = set(re.findall(r"\bhost\.(\w+)", TEXT[name]))
        assert used, name
        assert used <= members, (name, used - members)


def test_window_body_uses_existing_model_members():
    members = model_members()
    used = set(re.findall(r"\broot\.(\w+)", MAIN))
    assert used <= members, used - members


def test_ids_referenced_are_declared():
    declared = set(re.findall(r"\bid:\s*(\w+)", MAIN))
    for ident in ("root", "settingsWindow", "batterySource", "commandSource", "deviceSource",
                  "deviceWatchdog", "lightBrightnessSlider", "lightSpeedSlider"):
        assert ident in declared, ident
    for ident in set(re.findall(r"\b(\w+(?:Source|Watchdog|Slider|Window))\.", MAIN)):
        assert ident in declared, ident


def test_backend_members_exist_in_shim():
    shim_text = (ROOT / "app/gravastar_settings.py").read_text(encoding="utf-8")
    used = set(re.findall(r"\bbackend\.(\w+)", strip_noise(MAIN)))
    assert used == {"daemonProblem", "language", "run"}, used
    assert "def run(self, job_id, args)" in shim_text
    assert "def daemonProblem(self)" in shim_text
    assert "def language(self)" in shim_text
    for signal in re.findall(r"function on(\w+)\(", MAIN):
        assert f"{signal[0].lower()}{signal[1:]} = qt.Signal" in shim_text, signal


def test_no_plasma_objects_left_in_main():
    assert "Plasma5Support" not in re.sub(r"//[^\n]*", "", MAIN)
    assert "PlasmoidItem" not in MAIN and "Plasmoid." not in MAIN
    assert 'import "GsTheme.js" as Gs' in MAIN
    assert "Kirigami" not in MAIN


def test_window_is_a_toplevel_that_closes_the_app():
    assert re.search(r"^Window \{\n    id: settingsWindow", MAIN, flags=re.M)
    assert "visible: true" in MAIN
    # no ✕ and no "Close" button: the window is closed with its frame
    assert "settingsWindow.hide()" not in MAIN and "settingsWindow.close()" not in MAIN
    assert "✕" not in MAIN and "Zamknij" not in MAIN and "Close" not in MAIN


def test_self_test_object_name_present():
    assert 'objectName: "appRoot"' in MAIN


def test_banner_shows_daemon_problem():
    assert "settingsWindow.daemonProblem.length > 0" in MAIN


def test_pages_and_logic_are_copies_of_the_widget_ones():
    assert (QML / "Logic.js").read_text(encoding="utf-8") == (UI / "Logic.js").read_text(encoding="utf-8")
    for name in generator.PAGE_FILES + generator.SCRIPT_FILES:
        assert (QML / name).read_text(encoding="utf-8") == (UI / name).read_text(encoding="utf-8"), name


def test_widget_still_has_its_own_settings_window():
    main = (UI / "main.qml").read_text(encoding="utf-8")
    assert "Plasma5Support.DataSource" in main and "id: settingsWindow" in main


# ---- the stand-ins for Plasma5Support.DataSource, run in node -------------------------

def job_harness(scenario):
    start = MAIN.index("    property var jobs: ({})")
    end = MAIN.index("    Connections {\n        target: backend")
    segment = MAIN[start:end]
    segment = segment.replace("    property var jobs: ({})\n    property int nextJobId: 1\n", "")
    functions = re.sub(r"^    function (\w+)\(", r"settingsWindow.\1 = function (", segment, flags=re.M)
    script = """
const settingsWindow = { jobs: {}, nextJobId: 1 };
const log = [];
const backend = { run(id, args) { log.push(['run', id, args]); } };
const commandSource = {
  connectSource(s) { settingsWindow.startJob('command', s); }, disconnectSource() {},
  newData(n, d) { log.push(['command', n, d]); } };
const deviceSource = {
  connectSource(s) { settingsWindow.startJob('device', s); },
  disconnectSource(s) { settingsWindow.cancelJob('device', s); },
  newData(n, d) { log.push(['device', n, d]); } };
""" + functions + "\n" + scenario + "\nconsole.log(JSON.stringify(log));"
    result = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


@needs_node
def test_jobs_strip_daemon_path_and_route_results():
    log = job_harness("""
commandSource.connectSource('/usr/local/bin/gravastar-battery --set light_mode 3');
deviceSource.connectSource('/usr/local/bin/gravastar-battery --buttons');
settingsWindow.jobFinished(2, 'OK buttons', '');
settingsWindow.jobFinished(1, 'OK light_mode', '');
""")
    assert log[0] == ["run", 1, "--set light_mode 3"]
    assert log[1] == ["run", 2, "--buttons"]
    assert log[2] == ["device", "/usr/local/bin/gravastar-battery --buttons", {"stdout": "OK buttons", "stderr": ""}]
    assert log[3][0] == "command" and log[3][2]["stdout"] == "OK light_mode"


@needs_node
def test_identical_command_strings_complete_independently():
    log = job_harness("""
const s = '/usr/local/bin/gravastar-battery --set light_mode 3';
commandSource.connectSource(s); commandSource.connectSource(s);
settingsWindow.jobFinished(1, 'OK a', '');
settingsWindow.jobFinished(2, 'OK b', '');
""")
    results = [entry[2]["stdout"] for entry in log if entry[0] == "command"]
    assert results == ["OK a", "OK b"]


@needs_node
def test_watchdog_cancel_drops_late_result():
    log = job_harness("""
const s = '/usr/local/bin/gravastar-battery --buttons';
deviceSource.connectSource(s);
deviceSource.disconnectSource(s);          // watchdog gave up
settingsWindow.jobFinished(1, 'OK late', '');
""")
    assert [entry[0] for entry in log] == ["run"]


@needs_node
def test_unknown_job_id_is_ignored():
    log = job_harness("settingsWindow.jobFinished(-1, 'x', '');")
    assert log == []


@needs_node
def test_cache_handler_parses_sample_line():
    """Run batterySource.newData with the sample cache line against a stub model."""
    start = MAIN.index("        function newData(sourceName, data) {", MAIN.index("id: batterySource"))
    end = MAIN.index("    QtObject {\n        id: commandSource")
    handler = MAIN[start:end].rstrip()
    assert handler.endswith("}\n    }")
    handler = handler[: -len("\n    }")]
    handler = handler.replace("function newData(", "batterySource.newData = function (", 1)
    logic = (UI / "Logic.js").read_text(encoding="utf-8").replace(".pragma library", "", 1)
    script = logic + """
const root = {
  dpiText: 'x', connected: false, statusText: '', batteryText: '', charging: false,
  currentDeviceKey: '',
  deviceText: '', currentMid: '', lightTimeoutValues: [1,3,6,30,60,90,120,150,180,210,240],
  lodRaws: [3,1,2], sleepTimeValues: [3,6,30,60,90,120,150,180,210,240],
  lightCacheAcceptable() { return true; }, snapshotLightConfirmed() {},
  setMouseProfile(m) { this.currentMid = m; } };
const batterySource = { finished() {} };
""" + handler + """
batterySource.newData('cache', { stdout: '%s' });
console.log(JSON.stringify({c: root.connected, b: root.batteryText, d: root.dpiText, m: root.currentMid,
  lod: root.lodValue, sleep: root.sleepTimeValue, rate: root.reportRateRaw, mode: root.lightMode,
  bright: root.lightBrightness, speed: root.lightSpeed}));
""" % "87 0 4012 01 F548 1600 2 1 1 0 1 3 255 128 0 4 5 1 0 60 2 3 1 1 30"
    result = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    got = json.loads(result.stdout)
    assert got == {"c": True, "b": "87%", "d": "1600", "m": "01", "lod": 2, "sleep": 30,
                   "rate": 1, "mode": 3, "bright": 6, "speed": 5}
