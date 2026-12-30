// The page of a song or an artist: the whole history with it, and the chosen period in it.
import { AsTable, clock, Columns, Grid, steps } from "./charts.js";
import { useTone } from "./colour.js";
import { count, day, hours, html, Link, long, month, number, percent, useState } from "./lib.js";
import { DAY, monthEnd, Picker, placeAmong, span, time } from "./periods.js";
import { Facts } from "./shared.js";
import { ArtistLink, Picture, SongWall, trackId } from "./songs.js";

function Head({ what, name, by, picture, round, spotify, profile, more }) {
  useTone(picture);
  const facts = [
    ["plays", number(profile.plays)],
    ["of listening", hours(profile.hours)],
    ["first play", day(profile.first)],
    ["last play", day(profile.last)],
    ...more,
  ];
  return html`<div class="head">
    <div>
      <p class="which">${what}, number ${number(profile.rank)} of ${number(profile.count)}</p>
      <h1 class="long">${name}</h1>
      ${by && html`<p class="by"><${ArtistLink} name=${by} /></p>`}
      <${Facts} items=${facts} />
      ${spotify && html`<p class="actions"><a class="button" href=${spotify} target="_blank" rel="noopener noreferrer">Open in Spotify</a></p>`}
    </div>
    ${picture && html`<div class=${round ? "art round" : "art"}><${Picture} big src=${picture} /></div>`}
  </div>`;
}

/** The plays so far as a line, which goes through the milestones; those with room for it have a label. */
function Total({ profile, milestones, place, most }) {
  const reached = milestones.map((one) => ({ ...one, x: place(time(one.date)) }));
  let sum = 0;
  const ends = profile.months.map((m) => ({ x: place(monthEnd(m.start) - 1), plays: (sum += m.plays) })).filter((end) => end.plays);
  const points = [{ x: place(time(profile.first)), plays: 0 }, ...[...ends, ...reached].sort((a, b) => a.plays - b.plays || a.x - b.x)];
  const y = (plays) => 100 - (plays / most) * 100;
  let free = 84; // %: right of it is the total
  const labelled = new Set([...reached].reverse().filter(({ x }) => x < free && ((free = x - 14), true)));
  return html`<div class="total" aria-hidden="true">
    <svg viewBox="0 0 100 100" preserveAspectRatio="none"><path d=${points.map(({ x, plays }, i) => `${i ? "L" : "M"}${x.toFixed(2)} ${y(plays).toFixed(2)}`).join("")} /></svg>
    ${reached.map((one) => html`<span class="reached" key=${one.plays} data-tip=${`${number(one.plays)} plays: ${day(one.date)}`} style=${{ left: `${one.x}%`, top: `${y(one.plays)}%` }}>
      ${labelled.has(one) && html`<b>${number(one.plays)}, ${month(one.date)}</b>`}</span>`)}
    <b class="end" style=${{ right: 0, bottom: `${100 - y(sum)}%` }}>${count(sum, "play")}</b>
  </div>`;
}

