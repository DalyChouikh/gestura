#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 stride;  // one tap, 0..1
};
layout(binding = 1) uniform sampler2D source;

void main() {
    vec4 sum = vec4(0.0);
    float total = 0.0;
    for (int i = -6; i <= 6; ++i) {
        float w = exp(-float(i * i) / 14.0);
        sum += w * texture(source, clamp(qt_TexCoord0 + float(i) * stride, vec2(0.001), vec2(0.999)));
        total += w;
    }
    fragColor = sum / total * qt_Opacity;
}
