"""The scroll bar of the settings pages has a lane of its own (v2.5.3).

Before, the style's bar was drawn over the last pixels of the content: it cut off the `7/10` read-outs
and the ends of the sliders and stood inside the panel instead of at its edge. There is no Qt here, so the
tests check the structure that guarantees the layout: the lane is reserved as padding (the content is laid out
in `availableWidth`), the bar is placed at the view's right edge, and every scrolling page uses the component.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "package/contents/ui"
APP = ROOT / "app/qml"


def text(name, base=UI):
    return (base / name).read_text(encoding="utf-8")


def code(source):
    return re.sub(r"//[^\n]*", "", source)


def test_page_scroll_reserves_a_lane_and_places_the_bar_at_the_edge():
    page = code(text("GsPageScroll.qml"))
    assert re.match(r"(?:import [^\n]*\n)+\s*ScrollView\s*\{", page.strip() + "\n") or "ScrollView {" in page
    lane = int(re.search(r"rightPadding:\s*(\d+)", page).group(1))
    assert lane >= 12
    assert "contentWidth: availableWidth" in page and "clip: true" in page
    assert "ScrollBar.horizontal.policy: ScrollBar.AlwaysOff" in page
    bar = page[page.index("ScrollBar.vertical: GsScrollBar {"):]
    # placed like the style's own bar, but explicitly: at the right edge of the view, beside the content
    assert "parent: view" in bar
    assert "x: view.width - width" in bar
    assert "y: view.topPadding" in bar and "height: view.availableHeight" in bar


def test_bar_is_slim_hidden_when_nothing_scrolls_and_yellow_when_held():
    bar = code(text("GsScrollBar.qml"))
    assert re.match(r"\s*(?:import [^\n]*\n)+\s*ScrollBar\s*\{", bar)
    width = int(re.search(r"implicitWidth:\s*(\d+)", bar).group(1))
    assert width <= 10 and width + 6 <= int(re.search(r"rightPadding:\s*(\d+)", text("GsPageScroll.qml")).group(1))
    assert bar.count("opacity: bar.size < 1.0 ? 1 : 0") == 2      # thumb and lane vanish when nothing scrolls
    assert "bar.pressed ? Gs.accent" in bar
    assert "Gs.lineStrong" in bar and "Gs.bg0" in bar


def test_every_scrolling_page_uses_the_component():
    main = text("main.qml")
    for ident in ("performanceScroll", "lightingScroll"):
        assert f"GsPageScroll {{\n                                id: {ident}\n" in main, ident
    for name in ("ButtonsPage.qml", "MacrosPage.qml"):
        source = code(text(name))
        assert re.search(r"^GsPageScroll\s*\{\s*\n\s*id: page\n", source, flags=re.M), name
        assert "ScrollBar." not in source, name        # the component owns the bar
    # no plain ScrollView is left on a page (the macro editor's text plate has its own wrapper)
    for name in ("main.qml", "ButtonsPage.qml", "MacrosPage.qml"):
        assert not re.search(r"(?<![\w.])ScrollView\s*\{", code(text(name))), name


def test_the_app_gets_the_same_files():
    for name in ("GsPageScroll.qml", "GsScrollBar.qml", "ButtonsPage.qml", "MacrosPage.qml"):
        assert text(name, APP) == text(name), name
    assert "GsPageScroll {" in text("Main.qml", APP)


def test_content_is_laid_out_in_the_available_width():
    main = text("main.qml")
    assert "width: performanceScroll.availableWidth" in main
    assert "width: lightingScroll.availableWidth" in main


# ---------------------------------------------------------------- the sliders stop on whole steps (v2.5.4)

def test_sliders_snap_to_their_steps_while_dragging():
    """NoSnap (Qt's default) lets the handle rest between two ticks; the value shown and sent is only rounded."""
    slider = code(text("GsSlider.qml"))
    assert "snapMode: Slider.SnapAlways" in slider
    assert "NoSnap" not in slider and "SnapOnRelease" not in slider
    main = text("main.qml")
    for ident in ("lightBrightnessSlider", "lightSpeedSlider"):
        block = main[main.index(f"id: {ident}"):]
        block = block[:block.index("Binding {")]
        assert "from: 1; to: 10; stepSize: 1" in block, ident      # a step of 1 is what the snapping uses
    assert text("GsSlider.qml", APP) == text("GsSlider.qml")
