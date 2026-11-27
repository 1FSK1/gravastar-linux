.pragma library

/*
 * Where the six buttons are on the mouse pictures (photoN.png, 432 × 356 px).
 *
 * The pictures are drawn by tools/make_mouse_art.py: a top view of a generic mouse (front at the top,
 * thumb buttons on the left edge), the same shape for every model, only the finish and the light differ.
 * A picture of the user's own (~/.config/gravastar-battery/pictures) brings its points as fractions
 * of the picture instead; fit() turns them into pixels of the same 432 x 356 box.
 * Coordinates are pixels of the picture itself, in slot order:
 *   Left, Right, Middle (wheel), Back, Forward, DPI.
 * To move a tag, change BUTTON_CENTERS in the generator (and the numbers here, a test compares them),
 * run the generator and tools/build_app_qml.py (the app gets a copy of the pictures).
 */

var WIDTH = 432;
var HEIGHT = 356;

var POINTS = {
    // GravaStar M1 (gunmetal)
    "photo0.png": [[174, 96], [258, 96], [216, 84], [131, 222], [131, 180], [216, 129]],
    // GravaStar M2 (black)
    "photo1.png": [[174, 96], [258, 96], [216, 84], [131, 222], [131, 180], [216, 129]],
    // GravaStar X PRO (silver)
    "photo2.png": [[174, 96], [258, 96], [216, 84], [131, 222], [131, 180], [216, 129]],
    // GravaStar X (graphite)
    "photo3.png": [[174, 96], [258, 96], [216, 84], [131, 222], [131, 180], [216, 129]],
    // GravaStar X AIR (translucent)
    "photo4.png": [[174, 96], [258, 96], [216, 84], [131, 222], [131, 180], [216, 129]]
};

// Tag positions for a picture; an unknown file gets none (the picture is then shown without tags).
function points(source) {
    var key = String(source);
    return POINTS.hasOwnProperty(key) ? POINTS[key] : [];
}

// Tag positions for a picture of the user's own. `fractions` are the six buttons as parts of the picture
// (0 = left / top, 1 = right / bottom); the picture is shown as large as possible, centred in the
// WIDTH x HEIGHT box. Returns pixels of that box (like POINTS), or nothing while the size is unknown.
function fit(fractions, imageWidth, imageHeight) {
    if (!fractions || fractions.length !== 6 || !(imageWidth > 0) || !(imageHeight > 0))
        return [];
    var scale = Math.min(WIDTH / imageWidth, HEIGHT / imageHeight);
    var width = imageWidth * scale;
    var height = imageHeight * scale;
    var left = (WIDTH - width) / 2;
    var top = (HEIGHT - height) / 2;
    var spots = [];
    for (var i = 0; i < 6; ++i)
        spots.push([left + fractions[i][0] * width, top + fractions[i][1] * height]);
    return spots;
}
