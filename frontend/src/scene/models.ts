/** 빌더 13종의 3D 모형. 각 모형은 그 사이트가 하는 일을 물건으로 보여준다. 정면은 +z. */
import * as THREE from "three";
import { C, Kit, glass, mat } from "./kit";

export interface Model { group: THREE.Group; tick: (t: number) => void; height: number }
type Maker = (k: Kit) => number;
const { PI } = Math;

/** 쇼핑형 — 진열창이 큰 2층 상가, 옥상에 쇼핑백. */
const shopping: Maker = (k) => {
  k.plinth();
  k.box(3.3, 1.35, 2.3, C.white, [0, 0.9, -0.45]);
  k.box(3.0, 1.0, 2.0, C.white, [0, 2.05, -0.55]);
  k.box(3.42, 0.1, 2.42, C.blue, [0, 1.6, -0.45]);
  k.box(3.12, 0.1, 2.12, C.blue, [0, 2.58, -0.55]);
  k.box(1.86, 0.92, 0.05, C.navy, [-0.55, 0.78, 0.7]);
  const goods = [C.amber, C.coral, C.teal, C.sky, C.amber, C.rose];
  goods.forEach((c, i) => {
    const x = -1.17 + (i % 3) * 0.62, y = i < 3 ? 0.86 : 0.4;
    k.box(0.54, 0.04, 0.2, C.wood, [x, y - 0.02, 0.8]);
    k.box(0.28, 0.26, 0.16, c, [x, y + 0.13, 0.8]);
  });
  k.door(0.52, 0.88, [1.05, 0.23, 0.71], C.blue);
  k.awning(3.3, 0.55, C.blue, C.white, [0, 1.62, 0.7], 10, 0.5);
  [-0.95, 0, 0.95].forEach((x) => k.window(0.56, 0.5, [x, 2.08, 0.46]));
  // 쇼핑백
  k.box(1.0, 1.12, 0.6, C.amber, [0.1, 3.18, -0.5], [0, 0.32, 0], 0.03);
  k.at([0.1, 3.72, -0.5], 0.32, () => {
    k.ring(0.22, 0.035, C.navy, [0, 0, 0.2], undefined, PI);
    k.ring(0.22, 0.035, C.navy, [0, 0, -0.2], undefined, PI);
  });
  k.tree([-1.75, 0.2, 1.45], 0.9); k.person([0.55, 0.22, 1.55], C.coral, 0.4);
  k.parcel(0.3, [1.6, 0.22, 1.4], 0.3);
  return 4;
};

/** 핫딜형 — 시계탑이 달린 시장 가판. 초침이 계속 돈다. */
const deal: Maker = (k) => {
  k.plinth("#ffe3dc");
  [[-1.4, -1], [1.4, -1], [-1.4, 0.7], [1.4, 0.7]].forEach(([x, z]) => k.cyl(0.06, 0.06, 1.75, C.white, [x, 1.1, z]));
  k.box(3.1, 0.12, 2.0, C.white, [0, 1.98, -0.15]);
  k.awning(3.1, 0.95, C.coral, C.white, [0, 2.02, 0.35], 9, 0.5);
  k.box(2.9, 0.62, 0.7, C.wood, [0, 0.53, 0.55]);
  k.box(3.0, 0.07, 0.8, C.woodDark, [0, 0.87, 0.55]);
  const cs = [C.amber, C.teal, C.sky, C.coral, C.amber, C.white, C.teal];
  cs.forEach((c, i) => k.box(0.3, 0.2 + (i % 3) * 0.09, 0.3, c, [-1.14 + i * 0.38, 1.0 + (i % 3) * 0.045, 0.52], [0, i * 0.2, 0]));
  k.box(2.7, 1.5, 0.1, C.rose, [0, 1.1, -1.0]);
  k.box(0.9, 0.7, 0.8, C.white, [0, 2.35, -0.2]);
  k.cyl(0.98, 0.98, 0.34, C.coral, [0, 3.25, -0.1], [PI / 2, 0, 0], 48);
  k.cyl(0.84, 0.84, 0.36, C.white, [0, 3.25, -0.1], [PI / 2, 0, 0], 48);
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * PI * 2;
    k.box(0.05, i % 3 ? 0.1 : 0.18, 0.03, C.navy, [Math.sin(a) * 0.68, 3.25 + Math.cos(a) * 0.68, 0.09], [0, 0, -a], 0.005);
  }
  k.box(0.08, 0.42, 0.03, C.navy, [0.13, 3.36, 0.11], [0, 0, -0.85], 0.01);
  const hand = k.moving((h) => { h.box(0.05, 0.62, 0.03, C.coral, [0, 0.26, 0]); h.cyl(0.07, 0.07, 0.05, C.coral, [0, 0, 0], [PI / 2, 0, 0]); }, [0, 3.25, 0.14]);
  k.ticks.push((t) => { hand.rotation.z = -Math.floor(t * 2) * (PI / 15); });
  k.parcel(0.42, [-1.55, 0.22, 1.5], 0.2); k.parcel(0.32, [-1.5, 0.55, 1.48], 0.6);
  k.person([0.4, 0.22, 1.55], C.blue, PI); k.person([1.05, 0.22, 1.7], C.amber, PI - 0.5);
  return 4.2;
};

