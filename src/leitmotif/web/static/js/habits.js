// When, on what and how you listen: the chosen period in figures, beside the whole history.
import { AsTable, Hours, minutes, minuteSteps, Plot, Week } from "./charts.js";
import { useTone } from "./colour.js";
import { count, day, duration, html, Link, number, useState } from "./lib.js";
import { Picker } from "./periods.js";
import { PlainHead } from "./shared.js";
import { ArtistLink, Picture } from "./songs.js";
import { chosenIn, COLOURS, exact, Lines, Shares, Topic } from "./trends.js";

/** One line for all plays, or one with and one without shuffle. */
function Skips({ page, go }) {
  const [split, setSplit] = useState(false);
  const { skips } = page;
  const skipped = (i) => (skips.now ? exact(skips.now[i]) : "–");
  const figures = split
    ? [{ name: "of all plays", value: skipped(0) }, { name: "Shuffle on", colour: COLOURS[0], value: skipped(1) }, { name: "Shuffle off", colour: COLOURS[1], value: skipped(2) }]
    : [{ name: "of all plays", value: skipped(0) }];
  return html`<${Topic} title="Skips" note=${`Skipped before half of the song. A line has a gap where a quarter has fewer than 50 plays${split ? " of that kind" : ""}.`} figures=${figures}
      more=${html`<label class="check"><input type="checkbox" checked=${split} onChange=${() => setSplit(!split)} /> Compare shuffle on and off</label>`}>
    <${Lines} page=${page} trend=${skips} shown=${split ? [1, 2] : [0]} go=${go} /><//>`;
}

/** A line per year, from a typical session to one that only one in ten is longer than. */
function SessionLengths({ page, go }) {
  const { years } = page.sessions;
  const lines = minuteSteps(Math.max(...years.map((year) => year.long))), most = lines.at(-1);
  const items = years.map((year) => ({ ...year, start: `${year.year}-01-01`, last: `${year.year}-12-31` }));
  const tip = (year) => `${year.year}: ${count(year.sessions, "session")}, typically ${duration(year.typical)}, one in ten over ${duration(year.long)}`;
  return html`<${Plot} lines=${lines} label=${minutes} items=${items} chosen=${chosenIn(page)}
    below=${html`<div class="ticks" aria-hidden="true">${years.map((year) => html`<span>${year.year}</span>`)}</div>`}>
      <div class="columns spreads" aria-hidden="true">${years.map((year) => html`
      <button type="button" tabindex="-1" key=${year.year} class="column" data-tip=${tip(year)} onClick=${() => go(String(year.year))}>
        <i class="reach" style=${{ bottom: `${(year.typical / most) * 100}%`,
          height: `${((year.long - year.typical) / most) * 100}%` }}></i>
          <i class="typical" style=${{ bottom: `${(year.typical / most) * 100}%` }}></i></button>`)}</div><//>
    <${AsTable} head=${["", "Sessions", "Typical", "One in ten over"]} rows=${years.map((year) => [year.year, number(year.sessions), duration(year.typical), duration(year.long)])} />`;
}

const Longest = ({ sessions }) => html`<ol class="list longest">${sessions.map((session, i) => html`<li key=${session.start + i}>
  <span class="rank">${i + 1}</span><span class="round"><${Picture} src=${session.picture} /></span>
  <span class="what"><${Link} to="/" period=${session.period}><b>${duration(session.minutes)}</b>, ${day(session.start)}<//><span>Mostly <${ArtistLink} name=${session.artist} /></span></span>
  <span>${count(session.plays, "play")}</span></li>`)}</ol>`;

export function HabitsPage({ page, choices, go }) {
  const { period, week, years, devices, starts, skips, sessions } = page;
  useTone(page.cover);
  return {
    head: html`<${PlainHead} title="Habits" beside=${html`<${Picker} choices=${choices} period=${period} go=${go} />`}>
      <p class="lead">${skips.now ? "When, on what and how you listen. The figures are about the chosen period, the charts beside them about your whole history." : "No music in this period."}</p>
    <//>`,
    body: html`
      ${week && html`<section><${Week} large title="Through the week" week=${week} /></section>`}
      ${years.length > 0 && html`<section><${Hours} title="Hours of the day, year by year"
        note="The stronger the colour, the more of that year's plays. In local time." rows=${years.map(({ year, plays }) => ({
        name: year, short: html`<${Link} to="/habits" period=${String(year)}
          aria-current=${period.id === String(year) ? "true" : null}>${year}<//>`, plays, most: Math.max(...plays) }))} /></section>`}
      <${Shares} title="Devices" page=${page} trend=${devices} go=${go} />
      <${Shares} title="How songs start" page=${page} trend=${starts} go=${go} />
      <${Skips} page=${page} go=${go} />
      <${Topic} title="Listening sessions" note="Music without a break of more than half an hour, counted without the pauses. Dot: a typical session. Top of the line: 1 in 10 is longer."
        figures=${[{ name: sessions.count === 1 ? "session" : "sessions", value: number(sessions.count) },
          { name: "Typical length", colour: "typical", value: sessions.count ? duration(sessions.typical) : "–" },
          { name: "1 in 10 is over", colour: "reach", value: sessions.count ? duration(sessions.long) : "–" }]}>
        ${sessions.years.length > 0 && html`<${SessionLengths} page=${page} go=${go} />`}<//>
      ${sessions.longest.length > 0 && html`<section><h2>Longest sessions</h2><${Longest} sessions=${sessions.longest} /></section>`}`,
  };
}
