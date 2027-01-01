// Who ruled when: the top artists of each year, with a line that joins an artist's places.
import { AsTable } from "./charts.js";
import { count, hours, html, Link, percent, useState } from "./lib.js";
import { ArtistLink, Picture } from "./songs.js";

const listed = (items) => (items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items.at(-1)}`);

/** What there is to say about an artist's places, in time order. */
function told(places, top) {
  const best = Math.min(...places.map((place) => place.rank)), when = places.filter((place) => place.rank === best).map((place) => place.year);
  return `${count(places.length, "year")} in the top ${top}, ${best === 1 ? "first" : `at best place ${best}`} in ${listed(when)}.`;
}

export function Reigns({ places, top, period }) {
  const artists = Map.groupBy(places, (place) => place.name);
  const longest = [...artists].reduce((best, one) => (one[1].length > best[1].length ? one : best))[0]; // of equals the one who came first
  const [chosen, choose] = useState(longest);
  const first = places[0].year, years = Array.from({ length: places.at(-1).year - first + 1 }, (_, i) => first + i);
  const x = (year) => ((year - first + 0.5) / years.length) * 100, y = (rank) => ((rank - 0.5) / top) * 100;
  const lines = [...artists].filter(([, its]) => its.length > 1).sort(([a], [b]) => (a === chosen) - (b === chosen)); // the chosen one on top
  return html`<section><h2>Who ruled when</h2>
    <p class="note">The ${top} artists you spent most time with in each year. A line joins an artist's places, dotted over years
      outside the top ${top}. Small faces were there only once. Press one to follow it.</p>
    <div class="reigns">
      <div class="places" aria-hidden="true">${Array.from({ length: top }, (_, i) => html`<span>${i + 1}</span>`)}</div>
      <div class="field">
        <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">${lines.map(([name, its]) => html`<g key=${name} class=${name === chosen ? "on" : ""}>${its.slice(1).map((to, i) => {
          const from = its[i], middle = (x(from.year) + x(to.year)) / 2;
          return html`<path key=${to.year} class=${to.year - from.year > 1 ? "dotted" : ""}
            d=${`M${x(from.year)} ${y(from.rank)}C${middle} ${y(from.rank)} ${middle} ${y(to.rank)} ${x(to.year)} ${y(to.rank)}`} />`; })}</g>`)}</svg>
        ${places.map((place) => { const its = artists.get(place.name);
          return html`<button type="button" key=${`${place.year} ${place.rank}`}
          class=${`face${its.length > 1 ? "" : " once"}${place.name === chosen ? " on" : ""}`}
          tabindex=${its[0] === place ? null : "-1"} aria-pressed=${place.name === chosen} aria-label=${place.name}
            data-tip=${`${place.year}, place ${place.rank}: ${place.name}, ${hours(place.hours)}, ${percent(place.share)} of the year`}
          style=${{ left: `${x(place.year)}%`, top: `${y(place.rank)}%` }} onClick=${() => choose(place.name)}><${Picture} src=${place.picture} /></button>`; })}
      </div>
      <span></span><div class="reign-years">${years.map((year) => html`<${Link} key=${year} to="/taste" period=${String(year)}
        aria-label=${year} aria-current=${period.id === String(year) ? "true" : null}><i>${String(year).slice(0, 2)}</i>${String(year).slice(2)}<//>`)}</div>
    </div>
    <p class="told" role="status"><b><${ArtistLink} name=${chosen} /></b>: ${told(artists.get(chosen), top)}</p>
    <${AsTable} head=${["", ...Array.from({ length: top }, (_, i) => `Place ${i + 1}`)]}
      rows=${[...Map.groupBy(places, (place) => place.year)].map(([year, its]) => [year, ...its.map((place) => `${place.name} (${hours(place.hours)})`)])} />
  </section>`;
}
