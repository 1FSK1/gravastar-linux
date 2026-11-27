.pragma library

// Pure helpers shared by the Buttons and Macros pages (and unit-tested with node).
// The spec strings below are parsed by `parse_button_spec` in gravastar-battery.

var MEDIA_OPTIONS = [
    ["Play/Pause", "play_pause"], ["Next track", "next"],
    ["Previous track", "prev"], ["Stop", "stop"], ["Mute", "mute"],
    ["Volume +", "volume_up"], ["Volume −", "volume_down"],
    ["Media player", "player"], ["Email", "email"],
    ["Calculator", "calculator"], ["File explorer", "explorer"],
    ["Browser home", "browser_home"],
    ["Browser: back", "browser_back"],
    ["Browser: forward", "browser_forward"],
    ["Browser: stop", "browser_stop"],
    ["Browser: refresh", "browser_refresh"],
    ["Browser: search", "browser_search"],
    ["Browser: favourites", "browser_favorites"]
]

var CATEGORIES = [
    { id: "mouse", name: "Mouse button", options: [
        ["Left button", "left"], ["Right button", "right"],
        ["Middle button", "middle"], ["Back", "back"], ["Forward", "forward"]] },
    { id: "key", name: "Keyboard shortcut", options: null },
    { id: "media", name: "Media", options: MEDIA_OPTIONS },
    { id: "dpi", name: "DPI", options: [
        ["Next level (loop)", "loop"], ["DPI +", "up"], ["DPI −", "down"]] },
    { id: "scroll", name: "Scrolling", options: [
        ["Scroll up", "up"], ["Scroll down", "down"], ["Scroll left", "left"], ["Scroll right", "right"]] },
    { id: "fire", name: "Fire key (burst of clicks)", options: null },
    { id: "light", name: "Lighting on/off", options: [
        ["All lighting", "all"], ["DPI indicator", "dpi"],
        ["Logo", "logo"], ["LED strip", "strip"]] },
    { id: "rate", name: "Report rate switch", options: null },
    { id: "profile", name: "Profile switch", options: null },
    { id: "off", name: "Disabled", options: null },
    { id: "macro", name: "Macro (configure on the Macros page)", options: null }
]

function categoryNames() {
    return CATEGORIES.map(function (category) { return category.name })
}

function optionNames(categoryIndex) {
    var category = CATEGORIES[categoryIndex]
    if (!category || !category.options)
        return []
    return category.options.map(function (option) { return option[0] })
}

function categoryIndexById(id) {
    for (var i = 0; i < CATEGORIES.length; ++i)
        if (CATEGORIES[i].id === id)
            return i
    return -1
}

// Factory function of each button in slot order (Left, Right, Middle, Back, Forward, DPI);
// the daemon's BUTTON_DEFAULTS in spec form. Used to take a macro off a button.
var FACTORY_SPECS = ["mouse:left", "mouse:right", "mouse:middle", "mouse:back", "mouse:forward", "dpi:loop"]

function factorySpec(slot) {
    return slot >= 0 && slot < FACTORY_SPECS.length ? FACTORY_SPECS[slot] : ""
}

// Text that is allowed to reach the shell command line.
function isSafeArgument(text) {
    return /^[A-Za-z0-9_+:.\-]+$/.test(String(text))
}

// categoryIndex/optionIndex/combo/fire values -> spec string ("" when not applicable).
function buildSpec(categoryIndex, optionIndex, comboText, fireTimes, fireInterval) {
    var category = CATEGORIES[categoryIndex]
    if (!category)
        return ""
    switch (category.id) {
    case "key": {
        var combo = String(comboText || "").replace(/\s+/g, "").toUpperCase()
        return combo.length > 0 ? "key:" + combo : ""
    }
    case "fire":
        return "fire:" + Math.round(fireTimes) + ":" + Math.round(fireInterval)
    case "rate":
    case "profile":
    case "off":
        return category.id
    case "macro":
        return ""
    default:
        if (!category.options || optionIndex < 0 || optionIndex >= category.options.length)
            return ""
        return category.id + ":" + category.options[optionIndex][1]
    }
}

