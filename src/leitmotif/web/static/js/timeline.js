// Obsessions over time: when each song had its best days, and how intense they were.
import { useTone } from "./colour.js";
import { Fading } from "./fading.js";
import { count, day, html, Link, percent, shortMonth, useEffect, useLayoutEffect, useRef, useState } from "./lib.js";
import { DAY, Picker, time } from "./periods.js";
import { PlainHead } from "./shared.js";
import { byText, Picture, SongLink } from "./songs.js";

const iso = (ms) => new Date(ms).toISOString().slice(0, 10);
const KINDS = {
  week: { label: "Best week", days: "7 days", show: "Show this week", then: "that week", lowest: 7 },
  quarter: { label: "Best 90 days", days: "90 days", show: "Show these 90 days", then: "those 90 days", lowest: 30 },
};
const TOP = 34, BOTTOM = 30, LEFT = 34, RIGHT = 12; // pixels around the plot
const overlap = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;

const pen = document.createElement("canvas").getContext("2d");
function textWidth(text) {
  pen.font = `14px ${getComputedStyle(document.body).fontFamily}`; // as .song-name in style.css
  return pen.measureText(text).width;
}

function useWidth() {
  const element = useRef(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(element.current);
    return () => observer.disconnect();
  }, []);
  return [element, width];
}

/** Places the biggest obsessions as covers with a name where both fit, and all others as dots. */
function arrange(found, x, y, width, size) {
  const taken = [];
  let covers = Math.max(6, Math.round(width / 50));
  const points = found.map((one) => ({ x: x(time(one.first)), y: y(one.burst) }));
  return found.map((one, i) => {
    const at = points[i];
    const box = { left: at.x - size / 2, right: at.x + size / 2, top: at.y - size / 2, bottom: at.y + size / 2 };
    // A dot at the edge of a cover is fine, but one in its middle would leave little of it to see or press
    const crossed = points.some((other) => other !== at && Math.hypot(other.x - at.x, other.y - at.y) < size / 2);
    const fits = covers > 0 && !crossed && box.left >= 0 && box.right <= width && !taken.some((other) => overlap(box, other));
    if (!fits) return { one, at };
    covers -= 1;
    taken.push(box);
    const wide = Math.min(170, Math.ceil(textWidth(one.name)) + 2);
    for (const left of [box.right + 5, box.left - 5 - wide]) {
      const label = { left, right: left + wide, top: at.y - 10, bottom: at.y + 10 };
      if (label.left < LEFT || label.right > width || taken.some((other) => overlap(label, other))) continue;
      if (points.some((dot) => overlap(label, { left: dot.x - 7, right: dot.x + 7, top: dot.y - 7, bottom: dot.y + 7 }))) continue;
      taken.push(label);
      return { one, at, cover: true, label: { left, wide } };
    }
    return { one, at, cover: true };
  });
}

/** The start of every year, month or week in the chart, as many as there is room for. */
function ticks(first, last, width) {
  const from = new Date(time(first)), days = (time(last) - time(first)) / DAY + 1, found = [];
  if (days <= 62) {
    const step = Math.max(1, Math.ceil(days / (width / 80)));
    for (let ms = time(first); ms <= time(last); ms += step * DAY) found.push([ms, day(iso(ms)).replace(/ \d+$/, "")]);
    return found;
  }
  const step = Math.max(1, Math.ceil(days / 30.4 / (width / 56)));
  const months = step > 6 ? 12 * Math.ceil(step / 12) : [1, 2, 3, 6].find((n) => n >= step) ?? 6;
  for (let m = months >= 12 ? 0 : from.getUTCMonth() - (from.getUTCMonth() % months); ; m += months) {
    const ms = Date.UTC(from.getUTCFullYear(), m, 1);
    if (ms > time(last)) return found;
    if (ms < time(first)) continue;
    const date = iso(ms);
    found.push([ms, date.slice(5, 7) === "01" ? date.slice(0, 4) : shortMonth(date)]);
  }
}

