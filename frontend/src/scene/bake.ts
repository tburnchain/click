/** 개발용: 모형을 정지 이미지로 굽는다(bake.html). WebGL 이 없는 환경과 목록 썸네일에 쓴다.
 *  `npm run dev` 후 /bake.html?kind=shopping 을 투명 배경으로 캡처하면 된다. */
import * as THREE from "three";
import "wanted-sans/fonts/webfonts/variable/split/WantedSansVariable.css";
import { addLights, fontsReady, makeRenderer } from "./light";
import { KINDS, makeModel } from "./models";

declare global { interface Window { bake: (kind: string, size?: number) => string; kinds: string[] } }
await fontsReady();
const canvas = document.querySelector("canvas")!;
const renderer = makeRenderer(canvas, 1);
window.kinds = KINDS;
window.bake = (kind, size = 720) => {
  renderer.setSize(size, size, false);
  const scene = new THREE.Scene();
  addLights(scene, 7, 2048, 0.2);
  const m = makeModel(kind);
  m.tick(1.2); scene.add(m.group);
  const cam = new THREE.PerspectiveCamera(22, 1, 0.1, 100);
  const h = Math.max(m.height, 3.4), d = 10.4 + h * 2.4;
  cam.position.set(d * 0.47, d * 0.42 + h * 0.3, d * 0.78);
  cam.lookAt(0.25, h * 0.42, 0);
  renderer.render(scene, cam);
  return canvas.toDataURL("image/webp", 0.86);
};
document.body.dataset.ready = "1";
