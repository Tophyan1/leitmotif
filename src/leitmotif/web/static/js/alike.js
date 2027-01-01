// Which eras sound alike: a triangle of squares, era against era, and the songs that two of them share.
import { AsTable } from "./charts.js";
import { count, html, number, percent, useState } from "./lib.js";
import { By, Picture, SongLink } from "./songs.js";

const STEPS = [0.08, 0.2, 0.35, 0.55]; // most eras have little in common, so equal steps would hide the differences
const shade = (like) => 20 * (STEPS.filter((step) => like >= step).length + 1);

export function Alike({ eras, pairs }) {
  const of = (later, earlier) => pairs.find((pair) => pair.later === later && pair.earlier === earlier);
  const nearest = (later) => pairs.filter((pair) => pair.later === later).reduce((best, pair) => (pair.like > best.like ? pair : best));
  const [open, setOpen] = useState(() => nearest(eras.length - 1)); // is what you play now a return?
  const later = eras[open.later].label, earlier = eras[open.earlier].label, most = nearest(open.later);
  return html`<section><h2>Which eras sound alike</h2>
    <p class="note">The stronger the colour, the more two eras have in common: the same songs, played as much. Neighbours usually
      are alike; a strong square far from the edge of the stairs is a return. Press a square for the songs.</p>
    <div class="alike">
      <div><div class="matrix" style=${{ "--eras": eras.length }} role="group" aria-label="Two eras">${eras.map((era, a) => [
        html`<span class="era-name">${a + 1} <em>${era.label}</em></span>`,
        ...eras.map((other, b) => { const pair = b < a && of(a, b); return b > a ? html`<span></span>` : b === a ? html`<span class="self">${a + 1}</span>`
          : html`<button type="button" class="hour" key=${`${a} ${b}`} aria-label=${`${other.label} and ${era.label}`} aria-pressed=${pair === open} style=${{ "--share": `${shade(pair.like)}%` }}
            data-tip=${`${other.label} and ${era.label}: ${percent(pair.like)} alike`} onClick=${() => setOpen(pair)}></button>`; })])}</div>
        <div class="shades" aria-hidden="true"><span>Little in common</span>
          ${[20, 40, 60, 80, 100].map((share) => html`<i class="hour" style=${{ "--share": `${share}%` }}></i>`)}<span>Much</span></div>
        <${AsTable} head=${["", ...eras.slice(0, -1).map((era) => era.label)]}
          rows=${eras.slice(1).map((era, i) => [era.label, ...eras.slice(0, -1).map((_, b) => (b <= i ? percent(of(i + 1, b).like) : ""))])} /></div>
      <div role="status"><h3>${earlier} and ${later}</h3>
        <p class="note under">${percent(open.like)} alike, with ${count(open.shared, "song")} in common. ${most === open
          ? `No era before ${later} is more like it.` : `Of the eras before it, ${eras[most.earlier].label} is most like ${later} (${percent(most.like)}).`}</p>
        <ol class="list">${open.songs.map((song) => html`<li key=${song.uri}><${Picture} src=${song.cover} />
          <span class="what"><${SongLink} uri=${song.uri}><b>${song.name}</b><//><span><${By} song=${song} /></span></span>
          <span>${number(song.plays_earlier)} and ${count(song.plays_later, "play")}</span></li>`)}</ol></div>
    </div></section>`;
}
