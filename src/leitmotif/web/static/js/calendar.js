// Every day of the history as a square, darker for more music. Each leads to its day.
import { AsTable } from "./charts.js";
import { count, duration, html, Link, longDay, number, shortMonth } from "./lib.js";
import { DAY, time } from "./periods.js";

const WEEKS = 28; // the most that half a year can touch
const iso = (ms) => new Date(ms).toISOString().slice(0, 10);

function Half({ year, from, minutesOf, shareOf }) {
  const start = Date.UTC(year, from, 1), days = (Date.UTC(year, from + 6, 1) - start) / DAY;
  const shift = (new Date(start).getUTCDay() + 6) % 7; // weeks start on Monday
  return html`<div class="half">
    ${Array.from({ length: 6 }, (_, i) => { const first = Date.UTC(year, from + i, 1);
      return html`<span style=${{ left: `${(((first - start) / DAY + shift) / 7 / WEEKS) * 100}%` }}>${shortMonth(iso(first))}</span>`; })}
    <div class="squares">${Array.from({ length: days }, (_, i) => {
      const date = iso(start + i * DAY), minutes = minutesOf(date), place = i ? null : { gridRowStart: shift + 1 };
      return minutes === undefined ? html`<span key=${date} style=${place}></span>`
        : html`<${Link} key=${date} to="/" period=${`${date}..${date}`} tabindex="-1" class="hour" style=${{ ...place, "--share": `${shareOf(minutes)}%` }}
          data-tip=${`${longDay(date)}: ${minutes ? `${duration(minutes)} of music` : "no music"}`}><//>`;
    })}</div></div>`;
}

export function EveryDay({ calendar: { first, minutes, steps } }) {
  const start = time(first), end = start + (minutes.length - 1) * DAY;
  const minutesOf = (date) => minutes[(time(date) - start) / DAY];
  const shareOf = (n) => (n ? 20 * (steps.filter((step) => n > step).length + 1) : 0);
  const years = [];
  for (let year = Number(iso(end).slice(0, 4)); year >= Number(first.slice(0, 4)); year--) years.push(year);
  const withMusic = (year, month) => { // days with music, of the month's days in the history
    const its = Array.from({ length: 31 }, (_,
      i) => new Date(Date.UTC(year, month, i + 1))).filter((d) => d.getUTCMonth() === month).map((d) => minutesOf(iso(d.getTime()))).filter((n) => n !== undefined);
    return its.length ? its.filter(Boolean).length : "–";
  };
  return html`<section><h2>Every day</h2>
    <p class="note">You had music on ${number(minutes.filter(Boolean).length)} of ${count(minutes.length, "day")}. The stronger the colour, the more. Press a day to see it song by song.</p>
    <div aria-hidden="true">${years.map((year) => html`<div class="calendar" key=${year}><b>${year}</b><div class="halves">
      ${[0, 6].map((from) => html`<${Half} key=${from} year=${year} from=${from} minutesOf=${minutesOf} shareOf=${shareOf} />`)}</div></div>`)}
      <div class="shades"><i class="hour" style=${{ "--share": "0%" }}></i><span>No music</span>
        <span class="up-to">Up to ${duration(steps[0])}</span>
          ${[20, 40, 60, 80, 100].map((share) => html`<i class="hour" style=${{ "--share": `${share}%` }}></i>`)}<span>Over ${duration(steps[3])}</span>
        <span class="busiest">Each colour has a fifth of your days with music</span></div></div>
    <${AsTable} head=${["Days with music", ...Array.from({ length: 12 },
      (_, i) => shortMonth(`2024-${String(i + 1).padStart(2, "0")}-01`))]}
      rows=${years.map((year) => [year, ...Array.from({ length: 12 }, (_, i) => withMusic(year, i))])} />
  </section>`;
}
