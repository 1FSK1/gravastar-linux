import QtQuick
import QtQuick.Controls
import "GsTheme.js" as Gs

// Numeric field with square − / + keys.
SpinBox {
    id: control

    implicitWidth: 130
    implicitHeight: 36
    leftPadding: 34
    rightPadding: 34
    topPadding: 0
    bottomPadding: 0
    opacity: enabled ? 1.0 : 0.4

    contentItem: TextInput {
        z: 2
        text: control.textFromValue(control.value, control.locale)
        font.family: Gs.mono
        font.pixelSize: 14
        font.bold: true
        color: Gs.text
        selectionColor: Gs.accent
        selectedTextColor: Gs.accentOn
        horizontalAlignment: Qt.AlignHCenter
        verticalAlignment: Qt.AlignVCenter
        readOnly: !control.editable
        validator: control.validator
        inputMethodHints: Qt.ImhFormattedNumbersOnly
    }

    up.indicator: Rectangle {
        x: control.mirrored ? 0 : control.width - width
        height: control.height
        implicitWidth: 30
        implicitHeight: 36
        color: control.up.pressed ? Gs.accentFill : (control.up.hovered ? Gs.bg3 : Gs.bg2)
        border.width: 1
        border.color: Gs.lineStrong

        Text {
            anchors.centerIn: parent
            text: "+"
            font.pixelSize: 16
            font.bold: true
            color: Gs.accent
        }
    }

    down.indicator: Rectangle {
        x: control.mirrored ? control.width - width : 0
        height: control.height
        implicitWidth: 30
        implicitHeight: 36
        color: control.down.pressed ? Gs.accentFill : (control.down.hovered ? Gs.bg3 : Gs.bg2)
        border.width: 1
        border.color: Gs.lineStrong

        Text {
            anchors.centerIn: parent
            text: "−"
            font.pixelSize: 16
            font.bold: true
            color: Gs.accent
        }
    }

    background: Rectangle {
        implicitWidth: 130
        color: Gs.bg0
        border.width: 1
        border.color: control.activeFocus ? Gs.accent : Gs.lineStrong
    }
}