/** 랭킹형 — 1·2·3위 시상대. */
const ranking: Maker = (k) => {
  k.plinth();
  k.cyl(1.95, 1.95, 0.12, C.sky, [0, 0.28, 0], undefined, 64);
  const col = (x: number, h: number, n: string, c: string) => {
    k.box(1.05, h, 1.1, C.white, [x, 0.34 + h / 2, 0], undefined, 0.05);
    k.box(1.12, 0.1, 1.17, c, [x, 0.34 + h, 0], undefined, 0.04);
    k.board(n, 0.56, 0.56, C.white, c === C.amber ? C.navy : C.navy, [x, 0.34 + h * 0.55, 0.53], undefined, 0.92);
  };
  col(0, 1.7, "1", C.amber); col(-1.12, 1.15, "2", C.mid); col(1.12, 0.8, "3", C.coral);
  // 1위 트로피
  const y = 2.1;
  k.box(0.46, 0.14, 0.46, C.navy, [0, y + 0.07, 0]);
  k.cyl(0.05, 0.14, 0.24, mat(C.amber, { rough: 0.3, metal: 0.35 }), [0, y + 0.26, 0]);
  k.cyl(0.4, 0.13, 0.56, mat(C.amber, { rough: 0.3, metal: 0.35 }), [0, y + 0.64, 0], undefined, 40);
  k.add(new THREE.TorusGeometry(0.2, 0.045, 12, 30), mat(C.amber, { rough: 0.3, metal: 0.35 }), [-0.4, y + 0.68, 0]);
  k.add(new THREE.TorusGeometry(0.2, 0.045, 12, 30), mat(C.amber, { rough: 0.3, metal: 0.35 }), [0.4, y + 0.68, 0]);
  k.parcel(0.52, [-1.12, 1.55, 0], 0.35, C.teal, C.white);
  k.parcel(0.44, [1.12, 1.2, 0], -0.3, C.blue, C.white);
  k.person([-0.9, 0.22, 1.6], C.amber, 2.8); k.person([0.75, 0.22, 1.7], C.teal, 3.4);
  return 3.4;
};

