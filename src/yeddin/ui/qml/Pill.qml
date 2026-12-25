import QtQuick

// A button with a word on it.
Rectangle {
    id: pill
    property string text
    property bool bright: false
    signal clicked()
    implicitWidth: words.implicitWidth + 32
    implicitHeight: 36
    radius: height / 2
    color: bright ? Theme.ink : press.hovered ? Theme.fillHover : Theme.fill
    Behavior on color { ColorAnimation { duration: 180 } }
    Behavior on scale { SpringAnimation { spring: 6; damping: 0.32; epsilon: 0.002 } }
    Label { id: words; anchors.centerIn: parent; text: pill.text; size: 14; weight: Font.DemiBold; color: pill.bright ? Theme.onAccent : Theme.ink }
    Press { id: press; name: pill.text; onClicked: pill.clicked() }
}
