import QtQuick

// Shows `content` and keeps two pictures of it for the glass on top: as it is, and blurred.
Item {
    id: stage

    default property alias content: scene.data
    property vector2d light: Qt.vector2d(-0.5, -0.85)
    readonly property bool accelerated: GraphicsInfo.api !== GraphicsInfo.Software && GraphicsInfo.api !== GraphicsInfo.Unknown
    readonly property alias picture: sharp
    readonly property var blurred: last.result

    Item { id: scene; anchors.fill: parent }

    ShaderEffectSource {
        id: sharp
        anchors.fill: parent
        sourceItem: stage.accelerated ? scene : null
        hideSource: stage.accelerated
        visible: stage.accelerated
        smooth: true
    }

    component Pass: Item {
        id: pass
        property var from
        property vector2d stride
        readonly property alias result: grab
        width: Math.max(1, Math.round(stage.width / 4))
        height: Math.max(1, Math.round(stage.height / 4))
        ShaderEffect {
            id: effect
            anchors.fill: parent
            fragmentShader: "shaders/blur.frag.qsb"
            property var source: pass.from
            property vector2d stride: pass.stride
        }
        ShaderEffectSource { id: grab; sourceItem: effect; hideSource: true; visible: false; smooth: true }
    }

    ShaderEffectSource {
        id: small
        sourceItem: stage.accelerated ? scene : null
        textureSize: Qt.size(Math.max(1, stage.width / 4), Math.max(1, stage.height / 4))
        visible: false
        smooth: true
    }
    Pass { id: across; visible: stage.accelerated; from: small; stride: Qt.vector2d(1.35 / width, 0) }
    Pass { id: down; visible: stage.accelerated; from: across.result; stride: Qt.vector2d(0, 1.35 / height) }
    Pass { id: again; visible: stage.accelerated; from: down.result; stride: Qt.vector2d(1.9 / width, 0) }
    Pass { id: last; visible: stage.accelerated; from: again.result; stride: Qt.vector2d(0, 1.9 / height) }
}
