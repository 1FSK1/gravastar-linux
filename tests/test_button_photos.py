"""The picture of the connected mouse on the Buttons page (v2.3, drawn by tools/make_mouse_art.py since v2.6.3).

No Qt is available here, so this checks what can be checked without drawing: the picture
files, the tag table (six tags per photo, on the picture, not touching each other at any
window size the app allows), the model -> photo mapping in main.qml, the geometry formulas
of the photo frame, the vertical budget of the page at the default window size, and that
the page, the frame and the generated app copy are wired together.
"""
import importlib.util
import itertools
import json
import re
import shutil
import struct
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "package/contents/ui"
APP_QML = ROOT / "app/qml"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PHOTOS = [f"photo{n}.png" for n in range(5)]
MOUSES = [f"mouse{n}.png" for n in range(5)]
SLOTS = ("Left", "Right", "Middle", "Back", "Forward", "DPI")

node = shutil.which("node")
needs_node = pytest.mark.skipif(node is None, reason="node is not installed")

PHOTOS_JS = (UI / "Photos.js").read_text(encoding="utf-8")
MAIN = (UI / "main.qml").read_text(encoding="utf-8")
SHOT = (UI / "MouseShot.qml").read_text(encoding="utf-8")
PAGE = (UI / "ButtonsPage.qml").read_text(encoding="utf-8")
TAG = (UI / "SlotTag.qml").read_text(encoding="utf-8")


