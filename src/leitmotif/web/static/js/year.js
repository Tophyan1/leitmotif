// How a year went, on one axis: the hours, the top song and artist of each month, and the eras it ran through.
import { AsTable, Plot, steps } from "./charts.js";
import { count, day, hours, html, Link, shortMonth } from "./lib.js";
import { DAY, overlaps, placeAmong, time } from "./periods.js";
import { cut } from "./shared.js";
import { ArtistLink, Picture, SongLink } from "./songs.js";

const earlier = (a, b) => (a < b ? a : b);

/** The eras of each set as bands over the year's twelve months. What is between eras stays empty. */
function Eras({ period, choices }) {
  const months = Array.from({ length: 12 }, (_, i) => ({ start: `${period.first.slice(0, 4)}-${String(i + 1).padStart(2, "0")}-01` }));
  const place = placeAmong(months);
  const last = earlier(period.last, choices.last); // an era can go on after the history
  const sets = choices.era_sets
    .map((set) => ({ label: set.label, eras: set.eras.filter((era) => overlaps({ first: period.first, last }, era.first, era.last)) }))
    .filter((set) => set.eras.length);
  if (!sets.length) return null;
  return html`<div class="year-eras">
    ${sets.map((set) => html`<h3>${set.label}</h3><ul>${set.eras.map((era, i) => {
      const left = place(time(era.first)), width = place(time(earlier(era.last, last)) + DAY) - left;
      return html`<li key=${era.id} style=${{ left: `${left}%`, width: `calc(${width}% - 2px)` }}>
        <${Link} to="/" period=${era.id} class=${i % 2 ? "odd" : ""} aria-label=${era.label} data-tip=${`${era.label}, ${day(era.first)} – ${day(era.last)}`}><span>${era.label}</span><//></li>`;
    })}</ul>`)}
  </div>`;
}

const longMonth = (iso) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { timeZone: "UTC", month: "long" });

const tip = ({ start, bar, artist }) => `${[longMonth(start), cut(bar)].filter(Boolean).join(", ")}: ${hours(bar.hours)}${artist ? `, most time with ${artist.name} (${hours(artist.hours)})` : ""}`;

const Month = ({ start, period, song, artist, bar }) => html`<li>
  <h3><${Link} to="/" period=${period} aria-label=${longMonth(start)} data-tip=${tip({ start, bar, artist })}>${shortMonth(start)}<//>${cut(bar) && html`<small>${cut(bar)}</small>`}</h3>
  ${song ? html`<${SongLink} uri=${song.uri}><${Picture} src=${song.cover} /><b>${song.name}</b><//>
    <p><${ArtistLink} name=${song.artist} /></p><p>${count(song.plays, "play")}</p>` : html`<${Picture} /><p>No music</p>`}
</li>`;

export function ThroughTheYear({ page: { period, year }, choices, go }) {
  const all = Array.from({ length: 12 }, (_, i) => { // also those before and after the history
    const start = `${period.id}-${String(i + 1).padStart(2, "0")}-01`;
    return year.months.find((month) => month.start === start) ?? { start };
  });
  const lines = steps(Math.max(...year.months.map((month) => month.bar.hours))), most = lines.at(-1);
  return html`<section><h2>Through the year</h2>
    <p class="note">Hours of music per month, each month's most played song, and your eras.</p>
    <${Plot} lines=${lines} label=${(n) => n.toLocaleString("en")} below=${html`
      <ol class=${year.months.some((month) => cut(month.bar)) ? "year-months cuts" : "year-months"}>${all.map((month) => (month.bar ? html`<${Month} key=${month.start} ...${month} />` : html`<li key=${month.start}></li>`))}</ol>
      <${Eras} period=${period} choices=${choices} />`}>
      <div class="columns" aria-hidden="true">${all.map((month) => (month.bar ? html`<button type="button" tabindex="-1" key=${month.start} class="column" data-tip=${tip(month)} onClick=${() => go(month.period)}>
        <span class=${cut(month.bar) ? "bar cut" : "bar"} style=${{ height: `${(month.bar.hours / most) * 100}%` }}></span></button>` : html`<span key=${month.start} class="column"></span>`))}</div><//>
    <${AsTable} head=${["", "Hours", "Most played song", "Plays", "Most time with", "Hours"]} rows=${year.months.map(({ start, bar, song, artist }) => [
      [longMonth(start), cut(bar)].filter(Boolean).join(", "), bar.hours.toFixed(1), song ? `${song.name} by ${song.artist}` : "–", song ? song.plays : "–", artist ? artist.name : "–", artist ? artist.hours.toFixed(1) : "–"])} />
  </section>`;
}
