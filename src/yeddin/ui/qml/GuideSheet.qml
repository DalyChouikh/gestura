import QtQuick

Sheet {
    id: sheet
    required property var app
    required property var status
    property string mode: "mouse"
    readonly property var rows: { app.options.natural; return app.hintsFor(mode) }
    sheetWidth: 384
    sheetHeight: 74 + rows.length * 52 + 12
    Behavior on sheetHeight { SpringAnimation { spring: 4; damping: 0.42 } }
    onOpenChanged: if (open) mode = status.mode === "swipe" ? "swipe" : "mouse"
    Connections {
        target: sheet.status
        function onModeChanged() { if (sheet.status.mode === "mouse" || sheet.status.mode === "swipe") sheet.mode = sheet.status.mode }
    }

    Choice {
        id: tabs
        anchors { top: parent.top; topMargin: 18; left: parent.left; leftMargin: 18; right: parent.right; rightMargin: 18 }
        name: "Mode"
        labels: ["Mouse", "Swipe"]
        current: sheet.mode === "swipe" ? 1 : 0
        onChosen: index => sheet.mode = index ? "swipe" : "mouse"
    }
    Flickable {
        anchors { top: tabs.bottom; topMargin: 14; left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 10; rightMargin: 10; bottomMargin: 12 }
        contentHeight: list.height
        interactive: contentHeight > height
        clip: true
        Column {
            id: list
            width: parent.width
            Repeater {
                model: sheet.rows
                HintRow {
                    required property var modelData
                    width: list.width
                    hint: modelData
                    accent: sheet.mode === "swipe" ? Theme.swipe : Theme.mouse
                    lit: sheet.open && sheet.status.mode === sheet.mode && (sheet.status.pose === hint.pose || (hint.pose === "thumbs_up" && sheet.status.pose === "thumbs_down")) && sheet.status.hand
                }
            }
        }
    }
}
