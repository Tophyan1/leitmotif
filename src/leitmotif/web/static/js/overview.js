import { EveryDay } from "./calendar.js";
import { useTone } from "./colour.js";
import { DayHead, DayOverview, isDay } from "./day.js";
import { EraHead, EraOverview } from "./eras.js";
import { count, html } from "./lib.js";
import { Picker, span } from "./periods.js";
import { Places } from "./places.js";
import { compared, Defining, Facts, facts, FirstPlayed, Listening } from "./shared.js";
import { Artists, byText, Picture, SongWall } from "./songs.js";
import { Soundtrack } from "./soundtrack.js";
import { ThisWeek } from "./week.js";
import { ThroughTheYear } from "./year.js";

function lead({ numbers, comparison, songs, period }) {
  const top = songs[0];
  return html`${count(numbers.hours, "hour")} of music${compared(comparison)}. The song you played most${period.kind === "all" ? ""
    : " then"}: ${top.name} by ${byText(top)}, ${top.plays === 1 ? "once" : count(top.plays, "time")}.`;
}

/** An era and a day have their own top and page; any other period has these. */
export const Head = (props) => (isDay(props.page.period) ? html`<${DayHead} ...${props} />` : props.page.era ? html`<${EraHead} ...${props} />` : html`<${PeriodHead} ...${props} />`);
export const Overview = (props) => (isDay(props.page.period) ? html`<${DayOverview} ...${props} />` : props.page.era ? html`<${EraOverview} ...${props} />` : html`<${PeriodOverview} ...${props} />`);

function PeriodHead({ page, choices, go }) {
  const { period, numbers, songs } = page;
  const cover = songs[0]?.cover;
  useTone(cover);
  return html`<div class="head">
    <div>
      <${Picker} choices=${choices} period=${period} go=${go} />
      <h1 class=${period.label.length > 9 ? "long" : ""}>${period.label}</h1>
      <p class="span">${period.kind === "era" || period.kind === "all" ? span(period) : ""}</p>
      ${period.description && html`<p class="lead">${period.description}</p>`}
      ${numbers ? html`<p class="lead">${lead(page)}</p>` : html`<p class="lead">No music in this period.</p>`}
      ${numbers && html`<${Facts} items=${facts(numbers)} />`}
    </div>
    ${cover && html`<div class="art"><${Picture} big src=${cover} /></div>`}
  </div>`;
}

function PeriodOverview({ page, choices, go }) {
  const { period } = page;
  if (!page.numbers) return html`<p class="message">Choose another period above.</p>`;
  return html`
    ${page.year && html`<${ThroughTheYear} page=${page} choices=${choices} go=${go} />`}
    ${page.this_week && html`<${ThisWeek} week=${page.this_week} />`}
    ${page.months.length > 1 && html`<${Soundtrack} months=${page.months} />`}
    <section><h2>Most played songs</h2><${SongWall} songs=${page.songs} /></section>
    <${FirstPlayed} page=${page} />
    ${page.year && html`<${Defining} songs=${page.year.defining} />`}
    <section><h2>Most time with</h2><${Artists} artists=${page.artists} /></section>
    <${Listening} page=${page} go=${go} withoutMonths=${Boolean(page.year)} />
    ${page.calendar && html`<${EveryDay} calendar=${page.calendar} />`}
    ${page.week && (page.year || page.calendar) && html`<${Places} key=${`places ${period.id}`} year=${page.year ? period.id : null} />`}`;
}
