import QtQuick

// A hand of clear glass over `stage`: the glyph's blurred silhouette is taken for the surface (see glass_shape.frag).
Item {
    id: glass
    required property Item stage
    readonly property alias glyph: silhouette
    property alias pose: silhouette.pose
    property alias palm: silhouette.palm
    property alias duration: silhouette.duration
    property color tint: Qt.alpha(Theme.rest, 0.35)
    readonly property real roundness: width / 440 * 1.05

    Hand {
        id: silhouette
        anchors.fill: parent
        visible: !glass.stage.accelerated
    }
    ShaderEffectSource { id: outline; sourceItem: glass.stage.accelerated ? silhouette : null; visible: false; smooth: true }
    ShaderEffectSource {
        id: small
        sourceItem: glass.stage.accelerated ? silhouette : null
        visible: false
        smooth: true
        textureSize: Qt.size(Math.max(1, glass.width / 2), Math.max(1, glass.height / 2))
    }
    component Soften: Item {
        id: soften
        property var from
        property vector2d stride
        readonly property alias result: softened
        width: Math.max(1, Math.round(glass.width / 2))
        height: Math.max(1, Math.round(glass.height / 2))
        visible: glass.stage.accelerated
        ShaderEffect {
            id: pass
            anchors.fill: parent
            fragmentShader: "shaders/blur.frag.qsb"
            property var source: soften.from
            property vector2d stride: soften.stride
        }
        ShaderEffectSource { id: softened; sourceItem: pass; hideSource: true; visible: false; smooth: true }
    }
    Soften { id: across; from: small; stride: Qt.vector2d(glass.roundness / width, 0) }
    Soften { id: down; from: across.result; stride: Qt.vector2d(0, glass.roundness / height) }

    ShaderEffect {
        anchors.fill: parent
        visible: glass.stage.accelerated
        vertexShader: "shaders/glass.vert.qsb"
        fragmentShader: "shaders/glass_shape.frag.qsb"
        property vector2d itemSize: Qt.vector2d(width, height)
        property vector2d stage: Qt.vector2d(glass.stage.width, glass.stage.height)
        property vector2d light: glass.stage.light
        property color tint: glass.tint
        property real bend: glass.width / 440 * 46
        property var picture: glass.stage.picture
        property var blurred: glass.stage.blurred
        property var shape: outline
        property var relief: down.result
    }
}
