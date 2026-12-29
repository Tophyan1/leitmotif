// When, on what and how you listen: the chosen period in figures, beside the whole history.
import { AsTable, Hours, Week } from "./charts.js";
import { useTone } from "./colour.js";
import { count, day, duration, html, Link, number, percent } from "./lib.js";
import { overlaps, Picker } from "./periods.js";
import { ArtistLink, Picture } from "./songs.js";

const COLOURS = ["tint-one", "tint-two", "tint-three", "tint-other"]; // classes in style.css: always the same colour for the same name
const exact = (share) => (share === null ? "–" : share > 0 && share < 0.01 ? "< 1%" : share > 0.99 && share < 1 ? "> 99%" : percent(share));
const quarter = (part) => `${["Jan–Mar", "Apr–Jun", "Jul–Sep", "Oct–Dec"][(Number(part.start.slice(5, 7)) - 1) / 3]} ${part.start.slice(0, 4)}`;
const inside = (page, part) => overlaps(page.period, ...part.period.split(".."));

/** The years below a chart whose columns, one per item, are equally wide. */
const Years = ({ starts }) => html`<div class="year-ticks" aria-hidden="true">${starts.map((start, i) => (start.slice(5, 7) === "01" || !i) && html`
  <span key=${start} style=${{ left: `${(i / starts.length) * 100}%` }}>${start.slice(0, 4)}</span>`)}</div>`;

/** A topic: its name and figures on the left, which are also the chart's legend, and the chart. */
function Topic({ title, note, figures, children }) {
  return html`<section class="topic">
    <div><h2>${title}</h2>${note && html`<p class="note">${note}</p>`}
      <dl class="figures">${figures.map(({ name, value, colour }) => html`<div key=${name} class=${colour ? "" : "main"}><dt>${colour && html`<i class=${`swatch ${colour}`}></i>`}${name}</dt><dd>${value}</dd></div>`)}</dl>
    </div>
    <figure class="chart">${children}</figure>
  </section>`;
}

const Table = ({ trend, shown }) => html`<${AsTable} head=${["", ...shown.map((i) => trend.names[i])]}
  rows=${trend.parts.filter((part) => part.values).map((part) => [quarter(part), ...shown.map((i) => exact(part.values[i]))])} />`;

/** One column per quarter; the parts of each add up to all of it. */
function Stacked({ page, trend, shown, go }) {
  const tip = (part) => (part.values ? `${quarter(part)}: ${shown.filter((i) => part.values[i]).map((i) => `${trend.names[i]} ${exact(part.values[i])}`).join(", ")}` : `${quarter(part)}: hardly any music`);
  return html`<div class="columns stacked" aria-hidden="true">${trend.parts.map((part) => html`
      <button type="button" tabindex="-1" key=${part.start} class=${inside(page, part) ? "column" : "column outside"} data-tip=${tip(part)} onClick=${() => go(part.period)}>
        ${part.values && shown.map((i) => part.values[i] > 0 && html`<span class=${`part ${COLOURS[i]}`} style=${{ height: `${part.values[i] * 100}%` }}></span>`)}
      </button>`)}</div>
    <${Years} starts=${trend.parts.map((part) => part.start)} />
    <${Table} trend=${trend} shown=${shown} />`;
}

/** A line per name, with gaps where there were too few plays, over the quarters of the chosen period. */
function Lines({ page, trend, shown, go }) {
  const { parts } = trend, wide = parts.length;
  const most = Math.max(0.1, Math.ceil(Math.max(...parts.flatMap((part) => (part.values ? shown.map((i) => part.values[i] ?? 0) : [0]))) * 10) / 10);
  const value = (n, i) => parts[n]?.values?.[i] ?? null;
  const path = (i) => parts.map((_, n) => (value(n, i) === null ? "" : `${value(n - 1, i) === null ? "M" : "L"}${n + 0.5} ${100 - (value(n, i) / most) * 100}`)).join("");
  const what = (part, i) => `${trend.names[i].toLowerCase()} ${part.values[i] === null ? `too few plays (${part.counts[i]})` : exact(part.values[i])}`;
  const tip = (part) => (part.values ? `${quarter(part)}: ${shown.map((i) => what(part, i)).join(", ")}` : `${quarter(part)}: hardly any music`);
  return html`<div class="lines" aria-hidden="true">
      <span class="most">${percent(most)}</span>
      <div class="columns">${parts.map((part) => html`<button type="button" tabindex="-1" key=${part.start} class=${page.period.kind !== "all" && inside(page, part) ? "column within" : "column"} data-tip=${tip(part)} onClick=${() => go(part.period)}></button>`)}</div>
      <svg viewBox=${`0 0 ${wide} 100`} preserveAspectRatio="none">${shown.map((i, at) => html`<path key=${i} class=${COLOURS[at]} d=${path(i)} />`)}</svg>
      ${shown.map((i, at) => parts.map((_, n) => value(n, i) !== null && value(n - 1, i) === null && value(n + 1, i) === null && html`
        <i class=${`point ${COLOURS[at]}`} style=${{ left: `${((n + 0.5) / wide) * 100}%`, bottom: `${(value(n, i) / most) * 100}%` }}></i>`))}
    </div>
    <${Years} starts=${parts.map((part) => part.start)} />
    <${Table} trend=${trend} shown=${shown} />`;
}

