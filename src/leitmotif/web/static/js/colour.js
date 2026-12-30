// The page's colour comes from the cover at the top.
import { useEffect, useState } from "./lib.js";

const PLAIN = "hsl(200 12% 22%)";
const known = new Map();

/** The pictures' most striking colour, as hue and saturation. */
function hueOf(images) {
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
  const found = `${best * 15 + 7} ${Math.round(strength * 100)}%`;
  known.set(key, found);
  return found;
}
/** A dark tone of it, that white text is readable on. */
const toneOf = (images) => `hsl(${hueOf(images)} 22%)`;
/** The picture at this address; null if it can't be loaded. */
const loaded = (address) => new Promise((done) => {
  const image = new Image();
  image.onload = () => done(image);
  image.onerror = () => done(null);
  image.src = address;
});
const setTone = (tone) => document.documentElement.style.setProperty("--tone", tone);

/** Gives the page the colour of these covers; a plain one if there are none, or none can be loaded. */
export function useTone(...covers) {
  const wanted = covers.filter(Boolean);
  useEffect(() => {
    let current = true;
    Promise.all(wanted.map(loaded)).then((images) => {
      const found = images.filter(Boolean);
      if (current) setTone(found.length ? toneOf(found) : PLAIN);
    });
    return () => (current = false);
  }, [wanted.join(" ")]);
}

/** The colour of each of these covers by its address, once they are loaded. */
export function useColours(covers) {
  const [colours, setColours] = useState({});
  const wanted = [...new Set(covers.filter(Boolean))];
  useEffect(() => {
    let current = true;
    Promise.all(wanted.map(loaded)).then((images) => {
      if (current) setColours(Object.fromEntries(wanted.flatMap((cover, i) => (images[i] ? [[cover, `hsl(${hueOf([images[i]])} 46%)`]] : []))));
    });
    return () => (current = false);
  }, [wanted.join(" ")]);
  return colours;
}
