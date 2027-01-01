// A game: three covers of songs you played in one month, and four years to choose from.
import { useTone } from "./colour.js";
import { html, keep, kept, Link, longMonth, useEffect, useRef, useState } from "./lib.js";
import { PlainHead } from "./shared.js";
import { byText, Picture } from "./songs.js";

const ROUNDS = 10, CHOICES = 4;
function shuffled(list) {
  const found = [...list];
  for (let i = found.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [found[i], found[j]] = [found[j], found[i]]; }
  return found;
}

/** Rounds from different years where possible, and no song twice. Each has its question's place, and years to choose from. */
function newGame({ questions, years }) {
  const seen = new Set(), used = {}, rounds = [];
  const waiting = shuffled(questions.map((_, i) => i));
  while (rounds.length < ROUNDS && waiting.length) {
    const least = Math.min(...waiting.map((i) => used[questions[i].year] ?? 0));
    const [next] = waiting.splice(waiting.findIndex((i) => (used[questions[i].year] ?? 0) === least), 1), { year, songs } = questions[next];
    if (songs.some((song) => seen.has(song.uri))) continue;
    songs.forEach((song) => seen.add(song.uri));
    used[year] = (used[year] ?? 0) + 1;
    rounds.push({ question: next, years: [year, ...shuffled(years.filter((other) => other !== year)).slice(0, CHOICES - 1)].sort() });
  }
  return { rounds: shuffled(rounds), answers: [], shown: 0 };
}

function Game({ page }) {
  const [game, setGame] = useState(() => { const old = kept()?.game;
    return old?.rounds.every((one) => page.questions[one.question]?.year && one.years.includes(page.questions[one.question].year)) ? old
    : newGame(page); }); // a new export has other questions
  const next = useRef(null), title = useRef(null);
  const { rounds, answers, shown } = game;
  const change = (now) => { setGame(now); keep({ game: now }); }; // so that it's still there when you come back
  const right = answers.filter((answer, i) => answer === page.questions[rounds[i].question].year).length;
  const round = rounds[shown], question = round && page.questions[round.question], answer = answers[shown];
  useTone(...(question?.songs ?? []).map((song) => song.cover));
  useEffect(() => { if (answer) next.current.focus(); }, [answer]);
  const go = (now) => { change(now); title.current.focus(); };
  if (!round) return html`<section class="guess"><h2 tabindex="-1" ref=${title}>${right} of ${rounds.length} right</h2>
    <p>${right / rounds.length >= 0.8 ? "You know your own history well." : right / rounds.length >= 0.5 ? "You remember more than half of it." : "Some of it was a while ago."}</p>
    <ol class="guessed">${rounds.map(({ question: i }, n) => { const { year, period, songs } = page.questions[i];
      return html`<li key=${period}><span class="trio">${songs.map((song) => html`<${Picture} src=${song.cover} />`)}</span>
      <${Link} to="/" period=${period}>${longMonth(`${period}-01`)}<//><span>${answers[n] === year ? "✓ Right" : `✗ You said ${answers[n]}`}</span></li>`; })}</ol>
    <p class="actions"><button type="button" class="button" onClick=${() => go(newGame(page))}>Play again</button></p></section>`;
  return html`<section class="guess">
    <p class="note">Round ${shown + 1} of ${rounds.length}, ${right} right so far</p>
    <h2 tabindex="-1" ref=${title}>In which year did you play these most?</h2>
    <ol class="trio large">${question.songs.map((song) => html`<li key=${song.uri}><${Picture} big src=${song.cover} /><b>${song.name}</b><span>${byText(song)}</span></li>`)}</ol>
    <div class="answers" role="group" aria-label="Years">${round.years.map((year) => { const mark = answer && (year === question.year ? "right" : year === answer ? "wrong" : ""); return html`
      <button type="button" key=${year} class=${mark || null} disabled=${Boolean(answer)}
        onClick=${() => change({ ...game, answers: [...answers, year] })}>${mark === "right" ? "✓ " : mark === "wrong" ? "✗ " : ""}${year}</button>`; })}</div>
    <p class="told" role="status">${answer && html`<b>${answer === question.year ? "Right!"
      : `No, it was ${question.year}.`}</b> You played all three a lot in <${Link} to="/"
      period=${question.period}>${longMonth(`${question.period}-01`)}<//>.`}</p>
    ${answer && html`<p class="actions"><button type="button" class="button" ref=${next}
      onClick=${() => go({ ...game, shown: shown + 1 })}>${shown + 1 === rounds.length ? "See your score" : "Next"}</button></p>`}
  </section>`;
}

export const GuessPage = ({ page }) => ({
  head: html`<${PlainHead} title="Guess the year"><p class="lead">How well do you know your own history?</p><//>`,
  body: page.years.length > 1 && page.questions.length ? html`<${Game} page=${page} />`
    : html`<p class="message">Your history is too short for this game. It needs songs that you played a lot in one year and hardly in another.</p>`,
});
