import QtQuick
import QtQuick.Shapes
import "GsTheme.js" as Gs

/*
 * Panel outline with cut ("armour plate") corners.
 * Used as a plain item, as the background of a control, or as a card; children
 * are placed on top of it like on a Rectangle.
 */
Item {
    id: frame

    property color fillColor: Gs.bg2
    property color strokeColor: Gs.line
    property real strokeWidth: 1
    property real cut: 8
    property bool cutTopLeft: true
    property bool cutTopRight: false
    property bool cutBottomRight: true
    property bool cutBottomLeft: false
    // Optional bright edge along the top-left cut, like a worn paint chip.
    property color accentColor: "transparent"
    property real accentLength: 30

    readonly property real inset: strokeWidth / 2
    readonly property real cornerTL: cutTopLeft ? cut : 0
    readonly property real cornerTR: cutTopRight ? cut : 0
    readonly property real cornerBR: cutBottomRight ? cut : 0
    readonly property real cornerBL: cutBottomLeft ? cut : 0

    Shape {
        anchors.fill: parent
        // Smooth diagonal edges without needing a newer Qt renderer.
        layer.enabled: true
        layer.samples: 4

        ShapePath {
            fillColor: frame.fillColor
            strokeColor: frame.strokeColor
            strokeWidth: frame.strokeWidth
            joinStyle: ShapePath.MiterJoin
            startX: frame.inset + frame.cornerTL
            startY: frame.inset
            PathLine { x: frame.width - frame.inset - frame.cornerTR; y: frame.inset }
            PathLine { x: frame.width - frame.inset; y: frame.inset + frame.cornerTR }
            PathLine { x: frame.width - frame.inset; y: frame.height - frame.inset - frame.cornerBR }
            PathLine { x: frame.width - frame.inset - frame.cornerBR; y: frame.height - frame.inset }
            PathLine { x: frame.inset + frame.cornerBL; y: frame.height - frame.inset }
            PathLine { x: frame.inset; y: frame.height - frame.inset - frame.cornerBL }
            PathLine { x: frame.inset; y: frame.inset + frame.cornerTL }
            PathLine { x: frame.inset + frame.cornerTL; y: frame.inset }
        }

        ShapePath {
            fillColor: "transparent"
            strokeColor: frame.cutTopLeft ? frame.accentColor : "transparent"
            strokeWidth: 2
            joinStyle: ShapePath.MiterJoin
            startX: frame.inset + 1
            startY: frame.inset + frame.cornerTL
            PathLine { x: frame.inset + frame.cornerTL; y: frame.inset + 1 }
            PathLine { x: frame.inset + frame.cornerTL + frame.accentLength; y: frame.inset + 1 }
        }
    }
}
