import QtQuick
import org.kde.plasma.plasmoid

WallpaperItem {
    id: root

    property real t: 0
    property point mouse: Qt.point(-10, -10)   // normalized 0..1, off-screen by default
    property point smooth: Qt.point(-10, -10)

    // Ease the shader's mouse toward the real pointer so motion feels fluid.
    FrameAnimation {
        running: true
        onTriggered: {
            root.t += frameTime
            root.smooth = Qt.point(
                root.smooth.x + (root.mouse.x - root.smooth.x) * 0.12,
                root.smooth.y + (root.mouse.y - root.smooth.y) * 0.12)
        }
    }

    Rectangle { anchors.fill: parent; color: "#05060d" }

    ShaderEffect {
        anchors.fill: parent
        property real time: root.t
        property vector2d mouse: Qt.vector2d(root.smooth.x, root.smooth.y)
        property vector2d res: Qt.vector2d(width, height)
        fragmentShader: Qt.resolvedUrl("../shaders/field.frag.qsb")
    }

    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.NoButton
        onPositionChanged: (m) => root.mouse = Qt.point(m.x / width, m.y / height)
        onExited: root.mouse = Qt.point(-10, -10)
    }
}
