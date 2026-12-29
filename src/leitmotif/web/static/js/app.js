import { html, render, startTips, useAddress, useEffect, useServer } from "./lib.js";
import { Head, Overview } from "./overview.js";
import { Strip } from "./periods.js";

function App() {
  const { period, go } = useAddress();
  const choices = useServer("/api/history");
  const { data: page, error, loading } = useServer(`/api/overview?period=${encodeURIComponent(period)}`);
  useEffect(() => {
    if (page) document.title = `${page.period.label} · Music history`;
  }, [page]);

  const problem = choices.error ?? error;
  if (problem)
    return html`<div class="message" role="alert"><p>${problem}</p><p><a href="/">Start again from all time</a></p></div>`;
  if (!choices.data || !page) return html`<p class="message">Loading your history …</p>`;
  return html`<div class=${loading ? "loading" : ""} aria-busy=${loading}>
    <header>
      <p class="site"><a href="/" onClick=${(event) => { event.preventDefault(); go("all"); }}>Music history</a></p>
      <${Strip} choices=${choices.data} period=${page.period} go=${go} />
      <${Head} page=${page} choices=${choices.data} go=${go} />
    </header>
    <main><${Overview} page=${page} go=${go} /></main>
    <footer>
      <p>A play counts from 30 seconds, and a song counts once whatever its release. Days are in UTC, hours of the day in
      local time. This site runs on your computer and only there; song links open Spotify.</p>
    </footer>
  </div>`;
}

startTips();
render(html`<${App} />`, document.getElementById("app"));
