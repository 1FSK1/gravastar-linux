import QtQuick
import QtQuick.Controls
import "GsTheme.js" as Gs

// Multi-line editor (macro scripts). Put it inside a GsScrollArea.
TextArea {
    color: Gs.text
    placeholderTextColor: Gs.dim
    selectionColor: Gs.accent
    selectedTextColor: Gs.accentOn
    font.family: Gs.mono
    font.pixelSize: 13
    leftPadding: 12
    rightPadding: 12
    topPadding: 10
    bottomPadding: 10
    background: null
}
