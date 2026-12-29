// The page's colour comes from the cover at the top.
import { useEffect } from "./lib.js";

const PLAIN = "hsl(200 12% 22%)";
const known = new Map();

/** A dark tone of the pictures' most striking colour, that white text is readable on. */
function toneOf(images) {
  const key = images.map((image) => image.src).join(" ");
  if (known.has(key)) return known.get(key);
  const size = 40;
  const canvas = Object.assign(document.createElement("canvas"), { width: size, height: size });
  const context = canvas.getContext("2d", { willReadFrequently: true });
  const pixels = images.map((image) => {
    context.drawImage(image, 0, 0, size, size);
    return context.getImageData(0, 0, size, size).data;
  });
  const hues = Array.from({ length: 24 }, () => ({ weight: 0, saturation: 0 }));
  for (const data of pixels) {
    const found = [];
    let coloured = 0;
    for (let i = 0; i < data.length; i += 4) {
      const [r, g, b] = [data[i] / 255, data[i + 1] / 255, data[i + 2] / 255];
      const high = Math.max(r, g, b), low = Math.min(r, g, b), range = high - low;
      if (range < 0.12) continue; // grey says nothing
      const hue = high === r ? ((g - b) / range + 6) % 6 : high === g ? (b - r) / range + 2 : (r - g) / range + 4;
      found.push([Math.floor(hue * 4) % 24, range, range / high]);
      coloured += range;
    }
    if (coloured / (size * size) < 0.02) continue; // black and white
    for (const [bin, range, saturation] of found) { // each cover counts the same, however bright it is
      hues[bin].weight += range / coloured;
      hues[bin].saturation += (range / coloured) * saturation;
    }
  }
  // With several covers, shades next to each other count together
  const near = (i) => (images.length < 2 ? hues[i].weight : hues.at(i - 1).weight + hues[i].weight * 1.5 + hues[(i + 1) % 24].weight);
  const best = hues.reduce((top, _, i) => (near(i) > near(top) ? i : top), 0);
  const { weight, saturation } = hues[best];
  const strength = weight ? Math.min(0.7, Math.max(0.35, saturation / weight)) : 0;
  const tone = `hsl(${best * 15 + 7} ${Math.round(strength * 100)}% 22%)`;
  known.set(key, tone);
  return tone;
}
const setTone = (tone) => document.documentElement.style.setProperty("--tone", tone);

/** Gives the page the colour of these covers; a plain one if there are none, or none can be loaded. */
export function useTone(...covers) {
  const wanted = covers.filter(Boolean);
  useEffect(() => {
    let current = true;
    const loaded = wanted.map((cover) => new Promise((done) => {
      const image = new Image();
      image.onload = () => done(image);
      image.onerror = () => done(null);
      image.src = cover;
    }));
    Promise.all(loaded).then((images) => {
      const found = images.filter(Boolean);
      if (current) setTone(found.length ? toneOf(found) : PLAIN);
    });
    return () => (current = false);
  }, [wanted.join(" ")]);
}
