import QtQuick
import Gestura

// A hand glyph that bends into its next pose.
PaintedHand {
    id: hand
    property int duration: 420
    antialiasing: true
    onPoseChanged: bend.restart()
    NumberAnimation {
        id: bend
        target: hand
        property: "morph"
        from: 0; to: 1
        duration: hand.duration
        easing.type: Easing.InOutCubic
    }
}
