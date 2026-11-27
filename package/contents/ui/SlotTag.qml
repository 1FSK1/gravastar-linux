import QtQuick
import "GsTheme.js" as Gs

/*
 * Numbered tag of a mouse button (1–6). The same tag marks the button on the photo,
 * in the list and in the editor. `hot` = the button being edited or pointed at.
 */
GsFrame {
    id: tag

    property int number: 0
    property bool hot: false

    implicitWidth: 26
    implicitHeight: 26
    cut: Math.max(4, Math.round(Math.min(width, height) * 0.25))
    fillColor: hot ? Gs.accent : Gs.scrim
    strokeColor: hot ? Gs.accentHi : Gs.accent

    Text {
        anchors.centerIn: parent
        text: String(tag.number)
        font.family: Gs.mono
        font.bold: true
        font.pixelSize: Math.max(9, Math.round(Math.min(tag.width, tag.height) * 0.5))
        color: tag.hot ? Gs.accentOn : Gs.accent
    }
}
