#!/usr/bin/env python3
"""Draws the mouse illustrations of the widget and of the settings app.

Everything here is original artwork: a top view of a generic ergonomic mouse (front at the top, thumb
buttons on the left edge) with a glossy button deck, a matte palm shell, a rubber wheel and a glowing
light bar. It is NOT the shape of any particular product; only the finish and the colour of the light
differ per model. The pictures are produced from SVG text built in this file, so they can be changed
by editing the numbers below and running

    python3 tools/make_mouse_art.py

The PNG files are rendered with rsvg-convert (package librsvg2-tools / librsvg2-bin) or, if that is
missing, with ImageMagick's `convert`. Nothing else is needed. The results are written next to the QML files:

    package/contents/ui/mouse0.png ... mouse4.png   284 x 360, the small picture in the popup
    package/contents/ui/photo0.png ... photo4.png   432 x 356, the page "Buttons" (with its tags)

app/qml gets its copy of the photoN.png files from tools/build_app_qml.py.

BUTTON_CENTERS are the places of the six buttons in the 284 x 360 drawing; button_points() turns them
into pixels of the 432 x 356 picture. package/contents/ui/Photos.js must list the same numbers
(tests/test_button_photos.py compares them).

Anyone who wants a photo of the own mouse instead can drop it into ~/.config/gravastar-battery/pictures/
(see README.md); these drawings are only what everybody gets without it.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "package" / "contents" / "ui"

MOUSE_SIZE = (284, 360)
PHOTO_SIZE = (432, 356)
# The mouse is drawn once in the 284 x 360 space; the 432 x 356 picture shows it centred.
PHOTO_OFFSET = ((PHOTO_SIZE[0] - MOUSE_SIZE[0]) // 2, (PHOTO_SIZE[1] - MOUSE_SIZE[1]) // 2)

# Slot order of the app: Left, Right, Middle (wheel), Back, Forward, DPI.
SLOTS = ("Left", "Right", "Middle", "Back", "Forward", "DPI")
BUTTON_CENTERS = {
    "Left": (100, 98),
    "Right": (184, 98),
    "Middle": (142, 86),
    "Back": (57, 224),        # the thumb button nearer the rear of the mouse
    "Forward": (57, 182),     # the thumb button nearer the front
    "DPI": (142, 131),
}

# One entry per model, in MID order 01..05: name, colour at the top, colour at the bottom of the shell,
# colour of the light, see-through shell?
MODELS = (
    ("GravaStar M1", "#8d949e", "#444a52", "#35c8ff", False),        # steel, cyan light
    ("GravaStar M2", "#43464c", "#131416", "#6dff7c", False),        # black, lime light
    ("GravaStar X PRO", "#f2f4f7", "#a3abb4", "#a77bff", False),     # silver, violet light
    ("GravaStar X", "#62666e", "#26282c", "#ffb340", False),         # graphite, amber light
    ("GravaStar X AIR", "#d3deec", "#6c8099", "#6fd6ff", True),      # smoked glass, ice-blue light
)

# Outline of the body: right-handed ergonomic shape, thumb hollow on the left, hump on the right.
BODY = ("M142,26 C176,26 206,42 222,86 C236,124 241,172 241,212 C241,258 233,296 215,318 "
        "C199,336 172,340 142,340 C112,340 85,336 70,320 C52,300 47,258 52,214 "
        "C55,184 55,160 60,134 C66,96 84,52 104,38 C116,30 128,26 142,26 Z")
# The two halves of the button deck (raised, glossy) and the seam between deck and palm shell.
LEFT_PANEL = ("M139,27 C112,27 90,40 78,70 C68,96 62,122 63,146 "
              "C86,157 118,159 139,153 Z")
RIGHT_PANEL = ("M145,27 C174,27 202,42 217,82 C229,114 235,136 235,146 "
               "C214,158 176,159 145,153 Z")


def _channels(color):
    return [int(color[i:i + 2], 16) for i in (1, 3, 5)]


def mix(first, second, amount):
    """Colour `amount` (0..1) of the way from `first` to `second`; both are #rrggbb."""
    a, b = _channels(first), _channels(second)
    return "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in zip(a, b))


