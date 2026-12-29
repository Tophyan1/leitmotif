import { Columns, Week } from "./charts.js";
import { setTone, toneOf } from "./colour.js";
import { count, day, duration, hours, html, month, number, shortMonth, useEffect, useState } from "./lib.js";
import { Picker, span } from "./periods.js";

const PLAIN = "hsl(200 12% 22%)";
const spotify = (uri) => `https://open.spotify.com/track/${encodeURIComponent(uri.split(":").pop())}`;

/** A cover or picture; an empty square if there is none, or it can't be downloaded. */
function Picture({ src, big, onLoad }) {
  const [failed, setFailed] = useState(null);
  return src && src !== failed
    ? html`<img class="picture" src=${src} alt="" loading=${big ? "eager" : "lazy"} onLoad=${onLoad} onError=${() => setFailed(src)} />`
    : html`<span class="picture"></span>`;
}

function lead({ numbers, comparison, songs, period }) {
  const change = comparison && Math.round(comparison.change * 100);
  // "in 2024", but "on the same days of 2025"
  const before = comparison && `${comparison.label.startsWith("the same days") ? "on" : "in"} ${comparison.label}`;
  const than = !comparison ? "" : change === 0 ? `, as much as ${before}`
    : `, ${Math.abs(change)}% ${change > 0 ? "more" : "less"} ${comparison.per_day ? `a day than in the era before, ${comparison.label}` : `than ${before}`}`;
  const top = songs[0];
  return `${count(numbers.hours, "hour")} of music${than}. The song you played most${period.kind === "all" ? "" : " then"}: ${top.name} by ${top.artist}, ${top.plays === 1 ? "once" : count(top.plays, "time")}.`;
}

export function Head({ page, choices, go }) {
  const { period, numbers, songs } = page;
  const cover = songs[0]?.cover;
  useEffect(() => { if (!cover) setTone(PLAIN); }, [cover]);
  const facts = numbers && [
    ["plays", number(numbers.plays)],
    ["songs", number(numbers.songs)],
    ["artists", number(numbers.artists)],
    [`days with music, ${duration(numbers.minutes_per_day)} on average`, number(numbers.days)],
    [`longest streak, from ${day(numbers.streak_start)}`, count(numbers.streak_days, "day")],
    [`on the busiest day, ${day(numbers.busiest_day)}`, duration(numbers.busiest_minutes)],
  ];
  return html`<div class="head">
    <div>
      <${Picker} choices=${choices} period=${period} go=${go} />
      <h1 class=${period.label.length > 9 ? "long" : ""}>${period.label}</h1>
      <p class="span">${period.kind === "era" || period.kind === "all" ? span(period) : ""}</p>
      ${period.description && html`<p class="lead">${period.description}</p>`}
      ${numbers ? html`<p class="lead">${lead(page)}</p>` : html`<p class="lead">No music in this period.</p>`}
      ${facts && html`<dl class="facts">${facts.map(([name, value]) => html`<div><dt>${name}</dt><dd>${value}</dd></div>`)}</dl>`}
    </div>
    ${cover && html`<div class="art"><${Picture} big src=${cover} onLoad=${(event) => setTone(toneOf(event.target))} /></div>`}
  </div>`;
}

const UNITS = {
  day: { title: "Day by day", label: day, tick: (bar, i, all) => (all.length <= 14 || i % 7 === 0 ? day(bar.start).replace(/ \d+$/, "") : "") },
  month: { title: "Month by month", label: month, tick: (bar, i, all) => (all.length <= 14 ? shortMonth(bar.start) : bar.start.slice(5, 7) === "01" ? bar.start.slice(0, 4) : "") },
  year: { title: "Year by year", label: (iso) => iso.slice(0, 4), tick: (bar) => bar.start.slice(0, 4) },
};

export function Overview({ page, go }) {
  const { songs, artists, bars, week, unit } = page;
  if (!page.numbers) return html`<p class="message">Choose another period above.</p>`;
  const { title, label, tick } = UNITS[unit];
  const items = bars.map((bar, i) => ({
    label: label(bar.start), value: bar.hours, shown: bar.hours.toFixed(1), tick: tick(bar, i, bars),
    tip: `${label(bar.start)}: ${hours(bar.hours)}, ${count(bar.plays, "play")}`,
    select: bar.period && bar.period !== page.period.id && bars.length > 1 ? () => go(bar.period) : null,
  }));
  return html`
    <section><h2>Most played songs</h2>
      <ol class="wall">${songs.map((song) => html`<li key=${song.uri}>
        <a href=${spotify(song.uri)} target="_blank" rel="noopener noreferrer" title="Open in Spotify">
          <${Picture} src=${song.cover} /><b>${song.name}</b></a>
        <span>${song.artist}</span><span>${count(song.plays, "play")}</span></li>`)}</ol>
    </section>
    <section><h2>Most time with</h2>
      <ol class="faces">${artists.map((artist) => html`<li key=${artist.name}><${Picture} src=${artist.picture} /><b>${artist.name}</b><span>${hours(artist.hours)}</span></li>`)}</ol>
    </section>
    <section class="two">
      <${Columns} title=${title} items=${items} unit="Hours" />
      ${week && html`<${Week} title="Through the week" week=${week} />`}
    </section>`;
}
