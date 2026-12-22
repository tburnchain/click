/** 공통 조명·렌더러 설정 — 한낮의 스튜디오 조명 하나로 모든 모형을 통일한다. */
import * as THREE from "three";

/** 프레임이 밀리면 해상도를 단계적으로 낮춘다. 그래도 느리면 false 를 돌려 정지 화면으로 바꾸게 한다. */
export class Governor {
  private n = 0; private sum = 0; private step = 0; private warm = 45;
  constructor(private r: THREE.WebGLRenderer, private relayout: () => void, private steps = [1.25, 1, 0.85]) {}
  /** ms: 직전 프레임 간격. 계속 움직여도 되면 true. */
  tick(ms: number): boolean {
    if (this.warm > 0) { this.warm--; return true; }
    if (ms > 400) return true;
    this.sum += ms; this.n++;
    if (this.n < 24 && this.sum < 1400) return true;
    const avg = this.sum / this.n; this.n = this.sum = 0;
    if (avg < 36) return true;
    while (this.step < this.steps.length && this.steps[this.step] >= this.r.getPixelRatio()) this.step++;
    if (this.step >= this.steps.length) return avg < 55;
    this.r.setPixelRatio(this.steps[this.step++]); this.relayout(); this.warm = 6;
    return true;
  }
}

export function makeRenderer(canvas: HTMLCanvasElement, maxDpr = 1.75) {
  const r = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
  r.setPixelRatio(Math.min(window.devicePixelRatio || 1, maxDpr));
  r.shadowMap.enabled = true;
  r.shadowMap.type = THREE.PCFShadowMap;
  r.setClearColor(0x000000, 0);
  return r;
}

export function addLights(scene: THREE.Scene, span: number, mapSize = 2048, shade = 0.26, shadeColor = "#061a5c") {
  scene.add(new THREE.HemisphereLight("#ffffff", "#c6d2f0", 2.0));
  const sun = new THREE.DirectionalLight("#fff3df", 2.6);
  sun.position.set(-span * 0.5, span * 1.5, span * 0.85);
  sun.castShadow = true;
  sun.shadow.mapSize.set(mapSize, mapSize);
  const c = sun.shadow.camera;
  c.left = c.bottom = -span; c.right = c.top = span; c.near = 0.1; c.far = span * 5;
  sun.shadow.bias = -0.0006; sun.shadow.normalBias = 0.03; sun.shadow.radius = 5;
  scene.add(sun, sun.target);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(200, 200), new THREE.ShadowMaterial({ color: shadeColor, opacity: shade }));
  floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true;
  scene.add(floor);
  return sun;
}

/** 간판 글자가 폴백 서체로 굽히지 않도록, 텍스처를 만들기 전에 서체를 기다린다. */
export async function fontsReady() {
  try { await document.fonts.load('900 48px "Wanted Sans Variable"', "NEWS123"); } catch { /* 폴백 서체로 진행 */ }
}
