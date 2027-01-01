// Where you were: stays outside your usual country, on All time and a year's page. Hidden, and not even loaded, until asked for.
import { count, day, dayMonth, duration, html, Link, useServer, useState } from "./lib.js";
import { DAY, time } from "./periods.js";
import { SongWall } from "./songs.js";

const names = new Intl.DisplayNames("en", { type: "region" });
const named = (stay) => stay.countries.map((code) => names.of(code)).join(", ");
const ROOM = 25; // the most that a name may take, in % of the year
const days = (stay) => (time(stay.last) - time(stay.first)) / DAY + 1;

export function Places({ year }) {
  const [shown, show] = useState(false), [chosen, choose] = useState(null);
  const { data, error } = useServer(shown ? "/api/places" : null);
  const years = data && (year ? [Number(year)] : Array.from({ length: Number(data.last.slice(0, 4)) - Number(data.first.slice(0, 4)) + 1 }, (_, i) => Number(data.last.slice(0, 4)) - i));
  const inYear = (stay, one) => Number(stay.first.slice(0, 4)) <= one && Number(stay.last.slice(0, 4)) >= one;
  const stays = data?.stays.filter((stay) => years.some((one) => inYear(stay, one))) ?? [];
  const open = stays.includes(chosen) ? chosen : null;
  return html`<section><h2>Where you were</h2>
    <p class="note">Stays outside your usual country, and what you played then. The country comes from your export, so a VPN can make it wrong.</p>
    <p class="actions"><button type="button" class="button" aria-expanded=${shown} onClick=${() => { show(!shown); choose(null); }}>${shown ? "Hide countries" : "Show countries"}</button></p>
    ${shown && error && html`<p role="alert">${error}</p>`}
    ${shown && data && (stays.length === 0 ? html`<p class="told">No stays elsewhere${year ? " in this year" : ""}.</p>` : html`
      <div class="stays">${years.map((one) => { const start = Date.UTC(one, 0, 1), length = Date.UTC(one + 1, 0, 1) - start;
        return html`<div class="calendar" key=${one}><b>${one}</b><div class="at-home">
        ${stays.filter((stay) => inYear(stay, one)).map((stay, i, its) => {
          const at = (ms) => ((Math.min(Math.max(ms, start), start + length) - start) / length) * 100;
          const from = at(time(stay.first)), width = at(time(stay.last) + DAY) - from, next = its[i + 1] ? at(time(its[i + 1].first)) : 100;
          const room = Math.max(width, Math.min(next - from, ROOM)); // the name ends where the next stay begins
          return html`<button type="button" key=${stay.first} class="stay" aria-pressed=${stay === open}
            aria-label=${`${named(stay)}, ${day(stay.first)} to ${day(stay.last)}`} data-tip=${`${named(stay)}: ${day(stay.first)} – ${day(stay.last)}`}
            style=${{ left: `${from}%`, width: `${room}%` }} onClick=${() => choose(stay === open ? null : stay)}>
              <span>${named(stay)}</span><i style=${{ width: `${(width / room) * 100}%` }}></i></button>`; })}</div></div>`; })}</div>
      ${open ? html`<p class="told" role="status">
        <b>${named(open)}</b>, <${Link} to="/" period=${open.period}>${open.first.slice(0, 4) === open.last.slice(0, 4)
        ? dayMonth(open.first) : day(open.first)} to ${day(open.last)}<//>: ${count(days(open),
        "day")} with ${duration(open.minutes)} of music. Most played then:</p><${SongWall} even songs=${open.songs} />`
        : html`<p class="told" role="status">Press a stay to see what you played then.</p>`}`)}
  </section>`;
}
