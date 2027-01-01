// The year after an obsession: a small chart per song, in three groups.
import { count, html, useState } from "./lib.js";
import { By, Picture, SongLink } from "./songs.js";

const FIRST = 8; // charts per group before you ask for all
const GROUPS = [
  ["stayed", "Stayed", ({ stayed_from: n }) => `At least ${n} plays in months 7 to 12, about ${Math.round(n / 6)} a month.`],
  ["faded", "Faded slowly", ({ faded_from: n, stayed_from: m }) => `${n} to ${m - 1} plays in months 7 to 12.`],
  ["burnt", "Burnt out", ({ faded_from: n }) => `At most ${n - 1} plays in months 7 to 12.`],
];

function Chart({ song, middle }) {
  const values = [song.plays, ...song.months], top = Math.max(...values, 1), last = values.length - 1;
  const line = (points) => points.map((value, i) => `${i ? "L" : "M"}${(i / last) * 100} ${100 - Math.min(value, 1) * 100}`).join("");
  return html`<li>
    <div class="fade-song"><${Picture} src=${song.cover} /><div><${SongLink} uri=${song.uri}><b>${song.name}</b><//><span><${By} song=${song} /></span></div></div>
    <div class="fade" role="img" aria-label=${`${count(song.plays, "play")} in its best week, then per 30 days: ${song.months.join(", ")}`}>
      <b>${top}</b><b>0</b>
      <svg viewBox="0 0 100 100" preserveAspectRatio="none">
        <path class="middle" d=${line(middle.map((share) => (share * song.plays) / top))} /><path d=${line(values.map((value) => value / top))} /></svg>
      ${values.map((value, i) => html`<i key=${i} style=${{ left: `${((i - 0.5) / last) * 100}%`, width: `${100 / last}%` }}
        data-tip=${i ? `Month ${i} after: ${count(value, "play")}` : `Best week: ${count(value, "play")}`}></i>`)}
    </div>
    <p class="fade-ends" aria-hidden="true"><span>Best week</span><span>A year later</span></p></li>`;
}

function Group({ title, note, songs, middle }) {
  const [all, setAll] = useState(false);
  return html`<div class="fate"><h3>${title}: ${count(songs.length, "song")}</h3><p class="note">${note}</p>
    <ol class="fades">${(all ? songs : songs.slice(0, FIRST)).map((song) => html`<${Chart} key=${song.uri} song=${song} middle=${middle} />`)}</ol>
    ${songs.length > FIRST && html`<p class="actions">
      <button type="button" class="button" aria-expanded=${all}
      onClick=${() => setAll(!all)}>${all ? "Show fewer" : `Show all ${songs.length}`}</button></p>`}</div>`;
}

export function Fading({ fading }) {
  const { songs, middle, recent } = fading;
  return html`<section><h2>The year after an obsession</h2>
    <p class="note">Do you burn songs out, or do they stay? Each chart starts with the plays in the song's best week, then has the
      plays per 30 days in the year after. The grey line is the middle of all your obsessions.
      ${recent > 0 && ` ${count(recent, "obsession")} ${recent === 1 ? "is" : "are"} left out, as your export doesn't have a full year after ${recent === 1 ? "it" : "them"} yet.`}</p>
    ${GROUPS.map(([fate, title, note]) => { const its = songs.filter((song) => song.fate === fate);
      return its.length > 0 && html`<${Group} key=${fate} title=${title} note=${note(fading)} songs=${its} middle=${middle} />`; })}
  </section>`;
}
