import QtQuick
import QtQuick.Shapes

// Line icons on a 24-pixel grid.
Item {
    id: icon
    property string name
    property color color: Theme.ink
    property real size: 22
    property real weight: 1.9
    readonly property bool solid: name === "play" || name === "stop"
    implicitWidth: size
    implicitHeight: size

    readonly property var paths: ({
        play: "M9 6.6 L17.6 12 L9 17.4 Z",
        stop: "M8.2 8.2 H15.8 V15.8 H8.2 Z",
        settings: "M4 8 H11.6 M17.4 8 H20 M11.6 8 a2.9 2.9 0 1 0 5.8 0 a2.9 2.9 0 1 0 -5.8 0 M4 16 H6.6 M12.4 16 H20 M6.6 16 a2.9 2.9 0 1 0 5.8 0 a2.9 2.9 0 1 0 -5.8 0",
        close: "M7 7 L17 17 M17 7 L7 17",
        minus: "M7 12 H17",
        plus: "M7 12 H17 M12 7 V17"
    })

    Shape {
        width: 24; height: 24
        scale: icon.size / 24
        transformOrigin: Item.TopLeft
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: icon.color
            strokeWidth: icon.solid ? 2.6 : icon.weight * 24 / icon.size
            fillColor: icon.solid ? icon.color : "transparent"
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: icon.paths[icon.name] ?? "" }
        }
    }
}
