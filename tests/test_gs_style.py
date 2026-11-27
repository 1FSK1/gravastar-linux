"""The GravaStar look of the settings UI (v2.2).

No Qt is available here, so these tests guard what can be guarded without drawing:
the palette is one set of values on both sides, every colour name used in QML exists,
every type used in QML is a Qt type or a file that ships, the settings window and the
pages use only the self-styled Gs* controls, imports match usage, the geometry formulas
of the cut-corner frame and of the slider ticks are right, contrast is readable, and the
app's Qt palette is built from the same colours.
"""
import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "package/contents/ui"
APP_QML = ROOT / "app/qml"

spec = importlib.util.spec_from_file_location("build_app_qml", ROOT / "tools/build_app_qml.py")
generator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generator)

core_spec = importlib.util.spec_from_file_location("settings_core_style", ROOT / "app/settings_core.py")
core = importlib.util.module_from_spec(core_spec)
core_spec.loader.exec_module(core)

shim_spec = importlib.util.spec_from_file_location("gravastar_settings_style", ROOT / "app/gravastar_settings.py")
shim = importlib.util.module_from_spec(shim_spec)
shim_spec.loader.exec_module(shim)

THEME_JS = (UI / "GsTheme.js").read_text(encoding="utf-8")
MAIN = (UI / "main.qml").read_text(encoding="utf-8")
STYLE_FILES = generator.STYLE_FILES
PAGES = ("ButtonsPage.qml", "MacrosPage.qml")
ALL_QML = sorted(p.name for p in UI.glob("*.qml") if p.name != "main.qml") + ["main.qml"]
STYLED = [name for name in ALL_QML if name != "main.qml"]


def strip_noise(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r'"(?:\\.|[^"\\\n])*"', '""', text)
    return re.sub(r"'(?:\\.|[^'\\\n])*'", "''", text)


def settings_window(main=MAIN):
    start = main.index("    Window {\n        id: settingsWindow\n")
    end = main.index("    Plasma5Support.DataSource {\n        id: batterySource")
    return main[start:end]


def palette_from_js():
    return {name: value for name, value in re.findall(r'^var (\w+) = "(#[0-9a-fA-F]{6,8})"', THEME_JS, flags=re.M)}


# ---------------------------------------------------------------- palette

def test_palette_is_the_same_in_qml_and_python():
    assert palette_from_js() == core.GS_COLORS


def test_palette_has_one_accent_and_dark_surfaces():
    colors = palette_from_js()
    for surface in ("bg0", "bg1", "bg2", "bg3"):
        value = colors[surface].lstrip("#")
        assert max(int(value[i:i + 2], 16) for i in (0, 2, 4)) < 0x30, surface
    assert colors["accent"].lower() == "#f2b42b"
    # alpha colours are written #AARRGGBB over the colour they tint
    assert colors["accentFill"][3:].lower() == colors["accent"][1:].lower()
    assert colors["negativeFill"][3:].lower() == colors["negative"][1:].lower()


def luminance(value):
    value = value.lstrip("#")[-6:]
    channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(foreground, background):
    colors = palette_from_js()
    a, b = luminance(colors[foreground]), luminance(colors[background])
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


@pytest.mark.parametrize("foreground,background,minimum", [
    ("text", "bg0", 7), ("text", "bg1", 7), ("text", "bg3", 7),
    ("muted", "bg0", 4.5), ("muted", "bg1", 4.5), ("muted", "bg2", 4.5), ("muted", "bg3", 4.5),
    ("accent", "bg0", 7), ("accent", "bg2", 7),
    ("accentOn", "accent", 7), ("accentOn", "accentHi", 7),
    ("positive", "bg1", 4.5), ("negative", "bg1", 4.5), ("negative", "bg0", 4.5),
    ("dim", "bg0", 3),
])
def test_text_is_readable(foreground, background, minimum):
    assert contrast(foreground, background) >= minimum


def test_gs_names_used_in_qml_exist_in_the_palette():
    known = set(palette_from_js()) | {"mono"}
    for name in ALL_QML:
        used = set(re.findall(r"\bGs\.(\w+)", strip_noise((UI / name).read_text(encoding="utf-8"))))
        assert used <= known, (name, used - known)
    assert re.search(r'^var mono = "monospace";', THEME_JS, flags=re.M)


