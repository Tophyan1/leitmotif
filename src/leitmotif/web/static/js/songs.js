// Songs and artists as the pages show them. Each leads to its own page.
import { count, hours, html, Link, useState } from "./lib.js";

export const trackId = (uri) => uri.split(":").pop();
export const SongLink = ({ uri, children }) => html`<${Link} to="/song" id=${trackId(uri)}>${children}<//>`;
export const ArtistLink = ({ name, children }) => (name === "Unknown" ? name : html`<${Link} to="/artist" id=${name}>${children ?? name}<//>`);

/** A cover or picture; an empty square if there is none, or it can't be downloaded. */
export function Picture({ src, big }) {
  const [failed, setFailed] = useState(null);
  return src && src !== failed
    ? html`<img class="picture" src=${src} alt="" loading=${big ? "eager" : "lazy"} onError=${() => setFailed(src)} />`
    : html`<span class="picture"></span>`;
}

/** Covers in rows; the first two larger unless `even`. */
export const SongWall = ({ songs, even }) => html`<ol class=${even ? "wall even" : "wall"}>${songs.map((song) => html`<li key=${song.uri}>
  <${SongLink} uri=${song.uri}><${Picture} src=${song.cover} /><b>${song.name}</b><//>
  <span><${ArtistLink} name=${song.artist} /></span><span>${count(song.plays, "play")}</span></li>`)}</ol>`;

export const SongList = ({ songs }) => html`<ol class="list">${songs.map((song, i) => html`<li key=${song.uri}>
  <span class="rank">${i + 1}</span><${Picture} src=${song.cover} />
  <span class="what"><${SongLink} uri=${song.uri}><b>${song.name}</b><//><span><${ArtistLink} name=${song.artist} /></span></span>
  <span>${count(song.plays, "play")}</span></li>`)}</ol>`;

/** Faces in one row, or in as many as needed with `grid`. */
export const Artists = ({ artists, grid }) => html`<ol class=${grid ? "faces grid" : "faces"}>${artists.map((artist) => html`<li key=${artist.name}>
  <${ArtistLink} name=${artist.name}><${Picture} src=${artist.picture} /><b>${artist.name}</b><//><span>${hours(artist.hours)}</span></li>`)}</ol>`;
