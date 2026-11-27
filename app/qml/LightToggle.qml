import QtQuick
import "GsTheme.js" as Gs

/*
 * Custom non-animated toggle. No Button/Switch template or style indicator
 * can draw a second thumb or temporarily hide the thumb during a pending write.
 * Cut-corner track and a square thumb; yellow when on.
 */
Item {
    id: control

    property bool checked: false
    property string label: "Toggle"
    // Optional help text, shown in a bubble while the toggle is pointed at.
    property string tip: ""
    signal toggled()

    implicitWidth: 58
    implicitHeight: 32
    width: implicitWidth
    height: implicitHeight
    Accessible.name: label
    Accessible.checkable: true
    Accessible.checked: checked

    GsFrame {
        id: track
        width: 48
        height: 24
        x: 5
        y: (parent.height - height) / 2
        cut: 6
        fillColor: control.checked ? Gs.accentFill : Gs.bg0
        strokeColor: control.checked ? Gs.accent : Gs.lineStrong
        opacity: control.enabled ? 1.0 : 0.5
    }

    Rectangle {
        id: thumb
        width: 14
        height: 14
        x: control.checked ? track.x + track.width - width - 6 : track.x + 6
        y: track.y + (track.height - height) / 2
        color: control.checked ? Gs.accent : Gs.muted
        opacity: control.enabled ? 1.0 : 0.5
    }

    MouseArea {
        anchors.fill: parent
        enabled: control.enabled
        cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: control.toggled()
    }

    HoverHandler {
        id: hover
        enabled: control.tip.length > 0
    }
    Loader {
        active: control.tip.length > 0
        sourceComponent: Component {
            GsTip {
                text: control.tip
                shown: hover.hovered
                y: control.height + 6
            }
        }
    }
}
