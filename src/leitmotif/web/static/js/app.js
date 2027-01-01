import { ComparePage } from "./compare.js";
import { ErasPage } from "./eras.js";
import { FilmPage } from "./film.js";
import { GuessPage } from "./guess.js";
import { ArtistPage, SongPage } from "./item.js";
import { HabitsPage } from "./habits.js";
import { go, html, Link, render, restoreScroll, startTips, useAddress, useEffect, useLayoutEffect, useRef, useServer, useState } from "./lib.js";
import { ArtistsPage, SongsPage } from "./lists.js";
import { Head, Overview } from "./overview.js";
import { Strip } from "./periods.js";
import { PlaylistPage, PlaylistsPage } from "./playlists.js";
import { RecordsPage } from "./records.js";
import { Search } from "./search.js";
import { Missing } from "./songs.js";
import { TastePage } from "./taste.js";
import { TimelinePage } from "./timeline.js";

// A page is a component that returns its coloured top and the rest, so both can share what is chosen on it
const OverviewPage = (props) => ({ head: html`<${Head} ...${props} />`, body: html`<${Missing} missing=${props.choices.missing} /><${Overview} ...${props} />` });
const PAGES = {
  "/": { name: "Overview", data: "/api/overview", view: OverviewPage, title: (page) => page.period.label },
  "/timeline": { name: "Timeline", data: "/api/timeline", view: TimelinePage },
  "/eras": { name: "Eras", data: "/api/eras", view: ErasPage },
  "/songs": { name: "Songs", data: "/api/songs", view: SongsPage, title: (page) => (page.artist ? `Songs by ${page.artist}` : "Songs") },
  "/artists": { name: "Artists", data: "/api/artists", view: ArtistsPage },
  "/habits": { name: "Habits", data: "/api/habits", view: HabitsPage },
  "/taste": { name: "Taste", data: "/api/taste", view: TastePage },
  "/compare": { name: "Compare", data: "/api/compare", view: ComparePage },
  "/records": { name: "Records", data: "/api/records", view: RecordsPage },
  "/playlists": { name: "Playlists", data: "/api/playlists", view: PlaylistsPage },
  "/film": { under: "/", data: "/api/film", view: FilmPage, title: () => "Play it back" },
  "/guess": { under: "/", data: "/api/guess", view: GuessPage, title: () => "Guess the year" },
  "/playlist": { under: "/playlists", data: "/api/playlist", view: PlaylistPage, title: (page) => page.playlist.name },
  "/song": { under: "/songs", data: "/api/song", view: SongPage, title: (page) => page.song.name },
  "/artist": { under: "/artists", data: "/api/artist", view: ArtistPage, title: (page) => page.artist.name },
};

const TIMELESS = ["/eras", "/playlists", "/playlist", "/guess"]; // these pages are the same for every period

/** The links to the pages; behind a button where they don't fit beside each other. */
function Menu({ path, period }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null), button = useRef(null);
  const current = PAGES[path].under ?? path;
  const key = (event) => { if (event.key === "Escape" && open) { setOpen(false); button.current.focus(); } };
  return html`<nav aria-label="Pages" ref=${box} onKeyDown=${key} onFocusOut=${(event) => !box.current.contains(event.relatedTarget) && setOpen(false)}>
    <button type="button" class="menu" ref=${button} aria-expanded=${open} aria-controls="pages" aria-label=${`Pages, now ${PAGES[current].name}`} onClick=${() => setOpen(!open)}>
      <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M3 6h18M3 12h18M3 18h18" /></svg>${PAGES[current].name}</button>
    <div id="pages" class=${open ? "pages open" : "pages"} onClick=${() => setOpen(false)}>
      ${Object.entries(PAGES).map(([to, { name }]) => name && html`<${Link} to=${to} period=${period} aria-current=${to === current ? "page" : null}>${name}<//>`)}
    </div>
  </nav>`;
}

function Frame({ path, view, page, choices }) {
  const { head, body } = view({ page, choices, go });
  const choose = (period) => (TIMELESS.includes(path) ? go(period, "/") : go(period));
  return html`
    <header>
      ${choices.demo && html`<p class="demo-line">Demo: an invented listener</p>`}
      <div class="site">
        <${Menu} path=${path} period=${page.period.id} />
        <${Search} />
      </div>
      <${Strip} choices=${choices} period=${page.period} go=${choose} />
      ${head}
    </header>
    <main>${body}</main>`;
}

function App() {
  const { path, period, id } = useAddress();
  const choices = useServer("/api/history");
  const { data: page, from, error, loading } = useServer(`${PAGES[path].data}?period=${encodeURIComponent(period)}${id && `&id=${encodeURIComponent(id)}`}`);
  // Until the answer for a new page is there, the last page stays, dimmed
  const shown = from && Object.keys(PAGES).find((other) => PAGES[other].data === from.split("?")[0]);
  const ready = Boolean(page && choices.data);
  useEffect(() => {
    if (page) document.title = `${PAGES[shown].title?.(page) ?? PAGES[shown].name} · Music history`;
  }, [page]);
  useLayoutEffect(() => { if (ready) restoreScroll(); }, [page, ready]);

  const problem = choices.error ?? error;
  if (problem)
    return html`<div class="message" role="alert"><p>${problem}</p><p><a href="/">Start again from all time</a></p></div>`;
  if (!ready) return html`<p class="message">Loading your history …</p>`;
  return html`<div class=${`${loading ? "loading" : ""} ${choices.data.demo ? "demo" : ""}`} aria-busy=${loading}>
    <${Frame} key=${shown} path=${shown} view=${PAGES[shown].view} page=${page} choices=${choices.data} />
    <footer>
      <p>A play counts from 30 seconds, and a song counts once whatever its release. Days are in UTC, hours of the day in
      local time. This site runs on your computer and only there.</p>
    </footer>
  </div>`;
}

startTips();
render(html`<${App} />`, document.getElementById("app"));