def test_theme_file_is_a_pragma_library():
    assert THEME_JS.startswith(".pragma library")


# ---------------------------------------------------------------- the settings UI is self-styled

PLAIN_CONTROLS = ("Label", "Button", "SpinBox", "Slider", "TextField", "TextArea")


@pytest.mark.parametrize("name", PAGES + ("LightOptionSelector.qml", "LightToggle.qml"))
def test_pages_use_only_gs_controls_and_no_kirigami(name):
    code = strip_noise((UI / name).read_text(encoding="utf-8"))
    assert "Kirigami" not in code and "org.kde" not in code
    for control in PLAIN_CONTROLS:
        assert not re.search(r"(?<![\w.])" + control + r"\s*\{", code), (name, control)


def test_settings_window_uses_only_gs_controls():
    code = strip_noise(settings_window())
    assert "Kirigami" not in code
    for control in PLAIN_CONTROLS:
        assert not re.search(r"(?<![\w.])" + control + r"\s*\{", code), control
    # scrolling pages are GsPageScroll (own lane for the bar); text areas must be wrapped
    assert "GsNavButton {" in code and "GsFrame {" in code and "GsTitle {" in code
    assert "active: settingsWindow.activePage === index" in code


def test_nav_button_is_not_checkable():
    code = strip_noise((UI / "GsNavButton.qml").read_text(encoding="utf-8"))
    assert "checkable" not in code and "control.checked" not in code and "property bool active" in code


def popup_source():
    return MAIN[MAIN.index("fullRepresentation:"):MAIN.index("Zębatka: uruchamia")]


def test_panel_icon_keeps_the_desktop_theme():
    assert "import org.kde.kirigami as Kirigami" in MAIN
    compact = MAIN[MAIN.index("compactRepresentation:"):MAIN.index("fullRepresentation:")]
    assert "Kirigami.Theme" in compact and "Gs." not in compact


def test_popup_is_drawn_in_the_gs_style():
    """v2.5.2: the popup looks like the settings window, not like a plain Plasma dialog."""
    popup = popup_source()
    code = strip_noise(popup)
    assert "Kirigami" not in code
    for control in PLAIN_CONTROLS:
        assert not re.search(r"(?<![\w.])" + control + r"\s*\{", code), control
    for needle in ("GsFrame {", "GsLabel {", "GsCaption {", "GsButton {", "Gs.mono", "Gs.bg0", "Gs.accent",
                   "Gs.positive", "Gs.negative"):
        assert needle in code, needle
    # the status orb and the model caption of the settings window header
    assert "root.connected ? Gs.positive : Gs.negative" in code
    assert "font.capitalization: Font.AllUppercase" in code and "font.letterSpacing" in code
    assert "root.tr(\"Connected\")" in popup and "root.tr(\"Not connected\")" in popup


def test_popup_keeps_its_size_and_readings():
    popup = popup_source()
    assert "Layout.minimumWidth: 440" in popup and "Layout.maximumWidth: 440" in popup
    outer = popup[:popup.index("GsFrame {")]           # the popup's own size, not its children's
    heights = set(re.findall(r"Layout\.(?:minimum|preferred|maximum)Height: (\d+)", outer))
    assert len(heights) == 1, heights                 # a fixed height: min = preferred = max
    for reading in ("root.batteryText", "root.dpiLabel", "root.showBolt", "root.mouseModel", "root.shownMouseImage"):
        assert reading in popup, reading
    assert 'GsCaption { text: root.tr("Battery") }' in popup and 'GsCaption { text: "DPI" }' in popup


def test_popup_gear_is_a_gs_button_that_opens_the_settings():
    popup = popup_source()
    gear = popup[popup.index("// The gear:"):popup.index("// Thin rule")]
    assert gear.count("GsButton {") == 1
    assert "onClicked: root.openSettings()" in gear
    assert 'ToolTip.text: root.tr("Mouse settings")' in gear
    assert "implicitWidth: 34" in gear                # narrow: it holds a glyph, not a word


