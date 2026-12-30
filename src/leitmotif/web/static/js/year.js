// How a year went: the eras it ran through, and the top song and artist of each month.
import { count, day, hours, html, Link, shortMonth } from "./lib.js";
import { DAY, overlaps, placeAmong, time } from "./periods.js";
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
    <div class="band-months" aria-hidden="true">${months.map((m) => html`<span>${shortMonth(m.start)}</span>`)}</div>
  </div>`;
}

const longMonth = (iso) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { timeZone: "UTC", month: "long" });

const Month = ({ start, period, song, artist }) => html`<li>
  <h3><${Link} to="/" period=${period}>${longMonth(start)}<//></h3>
  ${song ? html`<${SongLink} uri=${song.uri}><${Picture} src=${song.cover} /><b>${song.name}</b><//>
    <p><${ArtistLink} name=${song.artist} />, ${count(song.plays, "play")}</p>` : html`<${Picture} /><p>No music</p>`}
  ${artist && html`<p class="longest-with">Most time with <${ArtistLink} name=${artist.name} />, ${hours(artist.hours)}</p>`}
</li>`;

export const ThroughTheYear = ({ page: { period, year }, choices }) => html`<section><h2>Through the year</h2>
  <${Eras} period=${period} choices=${choices} />
  <p class="note each">Each month's most played song, and the artist you spent most time with.</p>
  <ol class="year-months">${year.months.map((month) => html`<${Month} key=${month.period} ...${month} />`)}</ol>
</section>`;
