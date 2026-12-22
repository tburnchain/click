// 3D 모형을 src/assets/models/*.webp 로 굽는다. 모형(src/scene/models.ts)을 고치면 다시 실행한다.
//   npm i --no-save playwright-core && node tools/bake.mjs [kind ...]
import { writeFileSync, mkdirSync } from "node:fs";
import { createServer } from "vite";
const { chromium } = await import(process.env.PLAYWRIGHT ?? "playwright-core");

const out = new URL("../src/assets/models/", import.meta.url);
mkdirSync(out, { recursive: true });
const vite = await createServer({ server: { port: 5199 }, logLevel: "error" });
await vite.listen();
const browser = await chromium.launch({ channel: "chrome", args: ["--enable-webgl", "--ignore-gpu-blocklist"] });
const page = await browser.newPage();
page.on("pageerror", (e) => console.log("ERR", e.message));
await page.goto("http://localhost:5199/bake.html");
await page.waitForSelector("body[data-ready]");
const kinds = process.argv.slice(2).length ? process.argv.slice(2) : await page.evaluate(() => window.kinds);
for (const k of kinds) {
  const url = await page.evaluate((x) => window.bake(x), k);
  const buf = Buffer.from(url.split(",")[1], "base64");
  writeFileSync(new URL(`${k}.webp`, out), buf);
  console.log(k, Math.round(buf.length / 1024) + "KB");
}
await browser.close(); await vite.close();
