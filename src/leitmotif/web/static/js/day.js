// A single day: every play as a tile, and the sessions with their songs.
import { useColours, useTone } from "./colour.js";
import { count, duration, html, Link, longDay, number, useState } from "./lib.js";
import { Picker } from "./periods.js";
import { Facts, PlainHead } from "./shared.js";
import { By, byText, Picture, SongLink, trackId } from "./songs.js";

export const isDay = (period) => period.kind === "custom" && period.first === period.last;

export function DayHead({ page: { period, numbers, songs }, choices, go }) {
  const top = songs[0];
  useTone(top?.cover);
  const facts = numbers && [["of music", duration(numbers.minutes_per_day)], [numbers.plays === 1 ? "play" : "plays", number(numbers.plays)],
    [numbers.songs === 1 ? "song" : "songs", number(numbers.songs)], [numbers.artists === 1 ? "artist" : "artists", number(numbers.artists)],
    ...(top.plays > 1 && numbers.songs > 1 ? [[`times ${top.name}`, number(top.plays)]] : [])];
  return html`<${PlainHead} title=${longDay(period.first)} beside=${html`<${Picker} choices=${choices} period=${period} go=${go} />`}>
    ${facts ? html`<${Facts} items=${facts} />` : html`<p class="lead">No music on this day.</p>`}<//>`;
}

const clock = (minutes) => `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
/** Days are in UTC and times local, so say when this day began and ended by the clock. */
function when(offset) {
  if (offset === null) return "Times are in UTC.";
  if (!offset) return "Times are local.";
  return `Times are local. Days go by UTC, so this one ran ${offset > 0 ? `from ${clock(offset)} to ${clock(offset)} the next day`
    : `from ${clock(1440 + offset)} the day before to ${clock(1440 + offset)}`}.`;
}

const partOfDay = (start) => { const hour = Number(start.slice(0, 2)); return hour < 5 ? "Night" : hour < 12 ? "Morning" : hour < 18 ? "Afternoon" : "Evening"; };
const DEVICES = { "Phone or tablet": "on your phone or tablet", Computer: "on your computer", "Speaker, TV or car": "on a speaker, TV or in the car" };
const about = ({ minutes, device, shuffled }) => [`${duration(minutes)} of music`, [DEVICES[device], shuffled && "shuffled"].filter(Boolean).join(", ")].filter(Boolean).join(" ");

/** The plays of a session, with repeats of a song in a row together. */
function runsOf(plays, name) {
  const runs = [];
  for (const play of plays) {
    if (runs.at(-1)?.song.uri === play.uri) runs.at(-1).plays.push(play);
    else runs.push({ id: `${name}-${runs.length}`, song: play, plays: [play] });
  }
  return runs;
}
function note({ plays }) {
  const skipped = plays.filter((play) => play.skipped).length;
  if (plays.length === 1) return skipped ? "skipped" : "";
  return `${plays.length} times in a row${skipped ? `, ${skipped === plays.length ? "all" : skipped} skipped` : ""}`;
}

export function DayOverview({ page: { day } }) {
  const [marked, mark] = useState(null); // the plays the pointer is on, in both places
  const colours = useColours(day?.sessions.flatMap((session) => session.plays.map((play) => play.cover)) ?? []);
  if (!day) return html`<p class="message">Try the day before or after, or choose another period above.</p>`;
  const sessions = day.sessions.map((session, i) => ({ ...session, runs: runsOf(session.plays, i) }));
  const over = (run) => ({ onPointerEnter: () => mark(run.id), onPointerLeave: () => mark(null) });
  return html`<section><h2>The day, song by song</h2>
      <p class="note">Every play is a tile, as wide as you listened. Low tiles were skipped early. ${when(day.offset)}</p>
      <div class="tape" aria-hidden="true">${sessions.map((session, i) => [
        session.silence !== null && html`<div class="silence" key=${`silence ${i}`}>${duration(session.silence)} of silence</div>`,
        html`<div class="block" key=${i} style=${{ flexGrow: Math.max(session.minutes, 1) }}>
          <div class="when"><b>${session.start}</b> to ${session.end}</div>
          <div class=${session.plays.length > 100 ? "tiles many"
            : "tiles"}>${session.runs.map((run) => run.plays.map((play,
            n) => html`<${Link} to="/song" id=${trackId(play.uri)} tabindex="-1" key=${`${run.id} ${n}`}
            class=${`tile${play.skipped ? " low" : ""}${run.id === marked ? " on" : ""}`} data-tip=${`${play.at} ${play.name} by ${byText(play)}${play.skipped ? ", skipped" : ""}`}
            style=${{ flexGrow: play.minutes, "--c": colours[play.cover] ?? "var(--other)" }} ...${over(run)}><//>`))}</div></div>`])}</div>
    </section>
    <section><h2>${sessions.length === 1 ? "The session" : `The ${count(sessions.length, "session")}`}</h2>
      ${sessions.map((session, i) => html`<div class="sitting" key=${i}>
        <div><h3>${partOfDay(session.start)}, ${session.start}</h3><p>${about(session)}</p>
          ${session.began && html`<p>Began the day before, at ${session.began}</p>`}
          ${session.ended && html`<p>Went on the next day, until ${session.ended}</p>`}</div>
        <ol class=${session.runs.length > 12 ? "log long" : "log"}>${session.runs.map((run) => html`<li key=${run.id} class=${run.id === marked ? "on" : ""} ...${over(run)}>
          <time>${run.song.at}</time><${Picture} src=${run.song.cover} />
          <span class="what"><${SongLink} uri=${run.song.uri}><b>${run.song.name}</b><//><span><${By} song=${run.song} /></span></span>
          <small>${note(run)}</small></li>`)}</ol></div>`)}
    </section>`;
}