/** 감성 셀렉트샵 — 아치 창과 행거. */
const boutique: Maker = (k) => {
  k.plinth("#f3e4dd");
  k.box(3.2, 2.5, 2.1, "#f8ebe4", [0, 1.45, -0.55], undefined, 0.06);
  k.box(3.35, 0.12, 2.25, C.rose, [0, 2.74, -0.55]);
  const arch = (w: number, h: number) => {
    const s = new THREE.Shape(); const r = w / 2;
    s.moveTo(-r, 0); s.lineTo(-r, h - r); s.absarc(0, h - r, r, PI, 0, true); s.lineTo(r, 0); s.closePath(); return s;
  };
  k.extrude(arch(1.5, 1.95), 0.06, C.white, [-0.62, 0.24, 0.48]);
  k.extrude(arch(1.3, 1.82), 0.04, "#c98d7d", [-0.62, 0.26, 0.54], undefined, 0);
  k.extrude(arch(0.86, 1.65), 0.06, C.white, [0.92, 0.24, 0.48]);
  k.extrude(arch(0.7, 1.53), 0.05, C.navy, [0.92, 0.26, 0.54], undefined, 0);
  // 행거와 옷
  k.cyl(0.022, 0.022, 1.02, C.navy, [-0.62, 1.45, 0.72], [0, 0, PI / 2]);
  const dress = new THREE.Shape();
  dress.moveTo(-0.09, 0); dress.lineTo(0.09, 0); dress.lineTo(0.11, -0.28); dress.lineTo(0.2, -0.78); dress.lineTo(-0.2, -0.78); dress.lineTo(-0.11, -0.28); dress.closePath();
  [[C.white, -0.32], [C.coral, 0], [C.teal, 0.32]].forEach(([c, x]) => k.extrude(dress, 0.05, c as string, [-0.62 + (x as number), 1.42, 0.7]));
  k.cyl(0.36, 0.42, 0.06, C.white, [1.1, 0.27, 1.45], undefined, 40);
  k.cyl(0.13, 0.17, 0.34, "#c98d7d", [1.45, 0.4, 1.3]); k.ball(0.27, C.leaf, [1.45, 0.78, 1.3]); k.ball(0.17, C.leafDark, [1.33, 0.98, 1.25]);
  k.cyl(0.13, 0.17, 0.34, "#c98d7d", [-1.65, 0.4, 0.95]); k.ball(0.25, C.leaf, [-1.65, 0.76, 0.95]);
  // 옥상 정원
  k.box(1.1, 0.22, 0.6, C.white, [-0.8, 2.9, -0.7]); k.bush([-1.05, 2.98, -0.7]); k.bush([-0.7, 2.98, -0.7]);
  k.person([0.25, 0.22, 1.6], C.white, 2.6);
  return 3.4;
};

/** 검색형 — 옥상에 돋보기와 검색창 간판. */
const search: Maker = (k) => {
  k.plinth("#dbe8ff");
  k.cyl(1.55, 1.55, 1.5, C.white, [0, 0.97, -0.2], undefined, 56);
  for (let i = 0; i < 9; i++) {
    const a = -1.25 + i * 0.312;
    k.box(0.38, 0.95, 0.06, i === 4 ? mat(C.navy) : glass(), [Math.sin(a) * 1.53, 0.95, -0.2 + Math.cos(a) * 1.53], [0, a, 0], 0.01);
  }
  k.cyl(1.72, 1.72, 0.14, C.blue, [0, 1.78, -0.2], undefined, 56);
  k.box(2.5, 0.62, 0.3, C.white, [0, 2.22, 0.55], undefined, 0.14);
  k.box(1.3, 0.11, 0.05, C.mid, [-0.32, 2.22, 0.71], undefined, 0.05);
  k.box(0.04, 0.3, 0.05, C.navy, [0.42, 2.22, 0.71], undefined, 0.01);
  k.cyl(0.21, 0.21, 0.08, C.blue, [0.92, 2.22, 0.69], [PI / 2, 0, 0]);
  const lens = k.moving((h) => {
    h.ring(0.78, 0.13, C.navy, [0, 0, 0]);
    h.add(new THREE.CylinderGeometry(0.74, 0.74, 0.05, 48), mat(C.sky, { rough: 0.08, alpha: 0.5 }), [0, 0, 0], [PI / 2, 0, 0]);
    h.cyl(0.12, 0.14, 0.95, C.amber, [0.88, -0.88, 0], [0, 0, PI / 4]);
  }, [-0.25, 3.5, -0.35]);
  k.ticks.push((t) => { lens.rotation.y = Math.sin(t * 0.7) * 0.45; });
  k.box(0.2, 0.9, 0.2, C.mid, [0.45, 2.3, -0.45]);
  k.person([-0.9, 0.22, 1.7], C.coral, 2.9); k.bush([1.7, 0.2, 1.5], 1.2);
  return 4.4;
};

