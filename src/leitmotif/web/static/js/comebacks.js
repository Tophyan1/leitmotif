// Songs that were silent for over a year, came back and stayed.
import { count, html, long, longMonth, useState } from "./lib.js";
import { DAY, time } from "./periods.js";
import { ArtistLink, Picture, SongLink } from "./songs.js";

const FIRST = 10; // rows shown before you ask for all
const VIEWS = {
  silence: { label: "Longest silence", rows: (songs) => songs },
  since: { label: "Most played since", rows: (songs) => [...songs].sort((a, b) => b.plays - a.plays) },
  picked: { label: "Picked by you", rows: (songs) => songs.filter((song) => song.picked) },
};

export function Comebacks({ page }) {
  const { first, last, songs } = page.comebacks;
  const [view, setView] = useState("silence"), [all, setAll] = useState(false);
  const from = time(first.slice(0, 4) + "-01-01"), to = time(last) + DAY;
  const place = (ms) => Math.max(0, ((ms - from) / (to - from)) * 100);
  const rows = VIEWS[view].rows(songs), shown = all ? rows : rows.slice(0, FIRST);
  const most = Math.max(...songs.map((song) => song.plays));
  const years = Array.from({ length: Number(last.slice(0, 4)) - Number(first.slice(0, 4)) + 1 }, (_, i) => Number(first.slice(0, 4)) + i);
  return html`<section><h2>Comebacks</h2>
    <p class="note">Songs that came back${page.period.kind === "all" ? "" : " in this period"} after more than a year of silence, and stayed: you played them at least 5 times since. The dot is the last play before the silence, the cover is where the song returned.</p>
    ${songs.length === 0 ? html`<p>None.</p>` : html`
    <div class="tools"><div class="views" role="group" aria-label="Which comebacks">${Object.entries(VIEWS).map(([name, { label }]) => html`<button type="button" key=${name} aria-pressed=${name === view} onClick=${() => { setView(name); setAll(false); }}>${label}</button>`)}</div>
      <span class="count" role="status">${count(rows.length, "comeback")}</span></div>
    ${rows.length > 0 && html`<div class="comeback axis" aria-hidden="true"><span></span><div class="way">${years.map((year) => html`<span style=${{ left: `${place(time(`${year}-01-01`))}%` }}>${year}</span>`)}</div></div>`}
    <ol>${shown.map((song) => { const left = place(time(song.left)), back = place(time(song.back)); return html`<li class="comeback" key=${`${song.uri} ${song.back}`}>
      <div class="what"><${SongLink} uri=${song.uri}><b>${song.name}</b><//><span><${ArtistLink} name=${song.artist} /></span></div>
      <div class="way" data-tip=${`Last played in ${longMonth(song.left)}, back in ${longMonth(song.back)}`}>
        <i style=${{ left: `${left}%`, width: `${back - left}%` }}></i><u style=${{ left: `${left}%` }}></u>
        <em class=${back - left < 20 ? "tight" : ""} style=${back - left < 20 ? { right: `calc(${100 - back}% + 25px)` } : { left: `${(left + back) / 2}%` }}>${long(song.days)}</em>
        <span class="returned" style=${{ left: `${back}%` }}><${Picture} src=${song.cover} /></span></div>
      <div class="since"><i style=${{ width: `${(song.plays / most) * 100}%` }}></i><span class="away">${long(song.days)} of silence, </span>${count(song.plays, "play")} since${song.picked && view !== "picked" ? ", picked by you" : ""}</div></li>`; })}</ol>
    ${rows.length > FIRST && html`<p class="actions"><button type="button" class="button" aria-expanded=${all} onClick=${() => setAll(!all)}>${all ? "Show fewer" : `Show all ${rows.length}`}</button></p>`}`}
  </section>`;
}