def test_sidebar_has_numbered_entries_instead_of_emoji():
    window = settings_window()
    for number in ("01", "02", "03", "04", "05", "06"):
        assert f'["{number}", root.tr(' in window
    for emoji in ("🎯", "⚡", "▦", "☼", "⌘", "ⓘ"):
        assert emoji not in window        # (the battery popup keeps its own ⚡ charging mark)


def test_language_buttons_use_the_primary_state_only():
    header = MAIN[MAIN.index("// Interface language."):MAIN.index("// Hairline with a short yellow section")]
    assert "flat:" not in header
    assert "highlighted: root.language === modelData.code" in header


def test_every_style_component_ships_and_is_copied_to_the_app():
    on_disk = {p.name for p in UI.glob("Gs*.qml")}
    assert on_disk == set(STYLE_FILES)
    for name in STYLE_FILES + ("GsTheme.js",):
        assert (APP_QML / name).is_file(), name
        assert (APP_QML / name).read_text(encoding="utf-8") == (UI / name).read_text(encoding="utf-8")


# ---------------------------------------------------------------- types and imports

QT_TYPES = {
    "Item", "Rectangle", "Text", "Row", "Column", "Grid", "Flow", "Repeater", "MouseArea", "Timer",
    "Binding", "Connections", "QtObject", "Window", "Image", "Component",
    "Label", "Button", "ScrollView", "Slider", "SpinBox", "TextField", "TextArea", "TextInput", "ToolTip",
    "ToolButton", "ColumnLayout", "RowLayout", "GridLayout", "StackLayout",
    "Shape", "ShapePath", "PathLine", "Loader", "ScrollBar",
    "PlasmoidItem", "SystemPalette", "TextMetrics", "HoverHandler",
}
PLASMA_TYPES = {"Plasma5Support.DataSource", "PlasmoidItem"}


def declared_types(text):
    """Capitalised type names that open a block (also after `name: `)."""
    return set(re.findall(r"(?:^|[\s:])((?:[A-Z]\w*)(?:\.[A-Z]\w*)?)\s*\{", strip_noise(text), flags=re.M))


def test_every_type_used_is_known():
    local = {p.stem for p in UI.glob("*.qml")}
    for name in ALL_QML:
        text = (UI / name).read_text(encoding="utf-8")
        for used in declared_types(text):
            if used in PLASMA_TYPES or used.split(".")[0] in {"ListElement", "State"}:
                continue
            assert used in QT_TYPES or used in local, (name, used)


@pytest.mark.parametrize("name", ALL_QML)
def test_imports_match_usage(name):
    text = (UI / name).read_text(encoding="utf-8")
    code = strip_noise(text)
    imports = set(re.findall(r"^import\s+(\S+)", text, flags=re.M))

    def needs(pattern):
        return re.search(pattern, code) is not None

    if needs(r"\bLayout\.|\b(?:Column|Row|Grid|Stack)Layout\b"):
        assert "QtQuick.Layouts" in imports, name
    if needs(r"\b(?:Shape|ShapePath|PathLine)\b"):
        assert "QtQuick.Shapes" in imports, name
    if needs(r"(?<![\w.])(?:Label|Button|Slider|SpinBox|TextField|TextArea|ScrollView|ToolTip)\b(?!\w)"):
        assert "QtQuick.Controls" in imports, name
    assert "QtQuick" in imports, name
    if needs(r"\bGs\.\w+"):
        assert '"GsTheme.js"' in imports, name
    if needs(r"\bLogic\.\w+"):
        assert '"Logic.js"' in imports, name
    if needs(r"\bI18n\.\w+"):
        assert '"I18n.js"' in imports, name


def test_only_the_frame_needs_the_shapes_module():
    for name in ALL_QML:
        text = (UI / name).read_text(encoding="utf-8")
        assert ("import QtQuick.Shapes" in text) == (name == "GsFrame.qml"), name


@pytest.mark.parametrize("name", ALL_QML)
def test_braces_and_parentheses_balance_in_every_file(name):
    clean = strip_noise((UI / name).read_text(encoding="utf-8"))
    for open_, close in ("{}", "()", "[]"):
        assert clean.count(open_) == clean.count(close), (name, open_)