/** 가격비교형 — 두 상품을 올린 양팔저울. */
const directory: Maker = (k) => {
  k.plinth();
  k.box(3.0, 0.95, 2.0, C.white, [0, 0.7, -0.4]);
  k.box(3.12, 0.1, 2.12, C.teal, [0, 1.2, -0.4]);
  [-1.0, -0.33, 0.33, 1.0].forEach((x, i) => {
    k.box(0.5, 0.6, 0.05, C.navy, [x, 0.66, 0.62]);
    k.box(0.36, 0.06, 0.03, [C.amber, C.sky, C.coral, C.sky][i], [x, 0.8, 0.66]);
    k.box(0.26, 0.05, 0.03, C.mid, [x - 0.05, 0.66, 0.66]);
    k.box(0.32, 0.05, 0.03, C.mid, [x - 0.02, 0.54, 0.66]);
  });
  k.cyl(0.5, 0.6, 0.14, C.navy, [0, 1.32, -0.4], undefined, 40);
  k.cyl(0.07, 0.09, 1.9, C.navy, [0, 2.3, -0.4]);
  k.ball(0.15, C.amber, [0, 3.3, -0.4]);
  const L = 1.35;
  const beam = k.moving((h) => { h.box(L * 2 + 0.12, 0.1, 0.12, C.amber, [0, 0, 0]); }, [0, 3.12, -0.4]);
  const pan = (color: string, tape: string) => k.moving((h) => {
    [[-0.38, 0.22], [0.38, 0.22], [0, -0.42]].forEach(([x, z]) => {
      const a = new THREE.Vector3(0, 0, 0), b = new THREE.Vector3(x, -0.98, z), d = b.clone().sub(a);
      const q = new THREE.Euler().setFromQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.clone().normalize()));
      h.cyl(0.012, 0.012, d.length(), C.navy, [x / 2, -0.49, z / 2], [q.x, q.y, q.z], 6);
    });
    h.cyl(0.52, 0.4, 0.1, C.teal, [0, -1.02, 0], undefined, 40);
    h.parcel(0.5, [0, -0.97, 0], 0.4, color, tape);
  });
  const a = pan(C.coral, C.white), b = pan(C.blue, C.white);
  k.ticks.push((t) => {
    const r = Math.sin(t * 0.9) * 0.13; beam.rotation.z = r;
    a.position.set(-Math.cos(r) * L, 3.12 - Math.sin(r) * L, -0.4);
    b.position.set(Math.cos(r) * L, 3.12 + Math.sin(r) * L, -0.4);
  });
  k.person([-0.4, 0.22, 1.55], C.amber, 3); k.tree([1.7, 0.2, 1.4], 0.75);
  return 3.6;
};

const ticket = (w: number, h: number, n = 0.16) => {
  const s = new THREE.Shape(), x = w / 2, y = h / 2;
  s.moveTo(-x, -y); s.lineTo(x, -y); s.lineTo(x, -n); s.absarc(x, 0, n, -PI / 2, PI / 2, true); s.lineTo(x, y);
  s.lineTo(-x, y); s.lineTo(-x, n); s.absarc(-x, 0, n, PI / 2, -PI / 2, true); s.closePath();
  return s;
};

