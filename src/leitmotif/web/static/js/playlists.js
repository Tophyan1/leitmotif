// The playlists this project made, the songs each should have now, what an update would change on Spotify, and those it could make.
import { useChecks } from "./checks.js";
import { useTone } from "./colour.js";
import { count, go, html, Link, number, useEffect, useRef, useState } from "./lib.js";
import { span } from "./periods.js";
import { Mosaic, PlainHead } from "./shared.js";
import { By, byText, Picture, SongLink } from "./songs.js";

/** A check in a few words, for a card. */
function summary(check) {
  if (!check) return "Not checked yet";
  if (check.outdated) return "Check again";
  if (check.gone) return "No longer on Spotify";
  const parts = [[check.added, "add"], [check.removed, "remove"], [check.replaced, "replace"]].filter(([songs]) => songs.length);
  return parts.map(([songs, what]) => `${number(songs.length)} to ${what}`).join(", ") || (check.reordered ? "New order" : "Up to date");
}

const checkedOn = (check) => `Checked on ${new Date(check.checked).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })}.`;

/** A button that says what is going on, if anything is. */
const Button = ({ checks, press, children }) => html`<button type="button" class="button" aria-disabled=${Boolean(checks.doing)}
  onClick=${() => checks.doing || press()}>${checks.doing ?? children}</button>`;

/** A button that asks before it does something on Spotify. */
function Confirmed({ checks, label, question, yes, act }) {
  const [asking, setAsking] = useState(false);
  const box = useRef(null), asked = useRef(false);
  useEffect(() => {
    // Not to the button that says yes, so that pressing Enter twice isn't an answer
    if (asking) box.current.querySelector("[role=group]").focus();
    else if (asked.current) box.current.querySelector("button").focus();
    asked.current = asking;
  }, [asking]);
  const key = (event) => { if (event.key === "Escape") setAsking(false); };
  return html`<div class="confirmed" ref=${box}>${asking
    ? html`<div role="group" tabindex="-1" aria-label=${question} onKeyDown=${key}><p>${question}</p>
        <p class="actions"><button type="button" class="button" onClick=${() => { setAsking(false); act(); }}>${yes}</button>
          <button type="button" class="button" onClick=${() => setAsking(false)}>Cancel</button></p></div>`
    : html`<p class="actions"><${Button} checks=${checks} press=${() => setAsking(true)}>${label}<//></p>`}</div>`;
}

const Problem = ({ problem }) => problem && html`<section><p class="problem" role="alert"><b>${problem.title}</b> ${problem.text}</p></section>`;

const Changed = ({ title, songs }) => songs.length > 0 && html`<div><h3>${title} (${number(songs.length)})</h3>
  <ul class="list">${songs.map(({ song, note }) => html`<li key=${song.uri}><${Picture} src=${song.cover} />
    <span class="what">${song.plays ? html`<${SongLink} uri=${song.uri}><b>${song.name}</b><//>` : html`<b>${song.name}</b>`}
      <span><${By} song=${song} />${note}</span></span></li>`)}</ul></div>`;

/** What the update will do, as a question. */
function question({ added, removed, replaced }) {
  const parts = [[added, "add"], [removed, "remove"], [replaced, "replace"]].filter(([songs]) => songs.length)
    .map(([songs, what], i, all) => `${what} ${i === all.length - 1 ? count(songs.length, "song") : number(songs.length)}`);
  const text = parts.length ? [parts.slice(0, -1).join(", "), parts.at(-1)].filter(Boolean).join(" and ") : "change the order of the songs";
  return `${text[0].toUpperCase()}${text.slice(1)} on Spotify?`;
}

/** What the last check found, and the button to do it. */
function Changes({ check, checks, id }) {
  const { added, removed, replaced, reordered } = check;
  const none = !added.length && !removed.length && !replaced.length && !reordered;
  const text = check.outdated ? "Something has changed since then, so check again."
    : check.gone ? "The playlist isn't in your Spotify account any more. It was probably deleted, or you are logged in with another account."
    : check.updated ? "The playlist on Spotify is up to date now."
    : none ? "Nothing: the playlist on Spotify is up to date."
    : reordered ? "The songs that stay also get another order." : "The songs that stay keep their order.";
  const plain = (songs) => songs.map((song) => ({ song }));
  return html`<section class="changes"><h2>What an update would change</h2>
    <p class="note" role="status">${check.updated && !check.outdated ? "Updated." : checkedOn(check)} ${text}</p>
    ${!check.outdated && !check.gone && html`<div class="change-lists">
      <${Changed} title="Added" songs=${plain(added)} />
      <${Changed} title="Removed" songs=${plain(removed)} />
      <${Changed} title="Replaced by another release" songs=${replaced.map((one) => ({ song: one.new, note: one.old.name !== one.new.name && ` (now ${one.old.name})` }))} />
    </div>
    ${!none && html`<${Confirmed} key=${check.checked} checks=${checks} label="Update" question=${question(check)} yes="Yes, update" act=${() => checks.update(id, check)} />`}`}</section>`;
}