@pytest.mark.parametrize("name", STYLED)
def test_ids_are_unique_per_file(name):
    ids = re.findall(r"\bid:\s*(\w+)", strip_noise((UI / name).read_text(encoding="utf-8")))
    assert len(ids) == len(set(ids)), name


def test_components_have_a_single_root_object():
    for name in STYLE_FILES + ("LightToggle.qml", "LightOptionSelector.qml"):
        code = strip_noise((UI / name).read_text(encoding="utf-8"))
        body = re.sub(r"^import .*$", "", code, flags=re.M).strip()
        assert re.match(r"[A-Z]\w*\s*\{", body), name
        depth, roots = 0, 0
        for char in body:
            if char == "{":
                if depth == 0:
                    roots += 1
                depth += 1
            elif char == "}":
                depth -= 1
        assert roots == 1 and depth == 0, name


def test_gs_component_roots():
    expected = {
        "GsButton.qml": "Button", "GsCaption.qml": "Label", "GsDots.qml": "Item", "GsFrame.qml": "Item",
        "GsLabel.qml": "Label", "GsNavButton.qml": "Button", "GsPageScroll.qml": "ScrollView",
        "GsScrollArea.qml": "ScrollView", "GsScrollBar.qml": "ScrollBar",
        "GsSlider.qml": "Slider", "GsSpinBox.qml": "SpinBox", "GsTextArea.qml": "TextArea",
        "GsTextField.qml": "TextField", "GsTip.qml": "ToolTip", "GsTitle.qml": "RowLayout",
    }
    assert set(expected) == set(STYLE_FILES)
    for name, root in expected.items():
        code = re.sub(r"^import .*$", "", strip_noise((UI / name).read_text(encoding="utf-8")), flags=re.M)
        assert re.match(r"\s*" + root + r"\s*\{", code), (name, root)


# ---------------------------------------------------------------- behaviour that must survive the new skin

def test_controls_keep_their_logic():
    window = settings_window()
    # sliders still write only on release / when not pressed
    assert "onPressedChanged: if (!pressed && enabled) root.applyMouseSetting(\"light_brightness\"" in window
    assert "onPressedChanged: if (!pressed && enabled) root.applyMouseSetting(\"light_speed\"" in window
    for ident in ("lightBrightnessSlider", "lightSpeedSlider", "lightRedSpin", "lightGreenSpin", "lightBlueSpin"):
        assert f"id: {ident}" in window
    assert window.count("GsSlider {") == 2 and window.count("GsSpinBox {") == 3
    macros = (UI / "MacrosPage.qml").read_text(encoding="utf-8")
    assert "GsScrollArea {" in macros and "GsTextArea {\n                id: scriptArea" in macros
    assert "onTextChanged: page.scheduleCheck()" in macros
    buttons = (UI / "ButtonsPage.qml").read_text(encoding="utf-8")
    assert "delegate: GsFrame {\n                            id: card" in buttons


def test_selector_and_toggle_stay_self_drawn():
    for name in ("LightOptionSelector.qml", "LightToggle.qml"):
        code = (UI / name).read_text(encoding="utf-8")
        assert "import QtQuick.Controls" not in code, name
        assert "MouseArea" in code
    toggle = (UI / "LightToggle.qml").read_text(encoding="utf-8")
    assert "signal toggled()" in toggle and "property bool checked" in toggle
    selector = (UI / "LightOptionSelector.qml").read_text(encoding="utf-8")
    assert "signal activated(int index)" in selector


def test_no_animation_was_added():
    for name in ALL_QML:
        code = strip_noise((UI / name).read_text(encoding="utf-8"))
        assert not re.search(r"\b(?:Behavior|NumberAnimation|ColorAnimation|PropertyAnimation|"
                             r"SequentialAnimation|Transition)\b", code), name


# ---------------------------------------------------------------- geometry formulas (evaluated, not drawn)

