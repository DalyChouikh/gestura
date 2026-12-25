import QtQuick

// A hand glyph acting out its gesture while `acting`.
Item {
    id: root
    property string pose: "point"
    property string motion: ""
    property bool acting: false
    property color color: Theme.ink
    readonly property real travel: height * 0.16
    onPoseChanged: glyph.pose = pose     // acting has set it, which ended its binding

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
        Behavior on opacity { NumberAnimation { duration: 460; easing.type: Easing.InOutQuad } }
    }

    // A timer, because an endless animation with a script in it outlives its item, one more after every mode change.
    Timer {
        property int way: -1
        interval: way < 0 && root.motion === "hold" ? 1500 : 620     // mostly the pose itself
        repeat: true
        triggeredOnStart: true
        running: root.acting && root.motion !== ""
        onTriggered: { way = -way; root.act(way) }
        onRunningChanged: if (!running) { way = -1; glyph.x = 0; glyph.y = 0; glyph.opacity = 1; glyph.pose = root.pose }
    }
    Behavior on scale { NumberAnimation { duration: 200 } }

    function act(way) {
        if (motion === "pinch") glyph.pose = way > 0 ? "point" : pose
        else if (motion === "vertical") glyph.y = -way * travel
        else if (motion === "horizontal") glyph.x = way * travel
        else if (motion === "tilt") glyph.pose = way > 0 ? "thumbs_up" : "thumbs_down"
        else if (motion === "hold") glyph.pose = way > 0 ? "relaxed" : pose
        else if (motion === "stay") glyph.opacity = way > 0 ? 0.35 : 1
    }
}
