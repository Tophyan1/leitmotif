// The lists of all songs and artists, as a table or as pictures.
import { useTone } from "./colour.js";
import { count, day, html, keep, kept, Link, month, number, plain, shortMonth, useEffect, useMemo, useRef, useState } from "./lib.js";
import { Picker } from "./periods.js";
import { PlainHead } from "./shared.js";
import { ArtistLink, Artists, By, byText, Picture, SongLink, SongWall } from "./songs.js";

const STEP = 100; // rows that are added at a time
const text = (key) => (a, b) => a[key].localeCompare(b[key], "en", { sensitivity: "base" });
const value = (key) => (a, b) => (a[key] < b[key] ? -1 : a[key] > b[key] ? 1 : 0);
const hoursOf = (h) => (h < 10 ? h.toFixed(1) : number(h));

/** A row's plays over the period, on a scale of its own: the line shows when, the bar in the next column how much. */
function Shape({ row, page: { unit, times } }) {
  const plays = row.over_time, most = Math.max(...plays), at = plays.indexOf(most);
  if (!(most > 0)) return null; // only played before regular listening began
  const label = unit === "year" ? times[at].slice(0, 4) : (unit === "month" ? month : day)(times[at]);
  const x = (i) => 2 + (i / (plays.length - 1)) * 96, y = (n) => 28 - (n / most) * 24;
  const tip = `Most ${unit === "day" ? "on" : "in"} ${label}: ${count(most, "play")}`;
  return html`<svg class="shape" viewBox="0 0 100 30" preserveAspectRatio="none" role="img" aria-label=${tip} data-tip=${tip}>
    <rect width="100" height="30" /><path d=${plays.map((n, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(n).toFixed(1)}`).join("")} /></svg>`;
}
function shapeColumn({ unit, times }) {
  const [first, last] = [times[0], times.at(-1)], oneYear = first.slice(0, 4) === last.slice(0, 4);
  const label = unit === "year" ? `${first.slice(0, 4)} to ${last.slice(0, 4)}` : unit === "month" && oneYear ? `${shortMonth(first)} to ${shortMonth(last)}` : "Over time";
  return { key: "over-time", label, cell: (row, page) => html`<${Shape} row=${row} page=${page} />` };
}

// `down`: starts with the highest
const NAME = { key: "name", label: "Name", compare: text("name") };
const NUMBERS = [
  { key: "plays", label: "Plays", compare: value("plays"), down: true, cell: (row) => number(row.plays) },
  { key: "hours", label: "Hours", compare: value("hours"), down: true, cell: (row) => hoursOf(row.hours) },
];
const DATES = [
  { key: "first", label: "First play", compare: value("first"), down: true, cell: (row) => day(row.first) },
  { key: "last", label: "Last play", compare: value("last"), down: true, cell: (row) => day(row.last) },
];
const SONGS = {
  unit: "song", sort: "plays",
  columns: [NAME, { key: "artist", label: "Artist", compare: text("artist"), cell: (row) => html`<${By} song=${row} />` }, ...NUMBERS, ...DATES],
  id: (row) => row.uri, words: (row) => `${row.name} ${row.credits.map(({ name }) => name).join(" ")}`, picture: (row) => row.cover,
  link: (row) => html`<${SongLink} uri=${row.uri}>${row.name}<//>`,
  grid: (rows) => html`<${SongWall} even songs=${rows} />`,
};
const ARTISTS = {
  unit: "artist", sort: "hours",
  columns: [NAME, { key: "songs", label: "Songs", compare: value("songs"), down: true, cell: (row) => number(row.songs) }, ...NUMBERS, ...DATES],
  id: (row) => row.name, words: (row) => row.name, picture: (row) => row.picture,
  link: (row) => html`<${ArtistLink} name=${row.name} />`,
  grid: (rows) => html`<${Artists} grid artists=${rows} />`,
};

/** Table or grid, kept in this browser (if it lets us). */
function useView() {
  const [view, setView] = useState(() => { try { return localStorage.getItem("view") === "grid" ? "grid" : "table"; } catch { return "table"; } });
  const choose = (next) => { setView(next); try { localStorage.setItem("view", next); } catch { /* only for this visit */ } };
  return [view, choose];
}

