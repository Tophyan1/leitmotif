import { ErasPage } from "./eras.js";
import { html, Link, render, startTips, useAddress, useEffect, useServer } from "./lib.js";
import { Head, Overview } from "./overview.js";
import { Strip } from "./periods.js";
import { TimelinePage } from "./timeline.js";

// A page is a component that returns its coloured top and the rest, so both can share what is chosen on it
const OverviewPage = (props) => ({ head: html`<${Head} ...${props} />`, body: html`<${Overview} ...${props} />` });
const PAGES = {
  "/": { name: "Overview", data: "/api/overview", view: OverviewPage },
  "/timeline": { name: "Timeline", data: "/api/timeline", view: TimelinePage },
  "/eras": { name: "Eras", data: "/api/eras", view: ErasPage },
};

function Frame({ path, view, page, choices, go }) {
  const { head, body } = view({ page, choices, go });
  const choose = (period) => go(period, path === "/eras" ? "/" : path); // the list of eras has no period of its own
  return html`
    <header>
      <nav class="site" aria-label="Pages">
        ${Object.entries(PAGES).map(([to, { name }]) => html`<${Link} to=${to} period=${page.period.id} go=${go} aria-current=${to === path ? "page" : null}>${name}<//>`)}
      </nav>
      <${Strip} choices=${choices} period=${page.period} go=${choose} />
      ${head}
    </header>
    <main>${body}</main>`;
}

function App() {
  const { path, period, go } = useAddress();
  const choices = useServer("/api/history");
  const { data: page, from, error, loading } = useServer(`${PAGES[path].data}?period=${encodeURIComponent(period)}`);
  // Until the answer for a new page is there, the last page stays, dimmed
  const shown = from && Object.keys(PAGES).find((other) => PAGES[other].data === from.split("?")[0]);
  useEffect(() => {
    if (page) document.title = `${shown === "/" ? page.period.label : PAGES[shown].name} · Music history`;
  }, [page]);

  const problem = choices.error ?? error;
  if (problem)
    return html`<div class="message" role="alert"><p>${problem}</p><p><a href="/">Start again from all time</a></p></div>`;
  if (!choices.data || !page) return html`<p class="message">Loading your history …</p>`;
  return html`<div class=${loading ? "loading" : ""} aria-busy=${loading}>
    <${Frame} key=${shown} path=${shown} view=${PAGES[shown].view} page=${page} choices=${choices.data} go=${go} />
    <footer>
      <p>A play counts from 30 seconds, and a song counts once whatever its release. Days are in UTC, hours of the day in
      local time. This site runs on your computer and only there; song links open Spotify.</p>
    </footer>
  </div>`;
}

startTips();
render(html`<${App} />`, document.getElementById("app"));
