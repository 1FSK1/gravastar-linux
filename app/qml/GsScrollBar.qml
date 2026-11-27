import QtQuick
import QtQuick.Controls
import "GsTheme.js" as Gs

// Slim angular scroll bar: a hairline lane with a grey thumb that turns yellow while it is held.
// Shown only while the content is taller than the view; GsPageScroll puts it in its own lane.
ScrollBar {
    id: bar

    policy: ScrollBar.AsNeeded
    minimumSize: 0.1
    hoverEnabled: true
    padding: 1
    implicitWidth: 8
    implicitHeight: 8
    visible: policy !== ScrollBar.AlwaysOff

    contentItem: Rectangle {
        implicitWidth: 6
        implicitHeight: 24
        color: bar.pressed ? Gs.accent : (bar.hovered ? Gs.accentLow : Gs.lineStrong)
        opacity: bar.size < 1.0 ? 1 : 0
    }

    background: Rectangle {
        color: Gs.bg0
        border.width: 1
        border.color: Gs.line
        opacity: bar.size < 1.0 ? 1 : 0
    }
}
