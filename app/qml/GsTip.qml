import QtQuick
import QtQuick.Controls
import "GsTheme.js" as Gs

/*
 * Help bubble in the Gs style: a dark plate with a thin accent edge and text that wraps at
 * about 340 px. It is created by a Loader inside the item it explains (GsCaption, LightToggle,
 * LightOptionSelector) and shown while that item is pointed at. No fade, like the rest of the UI.
 */
ToolTip {
    id: bubble

    property bool shown: false

    visible: shown && text.length > 0
    delay: 500
    timeout: -1
    margins: 8
    padding: 10
    enter: null
    exit: null
    // As wide as the text needs, up to 340 px; longer text wraps.
    width: Math.min(340, metrics.advanceWidth + leftPadding + rightPadding + 2)

    contentItem: Text {
        text: bubble.text
        wrapMode: Text.WordWrap
        color: Gs.text
        font.pixelSize: 12
    }

    background: GsFrame {
        cut: 8
        fillColor: Gs.bg3
        strokeColor: Gs.accentLow
        accentColor: Gs.accent
        accentLength: 22
    }

    TextMetrics {
        id: metrics
        text: bubble.text
        font.pixelSize: 12
    }
}
