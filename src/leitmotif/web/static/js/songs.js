// Songs and artists as the pages show them.
import { count, hours, html, useState } from "./lib.js";

const spotify = (uri) => `https://open.spotify.com/track/${encodeURIComponent(uri.split(":").pop())}`;

/** A cover or picture; an empty square if there is none, or it can't be downloaded. */
export function Picture({ src, big }) {
  const [failed, setFailed] = useState(null);
  return src && src !== failed
    ? html`<img class="picture" src=${src} alt="" loading=${big ? "eager" : "lazy"} onError=${() => setFailed(src)} />`
    : html`<span class="picture"></span>`;
}

export const InSpotify = ({ uri, children }) =>
  html`<a href=${spotify(uri)} target="_blank" rel="noopener noreferrer" title="Open in Spotify">${children}</a>`;

export const SongWall = ({ songs }) => html`<ol class="wall">${songs.map((song) => html`<li key=${song.uri}>
  <${InSpotify} uri=${song.uri}><${Picture} src=${song.cover} /><b>${song.name}</b><//>
  <span>${song.artist}</span><span>${count(song.plays, "play")}</span></li>`)}</ol>`;

export const SongList = ({ songs }) => html`<ol class="list">${songs.map((song, i) => html`<li key=${song.uri}>
  <span class="rank">${i + 1}</span><${Picture} src=${song.cover} />
  <span class="what"><${InSpotify} uri=${song.uri}><b>${song.name}</b><//><span>${song.artist}</span></span>
  <span>${count(song.plays, "play")}</span></li>`)}</ol>`;

export const Artists = ({ artists, grid }) => html`<ol class=${grid ? "faces grid" : "faces"}>${artists.map((artist) => html`<li key=${artist.name}>
  <${Picture} src=${artist.picture} /><b>${artist.name}</b><span>${hours(artist.hours)}</span></li>`)}</ol>`;