// Reverse of buildSpec for pre-filling the editor from the mouse's current state.
function editorFromButton(info) {
    var state = { category: 0, option: 0, combo: "", fireTimes: 1, fireInterval: 50 }
    if (!info)
        return state
    if (info.type === 6) {
        state.category = categoryIndexById("macro")
        return state
    }
    var spec = info.spec ? String(info.spec) : ""
    var colon = spec.indexOf(":")
    var kind = colon < 0 ? spec : spec.substring(0, colon)
    var arg = colon < 0 ? "" : spec.substring(colon + 1)
    var index = categoryIndexById(kind)
    if (index < 0)
        return state
    state.category = index
    if (kind === "key") {
        state.combo = arg
    } else if (kind === "fire") {
        var parts = arg.split(":")
        state.fireTimes = Math.max(0, Math.min(3, parseInt(parts[0], 10) || 0))
        state.fireInterval = Math.max(10, Math.min(255, parseInt(parts[1], 10) || 50))
    } else if (CATEGORIES[index].options) {
        for (var i = 0; i < CATEGORIES[index].options.length; ++i)
            if (CATEGORIES[index].options[i][1] === arg)
                state.option = i
    }
    return state
}

// UTF-8 bytes of a string as lowercase hex (shell-safe transport for free text).
function utf8Hex(text) {
    var encoded = encodeURIComponent(String(text))
    var out = ""
    for (var i = 0; i < encoded.length; ++i) {
        if (encoded.charAt(i) === "%") {
            out += encoded.substr(i + 1, 2).toLowerCase()
            i += 2
        } else {
            var code = encoded.charCodeAt(i).toString(16)
            out += code.length < 2 ? "0" + code : code
        }
    }
    return out
}

function macroPayloadHex(name, script, repeat) {
    return utf8Hex(JSON.stringify({ name: String(name), script: String(script),
                                    repeat: Math.round(repeat) }))
}

// "OK {json}" / "OK text" / "ERR text" -> { ok, text, data }
function parseReply(output, errorOutput) {
    var text = String(output || "").trim()
    var lines = text.split(/\r?\n/)
    var last = ""
    for (var i = lines.length - 1; i >= 0; --i) {
        if (lines[i].indexOf("OK") === 0 || lines[i].indexOf("ERR") === 0) {
            last = lines[i]
            break
        }
    }
    if (last === "")
        return { ok: false, data: null,
                 text: "ERR " + (String(errorOutput || "").trim().replace(/^ERR\s+/, "") || text || "No response from the process.") }
    if (last.indexOf("OK") !== 0)
        return { ok: false, data: null, text: last }
    var body = last.substring(2).trim()
    var data = null
    if (body.charAt(0) === "{") {
        try {
            data = JSON.parse(body)
        } catch (e) {
            return { ok: false, data: null, text: "ERR Unreadable daemon response." }
        }
    }
    return { ok: true, data: data, text: last }
}

// Reply of `gravastar-battery --pictures [MID]`: the user's own pictures (file URLs, "" when there is
// none) and the six button points as fractions of the picture. Anything unexpected means "no own picture",
// so the drawings stay. The buttons picture is only accepted together with six valid points.
function parsePictures(output) {
    var none = { mouse: "", buttons: "", points: [] }
    var data
    try {
        data = JSON.parse(String(output).trim().split(/\r?\n/)[0])
    } catch (e) {
        return none
    }
    if (!data || typeof data !== "object")
        return none
    function pictureUrl(value) {
        return (typeof value === "string" && /^file:\/\/\/[^?#]+\.(png|jpe?g|webp)$/i.test(value)) ? value : ""
    }
    var points = []
    if (Array.isArray(data.points) && data.points.length === 6) {
        for (var i = 0; i < 6; ++i) {
            var pair = data.points[i]
            if (!Array.isArray(pair) || pair.length !== 2
                    || typeof pair[0] !== "number" || typeof pair[1] !== "number"
                    || !(pair[0] >= 0 && pair[0] <= 1) || !(pair[1] >= 0 && pair[1] <= 1)) {
                points = []
                break
            }
            points.push([pair[0], pair[1]])
        }
    }
    var buttons = points.length === 6 ? pictureUrl(data.buttons) : ""
    return { mouse: pictureUrl(data.mouse), buttons: buttons, points: buttons !== "" ? points : [] }
}
