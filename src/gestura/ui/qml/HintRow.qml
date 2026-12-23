import QtQuick

// One gesture: the hand making it, how, and what it does. Lights up while the user makes it.
Item {
    id: row
    required property var hint
    property bool lit: false
    property color accent: Theme.mouse
    property bool acting: hover.hovered || lit
    implicitHeight: 52

    HoverHandler { id: hover }
    Rectangle {
        anchors.fill: parent
        radius: 18
        color: row.lit ? Qt.alpha(row.accent, 0.26) : hover.hovered ? "#14ffffff" : "transparent"
        Behavior on color { ColorAnimation { duration: 180 } }
    }
    ActingHand {
        id: hand
        x: 9
        anchors.verticalCenter: parent.verticalCenter
        width: 40; height: 40
        pose: row.hint.pose
        motion: row.hint.motion
        acting: row.acting
        color: row.lit ? row.accent : Theme.ink
    }
    Label {
        anchors { left: hand.right; leftMargin: 13; right: action.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
        text: row.hint.gesture
    }
    Label {
        id: action
        anchors { right: parent.right; rightMargin: 14; verticalCenter: parent.verticalCenter }
        text: row.hint.action
        color: row.lit ? Theme.ink : Theme.soft
    }
}
