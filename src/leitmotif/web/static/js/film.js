// The history as a film: the covers of each week's favourites, played one week after the other.
import { AsTable } from "./charts.js";
import { useTone } from "./colour.js";
import { day, duration, html, keep, kept, Link, useEffect, useMemo, useState } from "./lib.js";
import { DAY, time } from "./periods.js";
import { By, byText, Picture, SongLink } from "./songs.js";

const STEP = 520, LATE = 1500; // ms per week, and the longest to wait for a cover
const lastDay = (week) => new Date(time(week.start) + 6 * DAY).toISOString().slice(0, 10);
const loaded = new Map();
/** Done when these covers can be shown at once, or can't be loaded. */
const load = (covers) => Promise.all(covers.map((cover) => {
  if (!loaded.has(cover)) loaded.set(cover, new Promise((done) => { const image = new Image(); image.onload = image.onerror = done; image.src = cover; }));
  return loaded.get(cover);
}));
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

/** Moves on by itself while `playing`, but not before the covers of the next week are there. */
function usePlaying(film, at, setAt, speed) {
  const [playing, setPlaying] = useState(false);
  const covers = (n) => (film.weeks[n]?.songs ?? []).map((i) => film.songs[i].cover).filter(Boolean);
  useEffect(() => {
    if (!playing) return;
    if (at >= film.weeks.length - 1) return setPlaying(false);
    let current = true;
    for (let n = 2; n <= 6; n++) load(covers(at + n));
    Promise.all([wait(STEP / speed), Promise.race([load(covers(at + 1)), wait(LATE)])]).then(() => current && setAt(at + 1));
    return () => (current = false);
  }, [playing, at, speed]);
  return [playing, setPlaying];
}

function Years({ weeks }) {
  const last = Math.max(weeks.length - 1, 1), starts = weeks.flatMap((week, i) => (i && week.start.slice(0, 4) !== weeks[i - 1].start.slice(0, 4) ? [[i, week.start.slice(0, 4)]] : []));
  const marks = starts.length > 1 ? starts : [[0, day(weeks[0].start)], [last, day(lastDay(weeks.at(-1)))]];
  return html`<div class=${starts.length > 1 ? "film-years" : "film-years ends"}
    aria-hidden="true">${marks.map(([i, text]) => html`<span key=${i} style=${{ "--at": i / last }}>${text}</span>`)}</div>`;
}

function Stage({ film, eras }) {
  const { weeks, songs, covers } = film;
  const [at, setAt] = useState(() => Math.min(kept()?.week ?? 0, weeks.length - 1));
  const [address] = useState(() => location.search);
  const keepWeek = () => location.pathname === "/film" && location.search === address && keep({ week: at }); // not for another period, whose film is still loading
  const [speed, setSpeed] = useState(1);
  const [playing, setPlaying] = usePlaying(film, at, setAt, speed);
  const week = weeks[at], shown = week.songs.map((i) => songs[i]), top = shown[0];
  const most = useMemo(() => Math.max(...weeks.map((one) => one.minutes), 1), [weeks]);
  const middle = time(week.start) + 3 * DAY, number = eras.findIndex((era) => time(era.first) <= middle && middle <= time(era.last));
  useTone(top?.cover);
  useEffect(() => { // for when you come back; not at every step, as browsers limit how often
    const later = setTimeout(keepWeek, 300);
    return () => clearTimeout(later);
  }, [at]);
  useEffect(() => {
    const key = (event) => {
      if (event.key === "Escape") setPlaying(false);
      const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
      if (!step || event.altKey || event.ctrlKey || event.metaKey || event.target.closest("input, select")) return;
      setPlaying(false);
      setAt((now) => Math.max(0, Math.min(weeks.length - 1, now + step)));
    };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, []);
  const play = () => { if (!playing && at === weeks.length - 1) setAt(0); setPlaying(!playing); };
  return html`<div class="film" onClickCapture=${keepWeek}>
    <div class="stage">
      <div class="screen" aria-hidden="true">${Array.from({ length: covers },
        (_, i) => html`<div key=${`${i} ${shown[i]?.uri}`} data-tip=${shown[i] && `${shown[i].name}, ${byText(shown[i])}`}>
        <${Picture} big src=${shown[i]?.cover} /></div>`)}</div>
      <div><p class="film-era">${number < 0 ? "" : `Era ${number + 1}: ${eras[number].label}`}</p>
        <h1 class="long">Week of ${day(week.start)}</h1>
        <div class="film-meter"><i style=${{ width: `${(week.minutes / most) * 100}%` }}></i></div>
        <p>${week.minutes ? `${duration(week.minutes)} of music` : "No music this week"}</p>
        <p class="film-top">${top && html`Most played lately: <${SongLink} uri=${top.uri}>${top.name}<//>, <${By} song=${top} />`}</p>
        <p><${Link} to="/" period=${`${week.start}..${lastDay(week)}`}>See this week<//></p></div>
    </div>
    <div class="film-controls">
      <button type="button" class="button" onClick=${play}>${playing ? "❚❚ Pause" : "▶ Play"}</button>
      <div class="switch" role="group" aria-label="Speed">${[1, 2, 4].map((n) => html`<button type="button" key=${n} aria-pressed=${n === speed} onClick=${() => setSpeed(n)}>×${n}</button>`)}</div>
    </div>
    <input type="range" min="0" max=${weeks.length - 1} value=${at} aria-label="Week" aria-valuetext=${`Week of ${day(week.start)}`}
      onInput=${(event) => { setPlaying(false); setAt(Number(event.target.value)); }} />
    <${Years} weeks=${weeks} />
  </div>`;
}

export function FilmPage({ page, choices }) {
  const { weeks, songs, period } = page;
  if (!weeks.some((week) => week.songs.length))
    return { head: html`<div class="head plain"><h1 class="long">Play it back</h1></div>`, body: html`<p class="message">No music in this period.</p>` };
  return {
    head: html`<${Stage} key=${period.id} film=${page} eras=${choices.era_sets[0]?.eras ?? []} />`,
    body: html`<section>
      <p class="note">${period.kind === "all" ? "Your whole history"
        : period.label}, week by week. The covers are the songs you played most in the four weeks up to then, the first ones largest. The
          bar is the music in that week. Choose a year or an era above to play back only that. The arrow keys go a week back or on.</p>
      <${AsTable} head=${["Week of", "Music", "Most played in four weeks"]}
        rows=${weeks.map((week) => [day(week.start), week.minutes ? duration(week.minutes) : "–",
        week.songs.length ? `${songs[week.songs[0]].name}, ${byText(songs[week.songs[0]])}` : "–"])} />
    </section>`,
  };
}
