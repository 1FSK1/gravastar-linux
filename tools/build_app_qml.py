#!/usr/bin/env python3
"""Generate app/qml/ (the standalone settings window) from the Plasma widget's QML.

The widget's `main.qml` is the single source of truth for the settings UI until the
widget is slimmed down. This script lifts out its model block and settings window,
swaps the Plasma-only parts (PlasmoidItem, Plasma5Support DataSources) for small
stand-ins backed by the Python `backend` object, and copies the page files and the
Gs* style kit. The settings UI draws everything itself (GsTheme.js palette), so it
needs no Kirigami and looks the same in the widget and in the app.

    tools/build_app_qml.py          # rewrite app/qml/
    tools/build_app_qml.py --check  # exit 1 if app/qml/ is out of date

Every replacement asserts that its anchor text occurs exactly once, so a change in
main.qml that breaks an anchor fails loudly instead of producing a broken app.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "package/contents/ui"
OUT = ROOT / "app/qml"
# QML files copied unchanged: the pages, the self-drawn controls and the Gs* style kit.
STYLE_FILES = ("GsButton.qml", "GsCaption.qml", "GsDots.qml", "GsFrame.qml", "GsLabel.qml",
               "GsNavButton.qml", "GsPageScroll.qml", "GsScrollArea.qml", "GsScrollBar.qml", "GsSlider.qml", "GsSpinBox.qml",
               "GsTextArea.qml", "GsTextField.qml", "GsTip.qml", "GsTitle.qml")
PAGE_FILES = ("ButtonsPage.qml", "MacrosPage.qml", "LightOptionSelector.qml", "LightToggle.qml",
              "MouseShot.qml", "SlotTag.qml") + STYLE_FILES
SCRIPT_FILES = ("Logic.js", "I18n.js", "GsTheme.js", "Photos.js")
# Photos of the mice (binary, copied unchanged): photoN.png for MID 01..05.
ASSET_FILES = tuple(f"photo{n}.png" for n in range(5))


def once(text, old, new):
    assert text.count(old) == 1, (text.count(old), old[:80])
    return text.replace(old, new)


def regex_once(text, pattern, new):
    matches = re.findall(pattern, text, flags=re.S)
    assert len(matches) == 1, (len(matches), pattern[:80])
    return re.sub(pattern, lambda _m: new, text, count=1, flags=re.S)


def indent(text, spaces):
    pad = " " * spaces
    return "".join((pad + line if line.strip() else line) for line in text.splitlines(True))


def dedent(text, spaces):
    pad = " " * spaces
    lines = []
    for line in text.splitlines(True):
        if line.strip():
            assert line.startswith(pad), line
            line = line[spaces:]
        lines.append(line)
    return "".join(lines)


def extract(main):
    start_marker = "PlasmoidItem {\n    id: root\n\n"
    assert main.count(start_marker) == 1
    model_start = main.index(start_marker) + len(start_marker)
    model_end = main.index("\n    toolTipMainText:")
    model = main[model_start:model_end].rstrip("\n") + "\n"

    window_head = "    Window {\n        id: settingsWindow\n"
    assert main.count(window_head) == 1
    window_start = main.index(window_head)
    body_start = main.index("        property int activePage: 0\n", window_start) + len(
        "        property int activePage: 0\n")
    sources_start = main.index("    Plasma5Support.DataSource {\n        id: batterySource")
    window_text = main[body_start:sources_start].rstrip()
    assert window_text.endswith("\n    }"), "settings Window block must end right before batterySource"
    body = window_text[: -len("\n    }")].strip("\n") + "\n"
    sources = main[sources_start:]
    return model, body, sources


STAND_INS = {
    "batterySource": """    QtObject {
        id: batterySource
        // Fed by backend.cacheLine (the app reads the cache file directly).
        function finished(sourceName) { }
        function newData(sourceName, data) {""",
    "commandSource": """    QtObject {
        id: commandSource
        function connectSource(source) { settingsWindow.startJob("command", source) }
        function disconnectSource(source) { }
        function newData(sourceName, data) {""",
    "languageSource": """    QtObject {
        id: languageSource
        // The app learns about language changes from backend.language instead.
        property string pending: ""
        function disconnectSource(source) { }
        function newData(sourceName, data) {""",
    "deviceSource": """    QtObject {
        id: deviceSource
        function connectSource(source) { settingsWindow.startJob("device", source) }
        function disconnectSource(source) { settingsWindow.cancelJob("device", source) }
        function newData(sourceName, data) {""",
}

BANNER = """                GsFrame {
                    Layout.fillWidth: true
                    visible: settingsWindow.daemonProblem.length > 0
                    implicitHeight: bannerLabel.implicitHeight + 20
                    cut: 8
                    fillColor: Gs.negativeFill
                    strokeColor: Gs.negative
                    GsLabel {
                        id: bannerLabel
                        anchors.fill: parent
                        anchors.margins: 10
                        text: root.tr(settingsWindow.daemonProblem)
                        color: Gs.negative
                        wrapMode: Text.WordWrap
                    }
                }

"""

JOBS = """    // ---- Plasma5Support.DataSource stand-ins -------------------------------
    // The widget starts commands through `executable` data sources. Here every
    // command goes to the Python backend with a job id; the answer comes back
    // through backend.jobFinished and is handed to the very same handlers.
    property var jobs: ({})
    property int nextJobId: 1

    function startJob(kind, source) {
        const args = source.replace(/^\\S*gravastar-battery\\s*/, "")
        const jobId = settingsWindow.nextJobId
        settingsWindow.nextJobId = jobId + 1
        settingsWindow.jobs[jobId] = { kind: kind, source: source }
        backend.run(jobId, args)
    }

    function cancelJob(kind, source) {
        for (const jobId of Object.keys(settingsWindow.jobs)) {
            const job = settingsWindow.jobs[jobId]
            if (job.kind === kind && job.source === source) {
                delete settingsWindow.jobs[jobId]
                return
            }
        }
    }

    function jobFinished(jobId, stdoutText, stderrText) {
        const job = settingsWindow.jobs[jobId]
        if (!job)
            return                       // cancelled by the watchdog
        delete settingsWindow.jobs[jobId]
        const data = { stdout: stdoutText, stderr: stderrText }
        if (job.kind === "command")
            commandSource.newData(job.source, data)
        else
            deviceSource.newData(job.source, data)
    }

    Connections {
        target: backend
        function onJobFinished(jobId, stdoutText, stderrText) {
            settingsWindow.jobFinished(jobId, stdoutText, stderrText)
        }
        function onCacheLine(line) {
            batterySource.newData("cache", { stdout: line })
        }
        function onLanguageChanged() {
            root.applyLanguage(backend.language)
        }
        function onRaiseRequested() {
            // A second launch (e.g. the widget's gear) asks this window to come forward.
            settingsWindow.show()
            settingsWindow.raise()
            settingsWindow.requestActivate()
        }
    }
"""


def build():
    main = (UI / "main.qml").read_text(encoding="utf-8")
    model, body, sources = extract(main)

    # --- data sources -> stand-ins ---------------------------------------
    for name, stand_in in STAND_INS.items():
        pattern = (r"    Plasma5Support\.DataSource \{\n        id: " + name +
                   r"\n.*?        onNewData: \(sourceName, data\) => \{")
        sources = regex_once(sources, pattern, stand_in)
    assert "Plasma5Support" not in sources
    # The widget's cache-poll timer has no job here: the app's Bridge timer feeds backend.cacheLine.
    sources = regex_once(sources, r"    // ---- cache poll \(widget only.*?    // ---- end cache poll ----\n\n", "")
    assert "batterySource.poll" not in sources and "cachePoll" not in sources
    assert sources.count("Timer {") == 1

    # --- window body ------------------------------------------------------
    anchor = "                anchors.margins: 20\n                spacing: 14\n\n"
    body = once(body, anchor, anchor + BANNER)
    # The window is closed with its frame: there is no close button to rewire any more.
    assert "settingsWindow.hide()" not in body
    # The settings UI is self-styled: no Kirigami, no plain QQC2 controls in the window body.
    assert "Kirigami" not in body, "the settings window must use the Gs palette only"
    body = dedent(body, 4)

    header = (
        "// GENERATED by tools/build_app_qml.py from package/contents/ui/main.qml.\n"
        "// Do not edit: change main.qml (or the generator) and run the script again.\n"
        "import QtQuick\n"
        "import QtQuick.Window\n"
        "import QtQuick.Controls\n"
        "import QtQuick.Layouts\n"
        'import "Logic.js" as Logic\n'
        'import "I18n.js" as I18n\n'
        'import "GsTheme.js" as Gs\n'
        "\n"
        "Window {\n"
        "    id: settingsWindow\n"
        "    width: 900\n"
        "    height: 700\n"
        "    minimumWidth: 760\n"
        "    minimumHeight: 540\n"
        "    visible: true\n"
        '    title: root.tr("GravaStar — Mouse settings")\n'
        "    color: Gs.bg0\n"
        "\n"
        "    property int activePage: 0\n"
        "    // Empty when the daemon is installed and speaks a compatible API.\n"
        "    readonly property string daemonProblem: backend.daemonProblem\n"
        "\n"
        "    Component.onCompleted: root.applyLanguage(backend.language)\n"
        "\n"
        "    // ---- model, state handling and command queues (from main.qml) ----------\n"
        "    Item {\n"
        "        id: root\n"
        '        objectName: "appRoot"       // looked up by `gravastar-settings --check`\n'
        "        visible: false\n"
    )
    out = header + indent(model, 4).rstrip("\n") + "\n    }\n\n"
    out += JOBS + "\n"
    out += sources.rstrip("\n").rsplit("\n}", 1)[0] + "\n\n"
    out += body
    out += "}\n"

    files = {"Main.qml": out}
    for name in PAGE_FILES + SCRIPT_FILES:
        text = (UI / name).read_text(encoding="utf-8")
        assert "Kirigami" not in text and "org.kde" not in text, name
        files[name] = text
    for name in ASSET_FILES:
        files[name] = (UI / name).read_bytes()
    return files


def main(argv):
    files = build()
    stale = []
    for name, content in files.items():
        target = OUT / name
        if "--check" in argv:
            current = target.read_bytes() if target.exists() else None
            expected = content if isinstance(content, bytes) else content.encode("utf-8")
            if current != expected:
                stale.append(name)
        else:
            OUT.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                target.write_bytes(content)
            else:
                target.write_text(content, encoding="utf-8")
    if "--check" in argv:
        if stale:
            print("Out-of-date files in app/qml/: " + ", ".join(stale))
            return 1
        print("app/qml/ is up to date.")
        return 0
    print("Written: " + ", ".join(files))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