def frame_points(width, height, cut=8, tl=True, tr=False, br=True, bl=False, stroke=1):
    text = (UI / "GsFrame.qml").read_text(encoding="utf-8")
    values = {
        "width": width, "height": height, "strokeWidth": stroke, "cut": cut,
        "inset": stroke / 2,
        "cornerTL": cut if tl else 0, "cornerTR": cut if tr else 0,
        "cornerBR": cut if br else 0, "cornerBL": cut if bl else 0,
    }
    first_path = text[text.index("ShapePath {"):text.index("ShapePath {", text.index("ShapePath {") + 1)]

    def evaluate(expression):
        expression = re.sub(r"frame\.(\w+)", lambda m: repr(values[m.group(1)]), expression)
        assert re.fullmatch(r"[\d\s.+\-*/()]+", expression), expression
        return eval(expression)                                    # arithmetic only, checked above

    start = (evaluate(re.search(r"startX: (.+)", first_path).group(1)),
             evaluate(re.search(r"startY: (.+)", first_path).group(1)))
    points = [start]
    for x_expr, y_expr in re.findall(r"PathLine \{ x: (.+?); y: (.+?) \}", first_path):
        points.append((evaluate(x_expr), evaluate(y_expr)))
    return points


@pytest.mark.parametrize("size", [(120, 40), (205, 400), (34, 30), (42, 42)])
@pytest.mark.parametrize("corners", [
    dict(tl=True, tr=False, br=True, bl=False),
    dict(tl=False, tr=True, br=False, bl=True),
    dict(tl=False, tr=False, br=True, bl=False),
    dict(tl=True, tr=True, br=True, bl=True),
])
def test_frame_polygon_is_closed_inside_its_box_and_cuts_at_45_degrees(size, corners):
    width, height = size
    cut = 6
    points = frame_points(width, height, cut=cut, **corners)
    assert points[0] == points[-1], "the outline must close"
    for x, y in points:
        assert 0 <= x <= width and 0 <= y <= height, (x, y)
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        assert dx == 0 or dy == 0 or dx == dy, ((x0, y0), (x1, y1))     # straight or 45 degrees
    diagonals = sum(1 for (x0, y0), (x1, y1) in zip(points, points[1:])
                    if abs(x1 - x0) > 0 and abs(y1 - y0) > 0)
    assert diagonals == sum(corners.values())


def test_frame_without_cuts_is_a_plain_rectangle():
    points = frame_points(100, 40, cut=8, tl=False, tr=False, br=False, bl=False, stroke=2)
    assert {p for p in points} == {(1, 1), (99, 1), (99, 39), (1, 39)}


def test_frame_accent_edge_follows_the_top_left_cut():
    text = (UI / "GsFrame.qml").read_text(encoding="utf-8")
    second = text[text.rindex("ShapePath {"):]
    assert "frame.cutTopLeft ? frame.accentColor : \"transparent\"" in second
    assert "frame.accentLength" in second


def test_slider_ticks_span_the_rail_between_the_handle_centres():
    text = (UI / "GsSlider.qml").read_text(encoding="utf-8")
    expression = re.search(r"x: (control\.handleWidth / 2 \+ index \* .+)", text).group(1)
    handle_width, available, count = 14, 220, 9
    values = {"control.handleWidth": handle_width, "control.availableWidth": available,
              "control.tickCount": count}
    for key in sorted(values, key=len, reverse=True):
        expression = expression.replace(key, str(values[key]))
    positions = [eval(expression.replace("index", str(i))) for i in range(count + 1)]   # checked below
    assert positions[0] == handle_width / 2
    assert positions[-1] == available - handle_width / 2
    assert all(b > a for a, b in zip(positions, positions[1:]))
    assert "readonly property int tickCount: stepSize > 0" in text
    assert "control.handle." not in text, "the rail must not depend on the handle object (created later)"


# ---------------------------------------------------------------- the app's Qt palette

class FakeColor:
    def __init__(self, value):
        self.value = value


class FakePalette:
    class ColorRole:
        pass

    class ColorGroup:
        Disabled = "Disabled"

    def __init__(self):
        self.calls = []

    def setColor(self, *args):
        self.calls.append(args)


