import QtQuick
import QtQuick.Shapes

// The line of light along the edge of glass that has no picture behind it to bend.
Shape {
    id: rim
    property real radius: 28
    preferredRendererType: Shape.CurveRenderer
    ShapePath {
        strokeColor: "transparent"
        fillRule: ShapePath.OddEvenFill
        fillGradient: LinearGradient {
            x1: 0; y1: 0; x2: rim.width * 0.35; y2: rim.height
            GradientStop { position: 0.0; color: "#b0ffffff" }
            GradientStop { position: 0.35; color: "#30ffffff" }
            GradientStop { position: 0.75; color: "#22ffffff" }
            GradientStop { position: 1.0; color: "#70ffffff" }
        }
        PathRectangle { width: rim.width; height: rim.height; radius: Math.min(rim.radius, rim.height / 2) }
        PathRectangle { x: 1.2; y: 1.2; width: rim.width - 2.4; height: rim.height - 2.4; radius: Math.min(rim.radius, rim.height / 2) - 1.2 }
    }
}