function Chart({ page, choices, found, kind, go }) {
  const [element, width] = useWidth();
  const [open, setOpen] = useState(null);
  const opener = useRef(null);
  useEffect(() => setOpen(null), [found]);
  const small = width < 560;
  const height = small ? 400 : 500, size = small ? 34 : 48;
  const from = time(page.first), to = time(page.last) + DAY;
  const { lowest } = KINDS[kind];
  const highest = Math.max(...found.map((one) => one.burst), lowest * 1.5);
  // Room for half a cover above the highest and below the lowest one
  // Every step up multiplies: most obsessions are small, and would be squeezed together at the bottom
  const y = (burst) => height - BOTTOM - size / 2 - (Math.log(burst / lowest) / Math.log(highest / lowest)) * (height - TOP - BOTTOM - size);
  const x = (ms) => LEFT + ((ms - from) / (to - from)) * (width - LEFT - RIGHT);
  const lines = [lowest, 10, 20, 50, 100, 200, 500, 1000].filter((n) => n >= lowest && n <= highest);

  const show = (one) => (event) => { opener.current = event.currentTarget; setOpen(one); };
  const close = () => { setOpen(null); opener.current?.focus(); };
  const eras = (choices.era_sets[0]?.eras ?? []).map((era) => ({ ...era, left: Math.max(x(time(era.first)), LEFT), right: Math.min(x(time(era.last) + DAY), width - RIGHT) }));
  const placed = width ? arrange(found, x, y, width, size) : [];
  const covers = placed.filter((item) => item.cover), dots = placed.filter((item) => !item.cover);
  const tip = (one) => `${one.name}, ${byText(one)}: ${count(one.plays, "play")} in ${KINDS[kind].days} from ${day(one.first)}`;

  return html`<div>
    <p class="scale-name">Weighted plays in ${KINDS[kind].days}</p>
    <div class="timeline" ref=${element} style=${{ height: `${height}px` }}>
      ${width > 0 && html`
        ${eras.map((era, i) => era.right - era.left > 1 && html`<button type="button" class=${`band ${i % 2 ? "odd" : ""}`} key=${era.id} tabindex="-1" aria-hidden="true"
          style=${{ left: `${era.left}px`, width: `${era.right - era.left}px`, bottom: `${BOTTOM}px` }} data-tip=${era.label} onClick=${() => go(era.id)}><span>${era.right - era.left > 60 ? era.label : ""}</span></button>`)}
        ${lines.map((n) => html`<span class="line" key=${n} style=${{ top: `${y(n)}px`, left: `${LEFT}px`, right: `${RIGHT}px` }}><i>${n}</i></span>`)}
        ${ticks(page.first, page.last, width).map(([ms, text]) => html`<span class="at" key=${ms} style=${{ left: `${x(ms)}px` }}>${text}</span>`)}
        ${[...covers].reverse().map(({ one, at, label }) => html`
          <button type="button" class="cover" key=${one.uri} aria-label=${tip(one)} data-tip=${tip(one)} aria-expanded=${open === one} onClick=${show(one)}
            style=${{ left: `${at.x - size / 2}px`, top: `${at.y - size / 2}px`, width: `${size}px` }}><${Picture} big src=${one.cover} /></button>
          ${label && html`<span class="song-name" aria-hidden="true" style=${{ left: `${label.left}px`, top: `${at.y - 10}px`, width: `${label.wide}px` }}>${one.name}</span>`}`)}
        ${dots.map(({ one, at }) => html`<button type="button" class="dot" key=${one.uri} aria-label=${tip(one)} data-tip=${tip(one)} aria-expanded=${open === one} onClick=${show(one)}
          style=${{ left: `${at.x}px`, top: `${at.y}px` }}></button>`)}
        ${open && html`<${Card} one=${open} kind=${kind} close=${close} left=${Math.max(0, Math.min(x(time(open.first)) + size / 2 + 8, width - 330))} top=${Math.max(TOP, Math.min(y(open.burst) - 40, height - 240))} />`}`}
    </div>
    <details class="as-table"><summary>Show as a table</summary><div class="scroll"><table>
      <thead><tr><th scope="col">Song</th><th scope="col">Artist</th><th scope="col">From</th><th scope="col">To</th><th scope="col">Plays</th><th scope="col">Weighted</th><th scope="col">Share</th></tr></thead>
      <tbody>${found.map((one) => html`<tr key=${one.uri}><th scope="row"><${SongLink} uri=${one.uri}>${one.name}<//></th><td>${byText(one)}</td><td>${day(one.first)}</td><td>${day(one.last)}</td><td>${one.plays}</td><td>${one.burst}</td><td>${percent(one.share)}</td></tr>`)}</tbody>
    </table></div></details>
  </div>`;
}

function Card({ one, kind, close, left, top }) {
  const box = useRef(null);
  useLayoutEffect(() => { // before it is shown, so that Escape works from the first moment
    box.current.focus({ preventScroll: true });
    const key = (event) => event.key === "Escape" && close();
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, [one]);
  return html`<div class="card" role="dialog" aria-label=${one.name} tabindex="-1" ref=${box} style=${{ left: `${left}px`, top: `${top}px` }}>
    <button type="button" class="close" aria-label="Close" onClick=${close}>×</button>
    <${Picture} big src=${one.cover} />
    <div><b>${one.name}</b><span>${byText(one)}</span>
      <p>${day(one.first)} – ${day(one.last)}</p>
      <p>${count(one.plays, "play")}, ${percent(one.share)} of your listening in ${KINDS[kind].then}</p>
    </div>
    <p class="actions"><${Link} to="/" period=${`${one.first}..${one.last}`}>${KINDS[kind].show}<//><${SongLink} uri=${one.uri}>About this song<//></p>
  </div>`;
}

export function TimelinePage({ page, choices, go }) {
  const [kind, setKind] = useState("week");
  const found = page[kind];
  useTone(found[0]?.cover);
  return {
    head: html`<${PlainHead} title="Timeline" beside=${html`<${Picker} choices=${choices} period=${page.period} go=${go} />`}>
      <p class="lead">${found.length ? `${count(found.length, "obsession")} ${page.period.kind === "all" ? "in all your listening" : `that began in ${page.period.label}`}` : ""}</p>
      <div class="switch" role="group" aria-label="Kind of obsession">
        ${Object.entries(KINDS).map(([name, { label }]) => html`<button type="button" aria-pressed=${name === kind} onClick=${() => setKind(name)}>${label}</button>`)}
      </div>
    <//>`,
    body: html`<section>
      <p class="note">${kind === "week" ? "Songs you couldn't stop playing: their best 7 days, if that was at least once a day."
        : "Songs you kept playing: their best 90 days, with remixes and edits counted together."} Higher is more intense:
        a play you picked yourself counts more, a skipped or shuffled one less.</p>
      ${found.length ? html`<${Chart} page=${page} choices=${choices} found=${found} kind=${kind} go=${go} />` : html`<p>No obsession began in this period.</p>`}
    </section>
    ${kind === "week" && page.fading && html`<${Fading} key=${page.period.id} fading=${page.fading} />`}`,
  };
}
