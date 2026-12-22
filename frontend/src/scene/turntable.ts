/** 고른 가게 한 채를 돌려 보는 회전대. 끌면 돌아가고, 놓으면 천천히 제자리로 온다. */
import * as THREE from "three";
import { Governor, addLights, fontsReady, makeRenderer } from "./light";
import { makeModel, type Model } from "./models";

export async function startTurntable(canvas: HTMLCanvasElement, first: string, still: boolean) {
  await fontsReady();
  const renderer = makeRenderer(canvas, 2);
  const scene = new THREE.Scene();
  addLights(scene, 7, 2048, 0.2, "#20325e");
  const camera = new THREE.PerspectiveCamera(22, 1, 0.1, 100);
  const cache = new Map<string, Model>();
  let cur: { m: Model; in: number } | null = null, yaw = -0.1, vel = 0, drag = false, px = 0, h = 4;

  const show = (kind: string) => {
    if (cur) scene.remove(cur.m.group);
    let m = cache.get(kind); if (!m) { m = makeModel(kind); cache.set(kind, m); }
    scene.add(m.group); cur = { m, in: still ? 1 : 0 };
    if (still) draw(0, 0);
  };
  const layout = () => {
    const r = canvas.getBoundingClientRect();
    renderer.setSize(Math.max(1, r.width), Math.max(1, r.height), false);
    camera.aspect = r.width / Math.max(1, r.height); camera.updateProjectionMatrix();
  };
  const down = (e: PointerEvent) => { drag = true; px = e.clientX; canvas.setPointerCapture(e.pointerId); };
  const move = (e: PointerEvent) => { if (!drag) return; vel = (e.clientX - px) * 0.012; yaw += vel; px = e.clientX; if (still) draw(0, 0); };
  const up = () => { drag = false; };
  canvas.addEventListener("pointerdown", down); canvas.addEventListener("pointermove", move);
  canvas.addEventListener("pointerup", up); canvas.addEventListener("pointercancel", up);

  function draw(t: number, dt: number) {
    if (!cur) return;
    if (!drag && !still) { yaw += vel; vel *= 0.92; yaw += (Math.sin(t * 0.35) * 0.4 - 0.05 - yaw) * Math.min(1, dt * 0.8); }
    cur.in = Math.min(1, cur.in + dt * 2.6);
    const e = 1 - Math.pow(1 - cur.in, 3);
    cur.m.group.rotation.y = yaw + (1 - e) * -0.9;
    cur.m.group.scale.setScalar(0.72 + 0.28 * e);
    cur.m.tick(t);
    const goal = Math.max(cur.m.height, 3.6); h += (goal - h) * (still ? 1 : Math.min(1, dt * 7));
    const d = (8.4 + h * 2.05) * Math.max(1, 1.12 / camera.aspect);
    camera.position.set(d * 0.4, d * 0.4 + h * 0.3, d * 0.82); camera.lookAt(0, h * 0.4, 0);
    renderer.render(scene, camera);
  }
  layout(); show(first);
  const ro = new ResizeObserver(() => { layout(); if (still) draw(0, 0); }); ro.observe(canvas);
  const gov = new Governor(renderer, layout);
  let raf = 0, last = 0, time = 0, visible = true;
  const loop = (now: number) => {
    raf = requestAnimationFrame(loop);
    const ms = last ? now - last : 0, dt = Math.min(0.05, ms / 1000); last = now;
    if (!visible || document.hidden) return;
    time += dt; draw(time, dt);
    if (ms && !gov.tick(ms)) { cancelAnimationFrame(raf); still = true; if (cur) cur.in = 1; draw(time, 0); }
  };
  const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; }); io.observe(canvas);
  draw(0, 0);
  if (!still) raf = requestAnimationFrame(loop);
  return {
    show,
    stop: () => {
      cancelAnimationFrame(raf); ro.disconnect(); io.disconnect();
      canvas.removeEventListener("pointerdown", down); canvas.removeEventListener("pointermove", move);
      canvas.removeEventListener("pointerup", up); canvas.removeEventListener("pointercancel", up);
      cache.forEach((m) => m.group.traverse((o) => { if (o instanceof THREE.Mesh) o.geometry.dispose(); }));
      renderer.dispose();
    },
  };
}
