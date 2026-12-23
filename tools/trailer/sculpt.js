// Shapes modelled as distances and turned into a mesh (surface nets): forms flow into each other as in clay.
import * as THREE from 'three';

const { hypot, min, max, abs } = Math;
export const ball = (p, x, y, z, r) => hypot(p[0] - x, p[1] - y, p[2] - z) - r;
export const egg = (p, x, y, z, a, b, c) => {
  const u = (p[0] - x) / a, v = (p[1] - y) / b, w = (p[2] - z) / c, k = hypot(u, v, w), g = hypot(u / a, v / b, w / c);
  return g < 1e-6 ? -min(a, b, c) : k * (k - 1) / g;
};
export const rod = (p, a, b, ra, rb = ra) => {
  const x = p[0] - a[0], y = p[1] - a[1], z = p[2] - a[2], u = b[0] - a[0], v = b[1] - a[1], w = b[2] - a[2];
  const h = max(0, min(1, (x * u + y * v + z * w) / (u * u + v * v + w * w + 1e-9)));
  return hypot(x - u * h, y - v * h, z - w * h) - (ra + (rb - ra) * h);
};
export const slab = (p, x, y, z, a, b, c, r) => {
  const u = abs(p[0] - x) - a + r, v = abs(p[1] - y) - b + r, w = abs(p[2] - z) - c + r;
  return hypot(max(u, 0), max(v, 0), max(w, 0)) + min(max(u, v, w), 0) - r;
};
export const join = (a, b, k) => { const h = max(k - abs(a - b), 0) / k; return min(a, b) - h * h * k * 0.25; };
export const carve = (a, b, k) => -join(-a, b, k);
export const step = (a, b, x) => { const k = max(0, min(1, (x - a) / (b - a))); return k * k * (3 - 2 * k); };

const B = 6; // the grid is walked in blocks; the ones far from the surface are skipped

/** @param f distance of [x, y, z]; @param color optional [r, g, b] (linear) of a point */
export function sculpt(f, { from, to, cell, color, into }) {
  const nx = Math.ceil((to[0] - from[0]) / cell) + 1, ny = Math.ceil((to[1] - from[1]) / cell) + 1, nz = Math.ceil((to[2] - from[2]) / cell) + 1;
  const g = new Float32Array(nx * ny * nz), p = [0, 0, 0], far = B * cell * 0.87 * 1.25 + cell * 2;
  for (let bz = 0; bz < nz; bz += B) for (let by = 0; by < ny; by += B) for (let bx = 0; bx < nx; bx += B) {
    p[0] = from[0] + (bx + B / 2) * cell; p[1] = from[1] + (by + B / 2) * cell; p[2] = from[2] + (bz + B / 2) * cell;
    const mid = f(p), skip = abs(mid) > far;
    const ex = min(bx + B, nx), ey = min(by + B, ny), ez = min(bz + B, nz);
    for (let z = bz; z < ez; z++) for (let y = by; y < ey; y++) for (let x = bx, i = (z * ny + y) * nx + bx; x < ex; x++, i++) {
      if (skip) { g[i] = mid; continue; }
      p[0] = from[0] + x * cell; p[1] = from[1] + y * cell; p[2] = from[2] + z * cell;
      g[i] = f(p);
    }
  }
  const sx = 1, sy = nx, sz = nx * ny, id = new Int32Array(g.length).fill(-1), pos = [], tri = [];
  const corners = [0, sx, sy, sx + sy, sz, sx + sz, sy + sz, sx + sy + sz];
  const edges = [[0, 1], [2, 3], [4, 5], [6, 7], [0, 2], [1, 3], [4, 6], [5, 7], [0, 4], [1, 5], [2, 6], [3, 7]];
  for (let z = 0; z < nz - 1; z++) for (let y = 0; y < ny - 1; y++) for (let x = 0; x < nx - 1; x++) {
    const i = z * sz + y * sy + x;
    let mask = 0;
    for (let c = 0; c < 8; c++) if (g[i + corners[c]] < 0) mask |= 1 << c;
    if (mask === 0 || mask === 255) continue;
    let n = 0, a = 0, b = 0, d = 0;
    for (const [u, v] of edges) {
      if (((mask >> u) & 1) === ((mask >> v) & 1)) continue;
      const k = g[i + corners[u]] / (g[i + corners[u]] - g[i + corners[v]]);
      a += (u & 1) + ((v & 1) - (u & 1)) * k; b += ((u >> 1) & 1) + (((v >> 1) & 1) - ((u >> 1) & 1)) * k; d += (u >> 2) + ((v >> 2) - (u >> 2)) * k; n++;
    }
    id[i] = pos.length / 3;
    pos.push(from[0] + (x + a / n) * cell, from[1] + (y + b / n) * cell, from[2] + (z + d / n) * cell);
  }
  const quad = (a, b, c, d, flip) => { if (min(a, b, c, d) < 0) return; flip ? tri.push(a, c, b, b, c, d) : tri.push(a, b, c, b, d, c); };
  for (let z = 1; z < nz - 1; z++) for (let y = 1; y < ny - 1; y++) for (let x = 1; x < nx - 1; x++) {
    const i = z * sz + y * sy + x, s = g[i] < 0;
    if (s !== g[i + sx] < 0) quad(id[i - sy - sz], id[i - sz], id[i - sy], id[i], !s);
    if (s !== g[i + sy] < 0) quad(id[i - sx - sz], id[i - sx], id[i - sz], id[i], !s);
    if (s !== g[i + sz] < 0) quad(id[i - sx - sy], id[i - sy], id[i - sx], id[i], !s);
  }
  const count = pos.length / 3, normal = new Float32Array(pos.length), paint = color && new Float32Array(pos.length), e = cell * 0.6;
  for (let i = 0; i < count; i++) {
    const x = pos[3 * i], y = pos[3 * i + 1], z = pos[3 * i + 2];
    p[0] = x + e; p[1] = y; p[2] = z; let a = f(p); p[0] = x - e; a -= f(p); p[0] = x;
    p[1] = y + e; let b = f(p); p[1] = y - e; b -= f(p); p[1] = y;
    p[2] = z + e; let c = f(p); p[2] = z - e; c -= f(p); p[2] = z;
    const l = hypot(a, b, c) || 1;
    normal[3 * i] = a / l; normal[3 * i + 1] = b / l; normal[3 * i + 2] = c / l;
    if (paint) paint.set(color(p), 3 * i);
  }
  const mesh = into ?? new THREE.BufferGeometry();
  if (into) into.dispose();
  mesh.setIndex(new THREE.BufferAttribute(new Uint32Array(tri), 1));
  mesh.setAttribute('position', new THREE.BufferAttribute(new Float32Array(pos), 3));
  mesh.setAttribute('normal', new THREE.BufferAttribute(normal, 3));
  if (paint) mesh.setAttribute('color', new THREE.BufferAttribute(paint, 3));
  mesh.computeBoundingSphere();
  return mesh;
}

/** A colour as linear [r, g, b], for vertex colours. */
export const rgb = (hex) => new THREE.Color(hex).toArray();
export const blend = (a, b, k) => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k];
