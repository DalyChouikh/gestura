import QtQuick

// A hand glyph acting out its gesture while `acting`.
Item {
    id: root
    property string pose: "point"
    property string motion: ""
    property bool acting: false
    property color color: Theme.ink
    readonly property real travel: height * 0.16

    Hand {
        id: glyph
        width: parent.width
        height: parent.height
        color: root.color
        pose: root.pose
        palm: root.height * 0.42
        duration: 260
        transformOrigin: Item.Bottom
        Behavior on x { SpringAnimation { spring: 4; damping: 0.45 } }
        Behavior on y { SpringAnimation { spring: 4; damping: 0.45 } }
    }

    SequentialAnimation {
        running: root.acting && root.motion !== ""
        loops: Animation.Infinite
        onStopped: { glyph.x = 0; glyph.y = 0; glyph.rotation = 0; glyph.scale = 1; glyph.pose = root.pose }
        ScriptAction { script: root.act(1) }
        PauseAnimation { duration: 620 }
        ScriptAction { script: root.act(-1) }
        PauseAnimation { duration: 620 }
    }
    Behavior on scale { NumberAnimation { duration: 200 } }

    function act(way) {
        if (motion === "pinch") glyph.pose = way > 0 ? "point" : pose
        else if (motion === "vertical") glyph.y = -way * travel
        else if (motion === "horizontal") glyph.x = way * travel
        else if (motion === "tilt") glyph.pose = way > 0 ? "thumbs_up" : "thumbs_down"
        else if (motion === "hold") glyph.pose = way > 0 ? "relaxed" : pose
    }
}
