import QtQuick
import QtQuick.Controls
import "GsTheme.js" as Gs
import "Photos.js" as Photos

/*
 * Photo of the connected mouse with a numbered tag on each of its six buttons.
 * The tag of `activeSlot` lights up; hovering or clicking a tag is reported to the page.
 * A line of status text sits under the picture.
 */
GsFrame {
    id: shot

    property string source: ""
    property int activeSlot: -1
    property bool interactive: true
    property string statusText: ""
    property bool statusError: false
    signal tagClicked(int slot)
    signal tagHovered(int slot)          // -1 when the pointer leaves a tag
    signal pictureFailed()               // the file could not be loaded (the page then falls back to the drawing)

    // A picture of the user's own comes with its six points as fractions; the drawings are in Photos.js.
    property var customSpots: []
    readonly property var spots: customSpots.length === 6
        ? Photos.fit(customSpots, photo.implicitWidth, photo.implicitHeight)
        : Photos.points(source)
    readonly property real stageWidth: width - 16
    readonly property real stageHeight: height - 16 - statusZone
    readonly property real statusZone: 36
    readonly property real photoScale: Math.max(0.01, Math.min(stageWidth / Photos.WIDTH, stageHeight / Photos.HEIGHT))
    readonly property real photoLeft: 8 + (stageWidth - Photos.WIDTH * photoScale) / 2
    readonly property real photoTop: 8 + (stageHeight - Photos.HEIGHT * photoScale) / 2
    // The tags shrink with the photo so that two neighbours never touch (the closest pair is 32 px apart on the picture).
    readonly property real tagSize: Math.max(14, Math.min(20, Math.floor(photoScale * 32)))

    implicitWidth: 260
    implicitHeight: 260 * Photos.HEIGHT / Photos.WIDTH + 16 + statusZone
    cut: 12
    fillColor: Gs.bg2
    strokeColor: Gs.line
    accentColor: Gs.accent

    Image {
        id: photo
        x: shot.photoLeft
        y: shot.photoTop
        width: Photos.WIDTH * shot.photoScale
        height: Photos.HEIGHT * shot.photoScale
        source: shot.source === "" ? "" : Qt.resolvedUrl(shot.source)
        fillMode: Image.PreserveAspectFit
        // v2.7.1: a picture of your own can be a full-size photo: decode it off the GUI thread and
        // no larger than the picture box needs (twice its size keeps it sharp on a HiDPI screen).
        asynchronous: true
        sourceSize.width: Photos.WIDTH * 2
        sourceSize.height: Photos.HEIGHT * 2
        smooth: true
        mipmap: true
        onStatusChanged: if (status === Image.Error) shot.pictureFailed()
    }

    Repeater {
        model: shot.spots.length
        delegate: Item {
            id: spot
            required property int index
            readonly property bool hot: shot.activeSlot === index
            x: shot.photoLeft + shot.spots[index][0] * shot.photoScale - width / 2
            y: shot.photoTop + shot.spots[index][1] * shot.photoScale - height / 2
            width: shot.tagSize
            height: shot.tagSize
            z: hot ? 2 : 1

            // Ring around the lit tag, like the glow of the RGB orb.
            Rectangle {
                anchors.centerIn: parent
                width: parent.width + 12
                height: width
                radius: width / 2
                color: "transparent"
                border.width: 1
                border.color: Gs.accent
                opacity: 0.6
                visible: spot.hot
            }
            SlotTag {
                anchors.fill: parent
                number: spot.index + 1
                hot: spot.hot
            }
            MouseArea {
                anchors.fill: parent
                anchors.margins: -4
                hoverEnabled: true
                enabled: shot.interactive
                cursorShape: Qt.PointingHandCursor
                onEntered: shot.tagHovered(spot.index)
                onExited: shot.tagHovered(-1)
                onClicked: shot.tagClicked(spot.index)
            }
        }
    }

    Rectangle {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: statusLabel.top
        anchors.leftMargin: 10
        anchors.rightMargin: 10
        anchors.bottomMargin: 4
        height: 1
        color: Gs.line
    }
    Label {
        id: statusLabel
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: 10
        anchors.rightMargin: 10
        anchors.bottomMargin: 6
        height: shot.statusZone - 12
        text: shot.statusText
        color: shot.statusError ? Gs.negative : Gs.muted
        font.pixelSize: 10
        wrapMode: Text.WordWrap
        maximumLineCount: 2
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }
}