def _fade(name, x1, y1, x2, y2):
    """A mask that is black before (x1, y1), white after (x2, y2): fades the grip pattern in."""
    return (f'<linearGradient id="g{name}" gradientUnits="userSpaceOnUse" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">'
            '<stop offset="0" stop-color="#000000"/><stop offset="0.45" stop-color="#ffffff"/>'
            '<stop offset="0.55" stop-color="#ffffff"/><stop offset="1" stop-color="#000000"/></linearGradient>'
            if name.endswith("V") else
            f'<linearGradient id="g{name}" gradientUnits="userSpaceOnUse" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">'
            '<stop offset="0" stop-color="#000000"/><stop offset="0.5" stop-color="#ffffff"/>'
            '<stop offset="1" stop-color="#ffffff"/></linearGradient>') + (
            f'<mask id="mask{name}" maskUnits="userSpaceOnUse" x="0" y="0" width="284" height="360">'
            f'<rect width="284" height="360" fill="url(#g{name})"/></mask>')


def button_points():
    """Button centres in pixels of the 432 x 356 picture, in slot order."""
    dx, dy = PHOTO_OFFSET
    return [(BUTTON_CENTERS[name][0] + dx, BUTTON_CENTERS[name][1] + dy) for name in SLOTS]


def _inside_parts(accent):
    """What shows through a translucent shell: circuit board, battery, sensor and the light."""
    return f"""
  <path d="M102,98 C110,82 174,82 182,98 L188,262 C188,286 168,304 142,304 C116,304 96,286 96,262 Z"
        fill="#12664f" opacity="0.95"/>
  <path d="M110,112 H174 M108,132 H176 M106,152 H178 M106,276 H178" stroke="#8dfbd0" stroke-opacity="0.5" stroke-width="1.3"/>
  <circle cx="116" cy="124" r="2.4" fill="#e6c76a" opacity="0.9"/><circle cx="168" cy="124" r="2.4" fill="#e6c76a" opacity="0.9"/>
  <rect x="106" y="168" width="72" height="80" rx="9" fill="#262b33"/>
  <rect x="111" y="173" width="62" height="70" rx="6" fill="none" stroke="#ffffff" stroke-opacity="0.28"/>
  <path d="M120,190 H164 M120,204 H164 M120,218 H150" stroke="#ffffff" stroke-opacity="0.2" stroke-width="2"/>
  <circle cx="142" cy="266" r="14" fill="#07080a"/>
  <circle cx="142" cy="266" r="7" fill="{accent}" opacity="0.9"/>
  <rect x="122" y="150" width="40" height="10" rx="3" fill="#c3ccd6" opacity="0.85"/>
"""


