// The page's colour comes from the cover at the top.
import { useEffect } from "./lib.js";

const PLAIN = "hsl(200 12% 22%)";
const known = new Map();

/** A dark tone of the picture's most striking colour, that white text is readable on. */
function toneOf(image) {
  if (known.has(image.src)) return known.get(image.src);
  const size = 40;
  const canvas = Object.assign(document.createElement("canvas"), { width: size, height: size });
  const context = canvas.getContext("2d", { willReadFrequently: true });
  context.drawImage(image, 0, 0, size, size);
  const { data } = context.getImageData(0, 0, size, size);
  const hues = Array.from({ length: 24 }, () => ({ weight: 0, saturation: 0 }));
  let coloured = 0;
  for (let i = 0; i < data.length; i += 4) {
    const [r, g, b] = [data[i] / 255, data[i + 1] / 255, data[i + 2] / 255];
    const high = Math.max(r, g, b), low = Math.min(r, g, b), range = high - low;
    if (range < 0.12) continue; // grey says nothing
    const hue = high === r ? ((g - b) / range + 6) % 6 : high === g ? (b - r) / range + 2 : (r - g) / range + 4;
    const bin = hues[Math.floor(hue * 4) % 24], saturation = range / high;
    bin.weight += range;
    bin.saturation += range * saturation;
    coloured += range;
  }
  const best = hues.reduce((a, b) => (b.weight > a.weight ? b : a));
  const saturation = coloured / (size * size) < 0.02 ? 0 : Math.min(0.7, Math.max(0.35, best.saturation / best.weight));
  const tone = `hsl(${hues.indexOf(best) * 15 + 7} ${Math.round(saturation * 100)}% 22%)`;
  known.set(image.src, tone);
  return tone;
}
const setTone = (tone) => document.documentElement.style.setProperty("--tone", tone);

/** Gives the page the colour of this cover; a plain one without a cover, or if it can't be loaded. */
export function useTone(cover) {
  useEffect(() => {
    if (!cover) return setTone(PLAIN);
    const image = new Image();
    image.onload = () => setTone(toneOf(image));
    image.onerror = () => setTone(PLAIN);
    image.src = cover;
    return () => (image.onload = image.onerror = null);
  }, [cover]);
}
