// What you listen to: genres, how varied and how new it is, and how old the music was.
import { AsTable, Columns, Plot, steps } from "./charts.js";
import { useTone } from "./colour.js";
import { count, day, hours, html, Link, number, percent, useState } from "./lib.js";
import { Layers } from "./layers.js";
import { Picker } from "./periods.js";
import { PlainHead } from "./shared.js";
import { ArtistLink, Artists, Missing, Picture, SongWall } from "./songs.js";
import { AGES, chosenIn, COLOURS, exact, quarter, Shares, Topic, Years } from "./trends.js";

const FIRST = 6; // genres shown before you ask for all

/** The biggest genres, each with those that are nearly the same listening; pressing one shows its artists. */
function TopGenres({ genres }) {
  const [open, setOpen] = useState(null), [all, setAll] = useState(false);
  const most = genres[0].hours || 1;
  return html`<ol class="genres">${(all ? genres : genres.slice(0, FIRST)).map((genre, i) => html`<li key=${genre.name}>
    <button type="button" aria-expanded=${open === genre.name} onClick=${() => setOpen(open === genre.name ? null : genre.name)}>
      <span class="rank">${i + 1}</span><span><b>${genre.name}</b>${genre.also.length > 0 && html`<small>also ${genre.also.join(", ")}</small>`}</span>
      <span class="track" aria-hidden="true"><i style=${{ width: `${(genre.hours / most) * 100}%` }}></i></span><span>${genre.hours < 10 ? genre.hours.toFixed(1) : number(genre.hours)} h</span></button>
    ${open === genre.name && html`<${Artists} artists=${genre.artists} />
      ${genre.artist_count > genre.artists.length && html`<p class="note more">The ${genre.artists.length} you listened to longest, of ${count(genre.artist_count, "artist")}.</p>`}`}
  </li>`)}</ol>
  ${genres.length > FIRST && html`<p class="actions"><button type="button" class="button" aria-expanded=${all} onClick=${() => setAll(!all)}>${all ? "Show fewer" : `Show all ${genres.length}`}</button></p>`}`;
}

