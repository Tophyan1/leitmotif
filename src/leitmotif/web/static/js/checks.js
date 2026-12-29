// Comparing playlists with Spotify. This goes on, and is remembered, while you look at other pages.
import { ask, useEffect, useState } from "./lib.js";

let state = { running: null, results: {}, problem: null }; // running: { ids, done }
const watching = new Set();
const change = (more) => { state = { ...state, ...more }; watching.forEach((show) => show(state)); };

/** Checks these playlists one after the other. A problem stops it, as the next one would have the same. */
async function start(ids) {
  if (state.running || !ids.length) return;
  change({ running: { ids, done: 0 }, problem: null });
  let problem = null;
  for (const [done, id] of ids.entries()) {
    change({ running: { ids, done } });
    try {
      const result = await ask(`/api/check?id=${encodeURIComponent(id)}`, { method: "POST" });
      change({ results: { ...state.results, [id]: result } });
    } catch (error) {
      problem = error.message;
      break;
    }
  }
  change({ running: null, problem });
}

/** `of(playlist)`: its last check, `start(ids)`, `problem`: why the last run stopped, and `progress` during one. */
export function useChecks() {
  const [{ running, results, problem }, show] = useState(state);
  useEffect(() => {
    watching.add(show);
    show(state);
    return () => watching.delete(show);
  }, []);
  // The page can be newer than the result here, and know that it is outdated
  const of = ({ id, check }) => (results[id] && (!check || results[id].checked > check.checked) ? results[id] : check);
  const progress = running && (running.ids.length > 1 ? `Checking ${running.done + 1} of ${running.ids.length}` : "Checking …");
  return { of, start, problem, progress };
}
