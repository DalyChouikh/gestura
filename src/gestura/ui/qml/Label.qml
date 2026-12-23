import QtQuick

Text {
    property int weight: Font.Medium
    property real size: 14
    color: Theme.ink
    font.family: Theme.text
    font.pixelSize: size
    font.weight: weight
    font.letterSpacing: size * (size > 20 ? -0.02 : -0.006)
    renderType: Text.QtRendering
    elide: Text.ElideRight
}