/** 쿠폰형 — 매표소와 큰 티켓. */
const coupon: Maker = (k) => {
  k.plinth("#fff0d2");
  k.box(2.0, 2.0, 1.7, C.amber, [0, 1.2, -0.45], undefined, 0.06);
  k.box(2.3, 0.16, 2.0, C.white, [0, 2.26, -0.45]);
  k.box(1.42, 0.8, 0.06, C.navy, [0, 1.42, 0.42]);
  k.box(1.6, 0.1, 0.5, C.white, [0, 0.95, 0.55]);
  k.awning(2.3, 0.6, C.white, C.coral, [0, 2.2, 0.42], 8, 0.45);
  k.person([0, 0.88, 0.52], C.teal);
  k.at([0, 3.05, -0.35], -0.12, () => {
    k.extrude(ticket(2.7, 1.2), 0.22, C.coral, [0, 0, 0]);
    k.box(0.03, 0.95, 0.03, C.white, [0.55, 0, 0.26], undefined, 0.005);
    k.cyl(0.13, 0.13, 0.04, C.white, [-0.72, 0.22, 0.25], [PI / 2, 0, 0]); k.cyl(0.13, 0.13, 0.04, C.white, [-0.2, -0.22, 0.25], [PI / 2, 0, 0]);
    k.box(0.08, 0.86, 0.04, C.white, [-0.46, 0, 0.25], [0, 0, -0.75], 0.02);
    [0.28, 0, -0.28].forEach((y) => k.box(0.36, 0.08, 0.03, C.white, [0.9, y, 0.25], undefined, 0.02));
  });
  [[C.coral, 1.25, 0.5], [C.sky, 1.6, 0.2], [C.white, 1.4, 0.9]].forEach(([c, z, r], i) =>
    k.extrude(ticket(0.7, 0.34, 0.06), 0.03, c as string, [-1.3 + i * 0.25, 0.24 + i * 0.045, z as number], [-PI / 2, 0, r as number], 0.005));
  k.person([1.15, 0.22, 1.1], C.blue, 3.6); k.person([1.5, 0.22, 1.6], C.coral, 3.6);
  return 3.9;
};

/** 리뷰 블로그형 — 펼친 공책이 지붕, 연필이 기둥. */
const blog: Maker = (k) => {
  k.plinth();
  k.box(2.5, 1.45, 2.0, C.white, [-0.15, 0.95, -0.3]);
  k.door(0.5, 0.95, [-0.9, 0.23, 0.72], C.teal);
  k.window(0.85, 0.65, [0.35, 1.0, 0.71]);
  k.box(1.0, 0.16, 0.24, C.wood, [0.35, 0.56, 0.82]); k.bush([0.15, 0.6, 0.84], 0.6); k.bush([0.5, 0.6, 0.84], 0.6);
  // 공책 지붕
  [-1, 1].forEach((s) => {
    const a = s * -0.5;
    k.box(1.72, 0.12, 2.5, C.teal, [-0.15 + s * 0.74, 2.02, -0.3], [0, 0, a], 0.03);
    k.box(1.6, 0.12, 2.36, C.white, [-0.15 + s * 0.745, 2.12, -0.3], [0, 0, a], 0.02);
    for (let i = 0; i < 5; i++)
      k.box(1.15 - (i % 3) * 0.2, 0.02, 0.07, i === 1 ? C.coral : C.mid, [-0.15 + s * 0.77, 2.19, -1.15 + i * 0.42], [0, 0, a], 0.005);
  });
  // 연필
  k.at([1.65, 0.22, 0.75], 0, () => {
    k.cyl(0.19, 0.19, 2.3, C.amber, [0, 1.65, 0], undefined, 6); k.cyl(0.19, 0.02, 0.5, "#f1d2ac", [0, 0.25, 0], undefined, 6);
    k.cyl(0.055, 0.0, 0.14, C.navy, [0, 0.07, 0], undefined, 6);
    k.cyl(0.2, 0.2, 0.18, C.mid, [0, 2.88, 0]); k.cyl(0.19, 0.19, 0.26, C.coral, [0, 3.08, 0]);
  });
  k.person([-0.15, 0.22, 1.5], C.amber, 0.5); k.tree([-1.75, 0.2, 1.35], 0.8);
  return 3.4;
};

