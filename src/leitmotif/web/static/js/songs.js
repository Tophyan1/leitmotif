// Songs and artists as the pages show them. Each leads to its own page.
import { count, hours, html, Link, useState } from "./lib.js";

export const trackId = (uri) => uri.split(":").pop();
export const SongLink = ({ uri, children }) => html`<${Link} to="/song" id=${trackId(uri)}>${children}<//>`;
/** Nothing to link to if the export has no name. */
export const ArtistLink = ({ name, children }) => (name === "Unknown" ? children ?? name : html`<${Link} to="/artist" id=${name}>${children ?? name}<//>`);

const MOST = 4, SHOWN = 3; // some charity songs credit twenty artists
/** The artists of a song: those to show, and how many more there are. With `all`, everybody. */
const listed = ({ credits }, all) => (all || credits.length <= MOST ? [credits, 0] : [credits.slice(0, SHOWN), credits.length - SHOWN]);

/** Every artist of a song, each leading to their page, if there is one. */
export function By({ song, all }) {
  const [shown, more] = listed(song, all);
  return html`${shown.map(({ name, page }, i) => html`${i > 0 && ", "}${page ? html`<${ArtistLink} name=${name} />` : name}`)}${more > 0 && ` and ${more} more`}`;
}

/** The same as text. */
export function byText(song) {
  const [shown, more] = listed(song);
  return `${shown.map(({ name }) => name).join(", ")}${more ? ` and ${more} more` : ""}`;
}

/** A cover or picture; an empty square if there is none, or it can't be downloaded. */
export function Picture({ src, big }) {
  const [failed, setFailed] = useState(null);
  return src && src !== failed
    ? html`<img class="picture" src=${src} alt="" loading=${big ? "eager" : "lazy"} onError=${() => setFailed(src)} />`
    : html`<span class="picture"></span>`;
}

/** Why covers, pictures or genres are missing; nothing if the details of all songs and artists were fetched. */
export function Missing({ missing: { songs, all_songs, artists } }) {
  const fetch = html`Start the website with <code>--update</code> to fetch them.`;
  if (all_songs) return html`<section class="missing">
    <p>Covers and genres are missing, because the details of your songs haven't been fetched from Spotify. Step 2 of the getting-started
      notebook shows how to connect an app; after that, start the website with <code>--update</code>.</p></section>`;
  if (songs) return html`<section class="missing"><p>${count(songs, "song")} ${songs === 1 ? "has" : "have"} no cover or genres yet. ${fetch}</p></section>`;
  if (artists) return html`<section class="missing"><p>${count(artists, "artist")} ${artists === 1 ? "has" : "have"} no picture or genres yet. ${fetch}</p></section>`;
  return null;
}

/** Covers in rows; the first two larger unless `even`. */
const amount = ({ amount, unit, about }) => `${about ? "about " : ""}${count(amount, unit)}`;
/** How old a song was when you first played it: for a column, below a cover, and as a sentence. */
export const shortAge = (age) => (!age ? "–" : age.amount ? amount(age) : `same ${age.unit}`);
const thenAge = (age) => (age.reissue ? (age.amount ? `${amount(age)} after this version` : `this version out that same ${age.unit}`)
  : age.amount ? `then ${amount(age)} old` : `out that same ${age.unit}`);
export const ageSentence = (age) => {
  const out = `${age.reissue ? "this version" : "it"} came out`;
  return `First played on Spotify ${age.amount ? `${amount(age)} after ${out}` : `the ${age.unit} ${out}`}.`;
};

/** With `ages`, how old each song was when you first played it, where that is known, instead of its plays. */
export const SongWall = ({ songs, even, ages }) => html`<ol class=${even ? "wall even" : "wall"}>${songs.map((song) => html`<li key=${song.uri}>
  <${SongLink} uri=${song.uri}><${Picture} src=${song.cover} /><b>${song.name}</b><//>
  <span><${By} song=${song} /></span><span>${ages && song.age ? thenAge(song.age) : count(song.plays, "play")}</span></li>`)}</ol>`;

export const SongList = ({ songs }) => html`<ol class="list">${songs.map((song, i) => html`<li key=${song.uri}>
  <span class="rank">${i + 1}</span><${Picture} src=${song.cover} />
  <span class="what"><${SongLink} uri=${song.uri}><b>${song.name}</b><//><span><${By} song=${song} /></span></span>
  <span>${count(song.plays, "play")}</span></li>`)}</ol>`;

/** Faces in one row, or in as many as needed with `grid`. */
export const Artists = ({ artists, grid }) => html`<ol class=${grid ? "faces grid" : "faces"}>${artists.map((artist) => html`<li key=${artist.name}>
  <${ArtistLink} name=${artist.name}><${Picture} src=${artist.picture} /><b>${artist.name}</b><//><span>${hours(artist.hours)}</span></li>`)}</ol>`;
