import QtQuick

// The title and the buttons of the window on Windows, where Qt's own come out jagged (see title_bar.py). Qt still acts
// on a click by its place, the last three times `button` of the bar's width. It misses one that is over before it
// looks (0 of 12 worked with another program in front); only those come here.
Item {
    id: bar
    required property Window host
    readonly property bool maximized: host.visibility === Window.Maximized
    readonly property real dpr: Screen.devicePixelRatio
    readonly property real button: Math.floor(height * dpr * 1.5) / dpr
    readonly property real line: Math.floor(dpr) / dpr
    function onPixel(v) { return Math.round(v * dpr) / dpr }
    visible: height > 0

    Image {
        x: 16; y: bar.onPixel((bar.height - height) / 2)
        width: 16; height: 16
        sourceSize: Qt.size(16 * bar.dpr, 16 * bar.dpr)
        source: "../assets/icon.png"
    }
    Text {
        x: 40; y: bar.onPixel((bar.height - height) / 2)
        text: bar.host.title
        font { family: "Segoe UI"; pixelSize: 12 }
        renderType: Text.NativeRendering
        color: bar.host.active ? Theme.ink : Theme.soft
    }
    Row {
        anchors.right: parent.right
        Repeater {
            model: ["minimize", "maximize", "close"]
            Rectangle {
                id: place
                required property string modelData
                readonly property color ink: bar.host.active || pointer.hovered ? "white" : Theme.soft
                width: bar.button; height: bar.height
                color: !pointer.hovered ? "transparent" : modelData === "close" ? "#c42b1c" : Theme.fill
                HoverHandler { id: pointer }
                TapHandler {
                    onTapped: {
                        if (place.modelData === "close") bar.host.close()
                        else if (place.modelData === "minimize") bar.host.showMinimized()
                        else if (bar.maximized) bar.host.showNormal()
                        else bar.host.showMaximized()
                    }
                }

                Item {
                    id: sign
                    readonly property real back: bar.maximized ? bar.onPixel(2) : 0  // how far the window behind sticks out
                    x: bar.onPixel((place.width - width) / 2); y: bar.onPixel((place.height - height) / 2)
                    width: bar.onPixel(10); height: width

                    Rectangle { visible: place.modelData === "minimize"; y: bar.onPixel(sign.height / 2); width: sign.width; height: bar.line; color: place.ink }
                    Item {
                        visible: place.modelData === "maximize"
                        Rectangle { y: sign.back; width: sign.width - y; height: width; radius: 1; color: "transparent"; border { width: bar.line; color: place.ink } }
                        Rectangle { visible: bar.maximized; x: sign.back; width: sign.width - x; height: bar.line; color: place.ink }
                        Rectangle { visible: bar.maximized; x: sign.width - width; width: bar.line; height: sign.height - sign.back; color: place.ink }
                    }
                    Repeater {
                        model: place.modelData === "close" ? [45, -45] : []
                        Rectangle {
                            required property real modelData
                            anchors.centerIn: parent
                            width: sign.width * 1.4; height: bar.line * 1.2  // looks thinner than the straight ones
                            rotation: modelData
                            antialiasing: true
                            color: place.ink
                        }
                    }
                }
            }
        }
    }
}
