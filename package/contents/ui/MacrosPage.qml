import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "GsTheme.js" as Gs
import "Logic.js" as Logic

/*
 * Edytor makr: skrypt tekstowy -> pamięć myszy (tylko dla przycisku docelowego).
 * Makro mieści do 70 zdarzeń; naciśnięcie i puszczenie klawisza to dwa zdarzenia.
 */
GsPageScroll {
    id: page

    property var host: null
    property int slot: 3
    property string macroName: page.tr("My macro")
    property int macroRepeat: 1
    property string loadedScript: ""      // the text last put into the editor from the mouse or the library
    property bool checkOk: false
    property string checkText: page.tr("Enter the macro script.")
    readonly property bool canWrite: host !== null && host.lightControlsEnabled && !host.macroBusy
    readonly property var plainLabels: ["Left", "Right", "Middle", "Back", "Forward", "DPI"]
    // The buttons that hold a macro right now (from the last read of the mouse).
    readonly property var storedMacros: {
        const list = []
        const infos = host !== null ? host.buttonsInfo : []
        for (let i = 0; i < infos.length; ++i)
            if (infos[i].macro)
                list.push(infos[i])
        return list
    }

    // Text of the page follows the host's language (reading host.language re-evaluates bindings).
    function tr(message, fields) {
        return host ? host.tr(message, fields) : message
    }

    onVisibleChanged: {
        if (visible && host) {
            host.refreshButtons(false, function () { page.offerStored(page.slot) })
            host.refreshMacroLibrary()
        }
    }

    function scheduleCheck() {
        checkTimer.restart()
    }

    function runCheck() {
        const text = scriptArea.text
        if (text.trim().length === 0) {
            checkOk = false
            checkText = page.tr("Enter the macro script.")
            return
        }
        host.runDeviceCommand("--macro-check " + Logic.utf8Hex(text), function (out, err) {
            const reply = host.parseReply(out, err)
            page.checkOk = reply.ok
            page.checkText = reply.ok ? page.tr("Script OK: ") + reply.text.substring(2).trim()
                                      : reply.text.replace(/^ERR\s*/, "")
        })
    }

    function fillFrom(info) {
        page.macroName = info.macro.name
        scriptArea.text = info.macro.script
        page.loadedScript = scriptArea.text
        page.macroRepeat = Math.max(1, info.p2)
        host.macroMessage = page.tr("Macro loaded from the mouse (button “{label}”).", { label: info.label })
    }

    function loadFromMouse() {
        host.refreshButtons(true, function () {
            const info = host.buttonsInfo.length > page.slot ? host.buttonsInfo[page.slot] : null
            if (info && info.macro)
                page.fillFrom(info)
            else
                host.macroMessage = page.tr("ERR This button has no stored macro.")
        })
    }

    // Choosing a button that already holds a macro shows that macro in the editor, unless the
    // editor holds text the person has typed (that is never overwritten without asking).
    function offerStored(slot) {
        const info = host !== null && host.buttonsInfo.length > slot ? host.buttonsInfo[slot] : null
        if (!info || !info.macro)
            return
        const untouched = scriptArea.text.trim().length === 0 || scriptArea.text === page.loadedScript
        if (untouched)
            page.fillFrom(info)
        else
            host.macroMessage = page.tr("This button holds a macro, but the editor has changes, so it was not loaded. Use “Load” in the list of macros stored in the mouse.")
    }

    function selectSlot(selected) {
        page.slot = selected
        page.offerStored(selected)
    }

    function loadStored(info) {
        page.slot = info.slot
        page.fillFrom(info)
    }

    // Takes the macro off a button by giving the button its factory function back.
    function removeStored(info) {
        host.macroBusy = true
        host.macroMessage = page.tr("Removing the macro and restoring the factory function of the button…")
        host.runDeviceCommand("--set button_" + info.slot + " " + Logic.factorySpec(info.slot), function (out, err) {
            const reply = host.parseReply(out, err)
            host.macroBusy = false
            host.macroMessage = reply.text
            host.refreshButtons(true)
        })
    }

    function saveToMouse() {
        host.macroBusy = true
        host.macroMessage = page.tr("Saving the macro in the mouse and verifying it by reading it back…")
        const argument = Logic.macroPayloadHex(page.macroName, scriptArea.text, page.macroRepeat)
        host.runDeviceCommand("--set macro_" + page.slot + " " + argument, function (out, err) {
            const reply = host.parseReply(out, err)
            host.macroBusy = false
            host.macroMessage = reply.text
            host.refreshButtons(true)
        })
    }

    function saveToLibrary() {
        const name = page.macroName.trim()
        if (name.length === 0) {
            host.macroMessage = page.tr("ERR Enter a macro name.")
            return
        }
        host.runDeviceCommand("--macro-lib-save " + Logic.utf8Hex(name) + " "
                              + Logic.utf8Hex(scriptArea.text) + " " + page.macroRepeat,
                              function (out, err) {
            host.macroMessage = host.parseReply(out, err).text
            host.refreshMacroLibrary()
        })
    }

    function deleteFromLibrary(name) {
        host.runDeviceCommand("--macro-lib-delete " + Logic.utf8Hex(name), function (out, err) {
            host.macroMessage = host.parseReply(out, err).text
            host.refreshMacroLibrary()
        })
    }

    Timer {
        id: checkTimer
        interval: 600
        onTriggered: page.runCheck()
    }

    ColumnLayout {
        width: page.availableWidth
        spacing: 10

        GsTitle { text: page.tr("Macros") }
        GsLabel {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: page.tr("Write the macro as a script, choose a button and save it in the mouse. The macro is assigned to the selected button. Every write is verified by reading it back from the mouse memory.")
            color: Gs.muted
        }

        GsCaption { text: page.tr("Stored in the mouse") }
        GsLabel {
            visible: page.storedMacros.length === 0
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            color: Gs.muted
            text: page.host !== null && page.host.buttonsInfo.length === 0
                ? page.tr("The buttons have not been read from the mouse yet.")
                : page.tr("No macros are stored in the mouse.")
        }
        Repeater {
            model: page.storedMacros
            delegate: RowLayout {
                id: storedRow
                required property var modelData
                Layout.fillWidth: true
                spacing: 8
                SlotTag {
                    Layout.preferredWidth: 26
                    Layout.preferredHeight: 26
                    number: storedRow.modelData.slot + 1
                    hot: storedRow.modelData.slot === page.slot
                }
                GsLabel {
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    text: storedRow.modelData.label + " — " + page.tr("Macro “{name}” (×{repeat}, {events} events)", {
                        name: storedRow.modelData.macro.name,
                        repeat: Math.max(1, storedRow.modelData.p2),
                        events: storedRow.modelData.macro.events })
                }
                GsButton {
                    text: page.tr("Load")
                    onClicked: page.loadStored(storedRow.modelData)
                }
                GsButton {
                    text: page.tr("Remove from the button")
                    enabled: page.canWrite
                    onClicked: page.removeStored(storedRow.modelData)
                }
            }
        }

        GsCaption { text: page.tr("Target button") }
        LightOptionSelector {
            Layout.fillWidth: true
            model: page.host !== null && page.host.buttonsInfo.length === 6
                ? page.host.buttonsInfo.map(function (info) { return info.label + " — " + info.text })
                : page.plainLabels.map(function (name) { return page.tr(name) })
            currentIndex: page.slot
            enabled: page.canWrite
            onActivated: (selected) => page.selectSlot(selected)
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            GsLabel { text: page.tr("Name") }
            GsTextField {
                id: nameField
                Layout.fillWidth: true
                maximumLength: 30
                enabled: page.canWrite
                onTextEdited: page.macroName = text
            }
            Binding { target: nameField; property: "text"; value: page.macroName }
            GsLabel { text: page.tr("Repeats") }
            GsSpinBox {
                id: repeatSpin
                from: 1; to: 99
                enabled: page.canWrite
                onValueModified: page.macroRepeat = value
            }
            Binding { target: repeatSpin; property: "value"; value: page.macroRepeat }
        }

        GsCaption { text: page.tr("Macro script") }
        GsScrollArea {
            Layout.fillWidth: true
            Layout.preferredHeight: 190
            GsTextArea {
                id: scriptArea
                wrapMode: TextArea.NoWrap
                selectByMouse: true
                placeholderText: "key CTRL+C\ndelay 100\nclick left"
                enabled: page.canWrite
                onTextChanged: page.scheduleCheck()
            }
        }
        GsLabel {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: page.checkText
            color: page.checkOk ? Gs.positive : Gs.negative
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            GsButton {
                text: page.tr("Save to the mouse and assign")
                highlighted: true
                enabled: page.canWrite && page.checkOk
                onClicked: page.saveToMouse()
            }
            GsButton {
                text: page.tr("Load from the mouse")
                enabled: page.canWrite
                onClicked: page.loadFromMouse()
            }
            GsButton {
                text: page.tr("Save to the library")
                enabled: page.host !== null && page.checkOk
                onClicked: page.saveToLibrary()
            }
        }
        GsLabel {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: page.host === null ? "" : (page.host.macroBusy ? page.tr("Saving…") : page.host.macroMessage)
            color: (page.host !== null && page.host.macroMessage.indexOf("ERR") === 0)
                ? Gs.negative : Gs.muted
        }

        GsCaption {
            visible: page.host !== null && page.host.macroLibrary.length > 0
            text: page.tr("Macro library")
        }
        Repeater {
            model: page.host !== null ? page.host.macroLibrary : []
            delegate: RowLayout {
                id: libraryRow
                required property var modelData
                Layout.fillWidth: true
                spacing: 8
                GsLabel {
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    text: libraryRow.modelData.name + "  (×" + libraryRow.modelData.repeat + ")"
                }
                GsButton {
                    text: page.tr("Load")
                    onClicked: {
                        page.macroName = libraryRow.modelData.name
                        page.macroRepeat = libraryRow.modelData.repeat
                        scriptArea.text = libraryRow.modelData.script
                        page.loadedScript = scriptArea.text
                    }
                }
                GsButton {
                    text: page.tr("Delete")
                    onClicked: page.deleteFromLibrary(libraryRow.modelData.name)
                }
            }
        }

        GsCaption { text: page.tr("Script commands") }
        GsFrame {
            Layout.fillWidth: true
            implicitHeight: commandsText.implicitHeight + 24
            fillColor: Gs.bg0
            strokeColor: Gs.line
            GsLabel {
                id: commandsText
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 12
                wrapMode: Text.WordWrap
                font.family: Gs.mono
                font.pixelSize: 11
                color: Gs.muted
                text: page.tr("key CTRL+C       press and release a shortcut or key") + "\n"
                    + page.tr("down SHIFT       hold   (up SHIFT — release)") + "\n"
                    + page.tr("click left       click: left right middle back forward") + "\n"
                    + page.tr("mdown left       hold a mouse button (mup left — release)") + "\n"
                    + page.tr("type Hello 1     type text (US layout, ASCII only)") + "\n"
                    + page.tr("delay 100        wait 100 ms after the previous action") + "\n"
                    + page.tr("# comment        line ignored")
            }
        }
        GsLabel {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            font.pixelSize: 10
            color: Gs.muted
            text: page.tr("Limit: 70 events (a press and a release count separately). Keys still held at the end are released automatically. Saving macros is new and has not been checked on a real mouse by the author; “Restore from the backup” on the Buttons page undoes changes.")
        }
    }
}
