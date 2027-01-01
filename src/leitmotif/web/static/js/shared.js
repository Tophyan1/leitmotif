// What several pages show: figures, a comparison, listening over time, defining songs and a mosaic of covers.
import { Columns, Week } from "./charts.js";
import { count, day, dayMonth, duration, hours, html, Link, month, number, shortMonth } from "./lib.js";
import { Picture, SongWall } from "./songs.js";

/** ", 63% more than in 2024", which leads to the whole comparison, or nothing if there is nothing fair to compare with. */
export function compared(comparison) {
  const change = comparison && Math.round(comparison.change * 100);
  // "in 2024", but "on the same days of 2025"
  const before = comparison && `${comparison.shortened ? "on" : "in"} ${comparison.label}`;
  const than = !comparison ? "" : change === 0 ? `, as much as ${before}`
    : `, ${Math.abs(change)}% ${change > 0 ? "more" : "less"} ${comparison.per_day ? `a day than in the era before, ${comparison.label}` : `than ${before}`}`;
  return than && html`, <${Link} to="/compare">${than.slice(2)}<//>`;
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

/** Covers in a square: as many as fit in three, two or one across. */
export function Mosaic({ covers, big }) {
  const across = covers.length >= 9 ? 3 : covers.length >= 4 ? 2 : 1;
  return html`<span class="mosaic" style=${{ "--across": across }}>${Array.from({ length: across * across }, (_, i) => html`<${Picture} big=${big} src=${covers[i]} />`)}</span>`;
}

/** The songs that make an era or a year special, and what else belongs with them. */
export const Defining = ({ songs, children }) => html`<section><h2>Songs that define it</h2>
  <p class="note">Played a lot then, and more than at other times.</p>
  <${SongWall} songs=${songs} />${children}
</section>`;

/** The songs you had never played before this period, with a link to all of them. */
export const FirstPlayed = ({ page: { period, first_played: found } }) => found && html`<section>
  <h2>First played ${period.kind === "era" ? "in this era" : period.kind === "custom" ? "in these days" : `in ${period.label}`}</h2>
  <${SongWall} even ages songs=${found.songs} />
  ${found.count > found.songs.length && html`<p class="more"><${Link} class="button" to="/songs" period=${period.id} first>All ${number(found.count)} songs<//></p>`}
</section>`;

/** The top of a page without a cover: its title, with the choice of period (or anything else) on the same line. */
export const PlainHead = ({ title, beside, children }) => html`<div class="head plain"><div>
  <div class="title"><h1 class="long">${title}</h1>${beside}</div>${children}</div></div>`;

const UNITS = {
  day: { title: "Day by day", label: day, tick: (bar, i, all) => (all.length <= 14 || i % 7 === 0 ? day(bar.start).replace(/ \d+$/, "") : "") },
  month: { title: "Month by month", label: month, tick: (bar, i, all) => (all.length <= 14 ? shortMonth(bar.start) : bar.start.slice(5, 7) === "01" ? bar.start.slice(0, 4) : "") },
  year: { title: "Year by year", label: (iso) => iso.slice(0, 4), tick: (bar) => bar.start.slice(0, 4) },
};

/** Which part of its month or year a bar is about, if not all of it. */
export const cut = ({ since, until }) => [since && `from ${dayMonth(since)}`, until && `to ${dayMonth(until)}`].filter(Boolean).join(" ");

/** The listening over time and through the week, side by side; `withoutMonths` if the page has shown those already. */
export function Listening({ page, go, withoutMonths }) {
  const { period, bars, week, unit } = page;
  const { title, label, tick } = UNITS[unit];
  const items = bars.map((bar, i) => ({
    cut: cut(bar),
    label: label(bar.start), value: bar.hours, shown: bar.hours.toFixed(1), tick: tick(bar, i, bars),
    tip: `${label(bar.start)}${cut(bar) && `, ${cut(bar)}`}: ${hours(bar.hours)}, ${count(bar.plays, "play")}`,
    select: bar.period && bar.period !== period.id && bars.length > 1 ? () => go(bar.period) : null,
  }));
  return html`<section class="two">
    ${!(withoutMonths && unit === "month") && html`<${Columns} title=${title} items=${items} unit="Hours" />`}
    ${week && html`<${Week} title="Through the week" week=${week} />`}
  </section>`;
}
