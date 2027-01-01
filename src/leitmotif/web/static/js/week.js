// The top of All time: this week in the other years of your history. It changes from week to week.
import { count, dayMonth, duration, html, Link } from "./lib.js";
import { By, Picture, SongLink } from "./songs.js";

export const ThisWeek = ({ week: { first, last, years } }) => html`<section><h2>This week in other years</h2>
  <p class="note">${dayMonth(first)} to ${dayMonth(last)}: the song you played most in that week of each year.</p>
  <ol class="week-years">${years.map(({ label, period, song, minutes }) => html`<li key=${label}>
    <h3><${Link} to="/" period=${period}>${label}<//></h3>
    ${song ? html`<${SongLink} uri=${song.uri}><${Picture} src=${song.cover} /><b>${song.name}</b><//>
      <p><${By} song=${song} /></p><p>${count(song.plays, "play")} in ${duration(minutes)} of music</p>`
      : html`<div class="nothing">No music that week</div>`}</li>`)}</ol>
</section>`;
