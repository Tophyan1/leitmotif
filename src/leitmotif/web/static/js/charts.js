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
const clock = (hour) => `${String(hour).padStart(2, "0")}:00`;

/** Plays per weekday and hour, darker for more. */
export function Week({ title, week }) {
  const most = Math.max(...week.flat(), 1);
  const plays = (n) => `${n} ${n === 1 ? "play" : "plays"}`;
  return html`<figure class="chart">
    <figcaption><h2>${title}</h2></figcaption>
    <div class="week" aria-hidden="true">
      ${week.map((row, d) => [
        html`<span class="weekday">${WEEKDAYS[d].slice(0, 3)}</span>`,
        ...row.map((n, hour) => html`<span class="hour" style=${{ "--share": `${(n / most) * 100}%` }} data-tip=${`${WEEKDAYS[d]} ${clock(hour)}–${clock((hour + 1) % 24)}: ${plays(n)}`}></span>`),
      ])}
      <span></span>
      ${week[0].map((_, hour) => html`<span class="tick">${hour % 6 ? "" : clock(hour)}</span>`)}
    </div>
    <${AsTable} head=${["", ...week[0].map((_, hour) => clock(hour))]} rows=${week.map((row, d) => [WEEKDAYS[d], ...row])} />
  </figure>`;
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
