import { html } from "./lib.js";

/** A column per item: `{ label, value, tip, tick, select }`. `select`, if there, makes it a button. */
export function Columns({ title, items, unit }) {
  const most = Math.max(...items.map((item) => item.value), 0) || 1;
  const column = (item) => {
    const bar = html`<span class="bar" style=${{ height: `${(item.value / most) * 100}%` }}></span>`;
    return item.select
      ? html`<button type="button" class="column" data-tip=${item.tip} aria-label=${item.tip} onClick=${item.select}>${bar}</button>`
      : html`<span class="column" data-tip=${item.tip}>${bar}</span>`;
  };
  return html`<figure class="chart">
    <figcaption><h2>${title}</h2></figcaption>
    <div class="columns">${items.map(column)}</div>
    <div class="ticks" aria-hidden="true">${items.map((item) => html`<span>${item.tick}</span>`)}</div>
    <${AsTable} head=${["", unit]} rows=${items.map((item) => [item.label, item.shown])} />
  </figure>`;
}

const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
export const clock = (hour) => `${String(hour).padStart(2, "0")}:00`;

/** Plays per hour of the day in rows, darker for more: `{ name, short, plays, most }`, where `most` is as dark as it gets. */
export function Hours({ title, note, rows, large }) {
  const tip = (row, n, hour) => `${row.name} ${clock(hour)}–${clock((hour + 1) % 24)}: ${n} ${n === 1 ? "play" : "plays"}`;
  return html`<figure class=${large ? "chart large" : "chart"}>
    <figcaption><h2>${title}</h2>${note && html`<p class="note">${note}</p>`}</figcaption>
    <div class="week">
      ${rows.map((row) => [
        html`<span class="weekday">${row.short}</span>`,
        ...row.plays.map((n, hour) => html`<span class="hour" aria-hidden="true" style=${{ "--share": `${(n / (row.most || 1)) * 100}%` }} data-tip=${tip(row, n, hour)}></span>`),
      ])}
      <span></span>
      ${rows[0].plays.map((_, hour) => html`<span class="tick" aria-hidden="true">${hour % 6 ? "" : clock(hour)}</span>`)}
    </div>
    <${AsTable} head=${["", ...rows[0].plays.map((_, hour) => clock(hour))]} rows=${rows.map((row) => [row.name, ...row.plays])} />
  </figure>`;
}

/** Plays per weekday and hour. */
export function Week({ title, week, large }) {
  const most = Math.max(...week.flat());
  return html`<${Hours} title=${title} large=${large} rows=${week.map((plays, d) => ({ name: WEEKDAYS[d], short: WEEKDAYS[d].slice(0, 3), plays, most }))} />`;
}

export function AsTable({ head, rows }) {
  return html`<details class="as-table">
    <summary>Show as a table</summary>
    <div class="scroll"><table>
      <thead><tr>${head.map((cell) => html`<th scope="col">${cell}</th>`)}</tr></thead>
      <tbody>${rows.map(([name, ...cells]) => html`<tr><th scope="row">${name}</th>${cells.map((cell) => html`<td>${cell}</td>`)}</tr>`)}</tbody>
    </table></div>
  </details>`;
}
