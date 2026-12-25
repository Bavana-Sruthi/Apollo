// Measures the colours of the design system against each other: npm run contrast
import { readFileSync } from "node:fs";
const css = readFileSync(new URL("app/globals.css", import.meta.url), "utf8");
const colour = Object.fromEntries([...css.matchAll(/--color-([a-z]+): (#[0-9a-f]{6})/g)].map(([, name, hex]) => [name, hex]));
const light = (hex) => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16) / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)).reduce((sum, c, n) => sum + c * [0.2126, 0.7152, 0.0722][n], 0);
const contrast = (a, b) => ((x, y) => (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05))(light(colour[a]), light(colour[b]));
const grounds = ["night", "deep", "panel", "raised"];
const pairs = [
  ...["ivory", "faded", "gold", "sky", "rust"].flatMap((text) => grounds.map((ground) => [text, ground, 4.5])),
  ["deep", "gold", 4.5], ["deep", "ivory", 4.5], ["soot", "paper", 4.5], ["edge", "night", 3], ["edge", "panel", 3],
];
const bad = pairs.filter(([a, b, least]) => contrast(a, b) < least);
for (const [a, b, least] of pairs) console.log(`${contrast(a, b).toFixed(1).padStart(5)}  ${a} on ${b}${contrast(a, b) < least ? `   LESS THAN ${least}` : ""}`);
process.exit(bad.length ? 1 : 0);