/** 기사형 — 신문 가판대. */
const article: Maker = (k) => {
  k.plinth("#e4e9f2");
  k.box(2.7, 1.75, 1.6, C.navy, [0, 1.08, -0.5], undefined, 0.05);
  k.box(3.2, 0.14, 2.4, C.navy, [0, 2.06, -0.2]);
  k.box(2.3, 0.75, 0.06, "#ffe4a8", [0, 1.42, 0.31]);
  k.person([0.3, 0.8, 0.44], C.coral);
  k.box(2.5, 0.1, 0.5, C.white, [0, 0.98, 0.5]);
  for (let i = 0; i < 5; i++) {
    const c = [C.white, C.coral, C.white, C.sky, C.white][i];
    k.box(0.42, 0.56, 0.05, c, [-0.96 + i * 0.48, 0.62, 0.56], [-0.22, 0, 0], 0.01);
    k.box(0.32, 0.12, 0.02, c === C.white ? C.navy : C.white, [-0.96 + i * 0.48, 0.74, 0.575], [-0.22, 0, 0], 0.004);
  }
  k.board("NEWS", 2.0, 0.62, C.white, C.navy, [0, 2.5, 0.75], undefined, 0.8);
  // 말아 둔 신문
  k.cyl(0.42, 0.42, 1.9, C.white, [0.1, 2.58, -0.6], [0, 0, PI / 2], 36);
  k.cyl(0.43, 0.43, 0.24, C.coral, [0.1, 2.58, -0.6], [0, 0, PI / 2], 36);
  k.ring(0.24, 0.02, C.mid, [1.06, 2.58, -0.6], [0, PI / 2, 0]);
  for (let i = 0; i < 4; i++) k.box(0.62, 0.09, 0.46, i % 2 ? C.stone : C.white, [-1.4, 0.27 + i * 0.09, 1.35], [0, i * 0.08, 0], 0.01);
  k.person([0.75, 0.22, 1.5], C.teal, 3.3);
  return 3.1;
};

/** 기업형 — 단을 물린 유리 타워. */
const enterprise: Maker = (k) => {
  k.plinth();
  const tier = (w: number, y: number, floors: number, x: number, z: number) => {
    const h = floors * 0.42;
    k.box(w, h, w, glass(), [x, y + h / 2, z], undefined, 0.02);
    for (let f = 0; f <= floors; f++) k.box(w + 0.1, 0.07, w + 0.1, C.white, [x, y + f * 0.42, z], undefined, 0.015);
    const n = Math.round(w / 0.42);
    for (let i = 0; i <= n; i++) {
      const o = -w / 2 + (w / n) * i;
      [[o, w / 2], [o, -w / 2]].forEach(([a, b]) => k.box(0.05, h, 0.05, C.white, [x + a, y + h / 2, z + b], undefined, 0.01));
      [[w / 2, o], [-w / 2, o]].forEach(([a, b]) => k.box(0.05, h, 0.05, C.white, [x + a, y + h / 2, z + b], undefined, 0.01));
    }
  };
  k.box(3.3, 0.9, 2.9, C.white, [0, 0.67, -0.3], undefined, 0.05);
  k.box(3.4, 0.1, 3.0, C.navy, [0, 1.15, -0.3]);
  [-1.15, -0.6, 0.6, 1.15].forEach((x) => k.box(0.42, 0.6, 0.05, glass(), [x, 0.62, 1.16], undefined, 0.01));
  k.door(0.5, 0.7, [0, 0.23, 1.16], C.navy); k.box(1.2, 0.07, 0.6, C.amber, [0, 1.02, 1.4]);
  tier(2.1, 1.2, 6, -0.3, -0.4); tier(1.45, 3.75, 4, -0.45, -0.5);
  k.box(0.7, 0.3, 0.7, C.navy, [-0.45, 5.6, -0.5]);
  k.cyl(0.025, 0.025, 1.0, C.white, [-0.45, 6.2, -0.5]);
  k.box(0.55, 0.32, 0.03, C.amber, [-0.17, 6.5, -0.5], undefined, 0.01);
  k.tree([1.75, 0.2, 1.6], 0.8); k.tree([-1.75, 0.2, 1.6], 0.8);
  k.person([0.6, 0.22, 1.75], C.navy, 2.7);
  return 6.4;
};

