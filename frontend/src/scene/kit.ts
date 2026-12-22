/** 3D 모형 제작 도구 — 기본 도형을 쌓아 건물을 만들고, 재질별로 합쳐 드로콜을 줄인다. */
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

export const C = {
  white: "#f7f8fa", stone: "#dfe5ec", pad: "#edf1f6", mid: "#aebccd", navy: "#17264a", ink: "#2b3852",
  blue: "#2f63f0", sky: "#8db8ff", amber: "#ffb21f", coral: "#ff6648", teal: "#12a594",
  wood: "#cf9a63", woodDark: "#9c6b3f", leaf: "#4c9f63", leafDark: "#37804d", rose: "#f6b9ab", glass: "#a9d2f5",
} as const;

export const FONT = '"Wanted Sans Variable"';

type Mat = THREE.MeshLambertMaterial | THREE.MeshStandardMaterial;
const cache = new Map<string, Mat>();
export function mat(color: string, o: { rough?: number; metal?: number; glow?: number; alpha?: number } = {}) {
  const key = `${color}|${o.rough}|${o.metal}|${o.glow}|${o.alpha}`;
  let m = cache.get(key);
  if (!m) {
    // 무광 모형이라 값싼 램버트로 충분하다. 반짝여야 하는 금속만 PBR 을 쓴다.
    m = o.metal
      ? new THREE.MeshStandardMaterial({ color, roughness: o.rough ?? 0.4, metalness: o.metal, emissive: color, emissiveIntensity: o.glow ?? 0 })
      : new THREE.MeshLambertMaterial({ color, transparent: o.alpha !== undefined, opacity: o.alpha ?? 1 });
    cache.set(key, m);
  }
  return m;
}
export const glass = () => mat(C.glass);

/** 간판·숫자판. 글자를 캔버스에 그려 텍스처로 쓴다. */
export function sign(text: string, bg: string, fg: string, ratio = 2.6, size = 0.62) {
  const h = 192, w = Math.round(h * ratio);
  const cv = document.createElement("canvas");
  cv.width = w; cv.height = h;
  const x = cv.getContext("2d")!;
  x.fillStyle = bg; x.fillRect(0, 0, w, h);
  x.fillStyle = fg; x.textAlign = "center"; x.textBaseline = "middle";
  x.font = `900 ${Math.round(h * size)}px ${FONT}, "Malgun Gothic", sans-serif`;
  x.fillText(text, w / 2, h * 0.54);
  const t = new THREE.CanvasTexture(cv);
  t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  return new THREE.MeshLambertMaterial({ map: t });
}

type V3 = [number, number, number];

export class Kit {
  root = new THREE.Group();
  /** 매 프레임 호출되는 움직임(시계바늘, 저울 등). */
  ticks: ((t: number) => void)[] = [];
  private bucket = new Map<THREE.Material, THREE.BufferGeometry[]>();
  private stack: THREE.Matrix4[] = [new THREE.Matrix4()];

