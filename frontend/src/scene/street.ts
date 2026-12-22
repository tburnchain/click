/** 첫 화면의 상점가. 상품 상자가 벨트를 타고 들어오고, 커서가 가게를 누르면 수수료 동전이 튄다. */
import * as THREE from "three";
import { C, Kit, mat } from "./kit";
import { Governor, addLights, fontsReady, makeRenderer } from "./light";
import { makeCursor, makeModel, type Model } from "./models";

const GAP = 5.5;
const ROWS: string[][] = [
  ["article", "enterprise", "google_ads", "mixed"],
  ["directory", "shopping", "search", "ranking"],
  ["boutique", "deal", "coupon", "blog"],
];
/** 커서가 스스로 돌 때의 순서(앞줄·가운데 위주). */
const TOUR = ["shopping", "coupon", "ranking", "deal", "search", "blog", "directory", "boutique"];
const BELTS = [-GAP / 2, GAP / 2];
const X0 = -GAP * 1.5;

export interface StreetHooks {
  onAim: (kind: string | null, x: number, y: number) => void;
  onPick: (kind: string) => void;
  /** 화면 비율에 따라 장면 중심을 놓을 위치(0~1)와 거리 배율. */
  frame: (w: number, h: number) => { cx: number; cy: number; zoom: number };
}

interface Coin { mesh: THREE.Mesh; v: THREE.Vector3; life: number }

