import QtQuick
import "GsTheme.js" as Gs

// A field of small squares that fades out sideways, like the perforation of
// the mouse shell. Purely decorative.
Item {
    id: dots

    property int columns: 14
    property int rows: 3
    property real size: 3
    property real gap: 4
    property color color: Gs.lineStrong

    implicitWidth: columns * (size + gap) - gap
    implicitHeight: rows * (size + gap) - gap

    Grid {
        columns: dots.columns
        spacing: dots.gap

        Repeater {
            model: dots.columns * dots.rows
            delegate: Rectangle {
                required property int index
                width: dots.size
                height: dots.size
                color: dots.color
                opacity: 1.0 - (index % dots.columns) / dots.columns * 0.85
            }
        }
    }
}