/** 구글광고 전용 — 옥외 광고판과 과녁. */
const google_ads: Maker = (k) => {
  k.plinth("#dbe8ff");
  k.box(2.4, 0.95, 1.5, C.white, [0, 0.7, -0.4]); k.box(2.5, 0.1, 1.6, C.navy, [0, 1.2, -0.4]);
  k.door(0.44, 0.7, [0.7, 0.23, 0.37], C.blue); k.window(0.9, 0.42, [-0.4, 0.74, 0.36]);
  [-1.1, 1.1].forEach((x) => {
    k.box(0.12, 2.2, 0.12, C.ink, [x, 1.9, -0.35]);
    k.box(0.07, 1.2, 0.07, C.ink, [x * 0.72, 1.75, -0.35], [0, 0, x > 0 ? 0.62 : -0.62]);
  });
  k.box(3.7, 2.1, 0.22, C.ink, [0, 3.1, -0.3], undefined, 0.05);
  k.box(3.5, 1.9, 0.1, C.blue, [0, 3.1, -0.2], undefined, 0.02);
  k.at([-0.85, 3.1, -0.12], 0, () => {
    [[0.72, C.white], [0.52, C.coral], [0.32, C.white], [0.14, C.coral]].forEach(([r, c], i) => k.cyl(r as number, r as number, 0.05 + i * 0.05, c as string, [0, 0, 0], [PI / 2, 0, 0], 48));
  });
  k.box(1.25, 0.2, 0.05, C.white, [0.85, 3.5, -0.12], undefined, 0.03); k.box(0.95, 0.13, 0.05, C.sky, [0.7, 3.2, -0.12], undefined, 0.03);
  k.box(0.9, 0.34, 0.08, C.amber, [0.68, 2.74, -0.11], undefined, 0.04);
  [-1.2, 0, 1.2].forEach((x) => { k.box(0.05, 0.05, 0.5, C.ink, [x, 4.24, 0.02]); k.box(0.3, 0.1, 0.16, C.amber, [x, 4.22, 0.28], [0.5, 0, 0]); });
  k.person([-0.8, 0.22, 1.4], C.coral, 2.9); k.person([-0.35, 0.22, 1.55], C.white, 3.2); k.bush([1.6, 0.2, 1.4], 1.2);
  return 4.4;
};

/** 일반형 — 링크를 줄줄이 단 이정표. */
const general: Maker = (k) => {
  k.plinth("#dff1e6");
  k.cyl(0.11, 0.13, 3.3, C.woodDark, [0.2, 1.85, -0.1]);
  const plank = (y: number, dir: number, c: string, ry: number, w = 1.9) => {
    const s = new THREE.Shape();
    s.moveTo(-w / 2, -0.22); s.lineTo(w / 2 - 0.25, -0.22); s.lineTo(w / 2, 0); s.lineTo(w / 2 - 0.25, 0.22); s.lineTo(-w / 2, 0.22); s.closePath();
    k.at([0.2, y, -0.02], ry + (dir < 0 ? PI : 0), () => {
      k.extrude(s, 0.12, c, [0.35, 0, dir < 0 ? -0.2 : 0.04]);
      [dir < 0 ? -0.24 : 0.19].forEach((z) => k.box(w * 0.5, 0.07, 0.03, c === C.white ? C.mid : C.white, [0.25, 0, z], undefined, 0.02));
    });
  };
  plank(3.15, 1, C.blue, 0.12); plank(2.62, -1, C.amber, -0.1); plank(2.09, 1, C.coral, -0.15); plank(1.56, -1, C.teal, 0.14);
  k.cyl(0.55, 0.65, 0.16, C.leaf, [0.2, 0.28, -0.1], undefined, 32);
  k.box(1.3, 0.1, 0.42, C.wood, [-1.0, 0.62, 1.15]); [-1.5, -0.5].forEach((x) => k.box(0.1, 0.36, 0.36, C.ink, [x, 0.4, 1.15]));
  k.tree([-1.45, 0.2, -1.2], 1.15); k.tree([1.55, 0.2, -1.3], 0.85, C.leafDark);
  k.person([0.95, 0.22, 1.35], C.coral, 3.6); k.bush([1.6, 0.2, 0.9]);
  return 3.5;
};

