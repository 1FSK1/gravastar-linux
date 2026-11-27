import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "GsTheme.js" as Gs

// Entry of the side menu: a number tag, the name, a yellow bar when selected.
// `active` is set by the menu; the button itself is not checkable, so clicking the
// selected entry can never leave the menu without a selection.
Button {
    id: control

    property string number: ""
    property bool active: false

    hoverEnabled: true
    leftPadding: 14
    rightPadding: 10
    topPadding: 0
    bottomPadding: 0
    implicitHeight: 42
    opacity: enabled ? 1.0 : 0.4

    contentItem: RowLayout {
        spacing: 12

        Text {
            text: control.number
            font.family: Gs.mono
            font.pixelSize: 11
            font.bold: true
            color: control.active ? Gs.accent : Gs.dim
            verticalAlignment: Text.AlignVCenter
        }
        Text {
            Layout.fillWidth: true
            text: control.text
            font.pixelSize: 12
            font.bold: true
            font.capitalization: Font.AllUppercase
            font.letterSpacing: 1.0
            color: control.active ? Gs.text : Gs.muted
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
        }
    }

    background: Item {
        Rectangle {
            anchors.fill: parent
            color: control.active ? Gs.accentFill : (control.hovered ? Gs.bg3 : "transparent")
        }
        Rectangle {
            width: 3
            height: parent.height
            color: Gs.accent
            visible: control.active
        }
    }
}
