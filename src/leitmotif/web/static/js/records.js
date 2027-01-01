// Your personal bests in the chosen period.
import { useTone } from "./colour.js";
import { count, day, duration, html, Link, long, month } from "./lib.js";
import { Picker, span } from "./periods.js";
import { PlainHead } from "./shared.js";
import { ArtistLink, By, Picture, SongLink } from "./songs.js";

const mostly = ({ song }) => html`Most played: <${SongLink} uri=${song.uri}>${song.name}<//> by <${By} song=${song} />`;
const about = ({ song }) => html`<${SongLink} uri=${song.uri}>${song.name}<//> by <${By} song=${song} />`;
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
  ["100 plays", {
    first_100: { title: "First song to reach 100 plays", value: (n, record) => day(record.last), who: about },
    quickest_100: { title: "Quickest to 100 plays", value: (n) => (n ? long(n) : "Under a day"), who: about },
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
const WHEN = {
  comeback: ({ first, last }) => `Back on ${day(last)}, last played on ${day(first)}`,
  first_100: ({ first, value }) => (value ? `${long(value)} after its first play, on ${day(first)}` : "On the day of its first play"),
  quickest_100: ({ first, last }) => `First played on ${day(first)}, 100th play on ${day(last)}`,
};
const when = (record) => (WHEN[record.kind] ? WHEN[record.kind](record) : record.whole_month ? month(record.first) : span(record));

const NEXT = { session: "Next longest", streak: "Next longest", break: "Next longest", comeback: "Next longest", quickest_100: "Next quickest" };
const KINDS = Object.assign({}, ...GROUPS.map(([, kinds]) => kinds));
const titleOf = (record) => { const { title } = KINDS[record.kind]; return typeof title === "function" ? title(record.value) : title; };
const again = ({ equalled }) => equalled > 0 && `, and ${equalled === 1 ? "once" : `${equalled} times`} since`;

/** How far ahead the record is. */
function Next({ kind, next }) {
  if (!next) return null;
  const { value, who } = KINDS[kind];
  return html`<p>${NEXT[kind] ?? "Next best"}: ${kind === "comeback" ? long(next.value) : value(next.value, next)}, ${(who === about || who === artist) && html`${who(next)}, `}
    <${Link} to="/" period=${next.period}>${WHEN[kind] ? day(next.last) : when(next)}<//></p>`;
}

const Card = ({ record }) => {
  const { value, who } = KINDS[record.kind];
  return html`<li>
    <${Link} to="/" period=${record.period} aria-hidden="true"
      tabindex="-1">${record.kind === "streak" || record.kind === "break" ? html`<span class="blank">${record.value}</span>`
      : html`<${Picture} src=${record.song ? record.song.cover : record.picture} />`}<//>
    <b>${value(record.value, record)}</b><p>${titleOf(record)}</p>
    <p>${who && html`${who(record)}<br />`}<${Link} to="/" period=${record.period}>${when(record)}<//>${again(record)}</p><${Next} ...${record} /></li>`;
};

/** A day with several records, said once. */
const ofDay = (record) => !WHEN[record.kind] && !["week", "month", "streak", "break"].includes(record.kind) && record.first === record.last;
const WORDS = ["", "", "two", "three", "four", "five", "six", "seven", "eight"];
const Day = ({ records }) => html`<li>
  <${Link} to="/" period=${records[0].period} aria-hidden="true" tabindex="-1"><${Picture} src=${records.find((record) => record.song)?.song.cover ?? records[0].picture} /><//>
  <div><h3><${Link} to="/" period=${records[0].period}>${day(records[0].first)}<//> holds ${WORDS[records.length]} records</h3>
    <ul>${records.map((record) => { const { value, who } = KINDS[record.kind]; return html`<li key=${record.kind}><b>${value(record.value, record)}</b>
      <p>${titleOf(record)}${again(record)}</p>${who && html`<p>${who(record)}</p>`}<${Next} ...${record} /></li>`; })}</ul></div></li>`;

export function RecordsPage({ page, choices, go }) {
  const { period, records } = page;
  useTone(page.cover);
  const days = Object.values(Object.groupBy(records.filter(ofDay), (record) => record.first)).filter((found) => found.length > 1);
  const said = new Set(days.flat());
  return {
    head: html`<${PlainHead} title="Records" beside=${html`<${Picker} choices=${choices} period=${period} go=${go} />`}>
      <p class="lead">${records.length ? `Your personal bests ${period.kind === "all" ? "of all time" : period.kind === "custom"
        ? "in these days" : `in ${period.label}`}. Each leads to its day.` : "No music in this period."}</p>
    <//>`,
    body: html`${days.length > 0 && html`<section><h2>${days.length === 1 ? "A day with several records" : "Days with several records"}</h2>
      <ol class="record-days">${days.map((found) => html`<${Day} key=${found[0].first} records=${found} />`)}</ol></section>`}
    ${GROUPS.map(([title, kinds]) => {
      const found = records.filter((record) => kinds[record.kind] && !said.has(record));
      return found.length > 0 && html`<section key=${title}><h2>${title}</h2><ol class="records">${found.map((record) => html`<${Card} key=${record.kind} record=${record} />`)}</ol></section>`;
    })}`,
  };
}
