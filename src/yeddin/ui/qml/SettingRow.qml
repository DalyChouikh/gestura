import QtQuick

Item {
    id: row
    property string name
    property string note
    default property alias control: slot.data
    implicitHeight: 46
    width: parent ? parent.width : 0
    Label { id: label; anchors { left: parent.left; verticalCenter: parent.verticalCenter } text: row.name }
    Label {
        anchors { left: label.right; leftMargin: 8; verticalCenter: parent.verticalCenter }
        text: row.note
        color: Theme.soft
        font.features: ({ "tnum": 1 })
    }
    Item { id: slot; anchors { right: parent.right; top: parent.top; bottom: parent.bottom } width: childrenRect.width }
}