def fake_qt():
    roles = ("Window", "WindowText", "Base", "AlternateBase", "Text", "Button", "ButtonText", "BrightText",
             "ToolTipBase", "ToolTipText", "Highlight", "HighlightedText", "PlaceholderText", "Link",
             "Light", "Midlight", "Mid", "Dark", "Shadow")
    palette_class = type("QPalette", (FakePalette,), {})
    palette_class.ColorRole = type("ColorRole", (), {name: name for name in roles})
    return type("Qt", (), {"QPalette": palette_class, "QColor": FakeColor})


def test_every_qt_palette_role_is_a_real_role_and_uses_a_palette_colour():
    real_roles = {"Window", "WindowText", "Base", "AlternateBase", "Text", "Button", "ButtonText",
                  "BrightText", "ToolTipBase", "ToolTipText", "Highlight", "HighlightedText",
                  "PlaceholderText", "Link", "Light", "Midlight", "Mid", "Dark", "Shadow"}
    for role, colour in core.QT_PALETTE_ROLES + core.QT_DISABLED_ROLES:
        assert role in real_roles, role
        assert colour in core.GS_COLORS and len(core.GS_COLORS[colour]) == 7, colour


def test_build_palette_sets_every_role_with_the_gs_colours():
    qt = fake_qt()
    palette = shim.build_palette(qt)
    assert len(palette.calls) == len(core.QT_PALETTE_ROLES) + len(core.QT_DISABLED_ROLES)
    by_role = {call[0]: call[1].value for call in palette.calls if len(call) == 2}
    assert by_role["Window"] == core.GS_COLORS["bg0"]
    assert by_role["Highlight"] == core.GS_COLORS["accent"]
    disabled = [call for call in palette.calls if len(call) == 3]
    assert {call[0] for call in disabled} == {"Disabled"}
    assert all(call[2].value == core.GS_COLORS["dim"] for call in disabled)


def test_the_palette_is_applied_before_the_window_loads_and_is_never_fatal():
    text = (ROOT / "app/gravastar_settings.py").read_text(encoding="utf-8")
    apply_at = text.index("app.setPalette(build_palette(qt))")
    assert apply_at < text.index("engine.load(")
    assert re.search(r"try:\n\s+app\.setPalette\(build_palette\(qt\)\)\n\s+except Exception", text)
    assert "QPalette=QtGui.QPalette, QColor=QtGui.QColor" in text
    assert text.count("QPalette=QtGui.QPalette, QColor=QtGui.QColor") == 2      # PySide6 and PyQt6


# ---------------------------------------------------------------- docs and packaging

def test_docs_are_split_between_readme_changelog_and_docs():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert core.APP_VERSION in readme.splitlines()[0]
    assert f"## {core.APP_VERSION}\n" in changelog
    for version in ("2.6.0", "2.5.1", "2.3.0", "2.0.0"):
        assert f"## {version}" in changelog, version
    # the changelog lists the newest version first
    versions = re.findall(r"^## (\d+\.\d+\.\d+)\b", changelog, re.M)
    assert versions[0] == core.APP_VERSION
    history = (ROOT / "docs/historia-zmian.pl.md").read_text(encoding="utf-8")
    assert f"Co nowego w {core.APP_VERSION}" in history
    for version in ("2.6.0", "2.5.1", "2.3.8", "2.3.0", "2.2.0", "2.0.0"):
        assert f"Co nowego w {version}" in history, version
    for link in ("CHANGELOG.md", "docs/historia-zmian.pl.md", "docs/funkcje.pl.md", "PROTOCOL_NOTES.md"):
        assert link in readme and (ROOT / link).is_file(), link


def test_docs_are_written_for_every_reader_not_as_replies_to_one_person():
    # The notes started as answers in a conversation; second person singular and "write to me" do not belong in a public repo.
    pattern = re.compile(r"\b(Twoj\w*|Twój|Tobie|jak piszesz|napisz mi|poprzedniej wiadomości|wklej wynik)\b", re.I)
    for name in ("README.md", "CHANGELOG.md", "docs/historia-zmian.pl.md", "docs/funkcje.pl.md", "PROTOCOL_NOTES.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        found = pattern.findall(text)
        assert not found, (name, found)


def test_install_script_copies_the_whole_qml_directory():
    install = (ROOT / "install.sh").read_text(encoding="utf-8")
    assert 'cp -a "$HERE/app/qml" "$APP_DIR/qml"' in install
