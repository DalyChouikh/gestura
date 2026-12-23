import QtQuick

Text {
    property int weight: Font.Medium
    property real size: 14
    color: Theme.ink
    font.family: Theme.text
    font.pixelSize: size
    font.variableAxes: ({ "wght": weight })  // font.weight alone leaves a variable font at Regular
    font.letterSpacing: size * (size > 20 ? -0.02 : -0.006)
    renderType: Text.QtRendering
    elide: Text.ElideRight
}
