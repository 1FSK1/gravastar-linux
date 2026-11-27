import QtQuick
import "GsTheme.js" as Gs

/*
 * A deliberately self-drawn expandable selector.
 * It uses only a self-drawn list and no platform menu style.
 * so only the committed option is visually selected.
 */
Item {
    id: control

    property var model: []
    property int currentIndex: -1
    property bool expanded: false
    property int rowHeight: 32
    property int faceHeight: 36
    // Optional help text, shown in a bubble while the selector is pointed at (not while it is open).
    property string tip: ""
    signal activated(int index)

    implicitWidth: 220
    implicitHeight: faceHeight + (expanded ? model.length * rowHeight : 0)
    height: implicitHeight
    clip: false

    Column {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        spacing: 0

        GsFrame {
            id: face
            width: control.width
            height: control.faceHeight
            cut: 6
            cutTopLeft: false
            cutBottomRight: true
            fillColor: Gs.bg0
            strokeColor: control.enabled
                ? (control.expanded ? Gs.accent : Gs.lineStrong)
                : Gs.line
            opacity: control.enabled ? 1.0 : 0.6

            Text {
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.right: arrow.left
                anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                text: control.currentIndex >= 0 && control.currentIndex < control.model.length
                    ? String(control.model[control.currentIndex]) : "—"
                color: Gs.text
                font.pixelSize: 13
                elide: Text.ElideRight
                verticalAlignment: Text.AlignVCenter
            }
            Text {
                id: arrow
                anchors.right: parent.right
                anchors.rightMargin: 14
                anchors.verticalCenter: parent.verticalCenter
                text: control.expanded ? "▴" : "▾"
                color: Gs.accent
                font.pixelSize: 14
            }
            MouseArea {
                anchors.fill: parent
                enabled: control.enabled
                cursorShape: Qt.PointingHandCursor
                onClicked: control.expanded = !control.expanded
            }
        }

        Item {
            id: listBox
            width: control.width
            height: optionList.height
            visible: control.expanded

            Column {
                id: optionList
                width: parent.width
                spacing: 0

                Repeater {
                    model: control.model
                    delegate: Rectangle {
                        required property int index
                        required property var modelData
                        width: optionList.width
                        height: control.rowHeight
                        // Exactly one visual selected state: the last HID-confirmed value.
                        // Other rows do not receive an additional hover/highlight background.
                        color: index === control.currentIndex ? Gs.accentFill : Gs.bg1

                        Rectangle {
                            width: 3
                            height: parent.height
                            color: Gs.accent
                            visible: index === control.currentIndex
                        }
                        Rectangle {
                            width: parent.width
                            height: 1
                            anchors.bottom: parent.bottom
                            color: Gs.line
                        }
                        Text {
                            anchors.left: parent.left
                            anchors.leftMargin: 14
                            anchors.right: parent.right
                            anchors.rightMargin: 8
                            anchors.verticalCenter: parent.verticalCenter
                            text: String(modelData)
                            color: index === control.currentIndex ? Gs.accent : Gs.text
                            font.pixelSize: 13
                            font.bold: index === control.currentIndex
                            elide: Text.ElideRight
                            verticalAlignment: Text.AlignVCenter
                        }
                        MouseArea {
                            anchors.fill: parent
                            enabled: control.enabled
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                control.activated(index)
                                control.expanded = false
                            }
                        }
                    }
                }
            }

            // Outline of the whole list, drawn over the rows.
            Rectangle {
                anchors.fill: parent
                color: "transparent"
                border.width: 1
                border.color: Gs.accentLow
            }
        }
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
                shown: hover.hovered && !control.expanded
                y: control.faceHeight + 6
            }
        }
    }
}
