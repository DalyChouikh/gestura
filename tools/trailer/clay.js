// The materials: matte with a soft rim, as cloth and skin have, and a fine grain so that nothing looks like plastic.
import * as THREE from 'three';

const noise = `
  float h31(vec3 p){ p = fract(p * 0.1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
  float n3(vec3 p){ vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(h31(i), h31(i + vec3(1,0,0)), f.x), mix(h31(i + vec3(0,1,0)), h31(i + vec3(1,1,0)), f.x), f.y),
               mix(mix(h31(i + vec3(0,0,1)), h31(i + vec3(1,0,1)), f.x), mix(h31(i + vec3(0,1,1)), h31(i + vec3(1,1,1)), f.x), f.y), f.z); }
  // how the noise climbs, from the same eight corners
  vec3 g3(vec3 p){ vec3 i = floor(p), f = fract(p), u = f * f * (3.0 - 2.0 * f), d = 6.0 * f * (1.0 - f);
    float a = h31(i), b = h31(i + vec3(1,0,0)), c = h31(i + vec3(0,1,0)), e = h31(i + vec3(1,1,0)), k = h31(i + vec3(0,0,1)), l = h31(i + vec3(1,0,1)), m = h31(i + vec3(0,1,1)), n = h31(i + vec3(1,1,1));
    float k1 = b - a, k2 = c - a, k3 = k - a, k4 = a - b - c + e, k5 = a - c - k + m, k6 = a - b - k + l, k7 = -a + b + c - e + k - l - m + n;
    return d * vec3(k1 + k4 * u.y + k6 * u.z + k7 * u.y * u.z, k2 + k5 * u.z + k4 * u.x + k7 * u.z * u.x, k3 + k6 * u.x + k5 * u.y + k7 * u.x * u.y); }`;

export function clay(color, { rough = 0.85, fuzz = 0.35, skin = 0, grain = 0, scale = 60, weave = 0, wood = 0, painted = false, metal = 0, glow, power = 1, env = 1, ...more } = {}) {
  const m = new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal, vertexColors: painted, envMapIntensity: env, ...more });
  if (glow) { m.emissive = new THREE.Color(glow); m.emissiveIntensity = power; }
  if (!fuzz && !skin && !grain && !weave && !wood) return m;
  const f = (x) => Number(x).toFixed(4);
  m.onBeforeCompile = (s) => {
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vHere;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvHere = position;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec3 vHere;${noise}`);
    if (wood) s.fragmentShader = s.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>
      { vec3 q = vHere * vec3(${f(wood)}, ${f(wood * 7)}, ${f(wood * 7)}); float ring = n3(q + 2.0 * n3(q * 0.7)); diffuseColor.rgb *= 0.80 + 0.34 * ring + 0.10 * n3(q * vec3(4.0, 9.0, 9.0)); }`);
    if (grain || weave) s.fragmentShader = s.fragmentShader.replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
      { vec3 q = vHere * ${f(scale)};
        ${weave ? `vec3 w = sin(q * 6.2831); normal = normalize(normal + ${f(weave)} * vec3(w.x * w.y, w.y * w.z, w.x));` : ''}
        ${grain ? `normal = normalize(normal + ${f(grain * 0.42)} * g3(q));` : ''} }`);
    s.fragmentShader = s.fragmentShader.replace('#include <opaque_fragment>', `
      { float rim = pow(1.0 - saturate(dot(normal, normalize(vViewPosition))), 2.4);
        vec3 lit = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse;
        outgoingLight += lit * rim * ${f(fuzz * 1.6)};
        ${skin ? `outgoingLight += vec3(0.42, 0.10, 0.05) * dot(lit, vec3(0.45)) * (0.25 + rim) * ${f(skin)};` : ''} }
      #include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => [fuzz, skin, grain, scale, weave, wood].join();
  return m;
}
