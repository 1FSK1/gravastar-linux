.pragma library

/*
 * Colours of the settings UI.
 *
 * The look follows the hardware: gunmetal and near-black panels, a worn
 * industrial yellow as the single accent, hairline edges and cut corners.
 * One palette for the widget's window and for the standalone app; the Python
 * side keeps a copy of the same values (settings_core.GS_COLORS) and a test
 * makes sure the two never drift apart.
 *
 * Alpha colours are written as #AARRGGBB so no Qt object is needed here.
 */

var bg0 = "#0a0b0d";             // window
var bg1 = "#111316";             // panels
var bg2 = "#181b1f";             // cards, inputs
var bg3 = "#21252a";             // hover, raised parts

var line = "#2b3036";            // hairlines
var lineStrong = "#3d444c";      // outlines of controls

var text = "#e9ebee";
var muted = "#9ba2ab";
var dim = "#646b74";             // disabled text, placeholders

var accent = "#f2b42b";
var accentHi = "#ffc84a";        // hover on accent
var accentLow = "#9a741c";       // outline on hover
var accentFill = "#26f2b42b";    // 15 % accent
var accentOn = "#16120a";        // text on an accent fill

var positive = "#79d98c";
var negative = "#ff6b5c";
var negativeFill = "#26ff6b5c";  // 15 % negative
var scrim = "#d90a0b0d";         // 85 % window colour, behind tags laid over a photo

// Monospace is used for numbers and technical values.
var mono = "monospace";
