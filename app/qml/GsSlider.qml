import QtQuick
import QtQuick.Controls
import "GsTheme.js" as Gs

// Slider with a thin rail, one tick per step and a cut-corner handle.
Slider {
    id: control

    // Fixed, so neither the rail nor the ticks have to look at the handle object.
    readonly property real handleWidth: 14
    readonly property int tickCount: stepSize > 0 ? Math.max(1, Math.round((to - from) / stepSize)) : 1

    // The handle jumps from step to step while it is dragged. Qt's default (NoSnap) lets it rest
    // between two ticks and only the rounded number reaches the mouse.
    snapMode: Slider.SnapAlways

    implicitWidth: 220
    implicitHeight: 30
    opacity: enabled ? 1.0 : 0.4

    background: Item {
        x: control.leftPadding
        y: control.topPadding + control.availableHeight / 2 - height / 2
        width: control.availableWidth
        height: 22

        Rectangle {
            id: rail
            x: control.handleWidth / 2
            width: parent.width - control.handleWidth
            height: 4
            anchors.verticalCenter: parent.verticalCenter
            color: Gs.bg0
            border.width: 1
            border.color: Gs.lineStrong

            Rectangle {
                width: control.visualPosition * rail.width
                height: parent.height
                color: Gs.accent
            }
        }

        Repeater {
            model: control.tickCount + 1
            delegate: Rectangle {
                required property int index
                x: control.handleWidth / 2 + index * (control.availableWidth - control.handleWidth) / control.tickCount
                y: parent.height - 5
                width: 1
                height: 5
                color: Gs.lineStrong
            }
        }
    }

    handle: GsFrame {
        x: control.leftPadding + control.visualPosition * (control.availableWidth - width)
        y: control.topPadding + control.availableHeight / 2 - height / 2
        implicitWidth: control.handleWidth
        implicitHeight: 22
        width: implicitWidth
        height: implicitHeight
        cut: 4
        fillColor: control.pressed ? Gs.accentHi : Gs.accent
        strokeColor: Gs.accentHi
    }
}
