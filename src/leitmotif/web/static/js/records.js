// Your personal bests in the chosen period.
import { useTone } from "./colour.js";
import { count, day, duration, html, Link, month } from "./lib.js";
import { Picker, span } from "./periods.js";
import { ArtistLink, Picture, SongLink } from "./songs.js";

const long = (days) => (days < 730 ? count(days, "day") : `${(days / 365.25).toFixed(1)} years`);
const mostly = ({ song }) => html`Most played: <${SongLink} uri=${song.uri}>${song.name}<//> by <${ArtistLink} name=${song.artist} />`;
const about = ({ song }) => html`<${SongLink} uri=${song.uri}>${song.name}<//> by <${ArtistLink} name=${song.artist} />`;
const artist = (record) => record.artist && html`<${ArtistLink} name=${record.artist} />`;

// `title` (or how to make it from the value), how the value is written, and `who`: the song or artist it is about
const GROUPS = [
  ["Busiest times", {
    day: { title: "Most music in a day", value: duration, who: mostly },
    week: { title: "Most music in a week", value: duration, who: mostly },
    month: { title: "Most music in a month", value: duration, who: mostly },
    session: { title: "Longest listening session", value: duration, who: (record) => record.artist && html`Mostly ${artist(record)}` },
  }],
  ["On repeat", {
    song_day: { title: "Most plays of a song in a day", value: (n) => count(n, "play"), who: about },
    in_a_row: { title: "Most plays of a song in a row", value: (n) => count(n, "play"), who: about },
    artist_day: { title: "Most time with an artist in a day", value: duration, who: artist },
  }],
  ["Streaks, breaks and comebacks", {
    streak: { title: "Most days in a row with music", value: long },
    break: { title: "Longest break without music", value: long },
    comeback: { title: (n) => `First play in ${long(n)}`, value: () => "Biggest comeback", who: about },
  }],
  ["Exploring", {
    songs: { title: "Most different songs in a day", value: (n) => count(n, "song"), who: mostly },
    artists: { title: "Most different artists in a day", value: (n) => count(n, "artist"), who: mostly },
    new_songs: { title: "Most songs discovered in a day", value: (n) => count(n, "song"), who: (record) => html`Such as ${about(record)}` },
  }],
];
const when = (record) => (record.kind === "comeback" ? `Back on ${day(record.last)}, last played on ${day(record.first)}` : record.period.length === 7 ? month(record.first) : span(record));

const Card = ({ record, title, value, who }) => html`<li>
  <${Link} to="/" period=${record.period} aria-hidden="true" tabindex="-1">${record.kind === "streak" || record.kind === "break" ? html`<span class="blank">${record.value}</span>` : html`<${Picture} src=${record.song ? record.song.cover : record.picture} />`}<//>
  <b>${value(record.value)}</b><p>${typeof title === "function" ? title(record.value) : title}</p>
  <p>${who && html`${who(record)}<br />`}<${Link} to="/" period=${record.period}>${when(record)}<//>${record.equalled > 0 && `, and ${record.equalled === 1 ? "once" : `${record.equalled} times`} since`}</p></li>`;

export function RecordsPage({ page, choices, go }) {
  const { period, records } = page;
  useTone(page.cover);
  return {
    head: html`<div class="head plain"><div>
      <${Picker} choices=${choices} period=${period} go=${go} />
      <h1 class="long">Records</h1>
      <p class="lead">${records.length ? `Your personal bests ${period.kind === "all" ? "of all time" : period.kind === "custom" ? "in these days" : `in ${period.label}`}. Each leads to its day.` : "No music in this period."}</p>
    </div></div>`,
    body: html`${GROUPS.map(([title, kinds]) => {
      const found = records.filter((record) => kinds[record.kind]);
      return found.length > 0 && html`<section key=${title}><h2>${title}</h2><ol class="records">${found.map((record) => html`<${Card} key=${record.kind} record=${record} ...${kinds[record.kind]} />`)}</ol></section>`;
    })}`,
  };
}
