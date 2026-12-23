import QtQuick

// A round control lying on glass.
Rectangle {
    id: button
    property string icon
    property string name
    property bool on: false
    property color accent: Theme.ink
    default property alias content: slot.data
    signal clicked()
    implicitWidth: 44
    implicitHeight: 44
    radius: height / 2
    color: on ? accent : press.hovered ? Theme.fillHover : Theme.fill
    Behavior on color { ColorAnimation { duration: 180 } }
    Behavior on scale { SpringAnimation { spring: 6; damping: 0.32; epsilon: 0.002 } }
    Icon { anchors.centerIn: parent; name: button.icon; color: button.on ? Theme.onAccent : Theme.ink }
    Item { id: slot; anchors.fill: parent }
    Press { id: press; name: button.name; give: 0.88; onClicked: button.clicked() }
}
