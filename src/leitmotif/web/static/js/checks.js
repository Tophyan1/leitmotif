// Comparing playlists with Spotify, and changing them there. This goes on, and is remembered, while you look at other pages.
import { ask, useEffect, useState } from "./lib.js";

let state = { doing: null, results: {}, problem: null }; // doing: what the buttons say meanwhile
const watching = new Set();
const change = (more) => { state = { ...state, ...more }; watching.forEach((show) => show(state)); };
const post = (what, query) => ask(`/api/${what}?${new URLSearchParams(query)}`, { method: "POST" });
const keepResult = (id, result) => change({ results: { ...state.results, [id]: result } });

/** One thing at a time: does nothing while something else is going on. `title` heads the message if it fails, unless the error has its own. */
async function run(doing, title, work) {
  if (state.doing) return;
  change({ doing, problem: null });
  let problem = null;
  try {
    await work();
  } catch (error) {
    problem = { title: error.title ?? title, text: error.message };
  }
  change({ doing: null, problem });
}

/** Checks these playlists one after the other. A problem stops it, as the next one would have the same. The last one's page goes to `then`, if given: a check can change its songs. */
const start = (ids, then) => run("Checking …", "The check stopped.", async () => {
  for (const [done, id] of ids.entries()) {
    if (ids.length > 1) change({ doing: `Checking ${done + 1} of ${ids.length}` });
    keepResult(id, await post("check", { id }));
  }
  if (then) then(await ask(`/api/playlist?${new URLSearchParams({ id: ids.at(-1) })}`));
});

/** Makes the playlist on Spotify what this check showed. */
const update = (id, check) => run("Updating …", "The update didn't work.", async () => {
  try {
    keepResult(id, { ...(await post("update", { id, checked: check.checked })), updated: true });
  } catch (error) {
    if (error.status === 409 || error.status === 502) keepResult(id, { ...check, outdated: true }); // 503: nothing changed
    throw error;
  }
});

/** Makes a new playlist on Spotify, and gives its ID to `then`. */
const make = (id, version, then) => run("Making …", "The playlist wasn't made.", async () => {
  let made;
  try {
    made = await post("make", { id, version });
  } catch (error) {
    if (error.status === 502) error.title = "Making the playlist stopped partway."; // it can be on Spotify
    throw error;
  }
  then(made.id);
});

/** Gives a playlist new random songs, here and not on Spotify, and gives its page to `then`. */
const deal = (id, version, then) => run("Dealing …", "No new songs were dealt.", async () => then(await post("deal", { id, version })));

/** Asks Spotify which songs of a playlist that isn't made yet it can play, and gives its page with those to `then`. */
const findPlayable = (id, then) => run("Asking Spotify …", "The songs weren't checked.", async () => then(await post("playable", { id })));

/** `of(playlist)`: its last check; `problem`: why the last work stopped; `doing`: what is going on. */
export function useChecks() {
  const [{ doing, results, problem }, show] = useState(state);
  useEffect(() => {
    watching.add(show);
    show(state);
    return () => watching.delete(show);
  }, []);
  // The page can be newer than the result here, and either can know that the check is outdated
  const of = ({ id, check }) => {
    const result = results[id];
    if (!result || (check && result.checked < check.checked)) return check;
    return check?.checked === result.checked ? { ...result, outdated: result.outdated || check.outdated } : result;
  };
  return { of, start, update, make, deal, findPlayable, problem, doing };
}
