// The list of all eras, and an era's own page.
import { Alike } from "./alike.js";
import { useTone } from "./colour.js";
import { count, day, hours, html, Link, number, useState } from "./lib.js";
import { Picker, span } from "./periods.js";
import { compared, Defining, Facts, facts, FirstPlayed, Listening, Mosaic, PlainHead } from "./shared.js";
import { Artists, By, Picture, SongLink, SongList } from "./songs.js";

export function EraHead({ page, choices, go }) {
  const { period, era } = page;
  useTone(...era.covers);
  return html`<div class="head era-head">
    <div>
      <${Picker} choices=${choices} period=${period} go=${go} />
      <p class="which">${era.set_label}, ${era.number} of ${era.count}</p>
      <h1 class="long">${period.label}</h1>
      <p class="span">${span(period)}</p>
      <p class="story">${era.story}</p>
    </div>
    ${era.covers.length > 0 && html`<div class="art"><${Mosaic} big covers=${era.covers} /></div>`}
  </div>`;
}

export function EraOverview({ page, go }) {
  const { period, numbers, comparison, era, songs, artists } = page;
  const all = [[html`${numbers.hours < 1.5 ? "hour" : "hours"} of music${compared(comparison)}`, number(numbers.hours)], ...facts(numbers)];
  return html`
    <section class="row"><${Facts} items=${all} /></section>
    <${Defining} songs=${era.defining}>
      ${era.playlist && html`<p class="more"><${Link} to="/playlist" id=${era.playlist.id}>See its playlist, ${count(era.playlist.song_count, "song")}<//></p>`}
    <//>
    ${era.obsessions.length > 0 && html`<section><h2>Obsessions that began here</h2>
      <ul class="weeks">${era.obsessions.map((found) => html`<li key=${found.uri}>
        <${Picture} src=${found.cover} />
        <span class="what"><${SongLink} uri=${found.uri}><b>${found.name}</b><//><span><${By} song=${found} /></span>
          <${Link} to="/" period=${`${found.first}..${found.last}`}>${count(found.plays, "play")} in the week from ${day(found.first)}<//></span></li>`)}</ul>
      <p class="more"><${Link} to="/timeline" period=${period.id}>See them on the timeline<//></p>
    </section>`}
    <section class="two">
      <div><h2>Most played songs</h2><${SongList} songs=${songs} /></div>
      <div><h2>Most time with</h2><${Artists} grid artists=${artists} /></div>
    </section>
    <${FirstPlayed} page=${page} />
    <${Listening} page=${page} go=${go} />`;
}

/** Which set of eras is shown: the one the chosen era is from, until you switch. */
function useSet(page) {
  const chosen = page.sets.findIndex((set) => set.eras.some((era) => era.id === page.period.id));
  const [picked, setPicked] = useState(null);
  return [Math.min(picked ?? Math.max(chosen, 0), page.sets.length - 1), setPicked];
}

export function ErasPage({ page }) {
  const [shown, show] = useSet(page);
  const set = page.sets[shown];
  useTone(set?.eras[0]?.covers[0]);
  const most = Math.max(...(set?.eras ?? []).map((era) => era.per_week)) || 1;
  return {
    head: html`<${PlainHead} title="Eras">
      ${page.sets.length > 1 && html`<div class="switch" role="group" aria-label="Which eras">
        ${page.sets.map((other, i) => html`<button type="button" aria-pressed=${i === shown} onClick=${() => show(i)}>${other.label}</button>`)}
      </div>`}
    <//>`,
    body: set?.eras.length
      ? html`<section><ol class="cards">${set.eras.map((era, i) => html`<li key=${era.id}>
          <${Link} to="/" period=${era.id} aria-current=${era.id === page.period.id ? "true" : null}>
            <${Mosaic} covers=${era.covers} />
            <b>${i + 1} ${era.label}</b>
            <span>${span(era)}</span><span>${hours(era.hours)}, ${hours(era.per_week)} a week</span>
            <i class="intensity" style=${{ width: `${(era.per_week / most) * 100}%` }}></i>
          <//></li>`)}</ol></section>
        ${set.pairs.length > 0 && html`<${Alike} key=${set.label} eras=${set.eras} pairs=${set.pairs} />`}`
      : html`<p class="message">There are no eras yet. The notebook getting_started.ipynb finds them in your history, and
          you can write your own in data/eras.toml.</p>`,
  };
}