/** Plays per month, or the total so far: the best 90 days marked below, the chosen period stronger, and eras behind. */
function Months({ profile, period, choices, go, total, milestones }) {
  const { months } = profile;
  const place = placeAmong(months);
  const lines = steps(total ? profile.plays : Math.max(...months.map((m) => m.plays)), 1), most = lines.at(-1);
  const from = time(period.first), to = time(period.last) + DAY;
  const inside = (m) => time(m.start) < to && monthEnd(m.start) > from;
  const stretch = (first, last) => { const left = place(time(first)); return { left: `${left}%`, width: `${place(time(last) + DAY) - left}%` }; };
  const soFar = months.map(((sum) => (m) => (sum += m.plays))(0));
  const tip = (m, i) => `${month(m.start)}: ${count(m.plays, "play")}${total ? `, ${number(soFar[i])} so far` : ""}`;
  return html`<figure class="chart months-chart"><div class="plot">
    <div class="over-eras">
      ${(choices.era_sets[0]?.eras ?? []).filter((era) => time(era.last) >= time(months[0].start)).map((era, i) => html`<button type="button" tabindex="-1" aria-hidden="true" key=${era.id}
        class=${i % 2 ? "band odd" : "band"} style=${stretch(era.first, era.last)} data-tip=${era.label} onClick=${() => go(era.id)}><span>${era.label}</span></button>`)}
      <${Grid} lines=${lines} label=${number} />
      <div class="columns" aria-hidden="true">${months.map((m, i) => html`<button type="button" tabindex="-1" key=${m.start} class=${!inside(m) ? "column outside" : total && period.kind !== "all" ? "column within" : "column"} data-tip=${tip(m, i)} onClick=${() => go(m.period, "/")}>
        ${!total && html`<span class="bar" style=${{ height: `${(m.plays / most) * 100}%` }}></span>`}</button>`)}</div>
      ${total && html`<${Total} profile=${profile} milestones=${milestones} place=${place} most=${most} />`}
      <span class="best" style=${stretch(profile.best_first, profile.best_last)} data-tip="Best 90 days"></span>
    </div>
    <div class="year-ticks" aria-hidden="true">${months.filter((m, i) => m.start.slice(5, 7) === "01" || !i).map((m) => html`<span key=${m.start} style=${{ left: `${place(time(m.start))}%` }}>${m.start.slice(0, 4)}</span>`)}</div></div>
    <p class="key"><i></i> Best 90 days: ${day(profile.best_first)} – ${day(profile.best_last)}, ${count(profile.best_plays, "play")}</p>
    <${AsTable} head=${["", "Plays"]} rows=${months.filter((m) => m.plays).map((m) => [html`<${Link} to="/" period=${m.period}>${month(m.start)}<//>`, m.plays])} />
  </figure>`;
}

function Inside({ profile, period, what }) {
  if (period.kind === "all") return html`<p class="note">Choose a period to see it marked here.</p>`;
  const name = period.kind === "custom" ? span(period) : period.label;
  const { inside } = profile;
  return html`<p class="inside"><b>${name}:</b> ${inside ? `${count(inside.plays, "play")}, ${hours(inside.hours)}, number ${number(inside.rank)} of your ${what}s then` : "not played"}</p>`;
}

function EraShares({ sets }) {
  return sets.filter((set) => set.eras.length).map((set) => {
    const most = Math.max(...set.eras.map((era) => era.share)) || 1;
    return html`<div key=${set.label}><h2>${set.label}</h2><p class="note">Share of your listening in each era.</p>
      <ol class="shares">${set.eras.map((era) => html`<li key=${era.id}><${Link} to="/" period=${era.id}>${era.label}<//>
        <span class="track"><i style=${{ width: `${(era.share / most) * 100}%` }}></i></span><span>${era.share ? (era.share < 0.001 ? "< 0.1%" : era.share < 0.1 ? `${(era.share * 100).toFixed(1)}%` : percent(era.share)) : "–"}</span></li>`)}</ol></div>`;
  });
}

function Body({ page, choices, go, what, children }) {
  const { period, profile, milestones = [] } = page;
  const [total, setTotal] = useState(false);
  const hoursOfDay = profile.clock.map((plays, hour) => ({
    label: clock(hour), value: plays, shown: plays, tick: hour % 6 ? "" : clock(hour), tip: `${clock(hour)}–${clock((hour + 1) % 24)}: ${count(plays, "play")}`,
  }));
  return html`
    <section><h2>${total ? "Plays so far" : "Plays per month"}</h2>
      <div class="views" role="group" aria-label="Show">${[["Per month", false], ["Total so far", true]].map(([label, value]) => html`<button type="button" aria-pressed=${total === value} onClick=${() => setTotal(value)}>${label}</button>`)}</div>
      <div class="on-page"><${Picker} choices=${choices} period=${period} go=${go} /></div>
      <${Inside} profile=${profile} period=${period} what=${what} />
      <${Months} profile=${profile} period=${period} choices=${choices} go=${go} total=${total} milestones=${milestones} />
    </section>
    ${children}
    ${profile.era_sets.some((set) => set.eras.length) && html`<section class="two"><${EraShares} sets=${profile.era_sets} /></section>`}
    ${hoursOfDay.length > 0 && html`<section class="two"><${Columns} title="Through the day" items=${hoursOfDay} unit="Plays" least=${1} /></section>`}`;
}

/** When a song reached 10, 50, 100 ... plays; nothing below 10. */
const Milestones = ({ found }) => found.length > 0 && html`<section><h2>Milestones</h2>
  <ol class="milestones">${found.map(({ plays, date, days }) => html`<li key=${plays}><b>${number(plays)} plays</b>
    <${Link} to="/" period=${`${date}..${date}`}>${day(date)}<//>
    <span>${days ? `${long(days)} after the first play` : "within a day of the first play"}</span></li>`)}</ol></section>`;

export const SongPage = ({ page, choices, go }) => ({
  head: html`<${Head} what="Song" name=${page.song.name} by=${page.song.artist} picture=${page.song.cover} profile=${page.profile}
    spotify=${`https://open.spotify.com/track/${encodeURIComponent(trackId(page.song.uri))}`} more=${[["skipped before half of it", percent(page.skip_share)]]} />`,
  body: html`<${Body} page=${page} choices=${choices} go=${go} what="song"><${Milestones} found=${page.milestones} /><//>`,
});

export const ArtistPage = ({ page, choices, go }) => ({
  head: html`<${Head} what="Artist" name=${page.artist.name} picture=${page.artist.picture} round profile=${page.profile}
    spotify=${page.artist.picture && `https://open.spotify.com/artist/${encodeURIComponent(page.artist.picture.split("/").pop())}`} more=${[[page.song_count === 1 ? "song" : "songs", number(page.song_count)]]} />`,
  body: html`<${Body} page=${page} choices=${choices} go=${go} what="artist">
    <section><h2>Most played songs</h2><${SongWall} songs=${page.songs} />
      ${page.song_count > page.songs.length && html`<p class="more"><${Link} class="button" to="/songs" period="all" id=${page.artist.name}>All ${number(page.song_count)} songs<//></p>`}
    </section>
  <//>`,
});