def mouse_elements(top, bottom, accent, see_through):
    """SVG elements of the mouse, in the 284 x 360 space."""
    shell_opacity = 0.42 if see_through else 1.0
    rim_dark = mix(bottom, "#000000", 0.55)
    rim_light = mix(top, "#ffffff", 0.55)
    deck_light = mix(top, "#ffffff", 0.22)
    deck_dark = mix(bottom, top, 0.35)
    palm_top = mix(top, bottom, 0.45)
    palm_bottom = mix(bottom, "#000000", 0.18)
    inside = _inside_parts(accent) if see_through else ""
    glass = ""
    if see_through:
        glass = ('<path d="M104,40 C150,32 196,40 222,90" fill="none" stroke="#ffffff" stroke-opacity="0.65" stroke-width="2.2"/>'
                 '<path d="M66,140 C70,100 84,64 104,44" fill="none" stroke="#ffffff" stroke-opacity="0.45" stroke-width="1.6"/>')
    return f"""
  <defs>
    <linearGradient id="shell" x1="0.15" y1="0" x2="0.85" y2="1">
      <stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/>
    </linearGradient>
    <linearGradient id="deck" x1="0.1" y1="0" x2="0.9" y2="1">
      <stop offset="0" stop-color="{deck_light}"/><stop offset="1" stop-color="{deck_dark}"/>
    </linearGradient>
    <linearGradient id="palm" x1="0" y1="0" x2="0.3" y2="1">
      <stop offset="0" stop-color="{palm_top}"/><stop offset="1" stop-color="{palm_bottom}"/>
    </linearGradient>
    <linearGradient id="rim" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{rim_light}" stop-opacity="0.9"/>
      <stop offset="0.5" stop-color="{rim_dark}" stop-opacity="0.35"/>
      <stop offset="1" stop-color="{rim_dark}" stop-opacity="0.9"/>
    </linearGradient>
    <radialGradient id="sheen" cx="0.34" cy="0.16" r="0.52">
      <stop offset="0" stop-color="#ffffff" stop-opacity="0.5"/><stop offset="1" stop-color="#ffffff" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="vignette" cx="0.5" cy="0.42" r="0.66">
      <stop offset="0.55" stop-color="#000000" stop-opacity="0"/><stop offset="1" stop-color="#000000" stop-opacity="0.42"/>
    </radialGradient>
    <linearGradient id="key" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#ffffff" stop-opacity="0.62"/><stop offset="1" stop-color="#ffffff" stop-opacity="0.18"/>
    </linearGradient>
    <linearGradient id="rubber" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#050506"/><stop offset="0.45" stop-color="#2b2d31"/><stop offset="1" stop-color="#050506"/>
    </linearGradient>
    <pattern id="grip" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(38)">
      <rect width="2.2" height="6" fill="#000000" fill-opacity="0.30"/>
    </pattern>
    {_fade("RV", 0, 162, 0, 300)}{_fade("RH", 206, 0, 242, 0)}{_fade("LV", 0, 224, 0, 312)}{_fade("LH", 84, 0, 52, 0)}
    <clipPath id="outline"><path d="{BODY}"/></clipPath>
    <filter id="soft" x="-40%" y="-200%" width="180%" height="500%"><feGaussianBlur stdDeviation="7"/></filter>
    <filter id="glow" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="9"/></filter>
    <filter id="spark" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="3"/></filter>
  </defs>
  <ellipse cx="146" cy="343" rx="86" ry="9" fill="#000000" opacity="0.5" filter="url(#soft)"/>
  <path d="{BODY}" fill="none" stroke="{accent}" stroke-width="12" opacity="0.42" filter="url(#glow)"/>
  {inside}
  <path d="{BODY}" fill="url(#shell)" opacity="{shell_opacity}"/>
  <g clip-path="url(#outline)">
    <rect x="40" y="150" width="210" height="200" fill="url(#palm)" opacity="{0.55 if see_through else 0.9}"/>
    <g mask="url(#maskRH)"><g mask="url(#maskRV)"><path d="M200,150 H252 V320 H200 Z" fill="url(#grip)"/></g></g>
    <g mask="url(#maskLH)"><g mask="url(#maskLV)"><path d="M40,220 H90 V320 H40 Z" fill="url(#grip)"/></g></g>
    <g opacity="{0.62 if see_through else 1}">
    <path d="{LEFT_PANEL}" fill="url(#deck)" stroke="#000000" stroke-opacity="0.55" stroke-width="2"/>
    <path d="{RIGHT_PANEL}" fill="url(#deck)" stroke="#000000" stroke-opacity="0.55" stroke-width="2"/>
    </g>
    <path d="M66,128 C68,96 80,64 100,46 C112,36 124,31 136,30" fill="none" stroke="#ffffff" stroke-opacity="0.38" stroke-width="1.6"/>
    <path d="M150,30 C178,31 204,46 216,84" fill="none" stroke="#ffffff" stroke-opacity="0.30" stroke-width="1.6"/>
    <path d="M64,150 C90,160 118,162 139,156 M145,156 C176,162 212,160 233,150" fill="none"
          stroke="#ffffff" stroke-opacity="0.16" stroke-width="1.2"/>
    <path d="{BODY}" fill="url(#sheen)"/>
    <path d="{BODY}" fill="url(#vignette)"/>
  </g>
  {glass}
  <path d="{BODY}" fill="none" stroke="url(#rim)" stroke-width="2.2"/>
  <rect x="127" y="50" width="30" height="72" rx="14" fill="#000000" fill-opacity="0.62"/>
  <rect x="131" y="55" width="22" height="62" rx="10" fill="url(#rubber)" stroke="#ffffff" stroke-opacity="0.34" stroke-width="1.2"/>
  <path d="M133,64 H151 M133,71 H151 M133,78 H151 M133,85 H151 M133,92 H151 M133,99 H151 M133,106 H151"
        stroke="#ffffff" stroke-opacity="0.2" stroke-width="1.3"/>
  <rect x="136" y="48" width="14" height="5" rx="2.5" fill="{accent}" opacity="0.95"/>
  <rect x="127" y="125" width="30" height="12" rx="6" fill="url(#key)" stroke="#000000" stroke-opacity="0.5" stroke-width="1.2"/>
  <circle cx="142" cy="144" r="3.2" fill="{accent}" filter="url(#spark)"/>
  <circle cx="142" cy="144" r="2" fill="#ffffff" opacity="0.9"/>
  <circle cx="142" cy="258" r="21" fill="#000000" fill-opacity="0.22" stroke="#ffffff" stroke-opacity="0.16" stroke-width="1.4"/>
  <circle cx="142" cy="258" r="12" fill="none" stroke="{accent}" stroke-width="6" opacity="0.7" filter="url(#spark)"/>
  <circle cx="142" cy="258" r="12" fill="none" stroke="{accent}" stroke-width="2" stroke-opacity="0.95"/>
  <path d="M96,322 C120,334 164,334 188,322" fill="none" stroke="{accent}" stroke-width="6" stroke-linecap="round" opacity="0.65" filter="url(#spark)"/>
  <path d="M96,322 C120,334 164,334 188,322" fill="none" stroke="{accent}" stroke-width="2.2" stroke-linecap="round"/>
  <rect x="47" y="166" width="18" height="36" rx="8" fill="#000000" fill-opacity="0.4" transform="translate(1,2)"/>
  <rect x="47" y="208" width="18" height="36" rx="8" fill="#000000" fill-opacity="0.4" transform="translate(1,2)"/>
  <rect x="47" y="164" width="18" height="36" rx="8" fill="url(#key)" stroke="#000000" stroke-opacity="0.6" stroke-width="1.4"/>
  <rect x="47" y="206" width="18" height="36" rx="8" fill="url(#key)" stroke="#000000" stroke-opacity="0.6" stroke-width="1.4"/>
  <path d="M50,176 V188 M50,218 V230" stroke="#ffffff" stroke-opacity="0.55" stroke-width="1.4" stroke-linecap="round"/>
"""


