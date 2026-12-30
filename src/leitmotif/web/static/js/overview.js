import { Columns, Week } from "./charts.js";
import { useTone } from "./colour.js";
import { Defining, EraHead, EraOverview } from "./eras.js";
import { count, day, duration, hours, html, Link, month, number, shortMonth } from "./lib.js";
import { Picker, span } from "./periods.js";
import { Artists, Picture, SongWall } from "./songs.js";
import { ThroughTheYear } from "./year.js";

/** ", 63% more than in 2024", which leads to the whole comparison, or nothing if there is nothing fair to compare with. */
export function compared(comparison) {
  const change = comparison && Math.round(comparison.change * 100);
  // "in 2024", but "on the same days of 2025"
  const before = comparison && `${comparison.label.startsWith("the same days") ? "on" : "in"} ${comparison.label}`;
  const than = !comparison ? "" : change === 0 ? `, as much as ${before}`
    : `, ${Math.abs(change)}% ${change > 0 ? "more" : "less"} ${comparison.per_day ? `a day than in the era before, ${comparison.label}` : `than ${before}`}`;
  return than && html`, <${Link} to="/compare">${than.slice(2)}<//>`;
}

function lead({ numbers, comparison, songs, period }) {
  const top = songs[0];
  return html`${count(numbers.hours, "hour")} of music${compared(comparison)}. The song you played most${period.kind === "all" ? "" : " then"}: ${top.name} by ${top.artist}, ${top.plays === 1 ? "once" : count(top.plays, "time")}.`;
}

export const facts = (numbers) => [
  ["plays", number(numbers.plays)],
  ["songs", number(numbers.songs)],
  ["artists", number(numbers.artists)],
  [`days with music, ${duration(numbers.minutes_per_day)} on average`, number(numbers.days)],
  [`longest streak, from ${day(numbers.streak_start)}`, count(numbers.streak_days, "day")],
  [`on the busiest day, ${day(numbers.busiest_day)}`, duration(numbers.busiest_minutes)],
];
export const Facts = ({ items }) => html`<dl class="facts">${items.map(([name, value]) => html`<div><dt>${name}</dt><dd>${value}</dd></div>`)}</dl>`;

/** An era has its own top and page; any other period has these. */
export const Head = (props) => (props.page.era ? html`<${EraHead} ...${props} />` : html`<${PeriodHead} ...${props} />`);
export const Overview = (props) => (props.page.era ? html`<${EraOverview} ...${props} />` : html`<${PeriodOverview} ...${props} />`);

function PeriodHead({ page, choices, go }) {
  const { period, numbers, songs } = page;
  const cover = songs[0]?.cover;
  useTone(cover);
  return html`<div class="head">
    <div>
      <${Picker} choices=${choices} period=${period} go=${go} />
      <h1 class=${period.label.length > 9 ? "long" : ""}>${period.label}</h1>
      <p class="span">${period.kind === "era" || period.kind === "all" ? span(period) : ""}</p>
      ${period.description && html`<p class="lead">${period.description}</p>`}
      ${numbers ? html`<p class="lead">${lead(page)}</p>` : html`<p class="lead">No music in this period.</p>`}
      ${numbers && html`<${Facts} items=${facts(numbers)} />`}
    </div>
    ${cover && html`<div class="art"><${Picture} big src=${cover} /></div>`}
  </div>`;
}

const UNITS = {
  day: { title: "Day by day", label: day, tick: (bar, i, all) => (all.length <= 14 || i % 7 === 0 ? day(bar.start).replace(/ \d+$/, "") : "") },
  month: { title: "Month by month", label: month, tick: (bar, i, all) => (all.length <= 14 ? shortMonth(bar.start) : bar.start.slice(5, 7) === "01" ? bar.start.slice(0, 4) : "") },
  year: { title: "Year by year", label: (iso) => iso.slice(0, 4), tick: (bar) => bar.start.slice(0, 4) },
};

/** The listening over time and through the week, side by side. */
export function Listening({ page, go }) {
  const { period, bars, week, unit } = page;
  const { title, label, tick } = UNITS[unit];
  const items = bars.map((bar, i) => ({
    label: label(bar.start), value: bar.hours, shown: bar.hours.toFixed(1), tick: tick(bar, i, bars),
    tip: `${label(bar.start)}: ${hours(bar.hours)}, ${count(bar.plays, "play")}`,
    select: bar.period && bar.period !== period.id && bars.length > 1 ? () => go(bar.period) : null,
  }));
  return html`<section class="two">
    <${Columns} title=${title} items=${items} unit="Hours" />
    ${week && html`<${Week} title="Through the week" week=${week} />`}
  </section>`;
}

function PeriodOverview({ page, choices, go }) {
  if (!page.numbers) return html`<p class="message">Choose another period above.</p>`;
  return html`
    ${page.year && html`<${ThroughTheYear} page=${page} choices=${choices} />`}
    <section><h2>Most played songs</h2><${SongWall} songs=${page.songs} /></section>
    ${page.year && html`<${Defining} songs=${page.year.defining} />`}
    <section><h2>Most time with</h2><${Artists} artists=${page.artists} /></section>
    <${Listening} page=${page} go=${go} />`;
}
