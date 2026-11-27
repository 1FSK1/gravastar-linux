"""Own pictures of the mouse (v2.7.0): `gravastar-battery --pictures [MID]`, Logic.parsePictures,
Photos.fit and the way the widget, the Buttons page and the app copy are wired to them.

The pictures live in ~/.config/gravastar-battery/pictures/ and never belong to the repository: the
folder is read, nothing is copied, and a missing, broken or unsafe entry simply leaves the drawing.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "package/contents/ui"
LOGIC = (UI / "Logic.js").read_text(encoding="utf-8")
PHOTOS = (UI / "Photos.js").read_text(encoding="utf-8")
MAIN = (UI / "main.qml").read_text(encoding="utf-8")
SHOT = (UI / "MouseShot.qml").read_text(encoding="utf-8")
PAGE = (UI / "ButtonsPage.qml").read_text(encoding="utf-8")
DAEMON = ROOT / "gravastar-battery"
backend = SourceFileLoader("gravastar_battery_pictures", str(DAEMON)).load_module()
core = SourceFileLoader("settings_core_pictures", str(ROOT / "app/settings_core.py")).load_module()

node = shutil.which("node")
needs_node = pytest.mark.skipif(node is None, reason="node is not installed")

SIX = [[0.2, 0.2], [0.8, 0.2], [0.5, 0.15], [0.1, 0.7], [0.1, 0.5], [0.5, 0.4]]


def put(folder, name, size=64):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(b"x" * size)


def put_points(folder, data):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "points.json").write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


def local(uri):
    return Path(url2pathname(urlparse(uri).path))


# ---------------------------------------------------------------- the daemon side

def test_the_folder_is_inside_the_config_directory():
    assert backend.PICTURE_DIR == Path(os.environ["HOME"]) / ".config" / "gravastar-battery" / "pictures"


def test_nothing_there_means_no_pictures(tmp_path):
    reply = backend.custom_pictures("01", folder=tmp_path / "missing")
    assert reply == {"dir": str(tmp_path / "missing"), "mouse": "", "buttons": "", "points": []}


def test_a_mouse_picture_alone_is_used_for_the_popup_but_not_for_the_buttons_page(tmp_path):
    put(tmp_path, "mouse.png")
    reply = backend.custom_pictures("01", folder=tmp_path)
    assert local(reply["mouse"]) == tmp_path / "mouse.png"
    assert reply["buttons"] == "" and reply["points"] == []      # no points: the drawing keeps its tags


def test_the_picture_of_the_model_wins_over_the_general_one(tmp_path):
    put(tmp_path, "mouse.png")
    put(tmp_path, "mouse-02.jpg")
    assert local(backend.custom_pictures("02", folder=tmp_path)["mouse"]) == tmp_path / "mouse-02.jpg"
    assert local(backend.custom_pictures("01", folder=tmp_path)["mouse"]) == tmp_path / "mouse.png"
    assert local(backend.custom_pictures("", folder=tmp_path)["mouse"]) == tmp_path / "mouse.png"


@pytest.mark.parametrize("extension", [".png", ".jpg", ".jpeg", ".webp"])
def test_supported_formats(tmp_path, extension):
    put(tmp_path, "mouse" + extension)
    assert local(backend.custom_pictures("", folder=tmp_path)["mouse"]).name == "mouse" + extension


@pytest.mark.parametrize("name", ["mouse.gif", "mouse.bmp", "mouse.svg", "mouse.png.txt", "mouse", "Mouse.png.bak"])
def test_other_files_are_ignored(tmp_path, name):
    put(tmp_path, name)
    assert backend.custom_pictures("", folder=tmp_path)["mouse"] == ""


def test_empty_oversized_and_non_files_are_ignored(tmp_path):
    put(tmp_path, "mouse.png", size=0)
    assert backend.custom_pictures("", folder=tmp_path)["mouse"] == ""
    big = tmp_path / "mouse.jpg"
    big.write_bytes(b"x")
    os.truncate(big, backend.PICTURE_MAX_BYTES + 1)
    assert backend.custom_pictures("", folder=tmp_path)["mouse"] == ""
    (tmp_path / "mouse.webp").mkdir()
    assert backend.custom_pictures("", folder=tmp_path)["mouse"] == ""
    put(tmp_path, "mouse-01.png", size=backend.PICTURE_MAX_BYTES)      # exactly at the limit is fine
    assert local(backend.custom_pictures("01", folder=tmp_path)["mouse"]).name == "mouse-01.png"


def test_the_buttons_picture_needs_its_six_points(tmp_path):
    put(tmp_path, "buttons.png")
    assert backend.custom_pictures("01", folder=tmp_path)["buttons"] == ""
    put_points(tmp_path, {"default": SIX})
    reply = backend.custom_pictures("01", folder=tmp_path)
    assert local(reply["buttons"]) == tmp_path / "buttons.png"
    assert reply["points"] == SIX


def test_the_buttons_picture_falls_back_to_the_mouse_picture(tmp_path):
    put(tmp_path, "mouse-01.png")
    put_points(tmp_path, {"01": SIX})
    reply = backend.custom_pictures("01", folder=tmp_path)
    assert local(reply["buttons"]) == tmp_path / "mouse-01.png" and local(reply["mouse"]) == tmp_path / "mouse-01.png"
    other = backend.custom_pictures("02", folder=tmp_path)
    assert other == {"dir": str(tmp_path), "mouse": "", "buttons": "", "points": []}


def test_order_of_the_buttons_picture_candidates(tmp_path):
    for name in ("mouse.png", "mouse-01.png", "buttons.png", "buttons-01.png"):
        put(tmp_path, name)
    put_points(tmp_path, {"default": SIX})
    assert local(backend.custom_pictures("01", folder=tmp_path)["buttons"]).name == "buttons-01.png"
    (tmp_path / "buttons-01.png").unlink()
    assert local(backend.custom_pictures("01", folder=tmp_path)["buttons"]).name == "buttons.png"
    (tmp_path / "buttons.png").unlink()
    assert local(backend.custom_pictures("01", folder=tmp_path)["buttons"]).name == "mouse-01.png"
    (tmp_path / "mouse-01.png").unlink()
    assert local(backend.custom_pictures("01", folder=tmp_path)["buttons"]).name == "mouse.png"


def test_points_of_the_model_win_over_the_default_and_the_first_entry_present_decides(tmp_path):
    put(tmp_path, "mouse.png")
    other = [[0.3, 0.3]] * 6
    put_points(tmp_path, {"default": SIX, "02": other})
    assert backend.custom_pictures("02", folder=tmp_path)["points"] == other
    assert backend.custom_pictures("01", folder=tmp_path)["points"] == SIX
    put_points(tmp_path, {"default": SIX, "02": "oops"})          # broken entry of the model: no silent fallback
    broken = backend.custom_pictures("02", folder=tmp_path)
    assert broken["points"] == [] and broken["buttons"] == ""
    assert local(broken["mouse"]).name == "mouse.png"             # the popup picture does not need points


@pytest.mark.parametrize("points", [
    SIX[:5], SIX + [[0.5, 0.5]], [[0.5, 0.5, 0.5]] * 6, [[0.5]] * 6, [[1.2, 0.5]] * 6, [[-0.1, 0.5]] * 6,
    [["0.5", "0.5"]] * 6, [[True, False]] * 6, [[None, 0.5]] * 6, "six", 7, None, {}, [[[0.5], 0.5]] * 6,
])
def test_invalid_points_are_refused(tmp_path, points):
    assert backend.picture_points(points) == []
    put(tmp_path, "mouse.png")
    put_points(tmp_path, {"default": points})
    assert backend.custom_pictures("", folder=tmp_path)["buttons"] == ""


@pytest.mark.parametrize("text", ["not json", "[]", "7", "null", '{"default": NaN}',
                                  '{"default": [[NaN, 0.5], [0,0], [0,0], [0,0], [0,0], [0,0]]}',
                                  '{"default": [[Infinity, 0.5], [0,0], [0,0], [0,0], [0,0], [0,0]]}', ""])
def test_unreadable_points_file_means_no_points(tmp_path, text):
    put(tmp_path, "mouse.png")
    put_points(tmp_path, text)
    reply = backend.custom_pictures("", folder=tmp_path)
    assert reply["points"] == [] and reply["buttons"] == ""


def test_integers_and_the_edges_are_valid_points():
    assert backend.picture_points([[0, 1], [1, 0], [0, 0], [1, 1], [0.5, 0.5], [0.25, 0.75]])[0] == [0.0, 1.0]


@pytest.mark.parametrize("mid", ["../x", "a/b", "--", "-", "ü", "a b", "123456789", "01\n", "01;"])
def test_odd_model_ids_only_get_the_general_pictures(tmp_path, mid):
    put(tmp_path, "mouse.png")
    put(tmp_path, "mouse-01.png")
    assert local(backend.custom_pictures(mid, folder=tmp_path)["mouse"]).name == ("mouse-01.png" if mid == "01\n" else "mouse.png")


def test_the_model_id_is_case_insensitive_and_trimmed(tmp_path):
    put(tmp_path, "mouse-0a.png")
    assert local(backend.custom_pictures("0A", folder=tmp_path)["mouse"]).name == "mouse-0a.png"
    assert local(backend.custom_pictures(" 0a ", folder=tmp_path)["mouse"]).name == "mouse-0a.png"
    assert backend.picture_mid(None) == "" and backend.picture_mid(7) == "7"


def test_file_urls_are_absolute_and_escaped(tmp_path):
    folder = tmp_path / "my pictures ęą"
    put(folder, "mouse.png")
    reply = backend.custom_pictures("", folder=folder)
    assert reply["mouse"].startswith("file:///") and " " not in reply["mouse"]
    assert local(reply["mouse"]) == folder / "mouse.png"
    assert reply["mouse"].isascii()


def test_the_command_prints_one_json_line_and_touches_nothing(tmp_path):
    folder = tmp_path / ".config" / "gravastar-battery" / "pictures"
    put(folder, "mouse-01.png")
    put_points(folder, {"01": SIX})
    environment = dict(os.environ, HOME=str(tmp_path))
    before = sorted(str(p) for p in tmp_path.rglob("*"))
    done = subprocess.run([sys.executable, str(DAEMON), "--pictures", "01"], capture_output=True, text=True,
                          env=environment, check=True)
    assert len(done.stdout.splitlines()) == 1
    data = json.loads(done.stdout)
    assert local(data["mouse"]) == folder / "mouse-01.png" and local(data["buttons"]) == folder / "mouse-01.png"
    assert data["points"] == SIX and data["dir"] == str(folder)
    assert sorted(str(p) for p in tmp_path.rglob("*")) == before        # read-only, no cache, no config written
    bare = subprocess.run([sys.executable, str(DAEMON), "--pictures"], capture_output=True, text=True,
                          env=environment, check=True)
    assert json.loads(bare.stdout)["mouse"] == "" and json.loads(bare.stdout)["points"] == []


def test_the_settings_app_may_run_it_and_only_it():
    assert "--pictures" in core.ALLOWED_COMMANDS
    assert core.split_arguments("--pictures 01") == ["--pictures", "01"]
    assert core.split_arguments("--pictures") == ["--pictures"]


# ---------------------------------------------------------------- Logic.parsePictures (node)

def parse(reply):
    source = LOGIC.replace(".pragma library", "", 1)
    script = source + "\nconsole.log(JSON.stringify(parsePictures(" + json.dumps(reply) + ")))"
    done = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


GOOD = {"mouse": "file:///home/u/.config/gravastar-battery/pictures/mouse-01.png",
        "buttons": "file:///home/u/.config/gravastar-battery/pictures/mouse-01.png", "points": SIX}


@needs_node
def test_a_good_reply_is_taken_as_it_is():
    assert parse(json.dumps(GOOD)) == {"mouse": GOOD["mouse"], "buttons": GOOD["buttons"], "points": SIX}
    assert parse(json.dumps(GOOD) + "\nsecond line") == parse(json.dumps(GOOD))


@needs_node
def test_a_reply_without_pictures_is_empty():
    none = {"mouse": "", "buttons": "", "points": []}
    for reply in ["", "garbage", "[]", "null", "7", '"x"', "ERR something", "{}", '{"mouse": 7}']:
        assert parse(reply) == none, reply


@needs_node
def test_buttons_picture_and_points_belong_together():
    only_picture = dict(GOOD, points=[])
    assert parse(json.dumps(only_picture)) == {"mouse": GOOD["mouse"], "buttons": "", "points": []}
    only_points = dict(GOOD, buttons="")
    assert parse(json.dumps(only_points)) == {"mouse": GOOD["mouse"], "buttons": "", "points": []}


@needs_node
@pytest.mark.parametrize("points", [SIX[:5], [[0.5, 1.5]] * 6, [[0.5, "0.5"]] * 6, [[0.5]] * 6, [None] * 6, "x"])
def test_bad_points_drop_the_buttons_picture_but_not_the_popup_picture(points):
    assert parse(json.dumps(dict(GOOD, points=points))) == {"mouse": GOOD["mouse"], "buttons": "", "points": []}


@needs_node
@pytest.mark.parametrize("url", [
    "http://example.com/mouse.png", "https://example.com/mouse.png", "file://host/mouse.png", "file:///a/mouse.gif",
    "file:///a/mouse.svg", "file:///a/mouse.png?x=1", "file:///a/mouse.png#x", "mouse.png", "qrc:/mouse.png",
    "javascript:alert(1)", "file:///a/mouse.png ", 5, None, ["file:///a.png"],
])
def test_only_local_picture_files_are_accepted(url):
    assert parse(json.dumps(dict(GOOD, mouse=url, buttons=url)))["mouse"] == ""
    assert parse(json.dumps(dict(GOOD, mouse=url, buttons=url)))["buttons"] == ""


@needs_node
@pytest.mark.parametrize("extension", ["png", "PNG", "jpg", "jpeg", "JPG", "webp"])
def test_accepted_extensions(extension):
    url = f"file:///a/mouse.{extension}"
    assert parse(json.dumps(dict(GOOD, mouse=url)))["mouse"] == url


# ---------------------------------------------------------------- Photos.fit (node)

def fit(fractions, width, height):
    source = PHOTOS.replace(".pragma library", "", 1)
    script = source + f"\nconsole.log(JSON.stringify(fit({json.dumps(fractions)}, {width}, {height})))"
    done = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


@needs_node
def test_tags_follow_the_picture_inside_the_box():
    box_w, box_h = 432, 356
    # a square picture is 356 x 356 in the middle of the box
    spots = fit(SIX, 100, 100)
    for (fx, fy), (x, y) in zip(SIX, spots):
        assert x == pytest.approx(38 + fx * 356) and y == pytest.approx(fy * 356)
    # a tall picture (like the ones of the mice) is limited by the height
    spots = fit([[0, 0]] * 5 + [[1, 1]], 165, 299)
    scale = box_h / 299
    assert spots[0] == pytest.approx([(box_w - 165 * scale) / 2, 0])
    assert spots[5] == pytest.approx([(box_w + 165 * scale) / 2, box_h])
    # a wide picture is limited by the width
    spots = fit([[0.5, 0.5]] * 6, 864, 356)
    assert spots[0] == pytest.approx([216, 178])
    spots = fit([[0, 0]] * 6, 864, 200)
    assert spots[0] == pytest.approx([0, (356 - 200 * 0.5) / 2])


@needs_node
def test_tags_wait_for_the_picture_size_and_the_right_number_of_points():
    assert fit(SIX, 0, 0) == [] and fit(SIX, 100, 0) == [] and fit(SIX, 0, 100) == []
    assert fit(SIX[:5], 100, 100) == [] and fit(SIX + [[0, 0]], 100, 100) == []
    assert fit([], 100, 100) == []


# ---------------------------------------------------------------- the wiring in QML

def test_the_widget_asks_once_per_model_and_at_start():
    assert MAIN.count("function loadCustomPictures(mid)") == 1
    assert MAIN.count("root.loadCustomPictures(") == 2             # callers: the start and the model profile
    assert "Component.onCompleted: root.loadCustomPictures(\"\")" in MAIN
    body = MAIN[MAIN.index("function setMouseProfile(mid)"):]
    body = body[:body.index("\n    }\n")]
    assert body.rstrip().endswith("root.loadCustomPictures(mid)")
    ask = MAIN[MAIN.index("function loadCustomPictures(mid)"):]
    ask = ask[:ask.index("\n    }\n")]
    assert "if (root.picturesFor === wanted)" in ask and "return" in ask
    assert 'root.runDeviceCommand("--pictures"' in ask
    assert "Logic.parsePictures(out)" in ask


def test_a_late_answer_for_another_model_is_ignored():
    ask = MAIN[MAIN.index("function loadCustomPictures(mid)"):]
    ask = ask[:ask.index("\n    }\n")]
    assert ask.index("if (root.picturesFor !== wanted)") < ask.index("root.customMouse = pictures.mouse")


def test_the_model_id_is_checked_before_it_reaches_the_command_line():
    assert "/^[0-9A-Za-z]{1,8}$/.test(String(mid))" in MAIN


def test_the_shown_pictures_prefer_the_own_ones():
    assert 'readonly property string shownMouseImage: customMouse !== "" ? customMouse : mouseImage' in MAIN
    assert 'readonly property string shownMousePhoto: customPhoto !== "" ? customPhoto : mousePhoto' in MAIN
    assert 'readonly property var shownSpots: customPhoto !== "" ? customSpots : []' in MAIN
    assert "Qt.resolvedUrl(root.shownMouseImage)" in MAIN
    assert "root.mouseImage)" not in MAIN.replace("shownMouseImage", "")      # nothing else bypasses the choice


def test_the_buttons_page_gets_the_picture_and_its_points_from_the_host():
    assert "source: page.host !== null ? page.host.shownMousePhoto : \"\"" in PAGE
    assert "customSpots: page.host !== null ? page.host.shownSpots : []" in PAGE
    assert "host.mousePhoto" not in PAGE


def test_a_picture_that_cannot_be_loaded_is_dropped():
    assert "onStatusChanged: if (status === Image.Error) root.dropCustomMouse()" in MAIN
    assert "onStatusChanged: if (status === Image.Error) shot.pictureFailed()" in SHOT
    assert "onPictureFailed: if (page.host !== null) page.host.dropCustomPhoto()" in PAGE
    drop = MAIN[MAIN.index("function dropCustomPhoto()"):]
    drop = drop[:drop.index("\n    }\n")]
    assert 'root.customPhoto = ""' in drop and "root.customSpots = []" in drop
    assert 'root.customMouse = ""' in MAIN[MAIN.index("function dropCustomMouse()"):][:80]


def test_mouse_shot_places_own_tags_from_fractions_and_keeps_the_drawing_table():
    assert "property var customSpots: []" in SHOT
    assert "customSpots.length === 6" in SHOT
    assert "Photos.fit(customSpots, photo.implicitWidth, photo.implicitHeight)" in SHOT
    assert ": Photos.points(source)" in SHOT
    assert re.search(r"Image \{\s*id: photo\b", SHOT)


def test_nothing_new_has_to_be_translated():
    # The feature has no text of its own: no tr() call in the new code.
    for name in ("loadCustomPictures", "dropCustomMouse", "dropCustomPhoto"):
        body = MAIN[MAIN.index(f"function {name}("):]
        body = body[:body.index("\n    }\n")]
        assert "tr(" not in body, name


def test_the_app_copy_has_the_same_logic():
    app = (ROOT / "app/qml/Main.qml").read_text(encoding="utf-8")
    for needle in ("function loadCustomPictures(mid)", "function dropCustomPhoto()", "readonly property var shownSpots",
                   "Component.onCompleted: root.loadCustomPictures(\"\")"):
        assert needle in app, needle
    assert "page.host.shownMousePhoto" in (ROOT / "app/qml/ButtonsPage.qml").read_text(encoding="utf-8")
    assert (ROOT / "app/qml/MouseShot.qml").read_text(encoding="utf-8") == SHOT
    assert (ROOT / "app/qml/Photos.js").read_text(encoding="utf-8") == PHOTOS


# ---------------------------------------------------------------- the repository stays free of such pictures

def test_the_repository_has_no_pictures_of_the_users():
    names = {path.name for path in ROOT.rglob("*") if path.is_file() and ".git" not in path.parts}
    assert not [name for name in names if re.match(r"(mouse|buttons)-[0-9a-z]+\.(png|jpe?g|webp)$", name)], names
    assert "points.json" not in names