def load_generator():
    spec = importlib.util.spec_from_file_location("make_mouse_art", ROOT / "tools/make_mouse_art.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def png_chunks(path):
    data = path.read_bytes()
    chunks, offset = [], 8
    while offset < len(data):
        length = struct.unpack(">I", data[offset:offset + 4])[0]
        chunks.append(data[offset + 4:offset + 8].decode("ascii"))
        offset += 12 + length
    return chunks


def png_header(path):
    data = path.read_bytes()
    assert data[:8] == PNG_SIGNATURE, f"{path.name} is not a PNG"
    width, height, depth, color_type = struct.unpack(">IIBB", data[16:26])
    return width, height, depth, color_type


def table():
    """POINTS from Photos.js as {file: [(x, y), ...]} (the file is plain data)."""
    points = {}
    for match in re.finditer(r'"(photo\d\.png)":\s*\[(\[.*?\])\]', PHOTOS_JS):
        points[match.group(1)] = [(int(x), int(y)) for x, y in re.findall(r"\[(\d+),\s*(\d+)\]", match.group(2))]
    return points


def number_after(name, text):
    return float(re.search(rf"{name}:\s*(-?[\d.]+)", text).group(1))


# ---------------------------------------------------------------- the picture files

@pytest.mark.parametrize("name", PHOTOS)
def test_photo_is_a_432_by_356_rgba_png(name):
    width, height, depth, color_type = png_header(UI / name)
    assert (width, height) == (432, 356)
    assert (depth, color_type) == (8, 6)          # 8 bits, RGBA (transparent background)


@pytest.mark.parametrize("name", MOUSES)
def test_popup_picture_is_a_284_by_360_rgba_png(name):
    width, height, depth, color_type = png_header(UI / name)
    assert (width, height) == (284, 360)
    assert (depth, color_type) == (8, 6)


@pytest.mark.parametrize("name", PHOTOS + MOUSES)
def test_pictures_carry_no_embedded_metadata(name):
    # Plain render output: no XMP / Photoshop / text chunks that would say where a picture came from.
    allowed = {"IHDR", "PLTE", "IDAT", "IEND", "pHYs", "gAMA", "sRGB", "cHRM", "tRNS", "bKGD"}
    assert set(png_chunks(UI / name)) <= allowed, png_chunks(UI / name)
    # The compressed pixel data (IDAT) is random-looking bytes, so only the other chunks are searched for names.
    data = (UI / name).read_bytes()
    offset, other = 8, b""
    while offset < len(data):
        length = struct.unpack(">I", data[offset:offset + 4])[0]
        if data[offset + 4:offset + 8] != b"IDAT":
            other += data[offset + 8:offset + 8 + length]
        offset += 12 + length
    assert b"xmp" not in other.lower() and b"photoshop" not in other.lower()


@pytest.mark.parametrize("name", PHOTOS)
def test_photo_copy_in_the_app_is_identical(name):
    assert (APP_QML / name).read_bytes() == (UI / name).read_bytes()


def test_photos_are_different_pictures():
    digests = {(UI / name).read_bytes() for name in PHOTOS}
    assert len(digests) == len(PHOTOS)


def test_photo_size_in_the_script_matches_the_files():
    assert "var WIDTH = 432;" in PHOTOS_JS and "var HEIGHT = 356;" in PHOTOS_JS


def test_photos_ship_with_the_widget_package():
    # The page loads them through Qt.resolvedUrl, so they have to sit next to the QML files.
    for name in PHOTOS + MOUSES:
        assert (UI / name).is_file()
    generator = (ROOT / "tools/build_app_qml.py").read_text(encoding="utf-8")
    assert 'f"photo{n}.png" for n in range(5)' in generator


# ---------------------------------------------------------------- the tag table

def test_every_photo_has_six_tags_in_slot_order():
    points = table()
    assert sorted(points) == PHOTOS
    for name, spots in points.items():
        assert len(spots) == len(SLOTS), name


def test_tags_lie_on_the_picture_with_room_for_the_tag():
    for name, spots in table().items():
        for slot, (x, y) in zip(SLOTS, spots):
            assert 24 <= x <= 432 - 24, (name, slot, x)
            assert 24 <= y <= 356 - 24, (name, slot, y)


def test_tags_keep_their_distance_on_the_picture():
    # Squares of side s overlap when both |dx| and |dy| are below s, so the Chebyshev
    # distance has to be at least the biggest tag measured in picture pixels.
    for name, spots in table().items():
        for (i, a), (j, b) in itertools.combinations(enumerate(spots), 2):
            assert max(abs(a[0] - b[0]), abs(a[1] - b[1])) >= 32, (name, SLOTS[i], SLOTS[j])


def test_front_and_rear_thumb_buttons_are_not_swapped():
    # Top view, front of the mouse at the top: Back (4) is the thumb button nearer the rear (lower on the picture),
    # Forward (5) the one nearer the front.
    for name, spots in table().items():
        assert spots[3][1] > spots[4][1], name


def test_the_main_buttons_are_above_the_thumb_buttons_which_sit_on_the_left_edge():
    for name, spots in table().items():
        left, right, middle, back, forward, dpi = spots
        assert max(left[1], right[1], middle[1], dpi[1]) < min(back[1], forward[1]), name
        assert max(back[0], forward[0]) < min(left[0], right[0], middle[0], dpi[0]), name


def test_left_and_right_buttons_are_either_side_of_the_wheel_and_the_dpi_button_is_behind_it():
    for name, spots in table().items():
        left, right, middle, _back, _forward, dpi = spots
        assert left[0] < middle[0] < right[0], name
        assert dpi[1] > middle[1] and abs(dpi[0] - middle[0]) <= 4, name


# ---------------------------------------------------------------- the generator of the pictures

def test_tag_table_matches_the_drawing():
    generator = load_generator()
    expected = [tuple(point) for point in generator.button_points()]
    for name, spots in table().items():
        assert spots == expected, name
    assert (generator.PHOTO_SIZE, generator.MOUSE_SIZE) == ((432, 356), (284, 360))


def test_generator_knows_the_five_models_of_the_widget():
    generator = load_generator()
    names = [model[0] for model in generator.MODELS]
    assert names == [model for _mid, model, *_ in profiles()]
    assert len({model[1:] for model in generator.MODELS}) == 5          # five different colour schemes


@pytest.mark.parametrize("kind,size", [("mouse", (284, 360)), ("photo", (432, 356))])
def test_generated_svg_is_valid_and_has_the_picture_size(kind, size):
    generator = load_generator()
    for index in range(5):
        root = ET.fromstring(generator.svg(index, kind))
        assert root.tag.endswith("svg")
        assert (int(root.get("width")), int(root.get("height"))) == size


def test_generator_uses_nothing_but_its_own_drawing():
    text = (ROOT / "tools/make_mouse_art.py").read_text(encoding="utf-8")
    assert "photo" in text and "xlink:href" not in text and "data:image" not in text and "<image" not in text


def test_button_centres_are_on_the_mouse_and_the_corners_are_empty():
    pil = pytest.importorskip("PIL.Image")
    generator = load_generator()
    for name in PHOTOS:
        picture = pil.open(UI / name).convert("RGBA")
        assert picture.size == (432, 356)
        for slot, (x, y) in zip(SLOTS, generator.button_points()):
            assert picture.getpixel((x, y))[3] > 70, (name, slot)
        for corner in ((0, 0), (431, 0), (0, 355), (431, 355)):
            assert picture.getpixel(corner)[3] == 0, (name, corner)


@needs_node
def test_points_function_returns_the_table_or_nothing():
    script = (
        PHOTOS_JS.replace(".pragma library", "")
        + "\nprocess.stdout.write(JSON.stringify([points('photo2.png'), points('nope.png'), points('toString'), points('')]));"
    )
    result = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    known, unknown, inherited, empty = json.loads(result.stdout)
    assert known == [list(spot) for spot in table()["photo2.png"]]
    assert unknown == [] and inherited == [] and empty == []


# ---------------------------------------------------------------- model -> photo

def profiles():
    block = re.search(r"const profiles = \{(.*?)\n        \}", MAIN, re.S).group(1)
    return re.findall(r'"(\d\d)":\s*\["([^"]+)",\s*"(mouse\d\.png)",\s*"(photo\d\.png)"\]', block)


def test_every_known_mid_has_its_own_photo():
    found = profiles()
    assert [mid for mid, *_ in found] == ["01", "02", "03", "04", "05"]
    assert {photo for *_, photo in found} == set(PHOTOS)
    for mid, model, mouse, photo in found:
        assert mouse.replace("mouse", "").split(".")[0] == photo.replace("photo", "").split(".")[0], (mid, model)
        assert (UI / photo).is_file() and (UI / mouse).is_file()


def test_the_model_names_belong_to_the_right_mid():
    names = {mid: model for mid, model, *_ in profiles()}
    assert names == {"01": "GravaStar M1", "02": "GravaStar M2", "03": "GravaStar X PRO",
                     "04": "GravaStar X", "05": "GravaStar X AIR"}


def test_unknown_mid_falls_back_to_the_first_photo():
    assert re.search(r'else \{[^}]*root\.mouseImage = "mouse0\.png"\s*root\.mousePhoto = "photo0\.png"', MAIN, re.S)
    assert 'property string mousePhoto: "photo0.png"' in MAIN


def test_the_settings_page_gets_the_photo_from_the_host():
    assert re.search(r"ButtonsPage\s*\{[^}]*host:\s*root", MAIN, re.S)
    assert "host.shownMousePhoto" in PAGE


# ---------------------------------------------------------------- the photo frame

def frame_geometry(page_width):
    """The geometry of MouseShot.qml for a given width of the photo column."""
    width = page_width
    height = (page_width - 16) * 356 / 432 + 52          # what ButtonsPage asks for
    status_zone = number_after("statusZone", SHOT)
    stage_w = width - 16
    stage_h = height - 16 - status_zone
    scale = max(0.01, min(stage_w / 432, stage_h / 356))
    left = 8 + (stage_w - 432 * scale) / 2
    top = 8 + (stage_h - 356 * scale) / 2
    size = max(14, min(20, int(scale * 32)))
    return {"scale": scale, "left": left, "top": top, "size": size, "stage_h": stage_h, "height": height}


def test_frame_formulas_are_the_ones_used_here():
    assert number_after("statusZone", SHOT) == 36
    assert "Math.max(14, Math.min(20, Math.floor(photoScale * 32)))" in SHOT
    assert "(page.photoWidth - 16) * 356 / 432 + 52" in PAGE      # 16 + statusZone
    assert "Math.max(220, Math.min(280, availableWidth * 0.44))" in PAGE


def test_the_photo_column_is_requested_in_the_aspect_ratio_of_the_picture():
    # stage_h / stage_w must equal 356 / 432 or the picture would not fill its stage.
    for page_width in (220, 240, 265, 280):
        geometry = frame_geometry(page_width)
        assert geometry["stage_h"] / (page_width - 16) == pytest.approx(356 / 432)


@pytest.mark.parametrize("page_width", [220, 235, 250, 265, 280])
def test_tags_stay_inside_the_frame_and_apart_at_every_photo_size(page_width):
    geometry = frame_geometry(page_width)
    size = geometry["size"]
    assert 14 <= size <= 20
    for name, spots in table().items():
        boxes = []
        for x, y in spots:
            cx = geometry["left"] + x * geometry["scale"]
            cy = geometry["top"] + y * geometry["scale"]
            boxes.append((cx - size / 2, cy - size / 2))
            assert cx - size / 2 >= 1 and cx + size / 2 <= page_width - 1, name
            assert cy - size / 2 >= 1 and cy + size / 2 <= geometry["height"] - 36 - 1, name
        for (ax, ay), (bx, by) in itertools.combinations(boxes, 2):
            assert max(abs(ax - bx), abs(ay - by)) >= size, (name, page_width)


def test_photo_width_follows_the_window():
    # photoWidth = clamp(0.44 * availableWidth, 220, 280); availableWidth ~ window - 297.
    def photo_width(window_width):
        return max(220, min(280, (window_width - 40 - 205 - 16 - 36) * 0.44))
    assert photo_width(900) == pytest.approx(265.32)
    assert photo_width(760) == 220                                 # smallest window
    assert photo_width(1600) == 280                                # large window


def test_small_tags_stay_readable():
    # SlotTag's digit is at least 9 px; at the smallest tag (14 px) the cut stays 4 px.
    assert "Math.max(9, Math.round(Math.min(tag.width, tag.height) * 0.5))" in TAG
    assert "Math.max(4, Math.round(Math.min(width, height) * 0.25))" in TAG


# ---------------------------------------------------------------- the page

def test_page_height_budget_at_the_default_window():
    window_height = int(number_after("height", re.search(r"Window \{[^}]*?height:\s*\d+", MAIN, re.S).group(0)))
    assert window_height == 700
    # header + rule + footer line + paddings, as measured on the mock-up of the window
    page_area = window_height - 188
    card = int(number_after("implicitHeight", re.search(r"delegate: GsFrame \{.*?implicitHeight:\s*44", PAGE, re.S).group(0)))
    gap = int(number_after("spacing", PAGE[PAGE.index("ColumnLayout {\n        width: page.availableWidth"):]))
    window_width = 900
    photo_width = max(220, min(280, (window_width - 40 - 205 - 16 - 36) * 0.44))
    photo_column = (photo_width - 16) * 356 / 432 + 52 + gap + 32
    list_column = 6 * card + 5 * gap
    title, description, buttons, footnote = 24, 3 * 16, 30, 3 * 13
    total = title + description + max(photo_column, list_column) + buttons + footnote + 4 * gap
    assert card == 44 and gap == 6
    assert total <= page_area - 20, (total, page_area)


def test_default_window_is_the_same_in_the_app_and_the_widget():
    generator = (ROOT / "tools/build_app_qml.py").read_text(encoding="utf-8")
    assert "width: 900" in MAIN and "height: 700" in MAIN
    assert '"    width: 900\\n"' in generator and '"    height: 700\\n"' in generator
    assert "minimumWidth: 760" in MAIN and "minimumHeight: 540" in MAIN


def test_page_is_wired_to_the_photo():
    assert "MouseShot {" in PAGE and "SlotTag {" in PAGE
    assert "activeSlot: page.shownSlot" in PAGE
    assert "readonly property int shownSlot: editedInfo !== null ? editingSlot : hoverSlot" in PAGE
    assert "onTagHovered: (slot) => page.hoverSlot = slot" in PAGE
    assert "onTagClicked: (slot) => page.toggleEdit(slot)" in PAGE
    assert "HoverHandler {" in PAGE
    assert "page.hoverSlot = card.index" in PAGE


def test_tags_are_numbered_from_one_in_the_photo_list_and_editor():
    assert "number: spot.index + 1" in SHOT
    assert "number: card.index + 1" in PAGE
    assert "number: page.editingSlot + 1" in PAGE


def test_editing_replaces_the_list_instead_of_adding_to_it():
    assert re.search(r"visible: page\.editedInfo === null\s*\n\s*Layout\.fillWidth: true", PAGE)
    assert "visible: page.editedInfo !== null" in PAGE


def test_leaving_the_page_clears_the_highlight():
    assert re.search(r"if \(!visible\) \{\s*editingSlot = -1\s*hoverSlot = -1", PAGE)


def test_toggle_edit_only_opens_buttons_that_exist_and_can_be_edited():
    body = PAGE[PAGE.index("function toggleEdit(slot)"):]
    body = body[:body.index("\n    }\n")]
    assert "editingSlot === slot" in body
    assert "canEdit && slot >= 0 && slot < infoList.length" in body


def test_tags_do_nothing_until_the_buttons_are_read():
    assert "interactive: page.infoList.length > 0" in PAGE
    assert "enabled: shot.interactive" in SHOT


def test_no_new_texts_need_translating():
    # The feature only reuses existing strings (the numbers are digits).
    i18n = (UI / "I18n.js").read_text(encoding="utf-8")
    for message in ("Change", "Read from the mouse", "Working…", "Button assignment"):
        assert f'"{message}"' in i18n or f"'{message}'" in i18n, message
