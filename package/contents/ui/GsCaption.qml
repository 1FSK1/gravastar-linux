import QtQuick
import QtQuick.Controls
import "GsTheme.js" as Gs

// Small tracked capitals: section captions and field names.
// `tip` (optional) is a help text shown in a bubble while the caption is pointed at.
Label {
    id: caption

    property string tip: ""

    color: Gs.muted
    font.pixelSize: 11
    font.bold: true
    font.capitalization: Font.AllUppercase
    font.letterSpacing: 1.2

    HoverHandler {
        id: hover
        enabled: caption.tip.length > 0
    }
    Loader {
        active: caption.tip.length > 0
        sourceComponent: Component {
            GsTip {
                text: caption.tip
                shown: hover.hovered
                y: caption.height + 6
            }
        }
    }
}
