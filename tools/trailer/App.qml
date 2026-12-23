import QtQuick
import QtQuick.Effects
import Yeddin
import "../../src/yeddin/ui/qml"

// The two parts of the trailer that show the real thing: the app's window, and the last card. Everything is a function
// of `t`, in the film's seconds, so tools/make_trailer.py can draw it frame by frame.
Window {
    id: film
    property real t: 0
    property string shots                      // folder of the app's own pictures
    property var line                          // timeline.json
    readonly property bool tall: height > width
    readonly property real u: tall ? width / 1080 : width / 1920
    readonly property real beat: 60 / line.bpm.king
    readonly property real app: line.at.app
    readonly property real card: line.at.card
    readonly property bool last: t > card - 1
    visible: true
    color: "#0b0d0f"
    flags: Qt.FramelessWindowHint

    function clamp(x, a, b) { return Math.max(a, Math.min(b, x)) }
    function mix(a, b, k) { return a + (b - a) * k }
    function lin(a, b) { return clamp((t - a) / (b - a), 0, 1) }
    function out(a, b) { return 1 - Math.pow(1 - lin(a, b), 3) }
    function settle(a, d) { const x = (t - a) / d; return x <= 0 ? 0 : 1 - Math.exp(-5.2 * x) * Math.cos(5.4 * x) }  // a spring
    readonly property real pulse: last ? 0 : Math.exp(-4.2 * (((t - app) / beat) % 1 + 1) % 1)

    GlassStage {
        id: stage
        anchors.fill: parent
        light: Qt.vector2d(-0.5 + 0.25 * Math.sin(film.t * 0.6), -0.85)
        ShaderEffect {
            anchors.fill: parent
            fragmentShader: "../../src/yeddin/ui/qml/shaders/ridges.frag.qsb"
            property vector2d size: Qt.vector2d(width / film.u / 1.7, height / film.u / 1.7)
            property vector2d light: stage.light
            property color one: film.last ? Theme.mouse : "#a24bff"
            property color two: film.last ? Theme.swipe : "#2fd0ff"
            property color three: film.last ? Theme.hold : "#ff5c9a"
            property real lamps: film.last ? 1.0 * film.out(film.card, film.card + 1.4) : 1.15 + 0.5 * film.pulse
            property real trouble: 0
            property real wave: film.last ? film.out(film.card, film.card + 2.2) : film.lin(film.app - 0.1, film.app + 1.6)
            property real time: 40 + (film.last ? 0.25 * (film.t - film.card) : 0.9 * (film.t - film.app))
        }
    }

    // --- the app's window ----------------------------------------------------------------------------------------
    Item {
        id: product
        visible: !film.last
        readonly property real k: film.settle(film.app, 1.05)
        readonly property real drift: film.lin(film.app, film.app + 6 * film.beat)
        anchors.horizontalCenter: parent.horizontalCenter
        width: (film.tall ? 960 : 1130) * film.u
        height: width * 720 / 1040
        y: (film.tall ? 430 : 222) * film.u + (1 - k) * 130 * film.u
        scale: (0.8 + 0.2 * k) * (1 + 0.035 * drift + 0.006 * film.pulse)
        transform: [
            Rotation { origin.x: product.width / 2; origin.y: product.height / 2; axis { x: 0; y: 1; z: 0 } angle: 34 * (1 - product.k) - 7 + 10 * product.drift },
            Rotation { origin.x: product.width / 2; origin.y: product.height / 2; axis { x: 1; y: 0; z: 0 } angle: 14 * (1 - product.k) + 3 }
        ]
        Rectangle { anchors { fill: parent; margins: -11 * film.u } radius: 38 * film.u; color: "#38ffffff"; border { width: Math.max(1, 1.5 * film.u); color: "#8cffffff" } antialiasing: true }
        Item {
            anchors.fill: parent
            layer.enabled: true
            layer.smooth: true
            layer.effect: MultiEffect {
                maskEnabled: true
                maskThresholdMin: 0.5
                maskSpreadAtMin: 1
                maskSource: ShaderEffectSource {
                    smooth: true
                    hideSource: true
                    sourceItem: Rectangle { parent: product; width: product.width; height: product.height; radius: 28 * film.u; antialiasing: true }
                }
            }
            Repeater {
                model: ["live1", "live3", "live4"]
                Image {
                    required property string modelData
                    required property int index
                    readonly property real from: film.app + index * 2 * film.beat
                    width: parent.width; height: parent.height
                    source: film.shots + "/" + modelData + ".jpg"
                    smooth: true; mipmap: true
                    x: index ? (1 - film.out(from - 0.05, from + 0.3)) * width : 0      // like a page that was flicked
                }
            }
        }
    }

    // --- the words -----------------------------------------------------------------------------------------------
    component Say: Text {
        property real from
        property real size: 62 * film.u
        property int weight: Font.DemiBold
        readonly property real k: film.settle(from, 0.8)
        color: Theme.ink
        font { family: Theme.text; weight: weight; pixelSize: size; letterSpacing: -0.032 * size }
        lineHeight: 1.04
        horizontalAlignment: Text.AlignHCenter
        anchors.horizontalCenter: parent.horizontalCenter
        opacity: film.lin(from, from + 0.3)
        transform: Translate { y: (1 - k) * 26 * film.u }
    }
    Say { visible: !film.last; from: film.app + 0.06; y: (film.tall ? 150 : 74) * film.u; size: (film.tall ? 74 : 66) * film.u; text: film.tall ? "One webcam.\nNothing leaves the computer." : "One webcam. Nothing leaves the computer." }

    Item {
        visible: film.last
        anchors.centerIn: parent
        width: parent.width; height: 640 * film.u
        Image {
            anchors.horizontalCenter: parent.horizontalCenter
            source: "../../src/yeddin/ui/assets/icon.png"
            width: 250 * film.u; height: width; smooth: true; mipmap: true
            scale: film.settle(film.card, 0.8)
            opacity: film.lin(film.card, film.card + 0.12)
        }
        Say { from: film.card + 0.3; y: 284 * film.u; size: 118 * film.u; text: "Yeddin" }
        Say { from: film.card + 0.8; y: 444 * film.u; size: 46 * film.u; text: "Free for Windows, macOS and Linux" }
        Say { from: film.card + 1.3; y: 530 * film.u; size: 36 * film.u; weight: Font.Medium; color: Theme.soft; font.letterSpacing: 0; text: "github.com/DalyChouikh/yeddin" }
    }
    Rectangle { anchors.fill: parent; color: "black"; opacity: film.last ? film.lin(film.line.end - 0.35, film.line.end - 0.03) : 0 }
}
