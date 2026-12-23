#version 440
// A slab of glass with a rounded edge, over the picture behind it.
//
// The surface is flat in the middle and curves down at the rim (a squircle profile). Light from the picture is bent by
// Snell's law where the surface is tilted, so the rim shows a squeezed, slightly rainbowed image of what lies further
// in, as a real lens does. The flat part only frosts. A thin line of light runs along the edges that face the light.
// Outside the slab, the same item draws its shadow.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 1) in vec2 behind;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 itemSize;   // the item, slab and shadow margin, in pixels
    float margin;    // room for the shadow around the slab
    float radius;
    vec2 stage;      // size of the picture, pixels
    vec4 tint;       // colour laid over the glass, alpha = how much
    vec2 light;      // direction the light comes from
    float bezel;     // width of the curved rim, pixels
    float depth;     // thickness of the glass, pixels
    float frost;     // 0 clear .. 1 frosted
    float glow;      // brightness of the rim
    float shade;     // strength of the shadow
};
layout(binding = 1) uniform sampler2D picture;
layout(binding = 2) uniform sampler2D blurred;

float slab(vec2 p, vec2 half_, float r) {
    vec2 q = abs(p) - half_ + r;
    return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - r;
}

vec3 seen(vec2 shift, float frosting) {
    vec2 uv = behind + shift / stage;
    uv = clamp(uv, vec2(0.001), vec2(0.999));
    return mix(texture(picture, uv).rgb, texture(blurred, uv).rgb, frosting);
}

void main() {
    vec2 px = qt_TexCoord0 * itemSize;
    vec2 half_ = itemSize * 0.5 - margin;
    vec2 p = px - itemSize * 0.5;
    float r = min(radius, min(half_.x, half_.y));
    float d = slab(p, half_, r);

    float inside = clamp(0.5 - d, 0.0, 1.0);
    float ds = slab(p - vec2(0.0, margin * 0.22), half_, r);
    float shadow = shade * exp(-max(ds, 0.0) * max(ds, 0.0) / (margin * margin * 0.16)) * (1.0 - inside);

    vec3 color = vec3(0.0);
    if (inside > 0.0) {
        const vec2 e = vec2(1.0, 0.0);
        vec2 out_ = normalize(vec2(slab(p + e.xy, half_, r) - slab(p - e.xy, half_, r),
                                   slab(p + e.yx, half_, r) - slab(p - e.yx, half_, r)) + 1e-6);
        float b = min(bezel, min(half_.x, half_.y));
        float t = clamp(-d / b, 0.02, 1.0);
        float k = 1.0 - pow(1.0 - t, 4.0);
        float height = pow(k, 0.25);
        float slope = pow(1.0 - t, 3.0) / pow(k, 0.75) * depth / b;
        vec3 normal = normalize(vec3(out_ * min(slope, 4.0), 1.0));

        float frosting = frost * mix(0.45, 1.0, smoothstep(0.0, 1.0, t));
        vec3 bent;
        for (int c = 0; c < 3; ++c) {  // red, green and blue bend by slightly different amounts
            vec3 ray = refract(vec3(0.0, 0.0, -1.0), normal, 1.0 / (1.47 + 0.035 * float(c)));
            vec2 shift = ray.xy / max(-ray.z, 0.2) * (height * depth + depth * 0.6);
            bent[c] = seen(shift, frosting)[c];
        }
        float grey = dot(bent, vec3(0.2126, 0.7152, 0.0722));
        color = mix(vec3(grey), bent, 1.35);
        color = mix(color, tint.rgb, tint.a);

        // the rim: brightest where it faces the light, and again on the far side, where the light leaves the glass
        float facing = dot(out_, normalize(light));
        float edge = smoothstep(-2.2, -0.4, d) * inside;
        float line = edge * (0.16 + 0.84 * pow(abs(facing), 2.5) * (facing > 0.0 ? 1.0 : 0.55));
        float sheen = (1.0 - t) * (1.0 - t) * max(facing, 0.0) * 0.22;
        color += glow * (line * 0.75 + sheen);
        color += (fract(sin(dot(px, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) / 160.0;  // no banding
    }
    fragColor = vec4(color * inside, inside + shadow) * qt_Opacity;
}
