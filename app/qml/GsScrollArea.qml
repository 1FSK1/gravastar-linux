import QtQuick
import QtQuick.Controls
import "GsTheme.js" as Gs

// ScrollView whose plate (not the text inside) carries the outline.
ScrollView {
    id: area

    clip: true

    background: GsFrame {
        cut: 8
        cutTopLeft: false
        cutBottomRight: true
        fillColor: Gs.bg0
        strokeColor: Gs.lineStrong
    }
}
