// The chosen period in figures, beside a chart of the whole history: for Habits and Taste.
import { AsTable, Plot, steps } from "./charts.js";
import { html, percent } from "./lib.js";
import { overlaps } from "./periods.js";

export const COLOURS = ["tint-one", "tint-two", "tint-three", "tint-other"]; // classes in style.css: always the same colour for the same name
export const AGES = ["age-one", "age-two", "age-three"]; // one colour, stronger for older music
export const exact = (share) => (share === null ? "–" : share > 0 && share < 0.01 ? "< 1%" : share > 0.99 && share < 1 ? "> 99%" : percent(share));
export const quarter = (part) => `${["Jan–Mar", "Apr–Jun", "Jul–Sep", "Oct–Dec"][(Number(part.start.slice(5, 7)) - 1) / 3]} ${part.start.slice(0, 4)}`;
/** Which parts to mark in a chart of the whole history; nothing if the whole history is chosen. */
export const chosenIn = (page) => page.period.kind !== "all" && ((part) => overlaps(page.period, part.start, part.last));

/** The years below a chart whose columns, one per item, are equally wide. */
export const Years = ({ starts }) => html`<div class="year-ticks" aria-hidden="true">${starts.map((start, i) => (start.slice(5, 7) === "01" || !i) && html`
  <span key=${start} style=${{ left: `${(i / starts.length) * 100}%` }}><i>${start.slice(0, 2)}</i>${start.slice(2, 4)}</span>`)}</div>`;

/** A topic: its name and figures on the left, which are also the chart's legend, and the chart. */
export function Topic({ title, note, figures, more, children }) {
  return html`<section class="topic">
    <div><h2>${title}</h2>${note && html`<p class="note">${note}</p>`}
      <dl class="figures">${figures.map(({ name, value, colour }) => html`<div key=${name} class=${colour ? "" : "main"}><dt>${colour && html`<i class=${`swatch ${colour}`}></i>`}${name}</dt><dd>${value}</dd></div>`)}</dl>${more}
    </div>
    <figure class="chart">${children}</figure>
  </section>`;
}

const Table = ({ trend, shown }) => html`<${AsTable} head=${["", ...shown.map((i) => trend.names[i])]}
  rows=${trend.parts.filter((part) => part.values).map((part) => [quarter(part), ...shown.map((i) => exact(part.values[i]))])} />`;

/** One column per quarter; the parts of each add up to all of it. */
function Stacked({ page, trend, shown, colours, go }) {
  const tip = (part) => (part.values ? `${quarter(part)}: ${shown.filter((i) => part.values[i]).map((i) => `${trend.names[i]} ${exact(part.values[i])}`).join(", ")}` : `${quarter(part)}: hardly any music`);
  return html`<${Plot} lines=${[0, 0.5, 1]} label=${percent} items=${trend.parts} chosen=${chosenIn(page)} below=${html`<${Years} starts=${trend.parts.map((part) => part.start)} />`}>
      <div class="columns stacked" aria-hidden="true">${trend.parts.map((part) => html`
      <button type="button" tabindex="-1" key=${part.start} class="column" data-tip=${tip(part)} onClick=${() => go(part.period)}>
        ${part.values && shown.map((i) => part.values[i] > 0 && html`<span class=${`part ${colours[i]}`} style=${{ height: `${part.values[i] * 100}%` }}></span>`)}
      </button>`)}</div><//>
    <${Table} trend=${trend} shown=${shown} />`;
}

/** A line per name, with gaps where there were too few plays, over all quarters. A single line says where it ends. */
export function Lines({ page, trend, shown, go }) {
  const { parts } = trend, wide = parts.length;
  const lines = steps(Math.max(0.1, ...parts.flatMap((part) => (part.values ? shown.map((i) => part.values[i] ?? 0) : []))), 0.01), most = lines.at(-1);
  const value = (n, i) => parts[n]?.values?.[i] ?? null;
  const path = (i) => parts.map((_, n) => (value(n, i) === null ? "" : `${value(n - 1, i) === null ? "M" : "L"}${n + 0.5} ${100 - (value(n, i) / most) * 100}`)).join("");
  const end = shown.length === 1 ? parts.findLastIndex((_, n) => value(n, shown[0]) !== null) : -1;
  const what = (part, i) => `${trend.names[i].toLowerCase()} ${part.values[i] === null ? `too few plays (${part.counts[i]})` : exact(part.values[i])}`;
  const tip = (part) => (part.values ? `${quarter(part)}: ${shown.map((i) => what(part, i)).join(", ")}` : `${quarter(part)}: hardly any music`);
  return html`<${Plot} kind="lines" lines=${lines} label=${percent} items=${parts} chosen=${chosenIn(page)} below=${html`<${Years} starts=${parts.map((part) => part.start)} />`}>
      <div class="columns" aria-hidden="true">${parts.map((part) => html`<button type="button" tabindex="-1" key=${part.start} class="column" data-tip=${tip(part)} onClick=${() => go(part.period)}></button>`)}</div>
      <svg aria-hidden="true" viewBox=${`0 0 ${wide} 100`} preserveAspectRatio="none">${shown.map((i, at) => html`<path key=${i} class=${COLOURS[at]} d=${path(i)} />`)}</svg>
      ${shown.map((i, at) => parts.map((_, n) => value(n, i) !== null && value(n - 1, i) === null && value(n + 1, i) === null && html`
        <i class=${`point ${COLOURS[at]}`} style=${{ left: `${((n + 0.5) / wide) * 100}%`, bottom: `${(value(n, i) / most) * 100}%` }}></i>`))}
      ${end >= 0 && html`<b class="end" aria-hidden="true" style=${{ right: `${((wide - end - 1) / wide) * 100}%`, bottom: `${(value(end, shown[0]) / most) * 100}%` }}>${exact(value(end, shown[0]))}</b>`}
    <//>
    <${Table} trend=${trend} shown=${shown} />`;
}

export function Shares({ title, note, page, trend, colours = COLOURS, go }) {
  const shown = trend.names.map((_, i) => i).filter((i) => trend.now?.[i] || trend.parts.some((part) => part.values?.[i]));
  return html`<${Topic} title=${title} note=${note} figures=${shown.map((i) => ({ name: trend.names[i], colour: colours[i], value: trend.now ? exact(trend.now[i]) : "–" }))}>
    <${Stacked} page=${page} trend=${trend} shown=${shown} colours=${colours} go=${go} /><//>`;
}
