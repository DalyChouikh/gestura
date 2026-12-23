#version 440
// Glass cut to any silhouette: its blurred alpha is taken for the height of the surface.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 1) in vec2 behind;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 itemSize;
    vec2 stage;
    vec2 light;
    vec4 tint;
    float bend;  // pixels
};
layout(binding = 1) uniform sampler2D picture;
layout(binding = 2) uniform sampler2D blurred;
layout(binding = 3) uniform sampler2D shape;      // the silhouette
layout(binding = 4) uniform sampler2D relief;     // the silhouette, blurred

void main() {
    vec2 uv = qt_TexCoord0, one = 1.0 / itemSize;
    float inside = texture(shape, uv).a;
    float h = texture(relief, uv).a;
    vec2 g = vec2(texture(relief, uv + vec2(3.0 * one.x, 0.0)).a - texture(relief, uv - vec2(3.0 * one.x, 0.0)).a,
                  texture(relief, uv + vec2(0.0, 3.0 * one.y)).a - texture(relief, uv - vec2(0.0, 3.0 * one.y)).a) / 6.0;
    vec3 normal = normalize(vec3(-g * 34.0, 1.0));
    vec3 bent;
    for (int c = 0; c < 3; ++c) {
        vec3 ray = refract(vec3(0.0, 0.0, -1.0), normal, 1.0 / (1.42 + 0.05 * float(c)));
        vec2 at = behind + ray.xy * bend / stage;
        bent[c] = mix(texture(picture, at)[c], texture(blurred, at)[c], 0.35);
    }
    vec3 toLight = normalize(vec3(light, 0.75));
    float shine = pow(max(dot(reflect(-toLight, normal), vec3(0.0, 0.0, 1.0)), 0.0), 26.0);
    float back = pow(max(dot(reflect(-normalize(vec3(-light, 0.55)), normal), vec3(0.0, 0.0, 1.0)), 0.0), 14.0);
    float rim = smoothstep(0.80, 0.35, h) * (0.35 + 0.65 * abs(dot(normalize(g + 1e-5), normalize(light))));
    vec3 color = bent * 1.55 + 0.05;
    color = mix(color, tint.rgb, tint.a * (0.35 + 0.65 * (1.0 - normal.z)));
    color += vec3(0.95) * shine + tint.rgb * 0.35 * back + 0.70 * rim;
    // the shadow it throws on the stage
    float under = texture(relief, uv - vec2(0.0, 14.0 * one.y)).a * 0.42 * (1.0 - inside);
    fragColor = vec4(color * inside, inside + under) * qt_Opacity;
}
