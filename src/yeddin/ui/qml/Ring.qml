import QtQuick
import QtQuick.Shapes

// How far a held pose has come.
Shape {
    id: ring
    property real value: 0
    property color color: Theme.hold
    property real thickness: 3
    preferredRendererType: Shape.CurveRenderer
    opacity: value > 0 ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: 180 } }
    ShapePath {
        strokeColor: "#33ffffff"; strokeWidth: ring.thickness; fillColor: "transparent"
        PathAngleArc { centerX: ring.width / 2; centerY: ring.height / 2; radiusX: ring.width / 2 - ring.thickness / 2; radiusY: radiusX; startAngle: 0; sweepAngle: 360 }
    }
    ShapePath {
        strokeColor: ring.color; strokeWidth: ring.thickness; fillColor: "transparent"; capStyle: ShapePath.RoundCap
        PathAngleArc { centerX: ring.width / 2; centerY: ring.height / 2; radiusX: ring.width / 2 - ring.thickness / 2; radiusY: radiusX; startAngle: -90; sweepAngle: 360 * ring.value }
    }
}