/** A row per genre and a column per year, stronger for a larger share. */
function GenreYears({ table, period }) {
  const { years, names, also, shares } = table;
  const most = Math.max(...shares.flat()) || 1;
  return html`<figure class="chart">
    <figcaption><h2>Genres, year by year</h2><p class="note">The three biggest genres of each year; those that are nearly the same listening share a row. The stronger the colour, the larger their share of that year.</p></figcaption>
    <div class="genre-years" style=${{ "--across": years.length }}>
      <span></span>${years.map((year) => html`<${Link} to="/taste" period=${String(year)} aria-current=${period.id === String(year) ? "true" : null} aria-label=${year}><span class="century">${String(year).slice(0, 2)}</span>${String(year).slice(2)}<//>`)}
      ${names.map((name, row) => [html`<span>${name}${also[row].length > 0 && html` <small>also ${also[row].join(", ")}</small>`}</span>`, ...years.map((year, at) => html`
        <span class="hour" aria-hidden="true" style=${{ "--share": `${(shares[row][at] / most) * 100}%` }} data-tip=${`${name}, ${year}: ${exact(shares[row][at])}`}></span>`)])}
    </div>
    <${AsTable} head=${["", ...years]} rows=${names.map((name, row) => [[name, ...also[row]].join(", "), ...shares[row].map(exact)])} />
  </figure>`;
}

/** One bar per item, `{ start, last, period, value, tip }`, with the chosen period marked; no bar where the value is null.
 * `below` is what stands under the bars. */
function Bars({ page, items, scale, least, go, below, children }) {
  const lines = steps(Math.max(...items.map((item) => item.value ?? 0)), least), most = lines.at(-1);
  return html`<${Plot} lines=${lines} label=${scale} items=${items} chosen=${chosenIn(page)} below=${below}>
      <div class=${items.length > 12 ? "columns pairs many" : "columns pairs"} aria-hidden="true">${items.map((item) => html`<button type="button" tabindex="-1" key=${item.start} class="column" data-tip=${item.tip} onClick=${() => go(item.period)}>
        ${item.value !== null && html`<span class=${`part ${COLOURS[0]}`} style=${{ height: `${(item.value / most) * 100}%` }}></span>`}</button>`)}</div><//>
    ${children}`;
}

function Variety({ page, go }) {
  const { top_ten, artists, years } = page.variety;
  const items = years.map((y) => ({
    start: `${y.year}-01-01`, last: `${y.year}-12-31`, period: String(y.year), value: y.artists,
    tip: y.artists === null ? `${y.year}: fewer than 1,000 plays` : `${y.year}: ${number(y.artists)} artists in 1,000 plays, ${percent(y.top_ten)} of plays were of the top 10`,
  }));
  return html`<${Topic} title="Variety" note=${artists === null ? "The figures need a period with at least 1,000 plays." : "How many different artists there are in 1,000 of your plays, so that years with more and less music compare fairly."}
      figures=${[{ name: "artists in 1,000 plays", value: artists === null ? "–" : number(artists) }, { name: "of plays: the top 10 artists", value: top_ten === null ? "–" : percent(top_ten) }]}>
      ${years.length > 0 && html`<${Bars} page=${page} items=${items} scale=${number} least=${1} go=${go} below=${html`<div class="ticks" aria-hidden="true">${years.map((y) => html`<span>${y.year}</span>`)}</div>`}>
        <${AsTable} head=${["", "Artists in 1,000 plays", "Top 10 artists"]} rows=${years.map((y) => [y.year, y.artists === null ? "–" : number(y.artists), y.top_ten === null ? "–" : percent(y.top_ten)])} /><//>`}<//>
    ${years.length > 0 && html`<section><h3>Your favourite artist of each year</h3><ol class="faces favourites">${years.map((y) => html`<li key=${y.year}>
      <${Link} to="/taste" period=${String(y.year)}>${y.year}<//>
      <${ArtistLink} name=${y.favourite.name}><${Picture} src=${y.favourite.picture} /><b>${y.favourite.name}</b><//><small>${hours(y.favourite.hours)}, ${percent(y.share)}</small></li>`)}</ol></section>`}`;
}

function NewSongs({ page, go }) {
  const found = page.new;
  if (!found) return null;
  const { since, parts, songs } = found, counts = found.new !== null;
  const cut = page.period.first < since;
  const about = (part) => (part.new === null ? "hardly any music" : `${exact(part.new)} of plays were new to you, ${count(part.discovered, "song")} discovered${part.kept === null ? "" : `, ${exact(part.kept)} of them kept`}`);
  const items = parts.map((part) => ({ ...part, value: part.new, tip: `${quarter(part)}: ${about(part)}` }));
  return html`<${Topic} title="New to you" note=${`A song is new to you for 90 days after its first play. You kept it if you played it again after that.${cut ? ` Counted from ${day(since)}: in your first year of listening, every song looks new.` : ""}`}
      figures=${[{ name: "of plays were new", value: counts ? exact(found.new) : "–" }, { name: "songs discovered", value: counts ? number(found.discovered) : "–" }, { name: "of them kept", value: found.kept === null ? "–" : exact(found.kept) }]}>
      ${parts.length > 0 && html`<${Bars} page=${page} items=${items} scale=${percent} least=${0.01} go=${go} below=${html`<${Years} starts=${parts.map((part) => part.start)} />`}>
        <${AsTable} head=${["", "New to you", "Discovered", "Kept"]} rows=${parts.filter((part) => part.new !== null).map((part) => [quarter(part), exact(part.new), number(part.discovered), part.kept === null ? "–" : exact(part.kept)])} /><//>`}<//>
    ${songs.length > 0 && html`<section><h3>Most played songs you discovered${page.period.kind === "all" ? "" : " then"}</h3><${SongWall} songs=${songs} /></section>`}`;
}

export function TastePage({ page, choices, go }) {
  const { period, genres, ages, decades, dated } = page;
  useTone(page.cover);
  return {
    head: html`<${PlainHead} title="Taste" beside=${html`<${Picker} choices=${choices} period=${period} go=${go} />`}>
      <p class="lead">${dated !== null ? "What you listen to: genres, how varied and how new it is, and how old the music was." : "No music in this period."}</p>
    <//>`,
    body: html`
      <${Missing} missing=${choices.missing} />
      ${genres.top.length > 0 && html`<section><h2>Biggest genres</h2>
        <p class="note">Spotify gives genres to artists, often several, so the hours add up to more than your listening. ${percent(genres.known)} of your listening time is with artists that have one. Genres that are nearly the same listening share a row, with the hours of the biggest. Press a genre for its artists.</p>
        <${TopGenres} key=${period.id} genres=${genres.top} /></section>`}
      ${genres.years.names.length > 0 && html`<section><${GenreYears} table=${genres.years} period=${period} /></section>`}
      <${Variety} page=${page} go=${go} />
      <${NewSongs} page=${page} go=${go} />
      ${page.layers && html`<${Layers} key=${`layers ${period.id}`} page=${page} />`}
      ${(ages.now || ages.parts.length > 0) && html`<${Shares} title="Age of the music" note=${`How old a song was when you played it.${dated !== null && dated < 0.95 ? ` Only ${percent(dated)} of plays have a known release date.` : ""}`} page=${page} trend=${ages} colours=${AGES} go=${go} />`}
      ${decades.length > 0 && html`<section><${Columns} title="Decades the songs came out in" unit="Share of plays" scale=${percent} least=${0.01} items=${decades.map((d) => ({
        label: d.name, tick: d.name, value: d.share, shown: exact(d.share), tip: `${d.name}: ${exact(d.share)}, ${count(d.plays, "play")}` }))} /></section>`}`,
  };
}
