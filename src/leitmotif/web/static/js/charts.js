import { count, html, useWidth } from "./lib.js";

/** The values to draw lines at, from 0 to just above `most`: steps of 1, 2 or 5 (or 10, 20 ...), at least `least`. */
export function steps(most, least = 0) {
  const rough = Math.max(most / 4, least) || 1, ten = 10 ** Math.floor(Math.log10(rough));
  return upTo(most, ten * [1, 2, 5, 10].find((n) => ten * n >= rough * 0.9999));
}
/** The same for minutes: half hours, or as many whole hours as it takes. */
export const minuteSteps = (most) => upTo(most, most <= 40 ? 10 : most <= 120 ? 30 : 60 * Math.ceil(most / 240));
const upTo = (most, step) => Array.from({ length: Math.max(1, Math.ceil((most / step) * 0.9999)) + 1 }, (_, i) => i * step);
export const minutes = (n) => (n && n < 60 ? `${n} min` : n ? `${n / 60} h` : "0");

/** Lines behind columns, with their values on the left. */
export const Grid = ({ lines, label }) => html`<div class="gridlines" aria-hidden="true">${lines.map((value) => html`
  <span key=${value} style=${{ bottom: `${(value / lines.at(-1)) * 100}%` }}><b>${label(value)}</b></span>`)}</div>`;

/** Columns or lines on a scale, `lines` (see `steps`). Of the `items`, equally wide, those with `chosen(item)` are marked. */
export function Plot({ lines, label, items = [], chosen, kind = "", below, children }) {
  const first = chosen ? items.findIndex(chosen) : -1, many = chosen ? items.filter(chosen).length : 0;
  const place = (n) => `${n / items.length} * (100% + 2px)`; // the columns are 2px apart
  return html`<div class="plot"><div class=${`area ${kind}`}>
      ${first >= 0 && html`<span class="marked" aria-hidden="true" style=${{ left: `calc(${place(first)} - 2px)`, width: `calc(${place(many)} + 2px)` }}></span>`}
      <${Grid} lines=${lines} label=${label} />${children}</div>${below}</div>`;
}

const FULL = 34, SHORT = 20; // pixels "2024" and "24" need
/** The years below a chart whose columns, one per item, are equally wide: "24" where they are close together. The first
 * one can begin late in its year, and is left out if the next would run into it. */
export function Years({ starts }) {
  const [element, width] = useWidth();
  const years = starts.map((start, i) => ({ year: start.slice(0, 4), first: start.slice(5, 7) === "01", at: i / starts.length })).filter(({ first }, i) => first || !i);
  const apart = (i) => (years[i + 1] ? (years[i + 1].at - years[i].at) * width : Infinity);
  const close = years.some((_, i) => i > 0 && apart(i) < FULL);
  const shown = years.filter((_, i) => i > 0 || apart(0) >= (close ? SHORT : FULL));
  return html`<div class="year-ticks" aria-hidden="true" ref=${element}>${width > 0 && shown.map(({ year, at }) => html`
    <span key=${year} style=${{ left: `${at * 100}%` }}>${close ? year.slice(2) : year}</span>`)}</div>`;
}

const short = (n) => n.toLocaleString("en", { maximumFractionDigits: 2 });

/** A column per item: `{ label, value, tip, tick, cut, select }`. `cut` says which part of its time it is about, if not
 * all of it; `select`, if there, makes it a button. `least` is the smallest step of the scale. */
export function Columns({ title, items, unit, least, scale = short }) {
  const lines = steps(Math.max(...items.map((item) => item.value), 0), least), most = lines.at(-1);
  const column = (item) => {
    const bar = html`<span class=${item.cut ? "bar cut" : "bar"} style=${{ height: `${(item.value / most) * 100}%` }}></span>`;
    return item.select
      ? html`<button type="button" class="column" data-tip=${item.tip} aria-label=${item.tip} onClick=${item.select}>${bar}</button>`
      : html`<span class="column" data-tip=${item.tip}>${bar}</span>`;
  };
  return html`<figure class="chart">
    <figcaption><h2>${title}</h2></figcaption>
    <${Plot} lines=${lines} label=${scale} below=${html`<div class="ticks"
      aria-hidden="true">${items.map((item) => html`<span>${item.tick}${item.tick && item.cut && html`<small>${item.cut}</small>`}</span>`)}</div>`}>
      <div class="columns">${items.map(column)}</div><//>
    <${AsTable} head=${["", unit]} rows=${items.map((item) => [item.cut ? `${item.label}, ${item.cut}` : item.label, item.shown])} />
  </figure>`;
}

const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
export const clock = (hour) => `${String(hour).padStart(2, "0")}:00`;

/** Plays per hour of the day in rows, darker for more: `{ name, short, plays, most }`, where `most` is as dark as it gets. */
export function Hours({ title, note, rows, large, children }) {
  const tip = (row, n, hour) => `${row.name} ${clock(hour)}–${clock((hour + 1) % 24)}: ${n} ${n === 1 ? "play" : "plays"}`;
  return html`<figure class=${large ? "chart large" : "chart"}>
    <figcaption><h2>${title}</h2>${note && html`<p class="note">${note}</p>`}</figcaption>
    <div class="week">
      ${rows.map((row) => [
        html`<span class="weekday">${row.short}</span>`,
        ...row.plays.map((n, hour) => html`<span class="hour" aria-hidden="true" style=${{ "--share": `${(n / (row.most || 1)) * 100}%` }} data-tip=${tip(row, n, hour)}></span>`),
      ])}
      <span></span>
      ${rows[0].plays.map((_, hour) => html`<span class="tick" aria-hidden="true">${hour % 6 ? "" : clock(hour)}</span>`)}
    </div>
    ${children}
    <${AsTable} head=${["", ...rows[0].plays.map((_, hour) => clock(hour))]} rows=${rows.map((row) => [row.name, ...row.plays])} />
  </figure>`;
}

/** Plays per weekday and hour, with what the colours mean and the busiest hour. */
export function Week({ title, week, large }) {
  const most = Math.max(...week.flat()), at = week.flat().indexOf(most), hour = at % 24;
  return html`<${Hours} title=${title} large=${large} rows=${week.map((plays, d) => ({ name: WEEKDAYS[d], short: WEEKDAYS[d].slice(0, 3), plays, most }))}>
    ${most > 0 && html`<div class="shades"><span>None</span>${[0, 20, 40, 60, 80,
      100].map((share) => html`<i class="hour" aria-hidden="true" style=${{ "--share": `${share}%` }}></i>`)}<span>${count(most, "play")}</span>
      <span class="busiest">Busiest: ${WEEKDAYS[Math.floor(at / 24)]}, ${clock(hour)}–${clock((hour + 1) % 24)}</span></div>`}<//>`;
}

export function AsTable({ head, rows }) {
  return html`<details class="as-table">
    <summary>Show as a table</summary>
    <div class="scroll"><table>
      <thead><tr>${head.map((cell) => html`<th scope="col">${cell}</th>`)}</tr></thead>
      <tbody>${rows.map(([name, ...cells]) => html`<tr><th scope="row">${name}</th>${cells.map((cell) => html`<td>${cell}</td>`)}</tr>`)}</tbody>
    </table></div>
  </details>`;
}