function List({ page, kind }) {
  const [view, setView] = useView();
  const canBeNew = kind === SONGS && page.period.kind !== "all"; // over all time, every song is
  // Sorting, filter and length come back with the browser's back button
  const [list, setList] = useState(() => kept() ?? { sort: kind.sort, down: true, filter: "", length: STEP, first: new URLSearchParams(location.search).has("first") });
  const change = (more) => setList((old) => ({ ...old, length: STEP, ...more }));
  useEffect(() => keep(list), [list, page]);

  const onlyNew = canBeNew && list.first;
  const columns = useMemo(() => {
    const at = kind.columns.findIndex((column) => column.key === "plays");
    return page.times.length < 2 ? kind.columns : [...kind.columns.slice(0, at), shapeColumn(page), ...kind.columns.slice(at)];
  }, [page]);
  const most = useMemo(() => Math.max(...page.rows.map((row) => row[kind.sort])), [page]);
  const searchable = useMemo(() => page.rows.map((row, i) => ({ row, rank: i + 1, words: plain(kind.words(row)) })), [page]);
  const shown = useMemo(() => {
    const wanted = plain(list.filter).split(/\s+/).filter(Boolean);
    const { compare } = kind.columns.find((column) => column.key === list.sort);
    const found = searchable.filter(({ row, words }) => (!onlyNew || row.new) && wanted.every((word) => words.includes(word)));
    return found.sort((a, b) => (list.down ? compare(b.row, a.row) : compare(a.row, b.row))); // equals stay in the usual order
  }, [searchable, list.filter, list.sort, list.down, onlyNew]);

  const more = useRef(null);
  useEffect(() => {
    if (!more.current) return;
    const observer = new IntersectionObserver(([entry]) => entry.isIntersecting && setList((old) => ({ ...old, length: old.length + STEP })), { rootMargin: "800px" });
    observer.observe(more.current);
    return () => observer.disconnect();
  }, [shown, list.length]);

  const sortBy = (column) => change(column.key === list.sort ? { down: !list.down } : { sort: column.key, down: Boolean(column.down) });
  const rows = shown.slice(0, list.length);
  return html`<section>
    <div class="tools">
      <label>Filter <input type="search" value=${list.filter} autocomplete="off" spellcheck=${false} onInput=${(event) => change({ filter: event.target.value })} /></label>
      <label>Sort by <select value=${list.sort} onChange=${(event) => sortBy(kind.columns.find((column) => column.key === event.target.value))}>
        ${kind.columns.map((column) => html`<option value=${column.key} selected=${column.key === list.sort}>${column.label}</option>`)}</select></label>
      ${canBeNew && html`<label><input type="checkbox" checked=${list.first} onChange=${(event) => change({ first: event.target.checked })} /> First played in this period</label>`}
      <div class="views" role="group" aria-label="Show as">
        ${[["table", "Table"], ["grid", "Grid"]].map(([name, label]) => html`<button type="button" aria-pressed=${view === name} onClick=${() => setView(name)}>${label}</button>`)}
      </div>
      <span class="count" role="status">${(list.filter || onlyNew) && `${number(shown.length)} of ${count(page.rows.length, kind.unit)}`}</span>
    </div>
    ${kind === ARTISTS && html`<p class="note">A song counts in full for each of its artists, so together they have more hours than you listened.</p>`}
    ${view === "grid" ? kind.grid(rows.map(({ row }) => row)) : html`<table class="music">
      <thead><tr><th scope="col" class="rank"><span class="unseen">Place</span></th>
        ${columns.map((column) => !column.compare ? html`<th scope="col" class=${column.key}>${column.label}</th>` : html`<th scope="col" class=${column.key} aria-sort=${column.key !== list.sort ? null : list.down ? "descending" : "ascending"}>
          <button type="button" onClick=${() => sortBy(column)}>${column.label}</button></th>`)}</tr></thead>
      <tbody>${rows.map(({ row, rank }) => html`<tr key=${kind.id(row)}>
        <td class="rank">${rank}</td>
        ${columns.map((column) => column.key === "name"
          ? html`<th scope="row" class="name"><span class=${`of-${kind.unit}`}><${Picture} src=${kind.picture(row)} /><span>${kind.link(row)}${row.credits && html`<small>${byText(row)}</small>`}</span></span></th>`
          : html`<td class=${column.key}>${column.cell(row, page)}${column.key === kind.sort && html`<i class="amount" style=${{ width: `${(row[column.key] / most) * 100}%` }}></i>`}</td>`)}</tr>`)}</tbody>
    </table>`}
    ${shown.length === 0 && html`<p>Nothing matches.</p>`}
    ${rows.length < shown.length && html`<p ref=${more} class="note">Loading more …</p>`}
  </section>`;
}

function listPage(kind, title) {
  return ({ page, choices, go }) => {
    const { period, rows, artist } = page;
    useTone(rows[0] && kind.picture(rows[0]));
    const when = period.kind === "all" ? "in your history" : period.kind === "custom" ? "in these days" : `in ${period.label}`;
    return {
      head: html`<${PlainHead} title=${artist ? `Songs by ${artist}` : title} beside=${html`<${Picker} choices=${choices} period=${period} go=${go} />`}>
        <p class="lead">${rows.length ? `${count(rows.length, kind.unit)} ${when}` : "No music in this period."}</p>
        ${artist && html`<p class="actions"><${ArtistLink} name=${artist}>About ${artist}<//><${Link} to="/songs">All songs<//></p>`}
      <//>`,
      body: rows.length ? html`<${List} key=${artist} page=${page} kind=${kind} />` : html`<p class="message">Choose another period above.</p>`,
    };
  };
}
export const SongsPage = listPage(SONGS, "Songs");
export const ArtistsPage = listPage(ARTISTS, "Artists");
