import QtQuick

// A slab of glass over `stage` (see glass.frag). Put it anywhere, move it, scale it: it always shows what is behind.
Item {
    id: glass

    required property Item stage          // GlassStage: the pictures behind the glass
    property real radius: Math.min(width, height) / 2
    property color tint: Theme.glass
    property real bezel: 16
    property real depth: 26
    property real frost: 1
    property real glow: 1
    property real shade: 0.42
    readonly property real margin: 34

    ShaderEffect {
        visible: glass.stage.accelerated
        anchors.fill: parent
        anchors.margins: -glass.margin
        blending: true
        vertexShader: "shaders/glass.vert.qsb"
        fragmentShader: "shaders/glass.frag.qsb"
        property vector2d itemSize: Qt.vector2d(width, height)
        property vector2d stage: Qt.vector2d(glass.stage.width, glass.stage.height)
        property real margin: glass.margin
        property real radius: glass.radius
        property color tint: glass.tint
        property vector2d light: glass.stage.light
        property real bezel: glass.bezel
        property real depth: glass.depth
        property real frost: glass.frost
        property real glow: glass.glow
        property real shade: glass.shade
        property var picture: glass.stage.picture
        property var blurred: glass.stage.blurred
    }

    // Without a graphics card, Qt draws no shaders: plain smoked glass.
    Rectangle {
        visible: !glass.stage.accelerated
        anchors.fill: parent
        radius: Math.min(glass.radius, height / 2)
        color: "#d9191c20"
        border { width: 1; color: "#33ffffff" }
    }
}
