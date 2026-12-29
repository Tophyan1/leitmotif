// Shared by all pages: Preact, the server's data, the address, and how numbers and dates are written.
import { h, html, render, useCallback, useEffect, useRef, useState } from "/static/vendor/htm-preact.js";
export { h, html, render, useCallback, useEffect, useRef, useState };

export const number = (n) => Math.round(n).toLocaleString("en");
export const count = (n, unit) => `${number(n)} ${unit}${Math.round(n) === 1 ? "" : "s"}`;
export const percent = (share) => `${Math.round(share * 100)}%`;
export const hours = (h) => (h < 10 ? `${h.toLocaleString("en", { maximumFractionDigits: 1 })} ${h === 1 ? "hour" : "hours"}` : count(h, "hour"));
export const duration = (minutes) => (minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`);

const format = (iso, options) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { timeZone: "UTC", ...options }).replace("Sept", "Sep");
export const day = (iso) => format(iso, { day: "numeric", month: "short", year: "numeric" });
export const month = (iso) => format(iso, { month: "short", year: "numeric" });
export const shortMonth = (iso) => format(iso, { month: "short" });

/** The server's answer for `address`. While the next one loads, `data` is still the last one and `loading` is true. */
export function useServer(address) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  useEffect(() => {
    const stop = new AbortController();
    setState((old) => ({ ...old, loading: true }));
    fetch(address, { signal: stop.signal })
      .then(async (response) => {
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) throw new Error(data?.detail ?? "The server could not answer. Its window may say why.");
        setState({ data, error: null, loading: false });
      })
      .catch((error) => {
        if (stop.signal.aborted) return;
        const lost = error instanceof TypeError; // fetch's own error: there was no answer at all
        setState({ data: null, error: lost ? "The server doesn't answer. Is it still running?" : error.message, loading: false });
      });
    return () => stop.abort();
  }, [address]);
  return state;
}

const current = () => ({ path: location.pathname, period: new URLSearchParams(location.search).get("period") ?? "all" });
// The characters in period IDs are fine in an address as they are, and stay readable
export const addressOf = (path, period) => (period === "all" ? path : `${path}?period=${encodeURIComponent(period).replaceAll("%3A", ":")}`);

/** The page and period in the address, and a function to go to another period. */
export function useAddress() {
  const [place, setPlace] = useState(current);
  useEffect(() => {
    const changed = () => setPlace(current());
    addEventListener("popstate", changed);
    return () => removeEventListener("popstate", changed);
  }, []);
  const go = useCallback((period) => {
    const { path, period: now } = current();
    if (period === now) return;
    history.pushState(null, "", addressOf(path, period));
    setPlace(current());
  }, []);
  return { ...place, go };
}

/** One hover label for the whole site: any element with `data-tip` shows it. */
export function startTips() {
  const box = document.getElementById("tip");
  const hide = () => (box.hidden = true);
  addEventListener("pointermove", (event) => {
    const text = event.target.closest?.("[data-tip]")?.dataset.tip;
    if (!text) return hide();
    box.textContent = text;
    box.hidden = false;
    const { width, height } = box.getBoundingClientRect();
    box.style.left = `${Math.max(8, Math.min(event.clientX + 14, innerWidth - width - 8))}px`;
    box.style.top = `${event.clientY + 18 + height > innerHeight ? event.clientY - height - 12 : event.clientY + 18}px`;
  });
  document.addEventListener("pointerleave", hide);
  addEventListener("scroll", hide, { passive: true });
}
