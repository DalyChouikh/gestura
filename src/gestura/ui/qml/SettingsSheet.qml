import QtQuick

Sheet {
    id: sheet
    required property var app
    property bool aiming: reach.active       // shows the active region on the camera
    property real reachShown: reach.shown
    readonly property var o: app.options
    sheetHeight: o.canStay ? 530 : 484

    Flickable {
        anchors { fill: parent; leftMargin: 22; rightMargin: 22; topMargin: 14; bottomMargin: 12 }
        contentHeight: rows.height
        boundsBehavior: Flickable.DragOverBounds
        interactive: contentHeight > height

        Column {
            id: rows
            width: parent.width

            SettingRow {
                name: "Camera"
                Row {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 10
                    RoundButton { width: 30; height: 30; icon: "minus"; name: "Previous camera"; enabled: sheet.o.camera > 0; opacity: enabled ? 1 : 0.4; onClicked: sheet.app.setOption("camera", sheet.o.camera - 1) }
                    Label { width: 14; height: 30; text: sheet.o.camera + 1; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; font.features: ({ "tnum": 1 }) }
                    RoundButton { width: 30; height: 30; icon: "plus"; name: "Next camera"; enabled: sheet.o.camera < 9; opacity: enabled ? 1 : 0.4; onClicked: sheet.app.setOption("camera", sheet.o.camera + 1) }
                }
            }
            SettingRow {
                name: "Hand"
                Choice {
                    anchors.verticalCenter: parent.verticalCenter
                    name: "Hand"
                    labels: ["Left", "Right"]
                    current: sheet.o.leftHand ? 0 : 1
                    onChosen: index => sheet.app.setOption("leftHand", index === 0)
                }
            }
            SettingRow {
                name: "Zoom"
                note: zoom.shown.toFixed(1) + "×"
                Slide {
                    id: zoom
                    anchors.verticalCenter: parent.verticalCenter
                    name: "Zoom, for a hand far from the camera"
                    from: 1; to: 4; step: 0.5
                    value: sheet.o.zoom
                    onCommitted: value => sheet.app.setOption("zoom", value)
                }
            }
            SettingRow {
                name: "Reach"
                Slide {
                    id: reach
                    anchors.verticalCenter: parent.verticalCenter
                    name: "Reach: how far the hand moves to cross the screen"
                    from: 0.6; to: 1.8
                    value: sheet.o.reach
                    onCommitted: value => sheet.app.setOption("reach", value)
                }
            }
            SettingRow {
                name: "Scroll speed"
                Slide {
                    anchors.verticalCenter: parent.verticalCenter
                    name: "Scroll speed"
                    from: 0.25; to: 2.5
                    value: sheet.o.scroll
                    onCommitted: value => sheet.app.setOption("scroll", value)
                }
            }
            SettingRow {
                name: "Flick up or down"
                Choice {
                    anchors.verticalCenter: parent.verticalCenter
                    name: "Flick up or down"
                    labels: ["Page", "Scroll"]
                    current: sheet.o.flickPages ? 0 : 1
                    onChosen: index => sheet.app.setOption("flickPages", index === 0)
                }
            }
            SettingRow {
                name: "Natural scrolling"
                Toggle { anchors.verticalCenter: parent.verticalCenter; name: "Natural scrolling"; checked: sheet.o.natural; onToggled: on => sheet.app.setOption("natural", on) }
            }
            SettingRow {
                name: "Mirror the camera"
                Toggle { anchors.verticalCenter: parent.verticalCenter; name: "Mirror the camera"; checked: sheet.o.mirror; onToggled: on => sheet.app.setOption("mirror", on) }
            }
            SettingRow {
                name: "Show status on the desktop"
                Toggle { anchors.verticalCenter: parent.verticalCenter; name: "Show status on the desktop"; checked: sheet.o.overlay; onToggled: on => sheet.app.setOption("overlay", on) }
            }
            SettingRow {
                visible: sheet.o.canStay
                name: "Close button"
                Choice {
                    anchors.verticalCenter: parent.verticalCenter
                    name: "What the window's close button does"
                    labels: ["Hide", "Quit"]
                    current: sheet.o.stays ? 0 : 1
                    onChosen: index => sheet.app.setOption("stays", index === 0)
                }
            }
            Item {
                width: parent.width; height: 40
                Label {
                    anchors { left: parent.left; bottom: parent.bottom; bottomMargin: 8 }
                    size: 12; color: Theme.faint; font.features: ({ "tnum": 1 })
                    text: sheet.app.phase === "live" ? sheet.app.fps.toFixed(0) + " fps, " + sheet.app.latency.toFixed(0) + " ms" : ""
                }
                Label {
                    anchors { right: parent.right; bottom: parent.bottom; bottomMargin: 8 }
                    size: 12; color: Theme.faint
                    text: "Gestura " + sheet.app.version
                }
            }
        }
    }
}
