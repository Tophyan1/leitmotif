// The chosen period beside another one: figures, and what you played more in each.
import { useTone } from "./colour.js";
import { day, duration, html, number, percent } from "./lib.js";
import { Picker, span } from "./periods.js";
import { PlainHead } from "./shared.js";
import { ArtistLink, By, Picture, SongLink } from "./songs.js";

const amount = (n) => (n < 10 ? String(Math.round(n * 10) / 10) : number(n));
const WRITTEN = { hours: amount, number: (n, whole) => (whole ? number(n) : amount(n)), minutes: (n) => duration(Math.round(n)), share: percent };

function change({ unit, change: by }) {
  if (by === null) return "";
  const rounded = Math.round(by * 100), sign = rounded > 0 ? "+" : rounded < 0 ? "−" : "±";
  return unit === "share" ? `${sign}${Math.abs(rounded)} ${Math.abs(rounded) === 1 ? "point" : "points"}` : `${sign}${number(Math.abs(rounded))}%`;
}

function Figures({ page }) {
  const { sides, figures, per_month } = page;
  const written = (figure, value) => (value === null ? "–" : WRITTEN[figure.unit](value, !per_month || figure.total));
  return html`<table class="versions">
    <colgroup><col /><col /><col /><col /></colgroup>
    <thead><tr><td></td>${sides.map((side) => html`<th scope="col">${side.label}<small>${span(side)}</small></th>`)}<th scope="col">Change</th></tr></thead>
    <tbody>${figures.map((figure) => html`<tr key=${figure.name}><th scope="row">${figure.name}${figure.total && html` <small>(in the whole period)</small>`}</th>
      <td>${written(figure, figure.one)}</td><td>${written(figure, figure.other)}</td><td>${change(figure)}</td></tr>`)}</tbody>
  </table>`;
}

/** What there was more of in one period: the amount there, and in the other. The gap between the dots is the change. */
function More({ title, items, unit, here, there, most }) {
  const at = (n) => `${(n / most) * 100}%`;
  return html`<div><h3>${title}</h3>${!items.length && html`<p class="note">Nothing.</p>`}<ol class="list">${items.map((item) => html`<li key=${item.uri ?? item.name}>
    <span class=${item.uri ? "thumb" : "thumb round"}><${Picture} src=${item.picture} /></span>
    <span class="what">${item.uri ? html`<${SongLink} uri=${item.uri}><b>${item.name}</b><//><span><${By} song=${item} /></span>`
      : html`<${ArtistLink} name=${item.name}><b>${item.name}</b><//>`}</span>
    <span class="gap" aria-hidden="true"><i style=${{ left: at(Math.min(item.one, item.other)), width: at(Math.abs(item.one - item.other)) }}></i>
      <u class="then" style=${{ left: at(item.other) }}></u><u style=${{ left: at(item.one) }}></u></span>
    <span class="amounts"><b>${amount(item[here])}</b> vs ${amount(item[there])} ${unit}</span></li>`)}</ol></div>`;
}

function lead({ period, other, sides, figures, per_month }) {
  if (!other) return "Choose a period to compare with.";
  if (!sides) return `There is no music in ${period.label} or in ${other.label}.`;
  const by = Math.round(figures[0].change * 100);
  return `${by === 0 ? "As much" : `${number(Math.abs(by))}% ${by > 0 ? "more" : "less"}`} music${per_month ? " a day" : ""} in ${sides[0].label} ${by === 0 ? "as" : "than"} in ${sides[1].label}.`;
}

export function ComparePage({ page, choices, go }) {
  const { period, other, sides, artists, songs, per_month } = page;
  useTone(page.cover);
  const titles = sides && sides.map((side) => `More in ${side.label}`);
  const pair = (movers, unit) => {
    const most = Math.max(...[...movers.more, ...movers.less].flatMap((item) => [item.one, item.other])) || 1; // one scale for both lists
    return html`<p class="gap-key"><u></u> ${sides[0].label} <u class="then"></u> ${sides[1].label}</p><div class="two">
      <${More} title=${titles[0]} items=${movers.more} unit=${unit} here="one" there="other" most=${most} />
      <${More} title=${titles[1]} items=${movers.less} unit=${unit} here="other" there="one" most=${most} /></div>`;
  };
  return {
    head: html`<${PlainHead} title="Compare" beside=${html`<${Picker} choices=${choices} period=${period} go=${go} />`}>
      <div class="versus">${period.label} with<${Picker} name="Compare with" choices=${choices} period=${other} go=${(id) => go(period.id, "/compare", id)} /></div>
      <p class="lead">${lead(page)}</p>
    <//>`,
    body: sides ? html`
      <section><h2>In figures</h2>
        ${per_month && html`<p class="note">These periods differ in length, so hours, plays, days and discoveries are the average per 30 days.</p>`}
        ${!per_month && sides[0].last !== period.last && html`<p class="note">Up to ${day(sides[0].last)} and ${day(sides[1].last)}, so that both have as many days.</p>`}
        <${Figures} page=${page} /></section>
      <section><h2>Artists</h2><p class="note">${per_month ? "Hours per 30 days." : "In hours."}</p>${pair(artists, "h")}</section>
      <section><h2>Songs</h2><p class="note">${per_month ? "Plays per 30 days." : "In plays."}</p>${pair(songs, "plays")}</section>`
        : html`<p class="message">Choose two periods with music above.</p>`,
  };
}
