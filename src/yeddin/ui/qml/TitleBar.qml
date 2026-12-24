import QtQuick

// The title and the buttons of the window on Windows, where Qt's own come out jagged (see title_bar.py). They only
// show: Qt decides what a click does by its place, the last three times `button` of the bar's width.
Item {
    id: bar
    required property Window host
    readonly property real dpr: Screen.devicePixelRatio
    readonly property real button: Math.floor(height * dpr * 1.5) / dpr
    readonly property string glyphs: Qt.fontFamilies().includes("Segoe Fluent Icons") ? "Segoe Fluent Icons" : "Segoe MDL2 Assets"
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
            model: ["\ue921", bar.host.visibility === Window.Maximized ? "\ue923" : "\ue922", "\ue8bb"]
            Rectangle {
                id: place
                required property string modelData
                required property int index
                width: bar.button; height: bar.height
                color: !pointer.hovered ? "transparent" : index === 2 ? "#c42b1c" : Theme.fill
                HoverHandler { id: pointer }
                Text {
                    x: bar.onPixel((place.width - width) / 2); y: bar.onPixel((place.height - height) / 2)
                    text: place.modelData
                    font { family: bar.glyphs; pixelSize: 10 }
                    renderType: Text.NativeRendering
                    color: bar.host.active || pointer.hovered ? "white" : Theme.soft
                }
            }
        }
    }
}
