import QtQuick
import QtQuick.Controls
import "GsTheme.js" as Gs

// Single-line input on a dark plate; the outline turns yellow with focus.
TextField {
    id: control

    color: Gs.text
    placeholderTextColor: Gs.dim
    selectionColor: Gs.accent
    selectedTextColor: Gs.accentOn
    font.pixelSize: 13
    leftPadding: 12
    rightPadding: 12
    topPadding: 8
    bottomPadding: 8
    verticalAlignment: TextInput.AlignVCenter
    opacity: enabled ? 1.0 : 0.4

    background: GsFrame {
        implicitWidth: 200
        implicitHeight: 36
        cut: 6
        cutTopLeft: false
        cutBottomRight: true
        fillColor: Gs.bg0
        strokeColor: control.activeFocus ? Gs.accent : Gs.lineStrong
    }
}