/** 혼합형 — 검색·쇼핑·기사를 쌓아 올린 컨테이너. */
const mixed: Maker = (k) => {
  k.plinth();
  const unit = (w: number, h: number, d: number, c: string, x: number, y: number, z: number, ry: number, face: () => void) => k.at([x, y, z], ry, () => {
    k.box(w, h, d, c, [0, h / 2, 0], undefined, 0.05);
    for (let i = 0; i < 7; i++) k.box(0.05, h * 0.82, 0.03, c, [w / 2 + 0.012, h / 2, -d / 2 + 0.2 + (i * (d - 0.4)) / 6], [0, PI / 2, 0], 0.01);
    k.at([0, 0, d / 2], 0, face);
  });
  unit(3.0, 1.15, 1.9, C.coral, 0, 0.22, -0.2, 0, () => {
    k.box(1.6, 0.75, 0.05, glass(), [-0.45, 0.55, 0.01]); k.awning(1.8, 0.45, C.white, C.coral, [-0.45, 1.08, 0], 6);
    k.box(0.5, 0.8, 0.06, C.white, [1.0, 0.42, 0.01]);
  });
  unit(2.7, 1.1, 1.8, C.blue, 0.2, 1.38, -0.3, -0.2, () => {
    k.box(1.7, 0.42, 0.1, C.white, [-0.2, 0.55, 0.03], undefined, 0.1); k.box(0.8, 0.08, 0.05, C.mid, [-0.45, 0.55, 0.09], undefined, 0.03); k.cyl(0.13, 0.13, 0.05, C.amber, [0.42, 0.55, 0.09], [PI / 2, 0, 0]);
  });
  unit(2.2, 1.05, 1.7, C.amber, -0.25, 2.49, -0.3, 0.22, () => {
    [-0.66, 0, 0.66].forEach((x, i) => { k.box(0.52, 0.7, 0.05, C.white, [x, 0.53, 0.02], undefined, 0.01); k.box(0.4, i === 1 ? 0.3 : 0.14, 0.03, i === 1 ? C.coral : C.navy, [x, 0.72 - (i === 1 ? 0.06 : 0), 0.05], undefined, 0.01); k.box(0.36, 0.04, 0.03, C.mid, [x, 0.4, 0.05], undefined, 0.005); k.box(0.3, 0.04, 0.03, C.mid, [x - 0.03, 0.3, 0.05], undefined, 0.005); });
  });
  k.cyl(0.035, 0.035, 0.7, C.white, [-0.7, 3.85, -0.5]); k.ball(0.09, C.coral, [-0.7, 4.22, -0.5]);
  k.person([0.45, 0.22, 1.4], C.blue, 2.8); k.parcel(0.36, [-1.5, 0.22, 1.45], 0.3); k.bush([1.65, 0.2, 1.4], 1.1);
  return 4;
};

const MAKERS: Record<string, Maker> = {
  shopping, deal, ranking, boutique, search, directory, coupon, blog, article, enterprise, google_ads, general, mixed,
};
export const KINDS = Object.keys(MAKERS);

export function makeModel(kind: string): Model {
  const k = new Kit();
  const height = (MAKERS[kind] ?? general)(k);
  const group = k.build();
  return { group, height, tick: (t) => k.ticks.forEach((f) => f(t)) };
}

/** 브랜드 심볼의 커서를 입체로 만든 것. 끝점이 원점이다. */
export function makeCursor(): THREE.Group {
  const pts = [[18, 11], [18, 46.2], [26.8, 37.4], [33.4, 52.8], [37.8, 50.6], [31.2, 35.2], [42.2, 35.2]];
  const s = new THREE.Shape(pts.map(([x, y]) => new THREE.Vector2((x - 18) / 20, -(y - 11) / 20)));
  const k = new Kit();
  k.extrude(s, 0.3, C.navy, [0, 0, -0.2], undefined, 0.17);
  k.extrude(s, 0.16, C.white, [0, 0, 0.16], undefined, 0.05);
  return k.build();
}
