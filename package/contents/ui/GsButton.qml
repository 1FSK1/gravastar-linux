import QtQuick
import QtQuick.Controls
import "GsTheme.js" as Gs

/*
 * Angular button. `highlighted` (or `checked`) paints it as the primary,
 * yellow button; `danger` turns the hover outline red.
 */
Button {
    id: control

    property bool danger: false
    readonly property bool primary: highlighted || checked

    hoverEnabled: true
    leftPadding: 16
    rightPadding: 16
    topPadding: 0
    bottomPadding: 0
    implicitWidth: Math.max(78, contentItem.implicitWidth + leftPadding + rightPadding)
    implicitHeight: 34
    opacity: enabled ? 1.0 : 0.4

    contentItem: Text {
        text: control.text
        font.pixelSize: 12
        font.bold: true
        font.capitalization: Font.AllUppercase
        font.letterSpacing: 1.0
        color: control.primary ? Gs.accentOn : Gs.text
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }

    background: GsFrame {
        cut: 7
        fillColor: control.primary
            ? (control.down ? Gs.accentLow : (control.hovered ? Gs.accentHi : Gs.accent))
            : (control.down ? Gs.accentFill : (control.hovered ? Gs.bg3 : Gs.bg2))
        strokeColor: control.primary
            ? Gs.accentHi
            : (control.hovered || control.down
                ? (control.danger ? Gs.negative : Gs.accentLow)
                : Gs.lineStrong)
    }
}
