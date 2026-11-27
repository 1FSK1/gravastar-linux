import QtQuick
import QtQuick.Controls
import "GsTheme.js" as Gs

// Scrolling settings page. The vertical bar has a lane of its own at the right edge: the content
// is laid out beside it (availableWidth excludes the lane), so the bar never lies over labels,
// sliders or their value read-outs, whatever the style's own bars would do.
ScrollView {
    id: view

    clip: true
    rightPadding: 14
    contentWidth: availableWidth
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
    ScrollBar.vertical: GsScrollBar {
        parent: view
        x: view.width - width
        y: view.topPadding
        height: view.availableHeight
    }
}
