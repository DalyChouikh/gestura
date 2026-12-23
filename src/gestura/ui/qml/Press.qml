import QtQuick

// Clicks, keyboard and the give of a thing being pressed, for every control.
Item {
    id: press
    property Item target: parent
    property real give: 0.94
    property string name
    property int role: Accessible.Button
    readonly property bool down: area.pressed || key
    readonly property alias hovered: area.containsMouse
    property bool key: false
    signal clicked()
    anchors.fill: parent
    activeFocusOnTab: true
    Accessible.role: role
    Accessible.name: name
    Accessible.onPressAction: clicked()
    Keys.onPressed: event => {
        if (!event.isAutoRepeat && (event.key === Qt.Key_Space || event.key === Qt.Key_Return)) { key = true; event.accepted = true }
    }
    Keys.onReleased: event => { if (key && !event.isAutoRepeat) { key = false; clicked(); event.accepted = true } }
    onActiveFocusChanged: if (!activeFocus) key = false

    MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; onClicked: press.clicked() }
    Binding { target: press.target; property: "scale"; value: press.down ? press.give : 1 }

    // where the keyboard is
    Rectangle {
        anchors { fill: parent; margins: -4 }
        radius: (press.target.radius ?? height / 2) + 4
        color: "transparent"
        border { width: 2; color: Theme.ink }
        opacity: press.activeFocus && press.Window.window && press.Window.window.usingKeyboard ? 0.9 : 0
        Behavior on opacity { NumberAnimation { duration: 120 } }
    }
}
