import QtQuick
import QtQuick.Effects
import QtQuick.Shapes
import Gestura
import "../../src/gestura/ui/qml"

// The demo film. Everything is a function of `t`, in seconds, so tools/make_demo.py can draw it frame by frame.
Window {
    id: film
    property real t: 0
    property string shots                      // folder of the app's own pictures
    property bool tall: height > width
    readonly property real u: tall ? width / 1080 : width / 1920
    visible: true
    color: "#0b0d0f"
    flags: Qt.FramelessWindowHint

    // --------------------------------------------------------------------------------------------- time
    // scenes: [start, end]
    readonly property var cold: [0.0, 2.9]
    readonly property var hello: [2.9, 5.6]
    readonly property var desk: [5.6, 11.4]
    readonly property var kitchen: [11.4, 15.6]
    readonly property var talk: [15.6, 20.0]
    readonly property var couch: [20.0, 23.2]
    readonly property var app: [23.2, 28.0]
    readonly property var end: [28.0, 32.0]

    function clamp(x, a, b) { return Math.max(a, Math.min(b, x)) }
    function mix(a, b, k) { return a + (b - a) * k }
    function lin(a, b) { return clamp((t - a) / (b - a), 0, 1) }
    function glide(a, b) { const x = lin(a, b); return x * x * x * (10 - 15 * x + 6 * x * x) }      // how a hand moves
    function settle(a, d) { const x = (t - a) / d; return x <= 0 ? 0 : 1 - Math.exp(-5.2 * x) * Math.cos(5.4 * x) }  // a spring
    function shown(s) { return Math.min(lin(s[0], s[0] + 0.45), 1 - lin(s[1] - 0.35, s[1])) }
    function within(s) { return t >= s[0] - 0.01 && t < s[1] }

    // ------------------------------------------------------------------------------------- the cursor and the hand
    readonly property real d: t - desk[0]
    readonly property point cursor: {
        const a = Qt.point(170, 520), tile = Qt.point(252, 226), folder = Qt.point(735, 262), page = Qt.point(500, 470)
        const k1 = glide(desk[0] + 0.5, desk[0] + 1.6), k2 = glide(desk[0] + 2.1, desk[0] + 3.4), k3 = glide(desk[0] + 3.9, desk[0] + 4.8)
        let x = mix(a.x, tile.x, k1), y = mix(a.y, tile.y, k1) - 40 * Math.sin(Math.PI * k1)
        x = mix(x, folder.x, k2); y = mix(y, folder.y, k2) - 60 * Math.sin(Math.PI * k2)
        x = mix(x, page.x, k3); y = mix(y, page.y, k3) + 30 * Math.sin(Math.PI * k3)
        return Qt.point(x, y)
    }
    readonly property bool dragging: d > 1.95 && d < 3.55
    readonly property bool clicking: d > 5.0 && d < 5.25
    readonly property real page: 430 * settle(kitchen[0] + 1.0, 1.5) + 330 * settle(kitchen[0] + 2.3, 1.5)
    readonly property real slide: 1 - Math.pow(1 - lin(talk[0] + 1.55, talk[0] + 2.45), 4)
    readonly property real loud: 0.32 + 0.44 * glide(couch[0] + 0.7, couch[0] + 2.2)
    readonly property point sway: {
        if (within(desk)) return Qt.point((cursor.x - 450) * 0.16, (cursor.y - 330) * 0.2)
        if (within(kitchen)) return Qt.point(0, 60 - 130 * glide(kitchen[0] + 0.9, kitchen[0] + 1.5) + 130 * glide(kitchen[0] + 1.75, kitchen[0] + 2.15) - 130 * glide(kitchen[0] + 2.2, kitchen[0] + 2.8))
        if (within(talk)) return Qt.point(0, 95 - 150 * glide(talk[0] + 1.4, talk[0] + 1.75) + 65 * glide(talk[0] + 2.2, talk[0] + 2.9))
        if (within(couch)) return Qt.point(0, -14 * Math.sin((t - couch[0]) * 3))
        return Qt.point(0, 0)
    }
    readonly property bool demo: t >= desk[0] && t < app[0]
    readonly property real aside: glide(desk[0] - 0.55, desk[0] + 0.35) * (1 - glide(app[0] - 0.4, app[0] + 0.3))
    readonly property real mode: within(kitchen) || within(desk) ? 0 : within(talk) ? 1 : 2

    GlassStage {
        id: stage
        anchors.fill: parent
        light: Qt.vector2d(-0.5 + 0.25 * Math.sin(film.t * 0.4), -0.85)
        ShaderEffect {
            anchors.fill: parent
            fragmentShader: "../../src/gestura/ui/qml/shaders/ridges.frag.qsb"
            property vector2d size: Qt.vector2d(width / film.u / 1.7, height / film.u / 1.7)
            property vector2d light: stage.light
            property color one: Theme.mouse
            property color two: Theme.swipe
            property color three: Theme.hold
            property real lamps: film.mix(0.25, 1.25, film.glide(film.hello[0] - 0.2, film.hello[0] + 1.4))
            property real trouble: 0
            property real wave: film.t > film.hello[0] + 0.5 ? film.clamp(film.glide(film.hello[0] + 0.5, film.hello[0] + 3.2), 0, 1) : 1
            property real time: 40
        }
    }

    component Rounded: MultiEffect {
        id: rounded
        property real radius
        maskEnabled: true
        maskThresholdMin: 0.5
        maskSpreadAtMin: 1
        maskSource: ShaderEffectSource {
            smooth: true
            hideSource: true
            sourceItem: Rectangle { parent: rounded; width: rounded.width; height: rounded.height; radius: rounded.radius; antialiasing: true }
        }
    }

    // --------------------------------------------------------------------------------------------------- the hand
    GlassHand {
        id: hand
        Component.onCompleted: glyph.objectName = "glyph"
        stage: stage
        readonly property real big: (film.tall ? 760 : 760) * film.u
        readonly property real small: (film.tall ? 470 : 560) * film.u
        width: film.mix(big, small, film.aside)
        height: width
        palm: width * 0.30
        readonly property real cx: film.mix(film.width / 2, film.tall ? film.width / 2 : 330 * film.u, film.aside)
        readonly property real cy: film.mix(film.height * (film.tall ? 0.46 : 0.45), film.tall ? 1085 * film.u : 640 * film.u, film.aside)
        x: cx - width / 2 + film.sway.x * film.u * film.aside
        y: cy - height / 2 + (film.tall ? 16 + film.sway.y * 0.55 : film.sway.y) * film.u * film.aside + (1 - film.settle(film.hello[0], 1.0)) * 60 * film.u
        opacity: film.lin(film.hello[0], film.hello[0] + 0.5) * (1 - film.lin(film.app[0] - 0.35, film.app[0]))
        visible: opacity > 0
    }

    // ------------------------------------------------------------------------------------------------- the screen
    Item {
        id: monitor
        readonly property real k: (film.tall ? 0.96 : 1.21) * film.u       // its 1000 x 625 units, in pixels
        width: 1000 * k
        height: 625 * k
        x: film.tall ? (film.width - width) / 2 : film.width - width - 80 * film.u
        y: (film.tall ? 268 : 190) * film.u + (1 - film.settle(film.desk[0] - 0.15, 0.9)) * 70 * film.u
        opacity: film.lin(film.desk[0] - 0.15, film.desk[0] + 0.35) * (1 - film.lin(film.app[0] - 0.35, film.app[0]))
        visible: opacity > 0

        Glass { anchors { fill: parent; margins: -12 * film.u } stage: stage; radius: 40 * film.u; bezel: 22 * film.u; depth: 34 * film.u; tint: "#30101418"; shade: 0.6 }

        Item {
            id: inside
            width: 1000; height: 625
            scale: monitor.k
            transformOrigin: Item.TopLeft
            clip: true
            layer.enabled: true
            layer.smooth: true
            layer.textureSize: Qt.size(monitor.width, monitor.height)
            layer.effect: Rounded { radius: 26 }

            // 1: a desktop
            Rectangle {
                anchors.fill: parent
                visible: film.t < film.kitchen[0] + 0.7
                gradient: Gradient { orientation: Gradient.Vertical; GradientStop { position: 0; color: "#1d3b46" } GradientStop { position: 1; color: "#0f1f2b" } }
                component File: Item {
                    property string name
                    property color tone: "#dfe7ea"
                    default property alias face: faceSlot.data
                    width: 120; height: 150
                    Rectangle { id: faceSlot; width: 96; height: 96; x: 12; radius: 16; color: parent.tone; clip: true }
                    Label { anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 18 } text: parent.name; size: 17 }
                }
                File { x: 60; y: 330; name: "Notes"; tone: "#f3efe2"
                    Column { x: 16; y: 20; spacing: 10; Repeater { model: [60, 48, 64, 40]; Rectangle { required property int modelData; width: modelData; height: 6; radius: 3; color: "#9a937c" } } }
                }
                // the folder the picture goes into
                Item {
                    id: folder
                    x: 665; y: 190; width: 150; height: 160
                    readonly property real hit: film.settle(film.desk[0] + 3.55, 0.7) - film.settle(film.desk[0] + 3.75, 0.9)
                    scale: 1 + 0.12 * hit + (film.dragging && film.d > 3.1 ? 0.06 * film.lin(film.desk[0] + 3.1, film.desk[0] + 3.3) : 0)
                    Rectangle { x: 15; y: 4; width: 58; height: 30; radius: 9; color: "#5bb8c9" }
                    Rectangle { x: 15; y: 18; width: 120; height: 88; radius: 13; color: "#5bb8c9" }
                    Rectangle { x: 15; y: 34; width: 120; height: 72; radius: 13; color: "#7fd3e0" }
                    Label { anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 18 } text: "Holidays"; size: 17 }
                }
                // the page that opens next
                Rectangle {
                    id: recipe
                    x: 440; y: 400; width: 120; height: 150; radius: 12; color: "transparent"
                    scale: film.clicking ? 0.93 : 1
                    Rectangle { x: 12; width: 96; height: 96; radius: 16; color: "#f0b36b"
                        Rectangle { anchors.centerIn: parent; width: 62; height: 62; radius: 31; color: "#fbe3bd" }
                        Rectangle { anchors.centerIn: parent; width: 40; height: 40; radius: 20; color: "#d8893a" } }
                    Label { anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 18 } text: "Focaccia"; size: 17 }
                }
                // the picture being carried
                Item {
                    readonly property real gone: film.lin(film.desk[0] + 3.55, film.desk[0] + 3.8)
                    readonly property real held: film.settle(film.desk[0] + 1.95, 0.5) * (1 - gone)
                    width: 120; height: 150
                    x: 192 + (film.d > 1.95 ? Math.min(film.cursor.x, 735) - 252 : 0)
                    y: 170 + (film.d > 1.95 ? (film.d < 3.55 ? film.cursor.y : 262) - 226 : 0)
                    scale: (1 + 0.08 * held) * (1 - 0.85 * gone)
                    rotation: -5 * held * (1 - film.lin(film.desk[0] + 3.0, film.desk[0] + 3.4))
                    opacity: 1 - gone
                    Rectangle { x: 12 + 4; y: 12 * parent.held; width: 96; height: 96; radius: 16; color: "#50000000"; opacity: parent.held; scale: 1.06 }
                    Rectangle { x: 12; width: 96; height: 96; radius: 16; clip: true
                        gradient: Gradient { GradientStop { position: 0; color: "#ffb27a" } GradientStop { position: 0.55; color: "#f27f86" } GradientStop { position: 1; color: "#5c4f86" } }
                        Rectangle { x: 56; y: 20; width: 22; height: 22; radius: 11; color: "#fff1cf" } }
                    Shape { x: 12; width: 96; height: 96; preferredRendererType: Shape.CurveRenderer
                        ShapePath { strokeColor: "transparent"; fillColor: "#3b3563"; startX: 0; startY: 74; PathLine { x: 30; y: 48 } PathLine { x: 52; y: 68 } PathLine { x: 68; y: 56 } PathLine { x: 96; y: 78 } PathLine { x: 96; y: 82 } PathArc { x: 82; y: 96; radiusX: 14; radiusY: 14 } PathLine { x: 14; y: 96 } PathArc { x: 0; y: 82; radiusX: 14; radiusY: 14 } } }
                    Label { anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 18 } text: "Beach"; size: 17; opacity: 1 - parent.held }
                }
            }

            // 2: a recipe
            Rectangle {
                id: recipePage
                readonly property real open: film.settle(film.kitchen[0] - 0.25, 0.8)
                visible: film.t > film.kitchen[0] - 0.25 && film.t < film.talk[0] + 0.4
                width: 1000; height: 625; color: "#faf6ee"; clip: true
                transformOrigin: Item.Center
                x: (1 - open) * (500 - 500) ; y: (1 - open) * 140
                scale: film.mix(0.12, 1, Math.min(open, 1)); radius: 60 * (1 - Math.min(open, 1)); opacity: film.lin(film.kitchen[0] - 0.25, film.kitchen[0] - 0.1)
                Item {
                    width: parent.width; y: -film.page
                    Rectangle { width: 1000; height: 330; color: "#e9a75c"; clip: true
                        Rectangle { x: 210; y: 40; width: 580; height: 580; radius: 90; color: "#d98b3d"; rotation: -8
                            Repeater { model: 26; Rectangle { required property int index; x: 40 + (index * 137) % 480; y: 30 + (index * 211) % 300; width: 26 + index % 4 * 9; height: width; radius: width / 2; color: index % 3 ? "#f3c27c" : "#8a9a4e" } } }
                    }
                    component Line: Text { color: "#3a3128"; font.family: Theme.text; font.pixelSize: 27; lineHeight: 1.35; wrapMode: Text.WordWrap; width: 820; x: 90 }
                    Text { x: 88; y: 362; text: "Focaccia"; color: "#2a2119"; font.family: Theme.text; font.pixelSize: 74; font.variableAxes: ({ "wght": 700 }); font.letterSpacing: -2.4 }
                    Line { y: 466; text: "500 g flour, 400 g water, 10 g salt, 3 g yeast, olive oil"; color: "#8a6a3c" }
                    Line { y: 540; text: "Mix everything until no dry flour is left. Cover the bowl and wait half an hour." }
                    Line { y: 650; text: "Wet your hands. Fold the dough over itself four times, then let it rest again. Do this three times." }
                    Line { y: 770; text: "Oil a tray generously and tip the dough in. Leave it until it reaches the corners." }
                    Line { y: 880; text: "Press your fingertips all the way down. More oil, flaky salt, rosemary." }
                    Line { y: 990; text: "220 °C, 25 minutes, until the edges are dark." }
                    Rectangle { x: 90; y: 1110; width: 820; height: 240; radius: 24; color: "#d98b3d"
                        Repeater { model: 30; Rectangle { required property int index; x: 24 + (index * 137) % 750; y: 18 + (index * 71) % 180; width: 22 + index % 4 * 8; height: width; radius: width / 2; color: index % 3 ? "#f3c27c" : "#8a9a4e" } } }
                }
            }

            // 3: a talk
            Item {
                visible: film.t > film.talk[0] - 0.1 && film.t < film.couch[0] + 0.4
                opacity: film.lin(film.talk[0] - 0.1, film.talk[0] + 0.3)
                width: 1000; height: 625
                Rectangle { y: -625 * film.slide; width: 1000; height: 626; color: "#f2f4f5"
                    Text { x: 80; y: 190; width: 860; text: "A hand has\n27 bones."; color: "#14181b"; font.family: Theme.text; font.pixelSize: 118; font.variableAxes: ({ "wght": 700 }); font.letterSpacing: -4.6; lineHeight: 0.98 } }
                Rectangle { y: 625 - 625 * film.slide; width: 1000; height: 626; color: "#10241f"
                    Text { x: 80; y: 190; width: 560; text: "21 points\nread it."; color: "#eafff7"; font.family: Theme.text; font.pixelSize: 104; font.variableAxes: ({ "wght": 700 }); font.letterSpacing: -4; lineHeight: 0.98 }
                    Item { x: 552; y: 110; width: 330; height: 420
                        Repeater { model: film.points
                            Rectangle { required property var modelData; required property int index
                                readonly property real k: film.settle(film.talk[0] + 1.9 + index * 0.035, 0.5)
                                x: 165 + modelData[0] * 190 - width / 2; y: 400 + modelData[1] * 190 - height / 2; width: 17; height: 17; radius: 9; color: Theme.mouse; scale: k; opacity: Math.min(1, k * 2) } } }
                }
            }

            // 4: music
            Rectangle {
                visible: film.t > film.couch[0] - 0.1
                opacity: film.lin(film.couch[0] - 0.1, film.couch[0] + 0.3)
                width: 1000; height: 625
                gradient: Gradient { GradientStop { position: 0; color: "#1b2237" } GradientStop { position: 1; color: "#10131f" } }
                Item { anchors.centerIn: parent; anchors.verticalCenterOffset: -46; width: 330; height: 330
                    Repeater { model: 9
                        Rectangle { required property int index; anchors.centerIn: parent
                            readonly property real beat: 0.5 + 0.5 * Math.sin(film.t * 7.2 - index * 0.7)
                            width: 60 + index * 34 + beat * 26 * film.loud; height: width; radius: width / 2; color: "transparent"
                            border { width: 5; color: Qt.alpha(Qt.tint("#8fc3ff", Qt.alpha("#ffc979", index / 9)), 0.95 - index * 0.09) } } } }
                Rectangle { x: 270; y: 528; width: 460; height: 16; radius: 8; color: "#2effffff"
                    Rectangle { width: parent.width * film.loud; height: 16; radius: 8; color: "white" } }
            }

            // the cursor, and the click
            Item {
                visible: film.t < film.kitchen[0]
                x: film.cursor.x; y: film.cursor.y
                Rectangle { anchors.centerIn: parent; readonly property real k: film.lin(film.desk[0] + 1.95, film.desk[0] + 2.4); width: 40 + 90 * k; height: width; radius: width / 2; color: "transparent"; border { width: 5; color: Theme.mouse } opacity: k > 0 ? 1 - k : 0 }
                Rectangle { anchors.centerIn: parent; readonly property real k: film.lin(film.desk[0] + 5.0, film.desk[0] + 5.45); width: 40 + 90 * k; height: width; radius: width / 2; color: "transparent"; border { width: 5; color: Theme.mouse } opacity: k > 0 ? 1 - k : 0 }
                Shape { preferredRendererType: Shape.CurveRenderer; scale: 1.9; transformOrigin: Item.TopLeft
                    ShapePath { strokeColor: "#101418"; strokeWidth: 1.6; fillColor: "white"; joinStyle: ShapePath.RoundJoin
                        PathSvg { path: "M0 0 L0 19.5 L4.6 15.4 L7.6 22.2 L11 20.7 L8 14 L14.2 13.7 Z" } } }
            }
        }
    }

    // --------------------------------------------------------------------------------------------- the app itself
    Item {
        id: product
        readonly property real k: film.settle(film.app[0], 1.0)
        opacity: film.shown(film.app)
        visible: opacity > 0
        anchors.horizontalCenter: parent.horizontalCenter
        width: (film.tall ? 980 : 1130) * film.u
        height: width * 720 / 1040
        y: (film.tall ? 400 : 215) * film.u + (1 - k) * 90 * film.u
        scale: 0.94 + 0.06 * k
        Glass { anchors { fill: parent; margins: -12 * film.u } stage: stage; radius: 40 * film.u; bezel: 22 * film.u; depth: 34 * film.u; tint: "#30101418"; shade: 0.6 }
        Item {
            anchors.fill: parent
            layer.enabled: true
            layer.smooth: true
            layer.effect: Rounded { radius: 28 * film.u }
        Repeater {
            model: [{ file: "live1", from: 0 }, { file: "live3", from: 1.7 }, { file: "live4", from: 3.1 }]
            Image {
                required property var modelData
                anchors.fill: parent
                source: film.shots + "/" + modelData.file + ".jpg"
                smooth: true; mipmap: true
                opacity: modelData.from === 0 ? 1 : film.lin(film.app[0] + modelData.from, film.app[0] + modelData.from + 0.35)
            }
        }
        }
    }

    // ------------------------------------------------------------------------------------------------- the words
    component Say: Text {
        property var scene
        property real size: 76 * film.u
        property real late: 0
        readonly property real k: film.settle(scene[0] + 0.1 + late, 0.9)
        color: Theme.ink
        font.family: Theme.text
        property int weight: Font.DemiBold
        font.variableAxes: ({ "wght": weight })
        font.pixelSize: size
        font.letterSpacing: -0.032 * size
        lineHeight: 1.04
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        opacity: Math.min(film.lin(scene[0] + 0.1 + late, scene[0] + 0.55 + late), 1 - film.lin(scene[1] - 0.35, scene[1] - 0.05))
        visible: opacity > 0
        transform: Translate { y: (1 - k) * 26 * film.u }
    }
    Say { scene: film.cold; anchors.centerIn: parent; width: 900 * film.u; text: "It was cold." ; size: 96 * film.u; anchors.verticalCenterOffset: -56 * film.u }
    Say { scene: film.cold; late: 0.9; anchors.centerIn: parent; anchors.verticalCenterOffset: 62 * film.u; width: 980 * film.u; text: "The mouse was over there."; color: Theme.soft; size: 58 * film.u }
    Say { scene: film.hello; late: 0.5; anchors.horizontalCenter: parent.horizontalCenter; y: film.height * (film.tall ? 0.76 : 0.82); width: parent.width * 0.9; text: "So my hand became the mouse."; size: 64 * film.u }

    component Side: Say {
        horizontalAlignment: film.tall ? Text.AlignHCenter : Text.AlignLeft
        x: film.tall ? 60 * film.u : 96 * film.u
        y: film.tall ? 118 * film.u : 196 * film.u
        width: film.tall ? 960 * film.u : 500 * film.u
        size: (film.tall ? 72 : 70) * film.u
    }
    Side { scene: [film.desk[0], film.desk[0] + 1.9]; text: "Point." }
    Side { scene: [film.desk[0] + 1.8, film.desk[0] + 3.75]; text: "Pinch to grab." }
    Side { scene: [film.desk[0] + 3.65, film.desk[1] + 0.1]; text: "Pinch to click." }
    Side { scene: film.kitchen; text: film.tall ? "With flour on your hands." : "With flour\non your hands." }
    Side { scene: film.talk; text: film.tall ? "In front of a class." : "In front\nof a class." }
    Side { scene: film.couch; text: film.tall ? "Under a blanket." : "Under\na blanket." }
    Say { scene: film.app; anchors.horizontalCenter: parent.horizontalCenter; y: (film.tall ? 150 : 84) * film.u; width: (film.tall ? 960 : 1500) * film.u; text: film.tall ? "One webcam.\nNothing leaves the computer." : "One webcam. Nothing leaves the computer."; size: 62 * film.u }

    // --------------------------------------------------------------------------------------------------- the end
    Item {
        anchors.centerIn: parent
        width: 900 * film.u; height: 560 * film.u
        opacity: film.lin(film.end[0], film.end[0] + 0.5)
        visible: opacity > 0
        Image {
            anchors.horizontalCenter: parent.horizontalCenter
            source: "../../src/gestura/ui/assets/icon.png"
            width: 250 * film.u; height: width; smooth: true; mipmap: true
            scale: 0.8 + 0.2 * film.settle(film.end[0], 0.9)
        }
        Say { scene: [film.end[0] + 0.2, 99]; anchors.horizontalCenter: parent.horizontalCenter; y: 286 * film.u; text: "Gestura"; size: 112 * film.u }
        Say { scene: [film.end[0] + 0.6, 99]; anchors.horizontalCenter: parent.horizontalCenter; y: 440 * film.u; text: "github.com/DalyChouikh/gestura"; size: 38 * film.u; weight: Font.Medium; font.letterSpacing: 0; color: Theme.soft }
    }

    property var points: []
}
