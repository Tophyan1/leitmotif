import { ErasPage } from "./eras.js";
import { ArtistPage, SongPage } from "./item.js";
import { HabitsPage } from "./habits.js";
import { go, html, Link, render, restoreScroll, startTips, useAddress, useEffect, useLayoutEffect, useRef, useServer } from "./lib.js";
import { ArtistsPage, SongsPage } from "./lists.js";
import { Head, Overview } from "./overview.js";
import { Strip } from "./periods.js";
import { Search } from "./search.js";
import { TimelinePage } from "./timeline.js";

// A page is a component that returns its coloured top and the rest, so both can share what is chosen on it
const OverviewPage = (props) => ({ head: html`<${Head} ...${props} />`, body: html`<${Overview} ...${props} />` });
const PAGES = {
  "/": { name: "Overview", data: "/api/overview", view: OverviewPage, title: (page) => page.period.label },
  "/timeline": { name: "Timeline", data: "/api/timeline", view: TimelinePage },
  "/eras": { name: "Eras", data: "/api/eras", view: ErasPage },
  "/songs": { name: "Songs", data: "/api/songs", view: SongsPage, title: (page) => (page.artist ? `Songs by ${page.artist}` : "Songs") },
  "/artists": { name: "Artists", data: "/api/artists", view: ArtistsPage },
  "/habits": { name: "Habits", data: "/api/habits", view: HabitsPage },
  "/song": { under: "/songs", data: "/api/song", view: SongPage, title: (page) => page.song.name },
  "/artist": { under: "/artists", data: "/api/artist", view: ArtistPage, title: (page) => page.artist.name },
};

function Frame({ path, view, page, choices }) {
  const pages = useRef(null);
  useEffect(() => { // on a phone not all of them fit
    const chosen = pages.current.querySelector("[aria-current]");
    pages.current.scrollLeft = chosen.offsetLeft + chosen.offsetWidth - pages.current.clientWidth + 40;
  }, []);
  const { head, body } = view({ page, choices, go });
  const choose = (period) => (path === "/eras" ? go(period, "/") : go(period)); // the list of eras has no period of its own
  return html`
    <header>
      <div class="site">
        <nav aria-label="Pages" ref=${pages}>
          ${Object.entries(PAGES).map(([to, { name }]) => name && html`<${Link} to=${to} period=${page.period.id} aria-current=${to === (PAGES[path].under ?? path) ? "page" : null}>${name}<//>`)}
        </nav>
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
  return html`<div class=${loading ? "loading" : ""} aria-busy=${loading}>
    <${Frame} key=${shown} path=${shown} view=${PAGES[shown].view} page=${page} choices=${choices.data} />
    <footer>
      <p>A play counts from 30 seconds, and a song counts once whatever its release. Days are in UTC, hours of the day in
      local time. This site runs on your computer and only there.</p>
    </footer>
  </div>`;
}

startTips();
render(html`<${App} />`, document.getElementById("app"));
