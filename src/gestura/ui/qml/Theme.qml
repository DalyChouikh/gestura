pragma Singleton
import QtQuick

QtObject {
    readonly property color ink: "#f5f7f9"
    readonly property color soft: "#b9ffffff"
    readonly property color faint: "#73ffffff"
    readonly property color fill: "#1fffffff"      // a control's body on glass
    readonly property color fillHover: "#33ffffff"
    readonly property color glass: "#7a14171b"     // the tint of dark glass
    readonly property color onAccent: "#0b1210"

    readonly property color mouse: "#7ee6bd"
    readonly property color swipe: "#8fc3ff"
    readonly property color hold: "#ffc979"
    readonly property color rest: "#e4e8ec"
    readonly property color bad: "#ff8f7d"

    readonly property string text: textFont.status === FontLoader.Ready ? textFont.name : "Segoe UI"
    property FontLoader textFont: FontLoader { source: "../assets/fonts/InterVariable.ttf" }

    // The accent of a mode; while a pose is held to leave it, the colour of waiting.
    function accent(mode, hold) {
        if (hold > 0) return Theme.hold
        return mode === "mouse" ? mouse : mode === "swipe" ? swipe : rest
    }
}
