// Choosing a period: the strip with your whole history, and the menu next to the title.
import { day, hours, html, month, useRef, useState } from "./lib.js";

export const DAY = 86400000;
export const time = (iso) => Date.parse(`${iso}T00:00:00Z`);
export const monthEnd = (iso) => Date.UTC(Number(iso.slice(0, 4)), Number(iso.slice(5, 7)), 1);
const lastDay = (iso) => new Date(monthEnd(iso) - DAY).toISOString().slice(0, 10);

/** A function that gives a time's place, in %, on a row of these months that are all equally wide. */
export const placeAmong = (months) => (ms) => {
  const i = months.findIndex((m) => ms < monthEnd(m.start));
  if (i < 0) return 100;
  const start = time(months[i].start);
  return ((i + Math.max(0, (ms - start) / (monthEnd(months[i].start) - start))) / months.length) * 100;
};

/** Whether the period from one ISO day to another overlaps with the chosen one. */
export const overlaps = (period, first, last) => time(first) <= time(period.last) && time(last) >= time(period.first);

/** Every month as a bar, with the years and eras below, and a button for the whole history. Drag over months to choose them. */
export function Strip({ choices, period, go }) {
  const { months, era_sets } = choices;
  const bars = useRef(null);
  const [drag, setDrag] = useState(null);
  const most = Math.max(...months.map((m) => m.hours), 0.1);
  const from = time(period.first), to = time(period.last) + DAY;
  const chosen = (m, i) => (drag ? i >= Math.min(...drag) && i <= Math.max(...drag) : time(m.start) < to && monthEnd(m.start) > from);

  const at = (event) => {
    const box = bars.current.getBoundingClientRect();
    return Math.max(0, Math.min(months.length - 1, Math.floor(((event.clientX - box.left) / box.width) * months.length)));
  };
  const down = (event) => {
    if (event.button) return;
    bars.current.setPointerCapture(event.pointerId);
    setDrag([at(event), at(event)]);
  };
  const up = () => {
    if (!drag) return;
    const [a, b] = [Math.min(...drag), Math.max(...drag)];
    setDrag(null);
    go(a === b ? months[a].period : `${months[a].start}..${lastDay(months[b].start)}`);
  };

  const place = placeAmong(months);
  const years = [...new Set(months.map((m) => m.start.slice(0, 4)))].map((year) => [year, months.filter((m) => m.start.startsWith(year))]);

  return html`<section class="strip" aria-label="Choose a period">
    <div class="months" ref=${bars} onPointerDown=${down} onPointerMove=${(e) => drag && setDrag([drag[0], at(e)])} onPointerUp=${up} onPointerCancel=${() => setDrag(null)}>
      ${months.map((m, i) => html`<span class=${chosen(m, i) ? "chosen" : ""} data-tip=${`${month(m.start)}: ${hours(m.hours)}`}><i style=${{ height: `${(m.hours / most) * 100}%` }}></i></span>`)}
    </div>
    <button type="button" class="all-time" aria-pressed=${period.id === "all"} onClick=${() => go("all")}>All time</button>
    <div class="years">
      ${years.map(([year, its]) => html`<button type="button" style=${{ flexGrow: its.length }} aria-pressed=${period.id === year} onClick=${() => go(year)}>${year}</button>`)}
    </div>
    ${era_sets.map((set) => html`<div class="eras" role="group" aria-label=${set.label}>
      ${set.between.map((gap) => {
        const left = place(time(gap.first)), name = `Between eras: ${day(gap.first)} – ${day(gap.last)}`;
        return html`<button type="button" class="between" style=${{ left: `${left}%`, width: `calc(${place(time(gap.last) + DAY) - left}% - 2px)` }} aria-pressed=${period.id === gap.id}
          aria-label=${name} data-tip=${name} onClick=${() => go(gap.id)}></button>`;
      })}
      ${set.eras.map((era, i) => {
        const left = place(time(era.first)), width = place(time(era.last) + DAY) - left;
        return width <= 0 ? null : html`<button type="button" style=${{ left: `${left}%`, width: `calc(${width}% - 2px)` }} aria-pressed=${period.id === era.id}
          aria-label=${`${set.label}: ${era.label}`} data-tip=${`${era.label}, ${month(era.first)} – ${month(era.last)}`}
            onClick=${() => go(era.id)}><i class=${i < 9 ? null : "tens"}>${i + 1}</i><span> ${era.label}</span></button>`;
      })}
    </div>`)}
  </section>`;
}

/** Previous and next, a menu with everything, and any dates. A second one on a page has a `name` of its own, and may have
 * nothing chosen yet. */
export function Picker({ choices, period: chosen, go, name }) {
  const period = chosen ?? { id: "", label: "Choose a period", first: choices.first, last: choices.last };
  const [open, setOpen] = useState(false);
  const years = [...new Set(choices.months.map((m) => m.start.slice(0, 4)))].reverse();
  const listed = ["all", ...years, ...choices.era_sets.flatMap((set) => set.eras.map((era) => era.id))].includes(period.id);
  const submit = (event) => {
    event.preventDefault();
    const { first, last } = Object.fromEntries(new FormData(event.target));
    setOpen(false);
    go(first <= last ? `${first}..${last}` : `${last}..${first}`);
  };
  const step = (to, sign, label) => html`<button type="button" class="step" disabled=${!to} aria-label=${label} onClick=${() => go(to)}>${sign}</button>`;
  return html`<div class="picker">
    ${!name && step(period.previous, "‹", "Previous period")}
    <select aria-label=${name ?? "Period"} value=${period.id} onChange=${(event) => go(event.target.value)}>
      ${!listed && html`<option value=${period.id} selected disabled=${!period.id}>${period.label}</option>`}
      <option value="all" selected=${period.id === "all"}>All time</option>
      <optgroup label="Years">${years.map((year) => html`<option value=${year} selected=${period.id === year}>${year}</option>`)}</optgroup>
      ${choices.era_sets.map((set) => html`<optgroup label=${set.label}>${set.eras.map((era) => html`<option value=${era.id} selected=${period.id === era.id}>${era.label}</option>`)}</optgroup>`)}
    </select>
    ${!name && step(period.next, "›", "Next period")}
    <button type="button" aria-expanded=${open} onClick=${() => setOpen(!open)}>Other dates</button>
    ${open && html`<form key=${period.id} onSubmit=${submit}>
      <label>From <input type="date" name="first" required value=${period.first > choices.first ? period.first : choices.first} min=${choices.first} max=${choices.last} /></label>
      <label>to <input type="date" name="last" required value=${period.last < choices.last ? period.last : choices.last} min=${choices.first} max=${choices.last} /></label>
      <button type="submit">Show</button>
    </form>`}
  </div>`;
}

export const span = (period) => (period.first === period.last ? day(period.first) : `${day(period.first)} – ${day(period.last)}`);
