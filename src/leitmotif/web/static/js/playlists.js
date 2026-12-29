// The playlists this project made, and the songs each should have now.
import { useTone } from "./colour.js";
import { Mosaic } from "./eras.js";
import { count, html, Link, number } from "./lib.js";
import { span } from "./periods.js";
import { ArtistLink, Picture, SongLink } from "./songs.js";

const across = (covers) => (covers.length >= 9 ? 3 : covers.length >= 4 ? 2 : 1);

export function PlaylistsPage({ page: { sets } }) {
  useTone(sets[0]?.playlists[0].covers[0]);
  const all = sets.reduce((sum, set) => sum + set.playlists.length, 0);
  return {
    head: html`<div class="head plain"><div>
      <h1 class="long">Playlists</h1>
      <p class="lead">${all ? `${count(all, "playlist")} made from your history, with the songs each should have now.` : "No playlists yet."}</p>
    </div></div>`,
    body: all
      ? sets.map((set) => html`<section key=${set.label}><h2>${set.label}</h2><ol class="cards">${set.playlists.map((playlist) => html`<li key=${playlist.id}>
          <${Link} to="/playlist" id=${playlist.id}>
            <${Mosaic} covers=${playlist.covers} size=${across(playlist.covers)} />
            <b>${playlist.name}</b>
            <span>${playlist.first ? span(playlist) : playlist.about}</span>
            <span>${playlist.problem ? "Has a problem" : count(playlist.song_count, "song")}</span>
          <//></li>`)}</ol></section>`)
      : html`<p class="message">The last step of the notebook getting_started.ipynb makes playlists from your eras. They are listed here then.</p>`,
  };
}

export function PlaylistPage({ page: { playlist, songs } }) {
  useTone(...playlist.covers);
  return {
    head: html`<div class="head era-head">
      <div>
        <p class="which">Playlist, ${count(playlist.song_count, "song")}</p>
        <h1 class="long">${playlist.name}</h1>
        ${playlist.first && html`<p class="span">${span(playlist)}</p>`}
        <p class="story">${playlist.about}</p>
        <p class="actions"><a class="button" href=${`https://open.spotify.com/playlist/${encodeURIComponent(playlist.id)}`} target="_blank" rel="noopener noreferrer">Open in Spotify</a>
          ${playlist.era && html`<${Link} to="/" period=${playlist.era}>About this era<//>`}</p>
      </div>
      ${playlist.covers.length > 0 && html`<div class="art"><${Mosaic} big covers=${playlist.covers} size=${across(playlist.covers)} /></div>`}
    </div>`,
    body: playlist.problem
      ? html`<p class="message" role="status">${playlist.problem}</p>`
      : html`<section><h2>Songs it should have now</h2>
        <p class="note">Worked out from your history. The playlist on Spotify can differ until it is updated.</p>
        <table class="music">
          <thead><tr><th scope="col" class="rank"><span class="unseen">Place</span></th><th scope="col" class="name">Name</th><th scope="col" class="artist">Artist</th><th scope="col" class="plays">Plays</th></tr></thead>
          <tbody>${songs.map((song, i) => html`<tr key=${song.uri}><td class="rank">${i + 1}</td>
            <th scope="row" class="name"><span class="of-song"><${Picture} src=${song.cover} /><span>${song.plays ? html`<${SongLink} uri=${song.uri}>${song.name}<//>` : song.name}<small>${song.artist}</small></span></span></th>
            <td class="artist"><${ArtistLink} name=${song.artist} /></td><td class="plays">${number(song.plays)}</td></tr>`)}</tbody>
        </table></section>`,
  };
}
