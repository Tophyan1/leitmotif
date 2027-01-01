// All time in one look: a row per year with the cover of each month's most played song.
import { AsTable } from "./charts.js";
import { count, html, Link, longMonth, shortMonth } from "./lib.js";
import { byText, Picture } from "./songs.js";

const WEAK = 8; // with fewer plays than this, the top song was hardly a favourite
const about = ({ start, song }) => `${longMonth(start)}: ${song.name} by ${byText(song)}, ${count(song.plays, "play")}`;

/** The months of a year in groups: neighbours with the same song are together, months without music are null. */
function runsOf(year, months) {
  const runs = [];
  for (let n = 1; n <= 12; n++) {
    const month = months.find((one) => one.start === `${year}-${String(n).padStart(2, "0")}-01`), last = runs.at(-1);
    if (!month?.song) runs.push(null);
    else if (last && last[0].song.uri === month.song.uri) last.push(month);
    else runs.push([month]);
  }
  return runs;
}

export function Soundtrack({ months }) {
  const years = [...new Set(months.map((month) => month.start.slice(0, 4)))];
  const played = months.filter((month) => month.song);
  return html`<section><h2>Your soundtrack, month by month</h2>
    <p class="note">The song you played most in each month. An outline joins neighbouring months with the same song, and faded months had no clear favourite: fewer than ${WEAK} plays.</p>
    <div class="soundtrack" aria-hidden="true">
      <div><span></span>${Array.from({ length: 12 }, (_, i) => html`<span class="month-name">${shortMonth(`2024-${String(i + 1).padStart(2, "0")}-01`)}</span>`)}</div>
      ${years.map((year) => html`<div key=${year}>
        <b>${year}</b>${runsOf(year, months).map((run) => (run
        ? html`<div class=${run.length > 1 ? "run joined" : "run"} style=${{ gridColumn: `span ${run.length}` }}>
        ${run.map((month) => html`<${Link} key=${month.period} to="/" period=${month.period} tabindex="-1"
          class=${month.song.plays < WEAK ? "weak" : ""} data-tip=${about(month)}><${Picture} src=${month.song.cover} /><//>`)}</div>`
          : html`<span></span>`))}</div>`)}
    </div>
    <p class="actions"><${Link} to="/film" class="button">▶ Play it back<//><${Link} to="/guess" class="button">Guess the year<//></p>
    <${AsTable} head=${["", "Most played song", "Artist", "Plays"]} rows=${played.map(({ start, song }) => [longMonth(start), song.name, byText(song), song.plays])} />
  </section>`;
}
