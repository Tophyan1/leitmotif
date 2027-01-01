// Where your listening comes from: every quarter split by the year you first played each song, like sediment.
import { AsTable, Plot, Years } from "./charts.js";
import { day, html, percent, useState } from "./lib.js";
import { SongWall } from "./songs.js";
import { chosenIn, exact, quarter } from "./trends.js";

const HEIGHT = 360, LINE = 22; // pixels: of the chart (as in style.css), and between two names

/** Where each name stands: beside its layer, but never over the one above it. Layers too small to see have one too. */
function placesOf(shares) {
  let below = 0;
  const places = shares.map((share) => { const middle = (below + share / 2) * HEIGHT; below += share; return middle; });
  for (let i = 1; i < places.length; i++) places[i] = Math.max(places[i], places[i - 1] + LINE);
  for (let i = places.length - 1, most = HEIGHT - LINE / 2; i >= 0; i--, most -= LINE) places[i] = Math.min(places[i], most);
  return places;
}

/** The layer to begin with: that of the year the chosen period begins in, or the oldest. */
function firstLayer(period, years) {
  const year = Number(period.first.slice(0, 4));
  return period.kind !== "all" && years.includes(year) ? year : years[0];
}

export function Layers({ page }) {
  const { years, parts, songs, since } = page.layers;
  const [chosen, choose] = useState(() => firstLayer(page.period, years));
  const name = (year) => (year === years[0] ? `${year} or before` : String(year));
  const order = years.map((_, i) => i).reverse(); // the newest on top
  const now = parts.findLast((part) => part.values).values;
  const places = placesOf(order.map((i) => now[i]));
  const tip = (part, i) => `${quarter(part)}: ${exact(part.values[i])} of plays were songs you found in ${name(years[i])}`;
  const still = songs[years.indexOf(chosen)];
  return html`<section><h2>Where your listening comes from</h2>
      <p class="note">Each column is a quarter, split by the year you first played each song, with the newest on top. Press a layer or its year to follow it.</p>
      <div class="layers">
        <${Plot} lines=${[0, 0.25, 0.5, 0.75, 1]} label=${percent} items=${parts} chosen=${chosenIn(page)} below=${html`<${Years} starts=${parts.map((part) => part.start)} />`}>
          <div class="columns stacked" aria-hidden="true">${parts.map((part) => html`<span key=${part.start} class="column" data-tip=${`${quarter(part)}: hardly any music`}>
            ${part.values && order.map((i) => part.values[i] > 0
              && html`<button type="button" tabindex="-1" key=${years[i]} class=${`part layer${i % 2 ? " odd" : ""}${years[i] === chosen ? " on" : ""}`}
              style=${{ height: `${part.values[i] * 100}%` }} data-tip=${tip(part, i)} onClick=${() => choose(years[i])}></button>`)}</span>`)}</div><//>
        <div class="layer-names" role="group" aria-label="Year you first played the songs">${order.map((i,
          at) => html`<button type="button" key=${years[i]} style=${{ top: `${places[at]}px` }} aria-pressed=${years[i] === chosen}
          onClick=${() => choose(years[i])}>${i ? years[i] : `≤ ${years[i]}`} <span>${exact(now[i])}</span></button>`)}</div>
      </div>
      <${AsTable} head=${["", ...years.map(name)]} rows=${parts.filter((part) => part.values).map((part) => [quarter(part), ...part.values.map(exact)])} />
    </section>
    <section><h3>Songs from ${name(chosen)} that you still play</h3>
      ${still.length ? html`<p class="note under">The ones you played most since ${day(since)}.</p><${SongWall} even songs=${still} />` : html`<p class="note under">None since ${day(since)}.</p>`}
    </section>`;
}
