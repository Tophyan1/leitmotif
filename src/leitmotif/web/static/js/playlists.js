// The playlists this project made, the songs each should have now, and what an update would change on Spotify.
import { useChecks } from "./checks.js";
import { useTone } from "./colour.js";
import { Mosaic } from "./eras.js";
import { count, html, Link, number } from "./lib.js";
import { span } from "./periods.js";
import { ArtistLink, Picture, SongLink } from "./songs.js";

const across = (covers) => (covers.length >= 9 ? 3 : covers.length >= 4 ? 2 : 1);

/** A check in a few words, for a card. */
function summary(check) {
  if (!check) return "Not checked yet";
  if (check.outdated) return "Check again";
  if (check.gone) return "No longer on Spotify";
  const parts = [[check.added, "add"], [check.removed, "remove"], [check.replaced, "replace"]].filter(([songs]) => songs.length);
  return parts.map(([songs, what]) => `${number(songs.length)} to ${what}`).join(", ") || (check.reordered ? "New order" : "Up to date");
}

const checkedOn = (check) => `Checked on ${new Date(check.checked).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })}.`;

function CheckButton({ checks, ids, children }) {
  const press = () => checks.start(ids);
  return html`<button type="button" class="button" aria-disabled=${Boolean(checks.progress)} onClick=${press}>${checks.progress ?? children}</button>`;
}

const Problem = ({ text }) => text && html`<section><p class="problem" role="alert"><b>The check stopped.</b> ${text}</p></section>`;

const Changed = ({ title, songs }) => songs.length > 0 && html`<div><h3>${title} (${number(songs.length)})</h3>
  <ul class="list">${songs.map(({ song, note }) => html`<li key=${song.uri}><${Picture} src=${song.cover} />
    <span class="what">${song.plays ? html`<${SongLink} uri=${song.uri}><b>${song.name}</b><//>` : html`<b>${song.name}</b>`}
      <span>${song.plays ? html`<${ArtistLink} name=${song.artist} />` : song.artist}${note}</span></span></li>`)}</ul></div>`;

/** What the last check found. */
function Changes({ check }) {
  const { added, removed, replaced, reordered } = check;
  const none = !added.length && !removed.length && !replaced.length && !reordered;
  const text = check.outdated ? "Since then your history or eras gave it other songs, so check again."
    : check.gone ? "The playlist isn't in your Spotify account any more. It was probably deleted, or you are logged in with another account."
    : none ? "Nothing: the playlist on Spotify is up to date."
    : reordered ? "The songs that stay also get another order." : "The songs that stay keep their order.";
  const plain = (songs) => songs.map((song) => ({ song }));
  return html`<section class="changes"><h2>What an update would change</h2>
    <p class="note" role="status">${checkedOn(check)} ${text}</p>
    ${!check.outdated && !check.gone && html`<div class="change-lists">
      <${Changed} title="Added" songs=${plain(added)} />
      <${Changed} title="Removed" songs=${plain(removed)} />
      <${Changed} title="Replaced by another release" songs=${replaced.map((one) => ({ song: one.new, note: one.old.name !== one.new.name && ` (now ${one.old.name})` }))} />
    </div>`}</section>`;
}

export function PlaylistsPage({ page: { sets } }) {
  useTone(sets[0]?.playlists[0].covers[0]);
  const checks = useChecks();
  const all = sets.reduce((sum, set) => sum + set.playlists.length, 0);
  // Those never checked or checked longest ago first, so after a stop it goes on where it was
  const when = (playlist) => checks.of(playlist)?.checked ?? "";
  const order = sets.flatMap((set) => set.playlists).filter((one) => one.song_count).sort((a, b) => (when(a) < when(b) ? -1 : when(a) > when(b) ? 1 : 0));
  return {
    head: html`<div class="head plain"><div>
      <h1 class="long">Playlists</h1>
      <p class="lead">${all ? `${count(all, "playlist")} made from your history, with the songs each should have now.` : "No playlists yet."}</p>
      ${order.length > 0 && html`<p class="actions"><${CheckButton} checks=${checks} ids=${order.map((one) => one.id)}>Check all against Spotify<//></p>`}
    </div></div>`,
    body: all
      ? html`<${Problem} text=${checks.problem} />${sets.map((set) => html`<section key=${set.label}><h2>${set.label}</h2><ol class="cards">${set.playlists.map((playlist) => html`<li key=${playlist.id}>
          <${Link} to="/playlist" id=${playlist.id}>
            <${Mosaic} covers=${playlist.covers} size=${across(playlist.covers)} />
            <b>${playlist.name}</b>
            <span>${playlist.first ? span(playlist) : playlist.about}</span>
            <span>${playlist.problem ? "Has a problem" : count(playlist.song_count, "song")}</span>
            ${playlist.song_count > 0 && html`<span>${summary(checks.of(playlist))}</span>`}
          <//></li>`)}</ol></section>`)}`
      : html`<p class="message">The last step of the notebook getting_started.ipynb makes playlists from your eras. They are listed here then.</p>`,
  };
}

export function PlaylistPage({ page: { playlist, songs } }) {
  useTone(...playlist.covers);
  const checks = useChecks();
  const check = checks.of(playlist);
  return {
    head: html`<div class="head era-head">
      <div>
        <p class="which">Playlist, ${count(playlist.song_count, "song")}</p>
        <h1 class="long">${playlist.name}</h1>
        ${playlist.first && html`<p class="span">${span(playlist)}</p>`}
        <p class="story">${playlist.about}</p>
        <p class="actions"><a class="button" href=${`https://open.spotify.com/playlist/${encodeURIComponent(playlist.id)}`} target="_blank" rel="noopener noreferrer">Open in Spotify</a>
          ${playlist.song_count > 0 && html`<${CheckButton} checks=${checks} ids=${[playlist.id]}>Check<//>`}
          ${playlist.era && html`<${Link} to="/" period=${playlist.era}>About this era<//>`}</p>
      </div>
      ${playlist.covers.length > 0 && html`<div class="art"><${Mosaic} big covers=${playlist.covers} size=${across(playlist.covers)} /></div>`}
    </div>`,
    body: playlist.problem
      ? html`<p class="message" role="status">${playlist.problem}</p>`
      : html`<${Problem} text=${checks.problem} />${playlist.song_count > 0 && check && html`<${Changes} check=${check} />`}
      <section><h2>Songs it should have now</h2>
        <p class="note">Worked out from your history. The playlist on Spotify can differ until it is updated.</p>
        <table class="music">
          <thead><tr><th scope="col" class="rank"><span class="unseen">Place</span></th><th scope="col" class="name">Name</th><th scope="col" class="artist">Artist</th><th scope="col" class="plays">Plays</th></tr></thead>
          <tbody>${songs.map((song, i) => html`<tr key=${song.uri}><td class="rank">${i + 1}</td>
            <th scope="row" class="name"><span class="of-song"><${Picture} src=${song.cover} /><span>${song.plays ? html`<${SongLink} uri=${song.uri}>${song.name}<//>` : song.name}<small>${song.artist}</small></span></span></th>
            <td class="artist"><${ArtistLink} name=${song.artist} /></td><td class="plays">${number(song.plays)}</td></tr>`)}</tbody>
        </table></section>`,
  };
}
