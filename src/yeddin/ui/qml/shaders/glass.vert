#version 440
// Passes on where the fragment is in the window, so the glass shows what is behind it wherever it is moved.
layout(location = 0) in vec4 qt_Vertex;
layout(location = 1) in vec2 qt_MultiTexCoord0;
layout(location = 0) out vec2 qt_TexCoord0;
layout(location = 1) out vec2 behind;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
};
out gl_PerVertex { vec4 gl_Position; };

void main() {
    qt_TexCoord0 = qt_MultiTexCoord0;
    gl_Position = qt_Matrix * qt_Vertex;
    vec2 at = gl_Position.xy / gl_Position.w;
    behind = vec2(at.x * 0.5 + 0.5, 0.5 - at.y * 0.5);
}