  /** 지역 좌표계 안에서 그리기. */
  at(p: V3, ry: number, fn: () => void) {
    const m = new THREE.Matrix4().makeRotationY(ry).setPosition(...p);
    this.stack.push(this.stack[this.stack.length - 1].clone().multiply(m));
    fn();
    this.stack.pop();
    return this;
  }
  add(geo: THREE.BufferGeometry, m: THREE.Material, p: V3 = [0, 0, 0], r: V3 = [0, 0, 0]) {
    const local = new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(...r)).setPosition(...p);
    let g = geo.index ? geo.toNonIndexed() : geo.clone();
    for (const k of Object.keys(g.attributes)) if (!["position", "normal", "uv"].includes(k)) g.deleteAttribute(k);
    g = g.applyMatrix4(this.stack[this.stack.length - 1].clone().multiply(local));
    const arr = this.bucket.get(m) ?? [];
    arr.push(g); this.bucket.set(m, arr);
    return this;
  }
  box(w: number, h: number, d: number, color: string | THREE.Material, p: V3, r?: V3, radius = 0.035) {
    const rad = Math.min(radius, w / 2.01, h / 2.01, d / 2.01);
    // 멀리서 모서리가 안 보이는 작은 부재는 일반 상자로 — 삼각형이 12개로 끝난다
    const big = [w, h, d].filter((x) => x > 0.24).length >= 2 && rad >= 0.02;
    const g = big ? new RoundedBoxGeometry(w, h, d, 1, rad) : new THREE.BoxGeometry(w, h, d);
    return this.add(g, typeof color === "string" ? mat(color) : color, p, r);
  }
  cyl(r1: number, r2: number, h: number, color: string | THREE.Material, p: V3, r?: V3, seg = r1 < 0.1 ? 10 : 28) {
    return this.add(new THREE.CylinderGeometry(r1, r2, h, seg), typeof color === "string" ? mat(color) : color, p, r);
  }
  ball(rad: number, color: string, p: V3) {
    return this.add(new THREE.IcosahedronGeometry(rad, rad < 0.12 ? 1 : 2), mat(color), p);
  }
  ring(rad: number, tube: number, color: string, p: V3, r?: V3, arc = Math.PI * 2) {
    return this.add(new THREE.TorusGeometry(rad, tube, 8, 36, arc), mat(color), p, r);
  }
  extrude(shape: THREE.Shape, depth: number, color: string | THREE.Material, p: V3, r?: V3, bevel = 0.02) {
    const g = new THREE.ExtrudeGeometry(shape, {
      depth, bevelEnabled: bevel > 0, bevelSize: bevel, bevelThickness: bevel, bevelSegments: 1, curveSegments: 18,
    });
    return this.add(g, typeof color === "string" ? mat(color) : color, p, r);
  }
  board(text: string, w: number, h: number, bg: string, fg: string, p: V3, r?: V3, size?: number) {
    this.box(w + 0.08, h + 0.08, 0.09, bg, [p[0], p[1], p[2]], r);
    const off = new THREE.Vector3(0, 0, 0.049).applyEuler(new THREE.Euler(...(r ?? [0, 0, 0])));
    return this.add(new THREE.PlaneGeometry(w, h), sign(text, bg, fg, w / h, size), [p[0] + off.x, p[1] + off.y, p[2] + off.z], r);
  }

  /* ── 건축 부재 ── */
  plinth(color: string = C.pad, w = 4.2, d = 4.2) {
    return this.box(w, 0.22, d, color, [0, 0.11, 0], undefined, 0.09);
  }
  awning(w: number, depth: number, a: string, b: string, p: V3, n = 8, tilt = 0.42) {
    const sw = w / n, len = depth / Math.cos(tilt);
    for (let i = 0; i < n; i++) {
      const x = p[0] - w / 2 + sw * (i + 0.5), col = i % 2 ? b : a;
      this.box(sw * 0.995, 0.05, len, col, [x, p[1] - (Math.sin(tilt) * len) / 2, p[2] + depth / 2], [tilt, 0, 0], 0.008);
      this.cyl(sw / 2, sw / 2, 0.045, col, [x, p[1] - Math.sin(tilt) * len, p[2] + depth], [Math.PI / 2, 0, 0], 18);
    }
    return this;
  }
  window(w: number, h: number, p: V3, frame: string = C.white, ry = 0) {
    this.at(p, ry, () => {
      this.box(w + 0.12, h + 0.12, 0.08, frame, [0, 0, 0]);
      this.box(w, h, 0.06, glass(), [0, 0, 0.025], undefined, 0.01);
    });
    return this;
  }
  door(w: number, h: number, p: V3, color: string = C.navy) {
    this.box(w + 0.1, h + 0.05, 0.08, C.white, [p[0], p[1] + h / 2, p[2]]);
    this.box(w, h, 0.09, color, [p[0], p[1] + h / 2, p[2] + 0.02], undefined, 0.015);
    this.ball(0.035, C.amber, [p[0] + w * 0.34, p[1] + h * 0.5, p[2] + 0.09]);
    return this;
  }
  tree(p: V3, s = 1, color: string = C.leaf) {
    this.cyl(0.045 * s, 0.06 * s, 0.6 * s, C.woodDark, [p[0], p[1] + 0.3 * s, p[2]]);
    this.ball(0.36 * s, color, [p[0], p[1] + 0.86 * s, p[2]]);
    this.ball(0.25 * s, color, [p[0] + 0.2 * s, p[1] + 0.68 * s, p[2] + 0.1 * s]);
    this.ball(0.23 * s, color, [p[0] - 0.19 * s, p[1] + 0.72 * s, p[2] - 0.05 * s]);
    return this;
  }
  bush(p: V3, s = 1) {
    this.ball(0.2 * s, C.leafDark, [p[0], p[1] + 0.13 * s, p[2]]);
    this.ball(0.15 * s, C.leaf, [p[0] + 0.17 * s, p[1] + 0.1 * s, p[2] + 0.04]);
    return this;
  }
  /** 축척 인물 — 건축 모형처럼 크기를 가늠하게 한다. */
  person(p: V3, color: string, ry = 0) {
    return this.at(p, ry, () => {
      this.cyl(0.045, 0.04, 0.26, C.ink, [-0.05, 0.13, 0.03], [0.12, 0, 0], 12);
      this.cyl(0.045, 0.04, 0.26, C.ink, [0.05, 0.13, -0.03], [-0.12, 0, 0], 12);
      this.add(new THREE.CapsuleGeometry(0.095, 0.2, 3, 10), mat(color), [0, 0.4, 0]);
      this.ball(0.085, "#f0c7a4", [0, 0.68, 0]);
    });
  }
  parcel(s: number, p: V3, ry = 0, color: string = C.wood, tape: string = C.amber) {
    return this.at(p, ry, () => {
      this.box(s, s * 0.8, s, color, [0, s * 0.4, 0], undefined, 0.02);
      this.box(s * 0.2, s * 0.815, s * 1.012, tape, [0, s * 0.4, 0], undefined, 0.004);
    });
  }

  /** 움직이는 부품은 합치지 않고 따로 붙인다. */
  moving(build: (k: Kit) => void, p: V3 = [0, 0, 0]) {
    const k = new Kit();
    build(k);
    const g = k.build();
    g.position.set(...p);
    this.root.add(g);
    return g;
  }
  build() {
    for (const [m, list] of this.bucket) {
      const merged = mergeGeometries(list, false);
      list.forEach((g) => g.dispose());
      const mesh = new THREE.Mesh(merged, m);
      mesh.castShadow = !m.transparent; mesh.receiveShadow = true;
      this.root.add(mesh);
    }
    this.bucket.clear();
    return this.root;
  }
}