export function PlaylistsPage({ page: { sets } }) {
  useTone(sets[0]?.playlists[0].covers[0]);
  const checks = useChecks();
  const made = sets.flatMap((set) => set.playlists).filter((one) => one.made);
  // Those never checked or checked longest ago first, so after a stop it goes on where it was
  const when = (playlist) => checks.of(playlist)?.checked ?? "";
  const order = made.filter((one) => one.song_count).sort((a, b) => (when(a) < when(b) ? -1 : when(a) > when(b) ? 1 : 0));
  return {
    head: html`<${PlainHead} title="Playlists">
      <p class="lead">${made.length ? `${count(made.length, "playlist")} made from your history, with the songs each should have now.` : "No playlists yet."}</p>
      ${order.length > 0 && html`<p class="actions"><${Button} checks=${checks} press=${() => checks.start(order.map((one) => one.id))}>Check all against Spotify<//></p>`}
    <//>`,
    body: sets.length
      ? html`<${Problem} problem=${checks.problem}
        />${sets.map((set) => html`<section key=${set.label}><h2>${set.label}</h2>
        <ol class="cards">${set.playlists.map((playlist) => html`<li key=${playlist.id}>
          <${Link} to="/playlist" id=${playlist.id}>
            <${Mosaic} covers=${playlist.covers} />
            <b>${playlist.name}</b>
            <span>${playlist.first ? span(playlist) : playlist.about}</span>
            <span>${playlist.problem ? "Has a problem" : count(playlist.song_count, "song")}</span>
            ${playlist.made && playlist.song_count > 0 && html`<span>${summary(checks.of(playlist))}</span>`}
            ${!playlist.made && set.label !== "Not made yet" && html`<span>Not made yet</span>`}
          <//></li>`)}</ol></section>`)}`
      : html`<p class="message">The last step of the notebook getting_started.ipynb makes playlists from your eras. They are listed here then.</p>`,
  };
}

export function PlaylistPage({ page }) {
  const [newer, setNewer] = useState(null); // the page with its new songs, until another one is loaded
  const { playlist, songs, version, must_ask: mustAsk, left_out: leftOut } = newer?.from === page ? newer.now : page, { period } = page;
  const show = (now) => setNewer({ from: page, now });
  useTone(...playlist.covers);
  const checks = useChecks();
  const check = checks.of(playlist);
  const makeIt = () => checks.make(playlist.id, version, (id) => {
    // Unless you went to another page meanwhile
    if (new URLSearchParams(location.search).get("id") === playlist.id) go(period.id, "/playlist", id);
  });
  return {
    head: html`<div class="head era-head">
      <div>
        <p class="which">${playlist.made ? "Playlist" : "Not made yet"}, ${count(playlist.song_count, "song")}</p>
        <h1 class="long">${playlist.name}</h1>
        ${playlist.first && html`<p class="span">${span(playlist)}</p>`}
        <p class="story">${playlist.about}</p>
        <p class="actions">${playlist.made && html`<a class="button"
          href=${`https://open.spotify.com/playlist/${encodeURIComponent(playlist.id)}`} target="_blank" rel="noopener noreferrer">Open in Spotify</a>`}
          ${playlist.made && playlist.song_count > 0 && html`<${Button} checks=${checks} press=${() => checks.start([playlist.id], show)}>Check<//>`}
          ${playlist.deals && html`<${Button} checks=${checks} press=${() => checks.deal(playlist.id, version, show)}>Deal 50 new songs<//>`}
          ${playlist.era && html`<${Link} to="/" period=${playlist.era}>About this era<//>`}</p>
        ${playlist.deals && html`<p class="public">New songs are only dealt here. Check and then update to put them on Spotify. None comes back until all have had their turn.</p>`}
        ${check?.public && !check.gone && html`<p class="public">Everybody can see this playlist. To make it private, open it in the Spotify app and choose “Make private” in its menu (•••).</p>`}
        ${mustAsk && html`<p class="actions"><${Button} checks=${checks} press=${() => checks.findPlayable(playlist.id, show)}>Check songs<//></p>
          <p class="public">Spotify may not play all of these in your country any more. This asks it, and the next best songs take the
            places of those. Then you can make the playlist.</p>`}
        ${!playlist.made && !mustAsk && html`<${Confirmed} key=${playlist.id} checks=${checks} label="Make playlist" yes="Yes, make it" act=${makeIt}
          question=${`Make a playlist with ${count(playlist.song_count,
            "song")} on Spotify? Everybody will be able to see it, as Spotify makes every new playlist public. You can make it private in the app afterwards.`} />`}
      </div>
      ${playlist.covers.length > 0 && html`<div class="art"><${Mosaic} big covers=${playlist.covers} /></div>`}
    </div>`,
    body: playlist.problem
      ? html`<p class="message" role="status">${playlist.problem}</p>`
      : html`<${Problem} problem=${checks.problem} />${playlist.song_count > 0 && check && html`<${Changes} check=${check} checks=${checks} id=${playlist.id} />`}
      <section><h2>${playlist.made ? "Songs it should have now" : "Songs it would have"}</h2>
        <p class="note">Worked out from your history. ${playlist.made ? "The playlist on Spotify can differ until it is updated."
          : "One that Spotify can't play in your country becomes another release of that song, if there is one."}</p>
        ${leftOut.length > 0 && html`<p class="note">Left out, as Spotify can't play ${leftOut.length === 1 ? "it" : "them"} in your country: ${leftOut.map((song, i) =>
          html`${i > 0 && ", "}<${SongLink} uri=${song.uri}>${song.name}<//> by ${byText(song)}`)}.</p>`}
        <table class="music">
          <thead><tr><th scope="col" class="rank"><span class="unseen">Place</span></th><th scope="col" class="name">Name</th>
            <th scope="col" class="artist">Artist</th><th scope="col" class="plays">Plays</th></tr></thead>
          <tbody>${songs.map((song, i) => html`<tr key=${song.uri}><td class="rank">${i + 1}</td>
            <th scope="row" class="name"><span class="of-song"><${Picture} src=${song.cover} />
              <span>${song.plays ? html`<${SongLink} uri=${song.uri}>${song.name}<//>` : song.name}<small>${byText(song)}</small></span></span></th>
            <td class="artist"><${By} song=${song} /></td><td class="plays">${number(song.plays)}</td></tr>`)}</tbody>
        </table></section>`,
  };
}
