import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "GsTheme.js" as Gs

// Page heading: a yellow tick and the title in tracked capitals.
RowLayout {
    id: title

    property alias text: label.text
    spacing: 10

    Rectangle {
        Layout.preferredWidth: 4
        Layout.preferredHeight: 22
        color: Gs.accent
    }
    Label {
        id: label
        Layout.fillWidth: true
        color: Gs.text
        font.pixelSize: 19
        font.bold: true
        font.capitalization: Font.AllUppercase
        font.letterSpacing: 1.6
        elide: Text.ElideRight
    }
}