export async function startStreet(canvas: HTMLCanvasElement, hooks: StreetHooks, still: boolean) {
  await fontsReady();
  const renderer = makeRenderer(canvas);
  const scene = new THREE.Scene();
  addLights(scene, 15, 2048, 0.3);
  const camera = new THREE.PerspectiveCamera(17, 1, 1, 300);
  const town = new THREE.Group(); scene.add(town);

  const shops = new Map<string, { m: Model; pos: THREE.Vector3; lift: number }>();
  const hits: THREE.Mesh[] = [];
  ROWS.forEach((row, r) => row.forEach((kind, i) => {
    const m = makeModel(kind);
    const pos = new THREE.Vector3(X0 + i * GAP, 0, (r - 1) * GAP);
    m.group.position.copy(pos); town.add(m.group);
    shops.set(kind, { m, pos, lift: 0 });
    const hit = new THREE.Mesh(new THREE.BoxGeometry(4.2, m.height + 0.4, 4.2), new THREE.MeshBasicMaterial({ visible: false }));
    hit.position.copy(pos).setY(m.height / 2); hit.userData.kind = kind;
    town.add(hit); hits.push(hit);
  }));

  // 벨트와 입고 게이트
  const k = new Kit();
  const from = X0 - 5.6, to = X0 + GAP * 3 + 3.2, len = to - from;
  BELTS.forEach((z) => {
    k.box(len, 0.16, 0.86, C.white, [(from + to) / 2, 0.1, z], undefined, 0.05);
    k.box(len - 0.1, 0.05, 0.62, C.ink, [(from + to) / 2, 0.19, z], undefined, 0.01);
    for (let x = from + 0.4; x < to; x += 0.55) k.box(0.05, 0.02, 0.6, C.mid, [x, 0.225, z], undefined, 0.005);
    k.box(1.5, 1.55, 1.7, C.amber, [from + 0.3, 0.78, z], undefined, 0.07); k.box(0.06, 0.8, 0.8, C.navy, [from + 1.06, 0.6, z], undefined, 0.02);
    k.box(1.6, 0.12, 1.8, C.white, [from + 0.3, 1.6, z]);
  });
  town.add(k.build());

  const COLORS: [string, string][] = [[C.wood, C.amber], [C.white, C.blue], [C.coral, C.white], [C.wood, C.white], [C.teal, C.white], [C.sky, C.white]];
  const parcels = BELTS.flatMap((z, b) => Array.from({ length: 9 }, (_, i) => {
    const pk = new Kit(); const [c, t] = COLORS[(i + b * 2) % COLORS.length];
    pk.parcel(0.44 + ((i * 7) % 3) * 0.05, [0, 0, 0], (i % 4) * 0.12 - 0.15, c, t);
    const g = pk.build(); g.position.set(0, 0.23, z); g.traverse((o) => { o.castShadow = false; }); town.add(g);
    return { g, off: (i / 9) + b * 0.05 };
  }));

  // 커서와 동전
  const cursor = makeCursor(); cursor.scale.setScalar(1.15); cursor.traverse((o) => { o.castShadow = false; });
  const aim = new THREE.Group(); aim.add(cursor); town.add(aim);
  cursor.rotation.set(-0.35, 0.42, 0.06);
  const coinGeo = new THREE.CylinderGeometry(0.2, 0.2, 0.07, 26), coinMat = mat(C.amber, { rough: 0.28, metal: 0.45, glow: 0.12 });
  const coins: Coin[] = Array.from({ length: 14 }, () => {
    const mesh = new THREE.Mesh(coinGeo, coinMat); mesh.visible = false; town.add(mesh);
    return { mesh, v: new THREE.Vector3(), life: 0 };
  });
  const burst = (at: THREE.Vector3) => coins.forEach((c, i) => {
    const a = (i / coins.length) * Math.PI * 2 + Math.random();
    c.mesh.position.copy(at); c.v.set(Math.cos(a) * (1 + Math.random()), 4.4 + Math.random() * 2.2, Math.sin(a) * (1 + Math.random()));
    c.mesh.rotation.set(Math.random() * 3, Math.random() * 3, 0); c.life = 1.5; c.mesh.visible = true;
  });

  let hover: string | null = null, tour = 0, target = TOUR[0], phase = 0, clicked = false, W = 1, H = 1;
  const mouse = new THREE.Vector2(0, 0), lean = new THREE.Vector2(0, 0), ray = new THREE.Raycaster();
  const tip = (kind: string) => { const s = shops.get(kind)!; return new THREE.Vector3(s.pos.x + 0.15, s.m.height + 0.55, s.pos.z + 0.4); };
  aim.position.copy(tip(target));

  const layout = () => {
    const r = canvas.getBoundingClientRect(); W = Math.max(1, r.width); H = Math.max(1, r.height);
    renderer.setSize(W, H, false); camera.aspect = W / H;
    const f = hooks.frame(W, H);
    camera.userData.zoom = f.zoom;
    camera.setViewOffset(W, H, (0.5 - f.cx) * W, (0.5 - f.cy) * H, W, H);
    camera.updateProjectionMatrix();
  };
  const place = () => {
    const d = 78 * camera.userData.zoom, az = 0.6 + lean.x * 0.07, el = 0.55 - lean.y * 0.035;
    camera.position.set(Math.sin(az) * Math.cos(el) * d, Math.sin(el) * d, Math.cos(az) * Math.cos(el) * d);
    camera.lookAt(0, 1.2, 0);
  };

  const pointer = (e: PointerEvent) => {
    const r = canvas.getBoundingClientRect();
    mouse.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(mouse, camera);
    const over = e.target === canvas ? (ray.intersectObjects(hits)[0]?.object.userData.kind as string | undefined) : undefined;
    if ((over ?? null) !== hover) {
      hover = over ?? null; canvas.style.cursor = hover ? "pointer" : "";
      if (hover) { target = hover; phase = 0; clicked = false; }
      if (still) draw(0, 0);
    }
  };
  const click = (e: MouseEvent) => {
    pointer(e as PointerEvent);
    if (hover) hooks.onPick(hover);
  };
  window.addEventListener("pointermove", pointer, { passive: true });
  canvas.addEventListener("click", click);

  const v = new THREE.Vector3();
  function draw(t: number, dt: number) {
    lean.lerp(mouse, Math.min(1, dt * 2.5)); place();
    phase += dt;
    if (!hover && phase > 3.4) { tour = (tour + 1) % TOUR.length; target = TOUR[tour]; phase = 0; clicked = false; }
    const goal = tip(target);
    aim.position.lerp(goal, still ? 1 : 1 - Math.exp(-dt * 6));
    // 도착 후 0.9초에 한 번 누른다
    const press = phase > 0.9 && phase < 1.15 ? Math.sin(((phase - 0.9) / 0.25) * Math.PI) : 0;
    cursor.position.y = Math.sin(t * 2.2) * 0.09 - press * 0.5;
    if (press > 0.6 && !clicked) { clicked = true; burst(goal.clone().setY(goal.y - 0.4)); }
    for (const [kind, s] of shops) {
      const up = kind === target ? 0.28 - press * 0.22 : 0;
      s.lift += (up - s.lift) * (still ? 1 : 1 - Math.exp(-dt * 8));
      s.m.group.position.y = s.lift; s.m.tick(t);
    }
    parcels.forEach((p) => {
      const f = (p.off + t * 0.028) % 1; p.g.position.x = from + 1 + f * (len - 1.4);
      const edge = Math.min(1, Math.min(f, 1 - f) * 22); p.g.scale.setScalar(Math.max(0.001, edge));
    });
    coins.forEach((c) => {
      if (c.life <= 0) { c.mesh.visible = false; return; }
      c.life -= dt; c.v.y -= 11 * dt; c.mesh.position.addScaledVector(c.v, dt);
      c.mesh.rotation.x += dt * 7; c.mesh.rotation.y += dt * 5; c.mesh.scale.setScalar(Math.min(1, c.life * 3));
    });
    renderer.render(scene, camera);
    v.copy(goal).setY(goal.y + 1.0).project(camera);
    hooks.onAim(target, (v.x * 0.5 + 0.5) * W, (-v.y * 0.5 + 0.5) * H);
  }

  layout();
  const ro = new ResizeObserver(() => { layout(); if (still) draw(0, 0); }); ro.observe(canvas);
  const gov = new Governor(renderer, layout);
  let raf = 0, last = 0, time = 0, visible = true;
  const loop = (now: number) => {
    raf = requestAnimationFrame(loop);
    const ms = last ? now - last : 0, dt = Math.min(0.05, ms / 1000); last = now;
    if (!visible || document.hidden) return;
    time += dt; draw(time, dt);
    // 아주 느린 기기: 계속 돌리지 않고, 가리킬 때만 다시 그린다
    if (ms && !gov.tick(ms)) { cancelAnimationFrame(raf); still = true; draw(time, 0); }
  };
  const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; }); io.observe(canvas);
  renderer.shadowMap.autoUpdate = false; renderer.shadowMap.needsUpdate = true;
  draw(0, 0);
  if (!still) raf = requestAnimationFrame(loop);

  return () => {
    cancelAnimationFrame(raf); ro.disconnect(); io.disconnect();
    window.removeEventListener("pointermove", pointer); canvas.removeEventListener("click", click);
    scene.traverse((o) => { if (o instanceof THREE.Mesh) o.geometry.dispose(); });
    renderer.dispose();
  };
}
