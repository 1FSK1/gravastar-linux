"""The Info page shows the battery percentage (v2.3.9); the window header is back to model • CID / MID."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "package/contents/ui"
SOURCES = {
    "widget": (UI / "main.qml").read_text(encoding="utf-8"),
    "app": (ROOT / "app/qml/Main.qml").read_text(encoding="utf-8"),
}
I18N = (UI / "I18n.js").read_text(encoding="utf-8")


def info_grid(source):
    start = source.index("id: infoGrid")
    return source[start: source.index("Item { Layout.fillHeight: true }", start)]


def header(source):
    marker = re.search(r'text: root\.tr\("Mouse settings"\)\s+font\.pixelSize: 22', source).start()
    return source[marker: source.index("Item { Layout.fillWidth: true }", marker)]


@pytest.mark.parametrize("name", sorted(SOURCES))
def test_info_page_has_a_battery_row_after_the_model(name):
    grid = info_grid(SOURCES[name])
    assert grid.index("root.mouseModel") < grid.index('root.tr("Battery")') < grid.index('text: "CID"')
    assert "root.batteryText" in grid


@pytest.mark.parametrize("name", sorted(SOURCES))
def test_battery_row_uses_theme_colours_and_marks_charging(name):
    grid = info_grid(SOURCES[name])
    row = grid[grid.index("root.batteryText") - 30:]
    row = row[: row.index("}") + 1]
    assert "root.charging ? Gs.positive : Gs.text" in row
    assert 'root.tr("charging")' in row
    assert "Gs.accent" not in row                       # not yellow
    assert not re.search(r'#[0-9a-fA-F]{3,8}', row)


@pytest.mark.parametrize("name", sorted(SOURCES))
def test_header_does_not_carry_the_battery_any_more(name):
    head = header(SOURCES[name])
    assert "batteryText" not in head
    assert "CID 18 / MID" in head and "root.mouseModel" in head


def test_battery_caption_is_translated():
    assert '"Battery": "Bateria"' in I18N
