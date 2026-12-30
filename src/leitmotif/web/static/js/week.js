// The top of All time: this week in every year of your history. It changes from week to week.
import { count, dayMonth, duration, html, Link } from "./lib.js";
import { ArtistLink, Picture, SongLink } from "./songs.js";

export const ThisWeek = ({ week: { first, last, years } }) => html`<section><h2>This week in other years</h2>
  <p class="note">${dayMonth(first)} to ${dayMonth(last)}: the song you played most in that week of each year.</p>
  <ol class="week-years">${years.map(({ year, period, covered, song, minutes }) => html`<li key=${year}>
    <h3>${covered ? html`<${Link} to="/" period=${period}>${year}<//>` : year}</h3>
    ${song ? html`<${SongLink} uri=${song.uri}><${Picture} src=${song.cover} /><b>${song.name}</b><//>
      <p><${ArtistLink} name=${song.artist} /></p><p>${count(song.plays, "play")} in ${duration(minutes)} of music</p>`
      : html`<div class="nothing">${covered ? "No music that week" : "Not in your export yet"}</div>`}</li>`)}</ol>
</section>`;