def svg(model_index, kind):
    """SVG text of one picture; kind is "mouse" (284 x 360) or "photo" (432 x 356)."""
    _, top, bottom, accent, see_through = MODELS[model_index]
    width, height = MOUSE_SIZE if kind == "mouse" else PHOTO_SIZE
    shift = "" if kind == "mouse" else f' transform="translate({PHOTO_OFFSET[0]},{PHOTO_OFFSET[1]})"'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
            f'<g{shift}>{mouse_elements(top, bottom, accent, see_through)}</g></svg>\n')


def render(svg_text, size, target):
    """Writes the PNG; transparent background."""
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "art.svg"
        source.write_text(svg_text, encoding="utf-8")
        if shutil.which("rsvg-convert"):
            command = ["rsvg-convert", "-w", str(size[0]), "-h", str(size[1]), "-o", str(target), str(source)]
        elif shutil.which("convert"):
            command = ["convert", "-background", "none", "-density", "96", str(source),
                       "-resize", f"{size[0]}x{size[1]}!", f"PNG32:{target}"]
        else:
            sys.exit("Install rsvg-convert (librsvg2-tools / librsvg2-bin) or ImageMagick to render the pictures.")
        subprocess.run(command, check=True)


def main():
    for index, (name, *_rest) in enumerate(MODELS):
        render(svg(index, "mouse"), MOUSE_SIZE, UI / f"mouse{index}.png")
        render(svg(index, "photo"), PHOTO_SIZE, UI / f"photo{index}.png")
        print(f"{name}: mouse{index}.png, photo{index}.png")
    print("Now run: python3 tools/build_app_qml.py   (copies the photoN.png files into app/qml)")


if __name__ == "__main__":
    main()
