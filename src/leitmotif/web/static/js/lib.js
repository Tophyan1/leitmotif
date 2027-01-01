// Shared by all pages: Preact, the server's data, the address, and how numbers and dates are written.
import { h, html, render, useEffect, useLayoutEffect, useMemo, useRef, useState } from "/static/vendor/htm-preact.js";
export { h, html, render, useEffect, useLayoutEffect, useMemo, useRef, useState };

export const number = (n) => Math.round(n).toLocaleString("en");
export const count = (n, unit) => `${number(n)} ${unit}${Math.round(n) === 1 ? "" : "s"}`;
/** Many days, in years from two years. */
export const long = (days) => (days < 730 ? count(days, "day") : `${(days / 365.25).toFixed(1)} years`);
export const percent = (share) => `${Math.round(share * 100)}%`;
export const hours = (h) => (h < 10 ? `${h.toLocaleString("en", { maximumFractionDigits: 1 })} ${h === 1 ? "hour" : "hours"}` : count(h, "hour"));
export const duration = (minutes) => (minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`);

const format = (iso, options) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { timeZone: "UTC", ...options }).replace(/Sept\b/, "Sep");
export const day = (iso) => format(iso, { day: "numeric", month: "short", year: "numeric" });
/** "Tuesday 12 March 2024" */
export const longDay = (iso) => format(iso, { weekday: "long", day: "numeric", month: "long", year: "numeric" }).replace(",", "");
export const month = (iso) => format(iso, { month: "short", year: "numeric" });
export const dayMonth = (iso) => format(iso, { day: "numeric", month: "short" });
export const monthName = (iso) => format(iso, { month: "long" });
export const longMonth = (iso) => format(iso, { month: "long", year: "numeric" });
export const shortMonth = (iso) => format(iso, { month: "short" });

/** What the server answers; an error says in words what went wrong. */
export async function ask(address, options) {
  const response = await fetch(address, options).catch(() => { throw new Error("The server doesn't answer. Is it still running?"); });
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) throw Object.assign(new Error(typeof data?.detail === "string" ? data.detail : "The server could not answer. Its window may say why."), { status: response.status });
  return data;
}

/** The server's answer for `address`. While the next one loads, `data` and `from` are still the last answer and its
 * address, and `loading` is true. Without an address there is nothing to load. */
export function useServer(address) {
  const [state, setState] = useState({ data: null, from: null, error: null, loading: true });
  useEffect(() => {
    if (!address) return setState({ data: null, from: null, error: null, loading: false });
    const stop = new AbortController();
    setState((old) => ({ ...old, loading: true }));
    ask(address, { signal: stop.signal })
      .then((data) => setState({ data, from: address, error: null, loading: false }))
      .catch((error) => { if (!stop.signal.aborted) setState({ data: null, from: null, error: error.message, loading: false }); });
    return () => stop.abort();
  }, [address]);
  return state;
}

/** A ref for an element, and how wide that is now; 0 until it is there. */
export function useWidth() {
  const element = useRef(null);
  const [width, setWidth] = useState(0);
  useLayoutEffect(() => {
    setWidth(element.current.clientWidth);
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(element.current);
    return () => observer.disconnect();
  }, []);
  return [element, width];
}

function current() {
  const query = new URLSearchParams(location.search);
  return { path: location.pathname, period: query.get("period") ?? "all", id: query.get("id") ?? "" };
}
/** `id` is the song or artist that some pages are about, `first` ticks the box for songs first played then. The characters in period IDs stay readable. */
export function addressOf(path, period, id = "", first = false) {
  const query = [id && `id=${encodeURIComponent(id)}`, period !== "all" && `period=${encodeURIComponent(period).replaceAll("%3A", ":")}`, first && "first=1"];
  return [path, query.filter(Boolean).join("&")].filter(Boolean).join("?");
}

let moved = () => {}; // set by useAddress
let scroll = null; // where to be once the next page is there; null: stay
const remember = (more) => history.replaceState({ ...history.state, ...more }, "");

/** Goes to another period, page or song. Without a path, only the period changes. */
export function go(period, to, id = "", first = false) {
  const now = current();
  const address = to ? addressOf(to, period, id, first) : addressOf(now.path, period, now.id);
  if (address === addressOf(now.path, now.period, now.id)) return;
  remember({ scroll: scrollY });
  history.pushState(null, "", address);
  scroll = to ? 0 : null;
  moved();
}

/** What a page keeps for when you come back to it with the browser's back button. */
export const kept = () => history.state?.kept;
export const keep = (state) => remember({ kept: state });

/** The page, period and song or artist in the address. */
export function useAddress() {
  const [place, setPlace] = useState(current);
  useEffect(() => {
    history.scrollRestoration = "manual"; // the browser would do it before the page is there
    scroll = history.state?.scroll ?? null;
    moved = () => setPlace(current());
    const back = () => { scroll = history.state?.scroll ?? 0; moved(); };
    const leave = () => remember({ scroll: scrollY });
    addEventListener("popstate", back);
    addEventListener("pagehide", leave);
    return () => { removeEventListener("popstate", back); removeEventListener("pagehide", leave); };
  }, []);
  return place;
}

/** To be called when a new page is there. */
export function restoreScroll() {
  if (scroll !== null) scrollTo(0, scroll);
  scroll = null;
}

/** A link within the site, that keeps the period unless it has its own. Opening it in a new tab works as usual. */
export function Link({ to, period = current().period, id, first, children, ...rest }) {
  const click = (event) => {
    if (event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    go(period, to, id, first);
  };
  return html`<a href=${addressOf(to, period, id, first)} onClick=${click} ...${rest}>${children}</a>`;
}

/** Lower case without accents, to compare names; the same rule as `plain` in lookup.py. */
export const plain = (text) => text.toLowerCase().normalize("NFKD").replace(/\p{M}/gu, "").replace(/[øłđıæœß]/g, (c) => LETTERS[c]);
const LETTERS = { ø: "o", ł: "l", đ: "d", ı: "i", æ: "ae", œ: "oe", ß: "ss" };

/** One hover label for the whole site: any element with `data-tip` shows it. */
export function startTips() {
  const box = document.getElementById("tip");
  const hide = () => (box.hidden = true);
  addEventListener("pointermove", (event) => {
    const target = event.target.closest?.("[data-tip]"), text = target?.dataset.tip;
    if (!text || target.ariaExpanded === "true") return hide(); // what it opened says more
    box.textContent = text;
    box.hidden = false;
    const { width, height } = box.getBoundingClientRect();
    box.style.left = `${Math.max(8, Math.min(event.clientX + 14, innerWidth - width - 8))}px`;
    box.style.top = `${event.clientY + 18 + height > innerHeight ? event.clientY - height - 12 : event.clientY + 18}px`;
  });
  document.addEventListener("pointerleave", hide);
  addEventListener("click", hide, { capture: true });
  addEventListener("scroll", hide, { passive: true });
}
