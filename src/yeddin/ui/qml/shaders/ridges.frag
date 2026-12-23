#version 440
// The empty stage: the ridges of a palm print, engraved in a dark surface and lit by lamps in the colours of the modes.
// Fine lines make the glass over them visible: they bend at its rim.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 size;
    vec2 light;
    float time;
    float wave;    // a ripple running outwards, 0..1; at 1 it is gone
    float trouble; // 1: everything turns to the colour of an error
    float lamps;   // brightness of the coloured light
    vec4 one;
    vec4 two;
    vec4 three;
};

float hash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}

// Distance to the core of the print, in units of the window's shape, bent as skin is.
float print(vec2 p) {
    float t = time * 0.035;
    vec2 q = p + 0.34 * (vec2(noise(p * 1.1 + t), noise(p * 1.1 + vec2(5.2, 1.3) - t)) - 0.5)
               + 0.05 * (vec2(noise(p * 3.0 + 9.0), noise(p * 3.0 + 17.0)) - 0.5);
    float loop = length(vec2(q.x * 1.12, q.y < 0.0 ? q.y : q.y * 0.62));  // arches above, long strands below
    float ring = wave * 2.6;
    loop += 0.045 * exp(-pow((length(p) - ring) * 5.0, 2.0)) * (1.0 - wave);
    return loop;
}

void main() {
    vec2 px = (qt_TexCoord0 - vec2(0.5, 0.44)) * size;
    vec2 p = px / 420.0;
    float f = print(p) * 30.0;
    vec2 slope = vec2(dFdx(f), dFdy(f));
    float steep = max(length(slope), 1e-4);              // ridges per pixel
    float crest = abs(fract(f) - 0.5) * 2.0;              // 1 between two ridges, 0 on one
    float line = 1.0 - smoothstep(0.10, 0.10 + 2.6 * steep, crest);
    vec2 dir = slope / steep;

    // three lamps in the colours of the modes, far apart, and a neutral one over the hand
    vec2 d1 = p - vec2(-1.15, -0.55), d2 = p - vec2(1.20, -0.35), d3 = p - vec2(0.15, 1.25);
    float l1 = exp(-dot(d1, d1) * 0.62), l2 = exp(-dot(d2, d2) * 0.62), l3 = exp(-dot(d3, d3) * 0.85);
    vec3 bad = vec3(1.0, 0.50, 0.42);
    vec3 c1 = mix(one.rgb, bad, trouble), c2 = mix(two.rgb, bad, trouble), c3 = mix(three.rgb, bad, trouble);
    float pool = exp(-dot(p, p) * 1.15);

    vec3 color = vec3(0.046, 0.050, 0.056) + pool * vec3(0.085, 0.092, 0.100);
    color += (l1 * c1 + l2 * c2 + l3 * c3) * 0.115 * lamps;
    // the engraving: seen under the lamp, brighter where a ridge faces a light
    float facing = 0.35 + 0.65 * abs(dot(dir, normalize(light)));
    float seen = exp(-dot(p, p) * 1.9) * 0.20 + (l1 + l2 + l3) * 0.028;
    float ring = exp(-pow((length(p) - wave * 2.6) * 4.0, 2.0)) * (1.0 - wave) * 0.22;
    vec3 ink = mix(vec3(0.92, 0.96, 1.0), (l1 * c1 + l2 * c2 + l3 * c3) / max(l1 + l2 + l3, 1e-3), 0.55);
    color += ink * line * facing * (seen + ring);
    color += (hash(px + 0.5) - 0.5) / 180.0;
    fragColor = vec4(color, 1.0) * qt_Opacity;
}
