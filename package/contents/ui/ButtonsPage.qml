import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "GsTheme.js" as Gs
import "Logic.js" as Logic

/*
 * Przypisanie funkcji do sześciu przycisków myszy.
 * Strona nie rozmawia ze sprzętem sama: używa funkcji hosta (main.qml),
 * który przez demona zapisuje dane i sprawdza je odczytem z pamięci myszy.
 *
 * Układ: po lewej zdjęcie podłączonej myszy z numerami 1–6 na przyciskach, po prawej
 * zwarta lista sześciu przycisków; przycisk zmiany zastępuje listę edytorem wybranego
 * przycisku myszy, a jego numer świeci na zdjęciu. Całość mieści się w oknie bez przewijania.
 */
GsPageScroll {
    id: page

    property var host: null
    property int editingSlot: -1
    property int hoverSlot: -1
    property int editCategory: 0
    property int editOption: 0
    property string editCombo: ""
    property int editFireTimes: 1
    property int editFireInterval: 50
    property bool defaultsArmed: false
    readonly property bool canEdit: host !== null && host.lightControlsEnabled && !host.buttonsBusy
    readonly property string categoryId: Logic.CATEGORIES[editCategory].id
    readonly property var infoList: host !== null ? host.buttonsInfo : []
    readonly property var editedInfo: (editingSlot >= 0 && editingSlot < infoList.length) ? infoList[editingSlot] : null
    // The tag that is lit on the photo: the button being edited, otherwise the one pointed at.
    readonly property int shownSlot: editedInfo !== null ? editingSlot : hoverSlot
    readonly property real photoWidth: Math.max(220, Math.min(280, availableWidth * 0.44))
    readonly property string statusText: host === null ? "" : (host.buttonsBusy ? tr("Working…") : host.buttonsMessage)
    readonly property bool statusError: host !== null && host.buttonsMessage.indexOf("ERR") === 0

    // Text of the page follows the host's language (reading host.language re-evaluates bindings).
    function tr(message, fields) {
        return host ? host.tr(message, fields) : message
    }

    onVisibleChanged: {
        if (visible && host)
            host.refreshButtons(false)
        if (!visible) {
            editingSlot = -1
            hoverSlot = -1
            defaultsArmed = false
        }
    }

    function beginEdit(slot) {
        const info = host && host.buttonsInfo.length > slot ? host.buttonsInfo[slot] : null
        const state = Logic.editorFromButton(info)
        editCategory = state.category
        editOption = state.option
        editCombo = state.combo
        editFireTimes = state.fireTimes
        editFireInterval = state.fireInterval
        editingSlot = slot
    }

    // Click on a tag of the photo: open (or close) the editor of that button.
    function toggleEdit(slot) {
        if (editingSlot === slot)
            editingSlot = -1
        else if (canEdit && slot >= 0 && slot < infoList.length)
            beginEdit(slot)
    }

    function currentSpec() {
        return Logic.buildSpec(editCategory, editOption, editCombo, editFireTimes, editFireInterval)
    }

    // Text of a button's current function; a macro also shows its name and size.
    function functionText(info) {
        let text = info.valid ? info.text
            : tr("Unreadable configuration — showing the factory setting: ") + info.text
        if (info.macro !== null && info.macro !== undefined)
            text += " — " + tr("Macro “{name}” ({events} events)", { name: info.macro.name, events: info.macro.events })
        return text
    }

    Timer {
        id: disarmTimer
        interval: 6000
        onTriggered: page.defaultsArmed = false
    }

    ColumnLayout {
        width: page.availableWidth
        spacing: 6

        GsTitle { text: page.tr("Button assignment") }
        GsLabel {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: page.tr("Choose a function for each of the six buttons. Every write is verified by reading it back from the mouse memory. Before the first change the program saves a backup of the configuration, and the last button with a left click cannot be removed.")
            color: Gs.muted
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 14

            // ---- the photo of the connected mouse and the read button -----------------
            ColumnLayout {
                Layout.alignment: Qt.AlignTop
                Layout.preferredWidth: page.photoWidth
                Layout.maximumWidth: page.photoWidth
                spacing: 6

                MouseShot {
                    Layout.fillWidth: true
                    Layout.preferredHeight: (page.photoWidth - 16) * 356 / 432 + 52
                    source: page.host !== null ? page.host.shownMousePhoto : ""
                    customSpots: page.host !== null ? page.host.shownSpots : []
                    activeSlot: page.shownSlot
                    interactive: page.infoList.length > 0
                    statusText: page.statusText
                    statusError: page.statusError
                    onTagHovered: (slot) => page.hoverSlot = slot
                    onTagClicked: (slot) => page.toggleEdit(slot)
                    onPictureFailed: if (page.host !== null) page.host.dropCustomPhoto()
                }
                GsButton {
                    Layout.fillWidth: true
                    implicitHeight: 32
                    text: page.tr("Read from the mouse")
                    enabled: page.canEdit
                    onClicked: page.host.refreshButtons(true)
                }
            }

            // ---- the list of buttons, or the editor of one of them ---------------------
            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignTop
                spacing: 6

                GsLabel {
                    visible: page.infoList.length === 0
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: page.host !== null && page.host.lightControlsEnabled
                        ? page.tr("Reading the buttons from the mouse… If the mouse is asleep, move it and click “Read from the mouse”.")
                        : page.tr("Buttons can be configured for a connected mouse.")
                    color: Gs.muted
                }

                ColumnLayout {
                    visible: page.editedInfo === null
                    Layout.fillWidth: true
                    spacing: 6

                    Repeater {
                        model: page.infoList
                        delegate: GsFrame {
                            id: card
                            required property var modelData
                            required property int index
                            readonly property bool hot: page.shownSlot === index

                            Layout.fillWidth: true
                            implicitHeight: 44
                            cut: 8
                            fillColor: hot ? Gs.bg3 : Gs.bg2
                            strokeColor: hot ? Gs.accentLow : Gs.line
                            accentColor: hot ? Gs.accent : "transparent"
                            accentLength: 22

                            // Pointing at a row lights its tag on the photo.
                            HoverHandler {
                                id: cardHover
                                onHoveredChanged: {
                                    if (hovered)
                                        page.hoverSlot = card.index
                                    else if (page.hoverSlot === card.index)
                                        page.hoverSlot = -1
                                }
                            }
                            ToolTip.visible: cardHover.hovered && functionLabel.truncated
                            ToolTip.delay: 600
                            ToolTip.text: functionLabel.text

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 10
                                anchors.rightMargin: 10
                                anchors.topMargin: 5
                                anchors.bottomMargin: 5
                                spacing: 10

                                SlotTag {
                                    Layout.preferredWidth: 26
                                    Layout.preferredHeight: 26
                                    number: card.index + 1
                                    hot: card.hot
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 0
                                    GsLabel {
                                        Layout.fillWidth: true
                                        text: card.modelData.label
                                        font.bold: true
                                        font.pixelSize: 13
                                        elide: Text.ElideRight
                                    }
                                    GsLabel {
                                        id: functionLabel
                                        Layout.fillWidth: true
                                        text: page.functionText(card.modelData)
                                        color: Gs.muted
                                        font.pixelSize: 11
                                        maximumLineCount: 1
                                        elide: Text.ElideRight
                                    }
                                }
                                GsButton {
                                    implicitWidth: 76
                                    implicitHeight: 28
                                    leftPadding: 8
                                    rightPadding: 8
                                    text: page.tr("Change")
                                    enabled: page.canEdit
                                    onClicked: page.beginEdit(card.index)
                                }
                            }
                        }
                    }
                }

                GsFrame {
                    id: editor
                    visible: page.editedInfo !== null
                    Layout.fillWidth: true
                    implicitHeight: editorColumn.implicitHeight + 28
                    cut: 10
                    fillColor: Gs.bg2
                    strokeColor: Gs.accent
                    accentColor: Gs.accent

                    ColumnLayout {
                        id: editorColumn
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.margins: 14
                        spacing: 8

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10
                            SlotTag {
                                Layout.preferredWidth: 30
                                Layout.preferredHeight: 30
                                number: page.editingSlot + 1
                                hot: true
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 0
                                GsLabel {
                                    Layout.fillWidth: true
                                    text: page.editedInfo !== null ? page.editedInfo.label : ""
                                    font.bold: true
                                    font.pixelSize: 14
                                    elide: Text.ElideRight
                                }
                                GsLabel {
                                    Layout.fillWidth: true
                                    text: page.editedInfo !== null ? page.functionText(page.editedInfo) : ""
                                    color: Gs.muted
                                    font.pixelSize: 11
                                    wrapMode: Text.WordWrap
                                    maximumLineCount: 2
                                    elide: Text.ElideRight
                                }
                            }
                        }

                        GsCaption { text: page.tr("Button function") }
                        LightOptionSelector {
                            Layout.fillWidth: true
                            model: Logic.categoryNames().map(function (name) { return page.tr(name) })
                            currentIndex: page.editCategory
                            enabled: page.canEdit
                            onActivated: (selected) => {
                                page.editCategory = selected
                                page.editOption = 0
                            }
                        }
                        LightOptionSelector {
                            visible: Logic.optionNames(page.editCategory).length > 0
                            Layout.fillWidth: true
                            model: Logic.optionNames(page.editCategory).map(function (name) { return page.tr(name) })
                            currentIndex: page.editOption
                            enabled: page.canEdit
                            onActivated: (selected) => page.editOption = selected
                        }

                        GsTextField {
                            id: comboField
                            visible: page.categoryId === "key"
                            Layout.fillWidth: true
                            placeholderText: page.tr("e.g. CTRL+SHIFT+T, ALT+F4, WIN+D, F5, ESC")
                            enabled: page.canEdit
                            onTextEdited: page.editCombo = text
                        }
                        // Binding zamiast "text: ..." — przypisanie przez użytkownika nie zrywa powiązania.
                        Binding { target: comboField; property: "text"; value: page.editCombo }
                        GsLabel {
                            visible: page.categoryId === "key"
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            font.pixelSize: 11
                            color: Gs.muted
                            text: page.tr("Join keys with the + sign. Modifiers: CTRL, SHIFT, ALT, WIN. The mouse accepts at most 3 keys in a shortcut (e.g. CTRL+SHIFT+T). Names: A–Z, 0–9, F1–F24, ENTER, ESC, TAB, SPACE, BACKSPACE, DELETE, INSERT, HOME, END, PAGEUP, PAGEDOWN, UP, DOWN, LEFT, RIGHT, PRINTSCREEN, MENU, KP_0–KP_9.")
                        }

                        GridLayout {
                            visible: page.categoryId === "fire"
                            Layout.fillWidth: true
                            columns: 2
                            columnSpacing: 12
                            rowSpacing: 8
                            GsLabel { text: page.tr("Repeats (0–3)") }
                            GsSpinBox {
                                id: fireTimesSpin
                                from: 0; to: 3
                                enabled: page.canEdit
                                onValueModified: page.editFireTimes = value
                            }
                            Binding { target: fireTimesSpin; property: "value"; value: page.editFireTimes }
                            GsLabel { text: page.tr("Interval (10–255 ms)") }
                            GsSpinBox {
                                id: fireIntervalSpin
                                from: 10; to: 255
                                enabled: page.canEdit
                                onValueModified: page.editFireInterval = value
                            }
                            Binding { target: fireIntervalSpin; property: "value"; value: page.editFireInterval }
                        }

                        ColumnLayout {
                            visible: page.categoryId === "macro"
                            Layout.fillWidth: true
                            spacing: 6
                            GsLabel {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                text: page.tr("Create macros and assign them to a button on the “Macros” page.")
                                color: Gs.muted
                            }
                            GsButton {
                                text: page.tr("Go to Macros")
                                onClicked: page.host.openPage(4)
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                            Item { Layout.fillWidth: true }
                            GsButton {
                                text: page.tr("Cancel")
                                onClicked: page.editingSlot = -1
                            }
                            GsButton {
                                text: page.tr("Apply")
                                highlighted: true
                                enabled: page.canEdit && page.currentSpec().length > 0
                                onClicked: {
                                    const slot = page.editingSlot
                                    page.editingSlot = -1
                                    page.host.applyButtonSpec(slot, page.currentSpec())
                                }
                            }
                        }
                    }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            GsButton {
                text: page.defaultsArmed ? page.tr("Click again to confirm") : page.tr("Restore the factory buttons")
                highlighted: page.defaultsArmed
                enabled: page.canEdit
                onClicked: {
                    if (page.defaultsArmed) {
                        page.defaultsArmed = false
                        disarmTimer.stop()
                        page.host.restoreButtonDefaults()
                    } else {
                        page.defaultsArmed = true
                        disarmTimer.restart()
                    }
                }
            }
            GsButton {
                text: page.tr("Restore from the backup")
                enabled: page.canEdit
                ToolTip.visible: hovered
                ToolTip.text: page.tr("Returns to the configuration saved at the first change made in this program.")
                onClicked: page.host.restoreButtonsBackup()
            }
        }
        GsLabel {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            font.pixelSize: 10
            color: Gs.muted
            text: page.tr("Backups: ~/.config/gravastar-battery/ (buttons-backup-original.json — the state before the first change). The “DPI lock” functions from the manufacturer's software are display-only. Changing button functions is new and has not been checked on a real mouse by the author — if anything goes wrong, use the restore function.")
        }
    }
}