function Shares({ title, page, trend, go }) {
  const shown = trend.names.map((_, i) => i).filter((i) => trend.now?.[i] || trend.parts.some((part) => part.values?.[i]));
  return html`<${Topic} title=${title} figures=${shown.map((i) => ({ name: trend.names[i], colour: COLOURS[i], value: trend.now ? exact(trend.now[i]) : "–" }))}>
    <${Stacked} page=${page} trend=${trend} shown=${shown} go=${go} /><//>`;
}

function SessionLengths({ page, go }) {
  const { years } = page.sessions;
  const most = Math.max(...years.map((year) => year.long));
  const chosen = (year) => overlaps(page.period, `${year.year}-01-01`, `${year.year}-12-31`);
  const tip = (year) => `${year.year}: ${count(year.sessions, "session")}, typically ${duration(year.typical)}, one in ten over ${duration(year.long)}`;
  return html`<div class="scaled"><span class="most" aria-hidden="true">${duration(most)}</span><div class="columns pairs" aria-hidden="true">${years.map((year) => html`
      <button type="button" tabindex="-1" key=${year.year} class=${chosen(year) ? "column" : "column outside"} data-tip=${tip(year)} onClick=${() => go(String(year.year))}>
        <span class="part tint-one" style=${{ height: `${(year.typical / most) * 100}%` }}></span><span class="part tint-two" style=${{ height: `${(year.long / most) * 100}%` }}></span></button>`)}</div></div>
    <div class="ticks" aria-hidden="true">${years.map((year) => html`<span>${year.year}</span>`)}</div>
    <${AsTable} head=${["", "Sessions", "Typical", "One in ten over"]} rows=${years.map((year) => [year.year, number(year.sessions), duration(year.typical), duration(year.long)])} />`;
}

const Longest = ({ sessions }) => html`<ol class="list longest">${sessions.map((session, i) => html`<li key=${session.start + i}>
  <span class="rank">${i + 1}</span><span class="round"><${Picture} src=${session.picture} /></span>
  <span class="what"><${Link} to="/" period=${session.period}><b>${duration(session.minutes)}</b>, ${day(session.start)}<//><span>Mostly <${ArtistLink} name=${session.artist} /></span></span>
  <span>${count(session.plays, "play")}</span></li>`)}</ol>`;

export function HabitsPage({ page, choices, go }) {
  const { period, week, years, devices, starts, skips, sessions } = page;
  useTone(page.cover);
  const skipped = (i) => (skips.now ? exact(skips.now[i]) : "–");
  return {
    head: html`<div class="head plain"><div>
      <${Picker} choices=${choices} period=${period} go=${go} />
      <h1 class="long">Habits</h1>
      <p class="lead">${skips.now ? "When, on what and how you listen. The figures are about the chosen period, the charts beside them about your whole history." : "No music in this period."}</p>
    </div></div>`,
    body: html`
      ${week && html`<section><${Week} large title="Through the week" week=${week} /></section>`}
      ${years.length > 0 && html`<section><${Hours} title="Hours of the day, year by year" note="The stronger the colour, the more of that year's plays. In local time." rows=${years.map(({ year, plays }) => ({
        name: year, short: html`<${Link} to="/habits" period=${String(year)} aria-current=${period.id === String(year) ? "true" : null}>${year}<//>`, plays, most: Math.max(...plays) }))} /></section>`}
      <${Shares} title="Devices" page=${page} trend=${devices} go=${go} />
      <${Shares} title="How songs start" page=${page} trend=${starts} go=${go} />
      <${Topic} title="Skips" note="Skipped before half of the song. A line has a gap where a quarter has fewer than 50 plays of that kind."
        figures=${[{ name: "of all plays", value: skipped(0) }, { name: "Shuffle on", colour: COLOURS[0], value: skipped(1) }, { name: "Shuffle off", colour: COLOURS[1], value: skipped(2) }]}>
        <${Lines} page=${page} trend=${skips} shown=${[1, 2]} go=${go} /><//>
      <${Topic} title="Listening sessions" note="Music without a break of more than half an hour, counted without the pauses."
        figures=${[{ name: sessions.count === 1 ? "session" : "sessions", value: number(sessions.count) }, { name: "Typical length", colour: COLOURS[0], value: sessions.count ? duration(sessions.typical) : "–" },
          { name: "1 in 10 is over", colour: COLOURS[1], value: sessions.count ? duration(sessions.long) : "–" }]}>
        ${sessions.years.length > 0 && html`<${SessionLengths} page=${page} go=${go} />`}<//>
      ${sessions.longest.length > 0 && html`<section><h2>Longest sessions</h2><${Longest} sessions=${sessions.longest} /></section>`}`,
  };
}
