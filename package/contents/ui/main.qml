import QtQuick
import QtQuick.Window
import QtQuick.Controls
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.plasma5support as Plasma5Support
import org.kde.kirigami as Kirigami
import "Logic.js" as Logic
import "I18n.js" as I18n
import "GsTheme.js" as Gs

PlasmoidItem {
    id: root

    // --- Language (v2.1) -----------------------------------------------------
    // English text is the source; I18n.js holds the other languages. Reading `language`
    // inside tr() makes every binding that calls it re-evaluate when the language changes.
    property string language: "en"
    property bool languageBusy: false

    function tr(message, fields) {
        return I18n.translate(root.language, message, fields)
    }

    // Daemon replies are already in the chosen language; texts made here are translated.
    function parseReply(output, errorOutput) {
        const reply = Logic.parseReply(output, errorOutput)
        reply.text = root.tr(reply.text)
        return reply
    }

    // The language was changed elsewhere (settings file / other window): follow it.
    function applyLanguage(code) {
        const wanted = String(code || "").trim()
        if (root.languageBusy || !I18n.isLanguage(wanted) || wanted === root.language)
            return
        root.language = wanted
        if (root.buttonsLoaded)
            root.refreshButtons(true)       // labels come from the daemon, in the new language
    }

    // The user picked a language: switch at once, then store it through the daemon so that
    // its messages (and the other window) follow.
    function setLanguage(code) {
        if (!I18n.isLanguage(code) || code === root.language)
            return
        root.language = code
        root.languageBusy = true
        root.runDeviceCommand("--set-language " + code, function (out, err) {
            root.languageBusy = false
            if (root.buttonsLoaded)
                root.refreshButtons(true)
        })
    }

    property string batteryText: "--%"
    property string statusText: "Waiting for the GravaStar mouse"
    property string deviceText: "GravaStar Mouse"
    property string currentDeviceKey: ""
    property bool charging: false
    property bool connected: false
    property string mouseModel: root.tr("Unknown mouse")
    property string mouseImage: "mouse0.png"
    // Photo of the mouse for the button assignment page (tags 1–6 are placed in Photos.js).
    property string mousePhoto: "photo0.png"
    // Pictures the user put into ~/.config/gravastar-battery/pictures (daemon: --pictures). They replace the
    // drawings above; "" = none. customSpots: the six button points of customPhoto, as fractions of the picture.
    property string customMouse: ""
    property string customPhoto: ""
    property var customSpots: []
    property string picturesFor: "?"            // the MID the pictures were asked for ("" = no MID known yet)
    readonly property string shownMouseImage: customMouse !== "" ? customMouse : mouseImage
    readonly property string shownMousePhoto: customPhoto !== "" ? customPhoto : mousePhoto
    readonly property var shownSpots: customPhoto !== "" ? customSpots : []
    property string dpiText: ""
    readonly property string dpiLabel: dpiText === "" ? root.tr("Not read") : dpiText
    property string currentMid: "--"
    property int reportRateRaw: -1
    property int motionSyncValue: -1
    property int angleSnappingValue: -1
    property int rippleValue: -1
    property int lodValue: -1
    property int debounceValue: -1
    property int sensorModeValue: -1
    property int sleepSwitchValue: -1
    property int sleepTimeValue: -1
    readonly property var reportRateHz: [125, 250, 500, 1000, 2000, 4000]
    readonly property var reportRateRaws: [8, 4, 2, 1, 16, 32]
    // v2.5.0: the same reads and writes work for all five profiles (the manufacturer's read/write
    // layer has no model branches). Only the LOD scale follows the sensor: the 3395 (M1, M2) offers
    // 1 mm and 2 mm, the 3950 (X PRO, X, X AIR) adds 0.7 mm (raw value 3, listed first).
    readonly property var supportedMids: ["01", "02", "03", "04", "05"]
    readonly property bool mouseSupported: supportedMids.indexOf(currentMid) >= 0
    readonly property bool lodHasShortOption: currentMid === "03" || currentMid === "04" || currentMid === "05"
    // List position -> value written to the mouse (the manufacturer's order).
    readonly property var lodRaws: lodHasShortOption ? [3, 1, 2] : [1, 2]
    readonly property var lodLabels: lodHasShortOption ? ["0.7 mm", "1 mm", "2 mm"] : ["1 mm", "2 mm"]
    readonly property var sleepTimeValues: [3, 6, 30, 60, 90, 120, 150, 180, 210, 240]
    readonly property var sleepTimeLabels: ["30 s", "1 min", "5 min", "10 min", "15 min",
                                            "20 min", "25 min", "30 min", "35 min", "40 min"]
    // Ustawienia sensora idą tą samą optymistyczną kolejką co podświetlenie.
    readonly property var performanceKeys: ["report_rate", "motion_sync", "angle_snapping",
                                            "ripple", "lod", "debounce", "sensor_mode",
                                            "sleep_switch", "sleep_time"]
    // Help bubbles of the performance page; the same text is shown over a setting's name and over its control.
    readonly property string tipReportRate: root.tr("Report rate (polling rate): how many times per second the mouse reports its position to the computer. A higher value gives a smoother cursor and lower latency, but loads the processor more and drains the battery faster. 125–500 Hz is enough for office work, 1000 Hz and more helps in games.")
    readonly property string tipLod: root.tr("Lift-off Distance (LOD): how high above the mousepad you can raise the mouse before the sensor stops tracking. A low cut-off keeps the cursor still when you lift the mouse to reposition it, which matters in shooters. The M1 and M2 offer 1 mm and 2 mm; the X PRO, X and X AIR (a different sensor) also offer 0.7 mm. Try them one by one and keep the one where the cursor does not move after you lift the mouse.")
    readonly property string tipSensorMode: root.tr("Sensor mode: LP (low power) saves the battery and is enough for work and most games. HP (high performance) keeps the sensor at full speed: more accurate tracking in very fast movements, but the battery runs out sooner.")
    readonly property string tipPeak: root.tr("Peak Performance: when on, the sensor keeps working at full performance even while the mouse rests for a moment, and goes into power saving only after the time set next to it. The mouse is always ready to react at once, at the cost of faster battery use. When off, the mouse saves energy sooner.")
    readonly property string tipPeakTime: root.tr("Peak Performance time: how long after the last movement the mouse keeps full sensor performance before it switches to power saving (from 30 seconds to 40 minutes). A shorter time makes the battery last longer, a longer one keeps the mouse responding without any wake-up delay. It makes sense with Peak Performance switched on.")
    readonly property string tipMotionSync: root.tr("Motion Sync: synchronises the sensor readings with the report rate, so successive reports are evenly spaced and the cursor is steadier. It adds a very small delay (a fraction of a millisecond at 1000 Hz and more). Usually worth leaving on.")
    readonly property string tipAngle: root.tr("Straight Line Correction (angle snapping): smooths small deviations when you drag the mouse in a straight line and pulls the movement towards the horizontal or vertical. It helps with drawing and editing, but makes precise aiming in games harder, so leave it off there.")
    readonly property string tipRipple: root.tr("Ripple Control: additionally smooths the sensor signal and damps small cursor jitter that can appear at high DPI or on some surfaces. It can make movement slightly softer. Switch it off if you prefer a raw, unprocessed reading.")
    readonly property string tipDebounce: root.tr("Debounce Time: how long the mouse ignores further signals after a click, so that the bounce of the switch contacts does not cause an unwanted double click. A lower value gives a faster response but a bigger risk of double clicks with a worn switch; a higher one is safer but adds delay. The scale 0–8 is the same as in the manufacturer's software, which does not give milliseconds.")
    property int lightMode: 2
    property int lightRed: 255
    property int lightGreen: 0
    property int lightBlue: 0
    property int lightBrightness: 10
    property int lightSpeed: 8
    property int lightEnabledValue: -1
    property int lightMoveOffLed: 0
    property int lightOffTime: 6
    property var lightTimeoutValues: [1, 3, 6, 30, 60, 90, 120, 150, 180, 210, 240]
    property var lightPresets: [
        ["A", "#ff0000", 255, 0, 0], ["B", "#00ffff", 0, 255, 255],
        ["C", "#00ff00", 0, 255, 0], ["D", "#ff00ff", 255, 0, 255],
        ["E", "#ffff00", 255, 255, 0], ["F", "#ff5000", 255, 80, 0],
        ["G", "#0000ff", 0, 0, 255], ["H", "#e3007f", 227, 0, 127],
        ["I", "#2ea6df", 46, 166, 223], ["J", "#601985", 96, 25, 133],
        ["K", "#ffffff", 255, 255, 255], ["L", "#8bb224", 139, 178, 36],
        ["M", "#ff9b33", 255, 155, 51], ["N", "#d071ad", 208, 113, 173]
    ]
    property string controlMessage: root.tr("Changes are confirmed by a read-back from the receiver.")
    // Powód, dla którego zamiast aplikacji ustawień pokazano wbudowane okno (puste = brak).
    property string launchNote: ""
    // --- Sterowanie podświetleniem: interfejs reaguje od razu --------------
    // Kliknięcie jest pokazywane natychmiast (wartość optymistyczna). Komenda
    // idzie do monitora w tle, pojedynczo, a dla jednego ustawienia liczy się
    // tylko najnowsza wartość. OK/ERR z monitora decyduje już tylko o tym, czy
    // wartość zostaje, czy wraca do ostatnio potwierdzonej. Odczyt z cache jest
    // ignorowany podczas zapisu, przeciągania suwaka i chwilę po zapisie, więc
    // nieaktualny odczyt nie może na moment pokazać starej wartości.
    property bool lightCommandPending: false
    property string lightPendingKey: ""
    property string lightPendingValue: ""
    property string lightPendingSource: ""
    property var lightQueue: ({})
    property var lightConfirmed: ({})
    property double lightHoldUntil: 0
    readonly property bool lightControlsEnabled: connected && mouseSupported
    readonly property bool lightDragging: lightBrightnessSlider.pressed || lightSpeedSlider.pressed
    readonly property bool lightBusy: lightCommandPending || Object.keys(lightQueue).length > 0
    readonly property string lightStatusText: lightBusy ? root.tr("Saving…") : controlMessage
    readonly property var lightKeys: ["light_mode", "light_rgb", "light_brightness",
                                      "light_speed", "light_move_off_led", "light_off_time",
                                      "report_rate", "motion_sync", "angle_snapping", "ripple",
                                      "lod", "debounce", "sensor_mode", "sleep_switch", "sleep_time"]

    function lightValueString(key) {
        switch (key) {
        case "light_mode": return String(root.lightMode)
        case "light_rgb": return [root.lightRed, root.lightGreen, root.lightBlue].join(",")
        case "light_brightness": return String(root.lightBrightness)
        case "light_speed": return String(root.lightSpeed)
        case "light_move_off_led": return String(root.lightMoveOffLed)
        case "light_off_time": return String(root.lightOffTime)
        case "report_rate": {
            const rateIndex = root.reportRateRaws.indexOf(root.reportRateRaw)
            return String(rateIndex >= 0 ? root.reportRateHz[rateIndex] : -1)
        }
        case "motion_sync": return String(root.motionSyncValue)
        case "angle_snapping": return String(root.angleSnappingValue)
        case "ripple": return String(root.rippleValue)
        case "lod": return String(root.lodValue)
        case "debounce": return String(root.debounceValue)
        case "sensor_mode": return String(root.sensorModeValue)
        case "sleep_switch": return String(root.sleepSwitchValue)
        case "sleep_time": return String(root.sleepTimeValue)
        }
        return ""
    }

    function setLightValue(key, requested) {
        switch (key) {
        case "light_mode":
            root.lightMode = Number(requested)
            break
        case "light_rgb": {
            const rgb = String(requested).split(",").map(Number)
            if (rgb.length === 3) {
                root.lightRed = rgb[0]
                root.lightGreen = rgb[1]
                root.lightBlue = rgb[2]
            }
            break
        }
        case "light_brightness":
            root.lightBrightness = Number(requested)
            break
        case "light_speed":
            root.lightSpeed = Number(requested)
            break
        case "light_move_off_led":
            root.lightMoveOffLed = Number(requested)
            break
        case "light_off_time":
            root.lightOffTime = Number(requested)
            break
        case "report_rate": {
            const rateIndex = root.reportRateHz.indexOf(Number(requested))
            root.reportRateRaw = rateIndex >= 0 ? root.reportRateRaws[rateIndex] : -1
            break
        }
        case "motion_sync":
            root.motionSyncValue = Number(requested)
            break
        case "angle_snapping":
            root.angleSnappingValue = Number(requested)
            break
        case "ripple":
            root.rippleValue = Number(requested)
            break
        case "lod":
            root.lodValue = Number(requested)
            break
        case "debounce":
            root.debounceValue = Number(requested)
            break
        case "sensor_mode":
            root.sensorModeValue = Number(requested)
            break
        case "sleep_switch":
            root.sleepSwitchValue = Number(requested)
            break
        case "sleep_time":
            root.sleepTimeValue = Number(requested)
            break
        }
    }

    // Zapamiętuje aktualne wartości jako punkt powrotu na wypadek błędu zapisu.
    function snapshotLightConfirmed() {
        // Runs after every cache read. v2.7.1: a new object only when a value really changed, so
        // a quiet poll allocates nothing and wakes nothing that watches lightConfirmed.
        const snapshot = {}
        let changed = false
        for (let i = 0; i < root.lightKeys.length; ++i) {
            const key = root.lightKeys[i]
            snapshot[key] = root.lightValueString(key)
            if (root.lightConfirmed[key] !== snapshot[key])
                changed = true
        }
        if (changed)
            root.lightConfirmed = snapshot
    }

    function lightCacheAcceptable() {
        return !root.lightBusy && !root.lightDragging && Date.now() >= root.lightHoldUntil
    }

    function startLightCommand(key, value) {
        const source = "/usr/local/bin/gravastar-battery --set " + key + " " + value
        root.lightCommandPending = true
        root.lightPendingKey = key
        root.lightPendingValue = String(value)
        root.lightPendingSource = source
        commandSource.connectSource(source)
    }

    function nextLightCommand() {
        const keys = Object.keys(root.lightQueue)
        if (keys.length === 0) {
            root.lightHoldUntil = Date.now() + 2000
            return
        }
        const key = keys[0]
        const value = root.lightQueue[key]
        const rest = Object.assign({}, root.lightQueue)
        delete rest[key]
        root.lightQueue = rest
        root.startLightCommand(key, value)
    }

    function requestLightSetting(key, value) {
        const requested = String(value)
        root.setLightValue(key, requested)
        root.lightHoldUntil = Date.now() + 2000
        if (root.lightCommandPending) {
            const queue = Object.assign({}, root.lightQueue)
            queue[key] = requested
            root.lightQueue = queue
        } else {
            root.startLightCommand(key, requested)
        }
    }

    function finishLightCommandWithSuccess() {
        const confirmed = Object.assign({}, root.lightConfirmed)
        confirmed[root.lightPendingKey] = root.lightPendingValue
        root.lightConfirmed = confirmed
        root.lightCommandPending = false
        root.lightPendingKey = ""
        root.lightPendingValue = ""
        root.lightPendingSource = ""
        root.nextLightCommand()
    }

    function finishLightCommandWithError() {
        const key = root.lightPendingKey
        // Wróć do ostatniej potwierdzonej wartości, chyba że czeka już nowsza.
        if (root.lightQueue[key] === undefined && root.lightConfirmed[key] !== undefined)
            root.setLightValue(key, root.lightConfirmed[key])
        root.lightCommandPending = false
        root.lightPendingKey = ""
        root.lightPendingValue = ""
        root.lightPendingSource = ""
        root.nextLightCommand()
    }

    function applyMouseSetting(key, value) {
        if (!root.connected || !root.mouseSupported) {
            root.controlMessage = root.tr("Saving is available only for a connected mouse.")
            return
        }
        if (key.startsWith("light_") || root.performanceKeys.indexOf(key) >= 0) {
            root.requestLightSetting(key, value)
            return
        }
        root.controlMessage = root.tr("Sending the setting and waiting for the read-back…")
        commandSource.connectSource("/usr/local/bin/gravastar-battery --set " + key + " " + value)
    }

    function applyLightRgb(red, green, blue) {
        root.applyMouseSetting("light_rgb", [red, green, blue].join(","))
    }

    // --- Przyciski i makra (v1.12) -----------------------------------------
    // Polecenia do demona (odczyt przycisków, zapis funkcji i makr, biblioteka
    // makr) idą jedno po drugim przez osobne źródło danych, żeby nie mieszać
    // się z kolejką ustawień sensora i podświetlenia.
    property var buttonsInfo: []
    property bool buttonsLoaded: false
    property string buttonsMessage: ""
    property int buttonsJobs: 0
    readonly property bool buttonsBusy: buttonsJobs > 0
    property var macroLibrary: []
    property bool macroBusy: false
    property string macroMessage: ""
    property var deviceQueue: []
    property var deviceCurrent: null
    property bool deviceRunning: false

    function runDeviceCommand(args, callback) {
        root.deviceQueue = root.deviceQueue.concat([{ args: args, callback: callback }])
        root.pumpDeviceQueue()
    }

    function pumpDeviceQueue() {
        if (root.deviceRunning || root.deviceQueue.length === 0)
            return
        const next = root.deviceQueue[0]
        root.deviceQueue = root.deviceQueue.slice(1)
        next.source = "/usr/local/bin/gravastar-battery " + next.args
        root.deviceCurrent = next
        root.deviceRunning = true
        deviceWatchdog.restart()
        deviceSource.connectSource(next.source)
    }

    function finishDeviceCommand(stdoutText, stderrText) {
        deviceWatchdog.stop()
        const current = root.deviceCurrent
        root.deviceCurrent = null
        root.deviceRunning = false
        if (current && current.callback)
            current.callback(stdoutText, stderrText)
        root.pumpDeviceQueue()
    }

    function refreshButtons(force, afterLoad) {
        if (!root.lightControlsEnabled)
            return
        if (root.buttonsLoaded && !force) {
            if (afterLoad)
                afterLoad()
            return
        }
        root.buttonsJobs += 1
        root.runDeviceCommand("--buttons", function (out, err) {
            root.buttonsJobs -= 1
            const reply = root.parseReply(out, err)
            if (reply.ok && reply.data && reply.data.buttons) {
                root.buttonsInfo = reply.data.buttons
                root.buttonsLoaded = true
                root.buttonsMessage = root.tr("Button configuration read from the mouse.")
            } else {
                root.buttonsMessage = reply.text
            }
            if (afterLoad)
                afterLoad()
        })
    }

    function refreshMacroLibrary() {
        root.runDeviceCommand("--macro-lib", function (out, err) {
            const reply = root.parseReply(out, err)
            if (reply.ok && reply.data && reply.data.macros)
                root.macroLibrary = reply.data.macros
        })
    }

    function runButtonJob(args, pendingText) {
        if (!root.lightControlsEnabled) {
            root.buttonsMessage = root.tr("ERR Saving is available only for a connected mouse.")
            return
        }
        root.buttonsJobs += 1
        root.buttonsMessage = pendingText
        root.runDeviceCommand(args, function (out, err) {
            root.buttonsJobs -= 1
            root.buttonsMessage = root.parseReply(out, err).text
            root.refreshButtons(true)
        })
    }

    function applyButtonSpec(slot, spec) {
        if (!Logic.isSafeArgument(spec)) {
            root.buttonsMessage = root.tr("ERR The shortcut contains characters that are not allowed (allowed: letters, digits and + _ : . -).")
            return
        }
        root.runButtonJob("--set button_" + slot + " " + spec,
                          root.tr("Saving the button and verifying it by reading it back from the mouse…"))
    }

    function restoreButtonDefaults() {
        root.runButtonJob("--set buttons_defaults all", root.tr("Restoring the factory buttons…"))
    }

    function restoreButtonsBackup() {
        root.runButtonJob("--set buttons_restore original", root.tr("Restoring from the backup…"))
    }

    function openPage(index) {
        settingsWindow.activePage = index
    }

    onConnectedChanged: {
        if (!connected) {
            root.buttonsLoaded = false
        } else if (settingsWindow.visible && (settingsWindow.activePage === 2 || settingsWindow.activePage === 4)) {
            root.refreshButtons(false)
        }
    }

    // Asks the daemon which own pictures exist for this model (once per model; the answer needs no USB).
    function loadCustomPictures(mid) {
        const wanted = /^[0-9A-Za-z]{1,8}$/.test(String(mid)) ? String(mid) : ""
        if (root.picturesFor === wanted)
            return
        root.picturesFor = wanted
        root.runDeviceCommand("--pictures" + (wanted !== "" ? " " + wanted : ""), function (out, err) {
            if (root.picturesFor !== wanted)
                return                          // another model was seen meanwhile; its answer follows
            const pictures = Logic.parsePictures(out)
            root.customMouse = pictures.mouse
            root.customPhoto = pictures.buttons
            root.customSpots = pictures.points
        })
    }

    // A picture of the user's own that cannot be loaded is dropped: the drawing takes its place.
    function dropCustomMouse() {
        root.customMouse = ""
    }

    function dropCustomPhoto() {
        root.customPhoto = ""
        root.customSpots = []
    }

    Component.onCompleted: root.loadCustomPictures("")

    function setMouseProfile(mid) {
        root.currentMid = mid
        const profiles = {
            "01": ["GravaStar M1", "mouse0.png", "photo0.png"],
            "02": ["GravaStar M2", "mouse1.png", "photo1.png"],
            "03": ["GravaStar X PRO", "mouse2.png", "photo2.png"],
            "04": ["GravaStar X", "mouse3.png", "photo3.png"],
            "05": ["GravaStar X AIR", "mouse4.png", "photo4.png"]
        }
        if (profiles[mid]) {
            root.mouseModel = profiles[mid][0]
            root.mouseImage = profiles[mid][1]
            root.mousePhoto = profiles[mid][2]
        } else {
            root.mouseModel = "GravaStar Mouse (MID " + mid + ")"
            root.mouseImage = "mouse0.png"
            root.mousePhoto = "photo0.png"
        }
        root.loadCustomPictures(mid)
    }

    // The percentage in the cache is already the one the manufacturer's software would show: the
    // daemon applies its battery smoothing (v2.5.1), so the widget displays it as it is.

    toolTipMainText: connected ? mouseModel : deviceText
    toolTipSubText: connected
        ? batteryText + " • " + (charging ? root.tr("charging") : root.tr("on battery")) +
          (dpiText !== "" ? " • DPI: " + dpiText : "")
        : root.tr("No battery reading")

    TextMetrics {
        id: valueText
        font.pixelSize: 12
        font.weight: Font.DemiBold
        text: root.batteryText
    }

    readonly property bool showBolt: connected && charging
    readonly property int iconSize: 18
    readonly property int rowSpacing: 3
    readonly property int sidePadding: 4
    readonly property int slotWidth: Math.ceil(
        sidePadding * 2 + iconSize + rowSpacing + valueText.advanceWidth +
        (showBolt ? rowSpacing + 10 : 0))
    readonly property int slotHeight: 28

    Layout.minimumWidth: slotWidth
    Layout.preferredWidth: slotWidth
    Layout.maximumWidth: slotWidth
    Layout.fillWidth: false
    implicitWidth: slotWidth
    implicitHeight: slotHeight

    // The compact view is the panel button. Plasma opens fullRepresentation
    // when expanded; the MouseArea explicitly toggles that state.
    compactRepresentation: Item {
        id: compactView
        implicitWidth: root.slotWidth
        implicitHeight: root.slotHeight

        Row {
            anchors.left: parent.left
            anchors.leftMargin: root.sidePadding
            anchors.verticalCenter: parent.verticalCenter
            spacing: root.rowSpacing

            Image {
                source: Qt.resolvedUrl("mouse.svg")
                width: root.iconSize
                height: root.iconSize
                sourceSize.width: root.iconSize * 2
                sourceSize.height: root.iconSize * 2
                fillMode: Image.PreserveAspectFit
                anchors.verticalCenter: parent.verticalCenter
                smooth: true
            }

            Text {
                text: root.batteryText
                color: Kirigami.Theme.textColor
                font.pixelSize: 12
                font.weight: Font.DemiBold
                anchors.verticalCenter: parent.verticalCenter
            }

            Text {
                visible: root.showBolt
                text: "⚡"
                color: Kirigami.Theme.textColor
                font.pixelSize: 12
                anchors.verticalCenter: parent.verticalCenter
            }
        }

        MouseArea {
            anchors.fill: parent
            hoverEnabled: true
            preventStealing: true
            cursorShape: Qt.PointingHandCursor
            property bool wasExpanded: false

            // Match Plasma 6's default compact-representation click handling:
            // remember the state on press, then set it on click. This avoids
            // toggling twice when the applet/panel also processes the click.
            onPressed: wasExpanded = root.expanded
            onClicked: root.expanded = !wasExpanded
        }
    }

    // Details popup (v2.5.2: drawn in the style of the settings window): mouse artwork on a dark
    // card on the left; model, state, battery and DPI on the right, the gear opens the settings.
    fullRepresentation: Item {
        id: detailsView
        Layout.minimumWidth: 440
        Layout.preferredWidth: 440
        Layout.maximumWidth: 440
        Layout.minimumHeight: 168
        Layout.preferredHeight: 168
        Layout.maximumHeight: 168
        implicitWidth: 440
        implicitHeight: 168

        GsFrame {
            anchors.fill: parent
            fillColor: Gs.bg0
            strokeColor: Gs.lineStrong
            cut: 14
            accentColor: Gs.accent
            accentLength: 44

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 14
                anchors.rightMargin: 14
                anchors.topMargin: 16
                anchors.bottomMargin: 14
                spacing: 14

                GsFrame {
                    Layout.preferredWidth: 112
                    Layout.minimumWidth: 112
                    Layout.fillHeight: true
                    fillColor: Gs.bg1
                    strokeColor: Gs.line
                    cut: 10

                    Image {
                        anchors.fill: parent
                        anchors.margins: 8
                        source: Qt.resolvedUrl(root.shownMouseImage)
                        fillMode: Image.PreserveAspectFit
                        smooth: true
                        mipmap: true
                        sourceSize.width: 240
                        sourceSize.height: 300
                        asynchronous: true      // a large picture of your own must not stall the popup
                        opacity: root.connected ? 1.0 : 0.45
                        onStatusChanged: if (status === Image.Error) root.dropCustomMouse()
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 7

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10

                        // Status orb, like the one in the settings window header.
                        Item {
                            Layout.preferredWidth: 24
                            Layout.preferredHeight: 24
                            Layout.alignment: Qt.AlignVCenter
                            Rectangle {
                                anchors.fill: parent
                                radius: 12
                                color: "transparent"
                                border.width: 1
                                border.color: root.connected ? Gs.positive : Gs.negative
                                opacity: 0.45
                            }
                            Rectangle {
                                anchors.centerIn: parent
                                width: 10
                                height: 10
                                radius: 5
                                color: root.connected ? Gs.positive : Gs.negative
                            }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 1
                            GsLabel {
                                text: root.mouseModel
                                font.pixelSize: 16
                                font.bold: true
                                font.capitalization: Font.AllUppercase
                                font.letterSpacing: 1.6
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                            GsLabel {
                                text: "MID " + root.currentMid + "  •  "
                                    + (root.connected ? root.tr("Connected") : root.tr("Not connected"))
                                color: Gs.muted
                                font.family: Gs.mono
                                font.pixelSize: 10
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                        }

                        // The gear: a narrow angular button that opens the settings app.
                        GsButton {
                            Layout.alignment: Qt.AlignVCenter
                            implicitWidth: 34
                            leftPadding: 0
                            rightPadding: 0
                            ToolTip.visible: hovered
                            ToolTip.text: root.tr("Mouse settings")
                            contentItem: Text {
                                text: "⚙"
                                font.pixelSize: 18
                                color: parent.hovered ? Gs.accent : Gs.text
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                            }
                            onClicked: root.openSettings()
                        }
                    }

                    // Thin rule, the first 40 px in yellow (as under the settings window's title).
                    Item {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 2
                        Rectangle {
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            height: 1
                            color: Gs.line
                        }
                        Rectangle {
                            width: 40
                            height: 2
                            color: Gs.accent
                        }
                    }

                    // The two readings: battery and DPI.
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 16

                        ColumnLayout {
                            spacing: 0
                            GsCaption { text: root.tr("Battery") }
                            Row {
                                spacing: 6
                                GsLabel {
                                    text: root.batteryText
                                    font.family: Gs.mono
                                    font.pixelSize: 28
                                    font.bold: true
                                    color: root.connected ? Gs.text : Gs.dim
                                }
                                Text {
                                    visible: root.showBolt
                                    text: "⚡"
                                    font.pixelSize: 18
                                    color: Gs.positive
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                            }
                        }

                        Rectangle {
                            Layout.preferredWidth: 1
                            Layout.fillHeight: true
                            color: Gs.line
                        }

                        ColumnLayout {
                            spacing: 0
                            GsCaption { text: "DPI" }
                            GsLabel {
                                text: root.dpiLabel
                                font.family: Gs.mono
                                font.pixelSize: root.dpiText === "" ? 16 : 28
                                font.bold: true
                                color: root.connected ? Gs.accent : Gs.dim
                            }
                        }

                        Item { Layout.fillWidth: true }
                    }

                    Item { Layout.fillHeight: true }

                    // Only a hint while there is nothing to read; a connected mouse needs no caption.
                    GsLabel {
                        visible: !root.connected
                        text: root.tr("Waiting for the receiver")
                        color: Gs.muted
                        font.family: Gs.mono
                        font.pixelSize: 10
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                }
            }
        }
    }

    // --- Zębatka: uruchamia osobną aplikację ustawień (v2.0.2) --------------------
    // Aplikacja `gravastar-settings` (Qt/QML) ma te same strony co okno poniżej.
    // Gdy nie jest zainstalowana albo od razu się wyłącza (np. brak PySide6),
    // zębatka pokazuje wbudowane okno i mówi, dlaczego. Druga instancja aplikacji
    // tylko przywołuje pierwszą i kończy się kodem 0.
    property bool settingsLaunching: false
    readonly property string launchSettingsCommand:
        'app="$HOME/.local/bin/gravastar-settings"; ' +
        '[ -x "$app" ] || { echo missing; exit 0; }; ' +
        'setsid "$app" >/dev/null 2>&1 & pid=$!; sleep 2; ' +
        'if kill -0 "$pid" 2>/dev/null; then echo started; ' +
        'else wait "$pid"; if [ $? -eq 0 ]; then echo started; else echo failed; fi; fi'

    function showBuiltInSettings(note) {
        root.launchNote = note
        settingsWindow.show()
        settingsWindow.raise()
        settingsWindow.requestActivate()
    }

    function openSettings() {
        if (root.settingsLaunching)
            return
        root.settingsLaunching = true
        launchSource.connectSource(root.launchSettingsCommand)
    }

    Plasma5Support.DataSource {
        id: launchSource
        engine: "executable"
        interval: 0
        onNewData: (sourceName, data) => {
            launchSource.disconnectSource(sourceName)
            root.settingsLaunching = false
            const answer = String(data["stdout"] || "").trim()
            if (answer === "started") {
                root.launchNote = ""
            } else if (answer === "missing") {
                root.showBuiltInSettings(root.tr("The settings app is not installed (run install.sh) — showing the built-in window."))
            } else {
                root.showBuiltInSettings(root.tr("The settings app did not start (check: gravastar-settings --check) — showing the built-in window."))
            }
        }
    }

    // Separate desktop settings window, opened by the gear button.
    // This is a real top-level Qt window, not another page inside the battery popup.
    Window {
        id: settingsWindow
        width: 900
        height: 700
        minimumWidth: 760
        minimumHeight: 540
        visible: false
        title: root.tr("GravaStar — Mouse settings")
        color: Gs.bg0
        flags: Qt.Window

        property int activePage: 0

        Rectangle {
            anchors.fill: parent
            color: Gs.bg0

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 20
                spacing: 14

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 14

                    // Status orb: a lit core inside a soft ring, green while the mouse answers.
                    Item {
                        Layout.preferredWidth: 30
                        Layout.preferredHeight: 30
                        Layout.alignment: Qt.AlignVCenter
                        Rectangle {
                            anchors.centerIn: parent
                            width: 30
                            height: 30
                            radius: 15
                            color: "transparent"
                            border.width: 1
                            border.color: root.connected ? Gs.positive : Gs.negative
                            opacity: 0.45
                        }
                        Rectangle {
                            anchors.centerIn: parent
                            width: 12
                            height: 12
                            radius: 6
                            color: root.connected ? Gs.positive : Gs.negative
                        }
                    }

                    ColumnLayout {
                        spacing: 2
                        GsLabel {
                            text: root.tr("Mouse settings")
                            font.pixelSize: 22
                            font.bold: true
                            font.capitalization: Font.AllUppercase
                            font.letterSpacing: 2.0
                        }
                        GsLabel {
                            text: root.mouseModel + "  •  CID 18 / MID " + root.currentMid
                                + "  •  " + (root.connected ? root.tr("Connected") : root.tr("Not connected"))
                            color: Gs.muted
                            font.family: Gs.mono
                            font.pixelSize: 11
                        }
                    }
                    Item { Layout.fillWidth: true }
                    GsDots {
                        Layout.alignment: Qt.AlignVCenter
                        columns: 16
                        rows: 3
                    }
                    // Interface language. The window is closed with the window frame.
                    Row {
                        Layout.alignment: Qt.AlignVCenter
                        spacing: 6
                        Repeater {
                            model: I18n.LANGUAGES
                            delegate: GsButton {
                                text: modelData.name
                                highlighted: root.language === modelData.code
                                onClicked: root.setLanguage(modelData.code)
                            }
                        }
                    }
                }

                // Hairline with a short yellow section at the start.
                Item {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 2
                    Rectangle {
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        height: 1
                        color: Gs.line
                    }
                    Rectangle {
                        width: 64
                        height: 2
                        color: Gs.accent
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 16

                    GsFrame {
                        Layout.preferredWidth: 205
                        Layout.minimumWidth: 205
                        Layout.fillHeight: true
                        cut: 14
                        fillColor: Gs.bg1
                        strokeColor: Gs.line
                        accentColor: Gs.accent

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 10
                            anchors.topMargin: 18
                            spacing: 4

                            Repeater {
                                model: [
                                    ["01", root.tr("DPI & sensor")],
                                    ["02", root.tr("Performance")],
                                    ["03", root.tr("Buttons")],
                                    ["04", root.tr("Lighting")],
                                    ["05", root.tr("Macros")],
                                    ["06", root.tr("Info")]
                                ]
                                delegate: GsNavButton {
                                    required property var modelData
                                    required property int index
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 42
                                    number: modelData[0]
                                    text: modelData[1]
                                    active: settingsWindow.activePage === index
                                    onClicked: settingsWindow.activePage = index
                                }
                            }
                            Item { Layout.fillHeight: true }
                            GsDots {
                                Layout.alignment: Qt.AlignHCenter
                                columns: 12
                                rows: 2
                                color: Gs.line
                            }
                            GsLabel {
                                Layout.fillWidth: true
                                text: "GravaStar Device Monitor\n" + root.tr("Version") + " 2.7.1"
                                color: Gs.muted
                                font.family: Gs.mono
                                font.pixelSize: 10
                                horizontalAlignment: Text.AlignHCenter
                            }
                        }
                    }

                    GsFrame {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        cut: 14
                        fillColor: Gs.bg1
                        strokeColor: Gs.line
                        cutTopLeft: false
                        cutTopRight: true
                        cutBottomRight: false
                        cutBottomLeft: true
                        accentColor: "transparent"

                        StackLayout {
                            anchors.fill: parent
                            anchors.margins: 18
                            currentIndex: settingsWindow.activePage

                            // PAGE 0 — DPI and sensor
                            ColumnLayout {
                                spacing: 14
                                GsTitle { text: root.tr("DPI & sensor") }
                                GsLabel {
                                    text: root.tr("Currently configured mouse sensitivity")
                                    color: Gs.muted
                                }
                                GsFrame {
                                    Layout.fillWidth: true
                                    implicitHeight: 96
                                    cut: 12
                                    fillColor: Gs.bg2
                                    strokeColor: Gs.line
                                    accentColor: Gs.accent
                                    RowLayout {
                                        anchors.fill: parent
                                        anchors.margins: 18
                                        ColumnLayout {
                                            spacing: 2
                                            GsCaption { text: root.tr("CURRENT DPI") }
                                            GsLabel {
                                                text: root.dpiText === "" ? "—" : root.dpiText + " DPI"
                                                color: Gs.accent
                                                font.family: Gs.mono
                                                font.pixelSize: 34
                                                font.bold: true
                                            }
                                        }
                                        Item { Layout.fillWidth: true }
                                        GsLabel {
                                            text: "● " + root.tr("Live reading")
                                            color: Gs.positive
                                            font.pixelSize: 11
                                            font.capitalization: Font.AllUppercase
                                            font.letterSpacing: 1.2
                                        }
                                    }
                                }
                                GsCaption { text: root.tr("DPI levels stored in the device profile") }
                                Flow {
                                    Layout.fillWidth: true
                                    spacing: 8
                                    Repeater {
                                        model: [800, 1200, 1600, 2400, 3200, 6400]
                                        delegate: GsButton {
                                            required property int modelData
                                            required property int index
                                            implicitWidth: 88
                                            implicitHeight: 40
                                            text: modelData.toString()
                                            enabled: root.connected && root.mouseSupported
                                            highlighted: root.dpiText === modelData.toString()
                                            onClicked: root.applyMouseSetting("dpi", index)
                                        }
                                    }
                                }
                                GsLabel {
                                    Layout.fillWidth: true
                                    wrapMode: Text.WordWrap
                                    text: root.tr("Click a DPI level to set it. The 800–6400 DPI levels come from the manufacturer's profile. After sending, the program reads the register again and confirms the result.")
                                    color: Gs.muted
                                }
                                GsLabel {
                                    Layout.fillWidth: true
                                    wrapMode: Text.WordWrap
                                    text: root.controlMessage
                                    color: root.controlMessage.startsWith("ERR") ? Gs.negative : Gs.muted
                                }
                                Item { Layout.fillHeight: true }
                            }

                            // PAGE 1 — performance: sensor and power options.
                            // They use the same optimistic queue as the lighting page.
                            GsPageScroll {
                                id: performanceScroll
                                ColumnLayout {
                                    width: performanceScroll.availableWidth
                                    spacing: 10

                                    GsTitle { text: root.tr("Performance & sensor") }
                                    GsLabel {
                                        Layout.fillWidth: true
                                        wrapMode: Text.WordWrap
                                        text: root.tr("Sensor and power-saving settings from the GravaStar software. Saving works for all supported mice (M1, M2, X PRO, X, X AIR); a change is visible immediately and confirmed by reading it back from the mouse.")
                                        color: Gs.muted
                                    }
                                    GridLayout {
                                        Layout.fillWidth: true
                                        columns: 2
                                        columnSpacing: 16
                                        rowSpacing: 10

                                        GsCaption { text: root.tr("Report rate"); tip: root.tipReportRate; Layout.alignment: Qt.AlignTop; Layout.topMargin: 12 }
                                        LightOptionSelector {
                                            tip: root.tipReportRate
                                            Layout.fillWidth: true
                                            model: ["125 Hz", "250 Hz", "500 Hz", "1000 Hz", "2000 Hz", "4000 Hz"]
                                            currentIndex: root.reportRateRaws.indexOf(root.reportRateRaw)
                                            enabled: root.lightControlsEnabled && root.reportRateRaw >= 0
                                            onActivated: (index) => root.applyMouseSetting("report_rate", root.reportRateHz[index])
                                        }

                                        GsCaption { text: root.tr("Lift-off Distance (LOD)"); tip: root.tipLod; Layout.alignment: Qt.AlignTop; Layout.topMargin: 12 }
                                        LightOptionSelector {
                                            tip: root.tipLod
                                            Layout.fillWidth: true
                                            model: root.lodLabels
                                            currentIndex: root.lodRaws.indexOf(root.lodValue)
                                            enabled: root.lightControlsEnabled && root.lodValue >= 0
                                            onActivated: (index) => root.applyMouseSetting("lod", root.lodRaws[index])
                                        }

                                        GsCaption { text: root.tr("Sensor mode"); tip: root.tipSensorMode; Layout.alignment: Qt.AlignTop; Layout.topMargin: 12 }
                                        LightOptionSelector {
                                            tip: root.tipSensorMode
                                            Layout.fillWidth: true
                                            model: [root.tr("LP — low power"), root.tr("HP — high performance")]
                                            currentIndex: root.sensorModeValue
                                            enabled: root.lightControlsEnabled && root.sensorModeValue >= 0
                                            onActivated: (index) => root.applyMouseSetting("sensor_mode", index)
                                        }

                                        GsCaption { text: root.tr("Peak Performance"); tip: root.tipPeak }
                                        LightToggle {
                                            label: root.tr("Peak Performance")
                                            tip: root.tipPeak
                                            checked: root.sleepSwitchValue === 1
                                            enabled: root.lightControlsEnabled && root.sleepSwitchValue >= 0
                                            onToggled: root.applyMouseSetting("sleep_switch", root.sleepSwitchValue === 1 ? 0 : 1)
                                        }

                                        GsCaption { text: root.tr("Peak Performance time"); tip: root.tipPeakTime; Layout.alignment: Qt.AlignTop; Layout.topMargin: 12 }
                                        LightOptionSelector {
                                            tip: root.tipPeakTime
                                            Layout.fillWidth: true
                                            model: root.sleepTimeLabels
                                            currentIndex: root.sleepTimeValues.indexOf(root.sleepTimeValue)
                                            enabled: root.lightControlsEnabled && root.sleepTimeValue >= 0
                                            onActivated: (index) => root.applyMouseSetting("sleep_time", root.sleepTimeValues[index])
                                        }

                                        GsCaption { text: root.tr("Motion Sync"); tip: root.tipMotionSync }
                                        LightToggle {
                                            label: root.tr("Motion Sync")
                                            tip: root.tipMotionSync
                                            checked: root.motionSyncValue === 1
                                            enabled: root.lightControlsEnabled && root.motionSyncValue >= 0
                                            onToggled: root.applyMouseSetting("motion_sync", root.motionSyncValue === 1 ? 0 : 1)
                                        }

                                        GsCaption { text: root.tr("Straight Line Correction"); tip: root.tipAngle }
                                        LightToggle {
                                            label: root.tr("Straight Line Correction")
                                            tip: root.tipAngle
                                            checked: root.angleSnappingValue === 1
                                            enabled: root.lightControlsEnabled && root.angleSnappingValue >= 0
                                            onToggled: root.applyMouseSetting("angle_snapping", root.angleSnappingValue === 1 ? 0 : 1)
                                        }

                                        GsCaption { text: root.tr("Ripple Control"); tip: root.tipRipple }
                                        LightToggle {
                                            label: root.tr("Ripple Control")
                                            tip: root.tipRipple
                                            checked: root.rippleValue === 1
                                            enabled: root.lightControlsEnabled && root.rippleValue >= 0
                                            onToggled: root.applyMouseSetting("ripple", root.rippleValue === 1 ? 0 : 1)
                                        }

                                        GsCaption { text: root.tr("Debounce Time"); tip: root.tipDebounce; Layout.alignment: Qt.AlignTop; Layout.topMargin: 12 }
                                        LightOptionSelector {
                                            tip: root.tipDebounce
                                            Layout.fillWidth: true
                                            model: ["0", "1", "2", "3", "4", "5", "6", "7", "8"]
                                            currentIndex: root.debounceValue >= 0 && root.debounceValue <= 8 ? root.debounceValue : -1
                                            enabled: root.lightControlsEnabled && root.debounceValue >= 0
                                            onActivated: (index) => root.applyMouseSetting("debounce", index)
                                        }
                                    }
                                    GsLabel {
                                        Layout.fillWidth: true
                                        wrapMode: Text.WordWrap
                                        text: root.lightStatusText
                                        color: (!root.lightBusy && root.controlMessage.startsWith("ERR")) ? Gs.negative : Gs.muted
                                    }
                                    GsLabel {
                                        Layout.fillWidth: true
                                        wrapMode: Text.WordWrap
                                        font.pixelSize: 10
                                        color: Gs.muted
                                        text: root.tr("The Debounce values are the same as in the manufacturer's software (it does not give them in milliseconds). The “corded” mode of the original software is set automatically when the cable is used and has no switch here. If the mouse does not confirm the write, the value returns to the last confirmed one.")
                                    }
                                }
                            }

                            // PAGE 2 — buttons
                            ButtonsPage {
                                host: root
                            }

                            // PAGE 3 — lighting: controls mirror the vendor LampLight page.
                            GsPageScroll {
                                id: lightingScroll
                                ColumnLayout {
                                    width: lightingScroll.availableWidth
                                    spacing: 12

                                    GsTitle { text: root.tr("Lighting") }
                                    GsLabel {
                                        Layout.fillWidth: true
                                        text: root.tr("Settings reproduced from the GravaStar software. Saving is enabled for all supported mice; every change is checked by reading it back from the receiver.")
                                        color: Gs.muted
                                        wrapMode: Text.WordWrap
                                    }

                                    GsCaption { text: root.tr("Effect mode") }
                                    LightOptionSelector {
                                        id: lightModeSelector
                                        Layout.fillWidth: true
                                        model: ["OFF", root.tr("Rainbow Moving"), root.tr("Single Color Breathing"), root.tr("Rainbow Fixed"), root.tr("Neon"), root.tr("Rainbow Flicker"), root.tr("Colorful Fixed")]
                                        currentIndex: root.lightMode
                                        enabled: root.lightControlsEnabled
                                        // Fully custom list: no ComboBox popup delegate or second
                                        // style-provided current/highlight row can be painted.
                                        onActivated: (index) => root.applyMouseSetting("light_mode", index)
                                    }

                                    GsCaption { text: root.tr("Lighting colour") }
                                    Flow {
                                        Layout.fillWidth: true
                                        spacing: 6
                                        Repeater {
                                            model: root.lightPresets
                                            delegate: GsButton {
                                                required property var modelData
                                                implicitWidth: 34
                                                implicitHeight: 30
                                                enabled: root.lightControlsEnabled
                                                text: modelData[0]
                                                ToolTip.visible: hovered
                                                ToolTip.text: root.tr("Colour {letter} • {hex}", { letter: modelData[0], hex: modelData[1] })
                                                contentItem: GsLabel {
                                                    text: modelData[0]
                                                    color: (modelData[0] === "K" || modelData[0] === "E") ? "#202020" : "#ffffff"
                                                    font.bold: true
                                                    horizontalAlignment: Text.AlignHCenter
                                                    verticalAlignment: Text.AlignVCenter
                                                }
                                                background: GsFrame {
                                                    cut: 6
                                                    fillColor: modelData[1]
                                                    strokeWidth: (root.lightRed === modelData[2] && root.lightGreen === modelData[3] && root.lightBlue === modelData[4]) ? 3 : 1
                                                    strokeColor: (root.lightRed === modelData[2] && root.lightGreen === modelData[3] && root.lightBlue === modelData[4]) ? Gs.text : Gs.lineStrong
                                                }
                                                onClicked: root.applyLightRgb(modelData[2], modelData[3], modelData[4])
                                            }
                                        }
                                    }

                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 8
                                        GsFrame {
                                            Layout.preferredWidth: 42
                                            Layout.preferredHeight: 42
                                            cut: 9
                                            fillColor: Qt.rgba(root.lightRed / 255, root.lightGreen / 255, root.lightBlue / 255, 1)
                                            strokeColor: Gs.lineStrong
                                        }
                                        GsCaption { text: root.tr("Custom RGB colour") }
                                        Item { Layout.fillWidth: true }
                                    }
                                    GridLayout {
                                        Layout.fillWidth: true
                                        columns: 3
                                        columnSpacing: 8
                                        rowSpacing: 4
                                        GsCaption { text: "R"; horizontalAlignment: Text.AlignHCenter; Layout.fillWidth: true }
                                        GsCaption { text: "G"; horizontalAlignment: Text.AlignHCenter; Layout.fillWidth: true }
                                        GsCaption { text: "B"; horizontalAlignment: Text.AlignHCenter; Layout.fillWidth: true }
                                        GsSpinBox {
                                            id: lightRedSpin
                                            Layout.fillWidth: true
                                            from: 0; to: 255; editable: true
                                            value: root.lightRed
                                            enabled: root.lightControlsEnabled
                                            onValueModified: root.applyLightRgb(value, lightGreenSpin.value, lightBlueSpin.value)
                                        }
                                        GsSpinBox {
                                            id: lightGreenSpin
                                            Layout.fillWidth: true
                                            from: 0; to: 255; editable: true
                                            value: root.lightGreen
                                            enabled: root.lightControlsEnabled
                                            onValueModified: root.applyLightRgb(lightRedSpin.value, value, lightBlueSpin.value)
                                        }
                                        GsSpinBox {
                                            id: lightBlueSpin
                                            Layout.fillWidth: true
                                            from: 0; to: 255; editable: true
                                            value: root.lightBlue
                                            enabled: root.lightControlsEnabled
                                            onValueModified: root.applyLightRgb(lightRedSpin.value, lightGreenSpin.value, value)
                                        }
                                    }
                                    Binding { target: lightRedSpin; property: "value"; value: root.lightRed }
                                    Binding { target: lightGreenSpin; property: "value"; value: root.lightGreen }
                                    Binding { target: lightBlueSpin; property: "value"; value: root.lightBlue }

                                    RowLayout {
                                        Layout.fillWidth: true
                                        GsCaption { text: root.tr("Brightness") }
                                        Item { Layout.fillWidth: true }
                                        GsLabel { text: root.lightBrightness + "/10"; color: Gs.accent; font.family: Gs.mono; font.bold: true }
                                    }
                                    GsSlider {
                                        id: lightBrightnessSlider
                                        Layout.fillWidth: true
                                        from: 1; to: 10; stepSize: 1
                                        enabled: root.lightControlsEnabled
                                        onMoved: {
                                            root.lightBrightness = Math.round(value)
                                            if (!pressed) root.applyMouseSetting("light_brightness", Math.round(value))
                                        }
                                        onPressedChanged: if (!pressed && enabled) root.applyMouseSetting("light_brightness", Math.round(value))
                                    }
                                    Binding {
                                        target: lightBrightnessSlider
                                        property: "value"
                                        value: root.lightBrightness
                                        when: !lightBrightnessSlider.pressed
                                    }

                                    RowLayout {
                                        Layout.fillWidth: true
                                        GsCaption { text: root.tr("Animation speed") }
                                        Item { Layout.fillWidth: true }
                                        GsLabel { text: root.lightSpeed + "/10"; color: Gs.accent; font.family: Gs.mono; font.bold: true }
                                    }
                                    GsSlider {
                                        id: lightSpeedSlider
                                        Layout.fillWidth: true
                                        from: 1; to: 10; stepSize: 1
                                        enabled: root.lightControlsEnabled
                                        onMoved: {
                                            root.lightSpeed = Math.round(value)
                                            if (!pressed) root.applyMouseSetting("light_speed", Math.round(value))
                                        }
                                        onPressedChanged: if (!pressed && enabled) root.applyMouseSetting("light_speed", Math.round(value))
                                    }
                                    Binding {
                                        target: lightSpeedSlider
                                        property: "value"
                                        value: root.lightSpeed
                                        when: !lightSpeedSlider.pressed
                                    }

                                    GridLayout {
                                        Layout.fillWidth: true
                                        columns: 2
                                        columnSpacing: 14
                                        rowSpacing: 8
                                        GsLabel { text: root.tr("Lights off when moving"); wrapMode: Text.WordWrap }
                                        LightToggle {
                                            Layout.preferredWidth: 58
                                            Layout.preferredHeight: 32
                                            checked: root.lightMoveOffLed === 1
                                            enabled: root.lightControlsEnabled
                                            Accessible.name: root.tr("Lights off when moving")
                                            onToggled: root.applyMouseSetting(
                                                "light_move_off_led",
                                                root.lightMoveOffLed === 1 ? 0 : 1)
                                        }
                                        GsLabel { text: root.tr("Turn off when idle"); wrapMode: Text.WordWrap }
                                        LightOptionSelector {
                                            id: lightOffTimeSelector
                                            Layout.fillWidth: true
                                            model: [root.tr("10 seconds"), root.tr("30 seconds"), root.tr("1 minute"), root.tr("5 minutes"), root.tr("10 minutes"), root.tr("15 minutes"), root.tr("20 minutes"), root.tr("25 minutes"), root.tr("30 minutes"), root.tr("35 minutes"), root.tr("40 minutes")]
                                            currentIndex: root.lightTimeoutValues.indexOf(root.lightOffTime)
                                            enabled: root.lightControlsEnabled
                                            onActivated: (index) => root.applyMouseSetting("light_off_time", root.lightTimeoutValues[index])
                                        }
                                    }

                                    GsLabel {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 34
                                        wrapMode: Text.WordWrap
                                        maximumLineCount: 2
                                        elide: Text.ElideRight
                                        verticalAlignment: Text.AlignTop
                                        text: root.lightStatusText
                                        color: (!root.lightBusy && root.controlMessage.startsWith("ERR")) ? Gs.negative : Gs.muted
                                    }
                                    GsLabel {
                                        Layout.fillWidth: true
                                        wrapMode: Text.WordWrap
                                        font.pixelSize: 10
                                        text: root.tr("Changes are visible immediately and saved in the background. If the mouse does not confirm the write, the value returns to the last confirmed one.")
                                        color: Gs.muted
                                    }
                                }
                            }

                            // PAGE 4 — macros
                            MacrosPage {
                                host: root
                            }

                            // PAGE 5 — info
                            ColumnLayout {
                                spacing: 10
                                GsTitle { text: root.tr("Device information") }
                                GsFrame {
                                    Layout.fillWidth: true
                                    implicitHeight: infoGrid.implicitHeight + 36
                                    cut: 12
                                    fillColor: Gs.bg2
                                    strokeColor: Gs.line
                                    accentColor: Gs.accent
                                    GridLayout {
                                        id: infoGrid
                                        anchors.left: parent.left
                                        anchors.right: parent.right
                                        anchors.top: parent.top
                                        anchors.margins: 18
                                        columns: 2
                                        columnSpacing: 28
                                        rowSpacing: 12
                                        GsCaption { text: root.tr("Model") }
                                        GsLabel { text: root.mouseModel; font.family: Gs.mono; font.bold: true }
                                        GsCaption { text: root.tr("Battery") }
                                        GsLabel {
                                            text: root.batteryText + (root.charging ? "  •  " + root.tr("charging") : "")
                                            color: root.charging ? Gs.positive : Gs.text
                                            font.family: Gs.mono
                                            font.bold: true
                                        }
                                        GsCaption { text: "CID" }
                                        GsLabel { text: "18"; font.family: Gs.mono }
                                        GsCaption { text: "MID" }
                                        GsLabel { text: root.currentMid; font.family: Gs.mono }
                                        GsCaption { text: "DPI" }
                                        GsLabel { text: root.dpiLabel; font.family: Gs.mono }
                                        GsCaption { text: root.tr("Connection") }
                                        GsLabel {
                                            text: root.connected ? root.tr("Connected") : root.tr("Not connected")
                                            color: root.connected ? Gs.positive : Gs.negative
                                            font.family: Gs.mono
                                        }
                                    }
                                }
                                Item { Layout.fillHeight: true }
                            }
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    GsLabel {
                        Layout.fillWidth: true
                        text: root.launchNote.length > 0
                            ? root.launchNote
                            : root.tr("DPI, sensor, buttons, macros and lighting: writes are verified by a read-back.")
                        color: root.launchNote.length > 0 ? Gs.negative : Gs.muted
                        font.pixelSize: 11
                        wrapMode: Text.WordWrap
                    }
                }
            }
        }
    }

    Plasma5Support.DataSource {
        id: batterySource
        engine: "executable"
        // The user service owns the HID connection. It reads DPI right after an
        // unsolicited 08 0A report and refreshes the battery by itself. Plasma only
        // reads the local cache file here, not USB.
        // v2.5.2: the file is printed with `cat` (a few ms) instead of starting the Python
        // client, and every read is a one-shot command (interval 0) started by the `cachePoll`
        // timer below, so the popup does not depend on how fast the `executable` engine may
        // repeat a command by itself. The popup follows the mouse within ~0.3 s (v2.7.1; it was 0.12 s polls before).
        // Each read gets its own command text (a trailing shell comment with a counter): a
        // source name that is still known to the engine would hand back its old output.
        interval: 0
        readonly property string cacheCommand: "cat \"$HOME/.cache/gravastar-battery/state.txt\" 2>/dev/null || echo \"ERR no-cache\""
        property string pending: ""          // the read in flight
        property double startedAt: 0
        property int serial: 0

        function poll() {
            const now = Date.now()
            if (batterySource.pending !== "") {
                if (now - batterySource.startedAt < 2000)
                    return                   // the previous read is still running
                batterySource.disconnectSource(batterySource.pending)   // its answer got lost
            }
            batterySource.serial = batterySource.serial + 1
            batterySource.pending = batterySource.cacheCommand + " # " + batterySource.serial
            batterySource.startedAt = now
            batterySource.connectSource(batterySource.pending)
        }

        function finished(sourceName) {
            batterySource.disconnectSource(sourceName)
            if (sourceName === batterySource.pending)
                batterySource.pending = ""
        }

        onNewData: (sourceName, data) => {
            // One-shot: release the source (the next poll starts a new read).
            batterySource.finished(sourceName)
            const output = (data["stdout"] || "").trim()
            const fields = output.split(/\s+/)
            if (fields.length >= 5 && fields[0] !== "ERR") {
                const pct = Number(fields[0])
                const charge = fields[1] === "1"
                const mid = String(fields[3]).toUpperCase()
                const pid = String(fields[4]).toUpperCase()
                const deviceKey = pid + ":" + mid

                // DPI is updated independently of battery availability. A
                // sleeping mouse can omit battery telemetry while still
                // answering the active-DPI query.
                if (fields.length >= 6 && fields[5] !== "-") {
                    const dpiValue = Number(fields[5])
                    if (Number.isInteger(dpiValue) && dpiValue >= 100 && dpiValue <= 100000) {
                        root.dpiText = String(dpiValue)
                    }
                }
                if (fields.length >= 11 && root.lightCacheAcceptable()) {
                    const rate = Number(fields[7])
                    const motion = Number(fields[8])
                    const straight = Number(fields[9])
                    const ripple = Number(fields[10])
                    root.reportRateRaw = Number.isInteger(rate) ? rate : -1
                    root.motionSyncValue = motion === 0 || motion === 1 ? motion : -1
                    root.angleSnappingValue = straight === 0 || straight === 1 ? straight : -1
                    root.rippleValue = ripple === 0 || ripple === 1 ? ripple : -1
                }
                if (fields.length >= 20 && root.lightCacheAcceptable()) {
                    const parsedLight = fields.slice(11, 20).map(value => value === "-" ? NaN : Number(value))
                    const [mode, red, green, blue, speed, brightness, lightEnabled, moveOff, offTime] = parsedLight
                    if (Number.isInteger(mode) && mode >= 0 && mode <= 6) root.lightMode = mode
                    if (Number.isInteger(red) && red >= 0 && red <= 255) root.lightRed = red
                    if (Number.isInteger(green) && green >= 0 && green <= 255) root.lightGreen = green
                    if (Number.isInteger(blue) && blue >= 0 && blue <= 255) root.lightBlue = blue
                    if (Number.isInteger(speed) && speed >= 0 && speed <= 9) root.lightSpeed = speed + 1
                    if (Number.isInteger(brightness) && brightness >= 0 && brightness <= 9) root.lightBrightness = brightness + 1
                    if (Number.isInteger(lightEnabled) && (lightEnabled === 0 || lightEnabled === 1)) root.lightEnabledValue = lightEnabled
                    if (Number.isInteger(moveOff) && (moveOff === 0 || moveOff === 1)) root.lightMoveOffLed = moveOff
                    if (Number.isInteger(offTime) && root.lightTimeoutValues.indexOf(offTime) >= 0) root.lightOffTime = offTime
                }
                if (fields.length >= 25 && root.lightCacheAcceptable()) {
                    const parsedPerformance = fields.slice(20, 25).map(value => value === "-" ? NaN : Number(value))
                    const [lod, debounce, sensorMode, sleepSwitch, sleepTime] = parsedPerformance
                    root.lodValue = (Number.isInteger(lod) && lod >= 1 && lod <= 3) ? lod : -1
                    root.debounceValue = (Number.isInteger(debounce) && debounce >= 0 && debounce <= 255) ? debounce : -1
                    root.sensorModeValue = (sensorMode === 0 || sensorMode === 1) ? sensorMode : -1
                    root.sleepSwitchValue = (sleepSwitch === 0 || sleepSwitch === 1) ? sleepSwitch : -1
                    root.sleepTimeValue = (Number.isInteger(sleepTime) && root.sleepTimeValues.indexOf(sleepTime) >= 0) ? sleepTime : -1
                }
                if (fields.length >= 20 && root.lightCacheAcceptable()) {
                    root.snapshotLightConfirmed()
                }

                if (fields[0] === "NA") {
                    root.setMouseProfile(mid)
                    root.deviceText = "GravaStar Mouse (MID " + mid + ")"
                    root.connected = true
                    if (root.statusText.indexOf("Charging") === -1) {
                        root.statusText = "Connected • updating DPI"
                    }
                } else if (Number.isFinite(pct) && pct >= 0 && pct <= 100) {
                    root.currentDeviceKey = deviceKey
                    root.setMouseProfile(mid)
                    root.deviceText = "GravaStar Mouse (MID " + mid + ")"
                    root.batteryText = pct + "%"
                    root.charging = charge
                    root.statusText = charge ? "Charging" : "Connected"
                    root.connected = true
                }
            } else {
                // The receiver may be silent while the mouse sleeps. Retain
                // the last valid battery and charging state until new data.
                if (root.connected) {
                    root.statusText = "No new reading — showing the last state"
                } else {
                    root.statusText = "Waiting for the GravaStar mouse"
                }
            }
        }
    }

    Plasma5Support.DataSource {
        id: commandSource
        engine: "executable"
        interval: 0
        onNewData: (sourceName, data) => {
            // Najpierw odłącz źródło: kolejne polecenie może mieć identyczną treść
            // i nie wolno go wtedy odłączyć razem ze starym.
            commandSource.disconnectSource(sourceName)
            const stdoutText = (data["stdout"] || "").trim()
            const stderrText = (data["stderr"] || "").trim()
            root.controlMessage = stdoutText || stderrText || root.tr("ERR No response from the settings process.")
            if (root.lightCommandPending && sourceName === root.lightPendingSource) {
                const outputLines = stdoutText.split(/\r?\n/)
                const hasError = stderrText.length > 0 || outputLines.some(line => line.startsWith("ERR"))
                const hasSuccess = outputLines.some(line => line.startsWith("OK"))
                if (hasError || !hasSuccess) {
                    // Błąd: cofnij tylko to jedno ustawienie do ostatniej potwierdzonej wartości.
                    root.finishLightCommandWithError()
                } else {
                    // OK oznacza, że odczyt zwrotny zgadza się z zapisem; wartość
                    // jest już widoczna, więc tylko zapamiętujemy ją jako potwierdzoną.
                    root.finishLightCommandWithSuccess()
                }
            }
        }
    }

    Plasma5Support.DataSource {
        id: deviceSource
        engine: "executable"
        interval: 0
        onNewData: (sourceName, data) => {
            deviceSource.disconnectSource(sourceName)
            root.finishDeviceCommand(String(data["stdout"] || ""), String(data["stderr"] || ""))
        }
    }

    // Straż: gdyby proces nie zwrócił wyniku, kolejka poleceń nie może utknąć.
    Timer {
        id: deviceWatchdog
        interval: 90000
        onTriggered: {
            if (root.deviceRunning && root.deviceCurrent) {
                deviceSource.disconnectSource(root.deviceCurrent.source)
                root.finishDeviceCommand("", root.tr("Timed out waiting for the daemon's reply."))
            }
        }
    }

    Plasma5Support.DataSource {
        id: languageSource
        engine: "executable"
        interval: 0
        property int serial: 0
        property string pending: ""          // the question in flight
        property double startedAt: 0

        function ask() {
            const now = Date.now()
            if (languageSource.pending !== "") {
                if (now - languageSource.startedAt < 5000)
                    return                   // the previous question is still being answered
                languageSource.disconnectSource(languageSource.pending)   // its answer got lost
            }
            languageSource.serial = languageSource.serial + 1
            languageSource.pending = "/usr/local/bin/gravastar-battery --language # " + languageSource.serial
            languageSource.startedAt = now
            languageSource.connectSource(languageSource.pending)
        }

        onNewData: (sourceName, data) => {
            languageSource.disconnectSource(sourceName)
            if (sourceName === languageSource.pending)
                languageSource.pending = ""
            root.applyLanguage(String(data["stdout"] || ""))
        }
    }

    // ---- cache poll (widget only: the settings app reads the file itself) ----
    // v2.7.1: every read is a process that plasmashell starts on its own thread (the same one that
    // draws the panel and the volume OSD), so the fewer the better. While only the panel icon is
    // shown the battery is read every 5 s; while the popup (or the built-in settings window) is
    // open every 0.3 s, so a DPI change still shows at once. The popup's opening and the gear
    // trigger an immediate read, and the fast rate pauses while the settings app is starting
    // (starting it is the heaviest thing that happens here).
    readonly property bool watched: (root.expanded && !root.settingsLaunching) || settingsWindow.visible

    Timer {
        id: cachePoll
        interval: root.watched ? 300 : 5000
        repeat: true
        running: true
        triggeredOnStart: true
        onTriggered: batterySource.poll()
    }

    onExpandedChanged: {
        if (root.expanded) {
            batterySource.poll()
            root.refreshLanguage()
        }
    }

    // The language lives in ~/.config/gravastar-battery/ui.json (the daemon reads it too). Before
    // v2.7.1 the whole Python daemon was started every 3 s to read it. Now it is asked once at the
    // start, whenever the popup opens, and then only rarely (a change made in the settings app is
    // picked up by the next opening of the popup at the latest).
    function refreshLanguage() {
        languageSource.ask()
    }

    Timer {
        id: languageRefresh
        interval: root.expanded ? 10000 : 60000
        repeat: true
        running: true
        triggeredOnStart: true
        onTriggered: root.refreshLanguage()
    }
    // ---- end cache poll ----

}
