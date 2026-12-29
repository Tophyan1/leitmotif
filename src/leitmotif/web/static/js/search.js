// The search in the top bar: songs and artists by name, from any page.
import { count, go, html, number, useEffect, useLayoutEffect, useRef, useServer, useState } from "./lib.js";
import { Picture, trackId } from "./songs.js";

export function Search() {
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false); // the list
  const [wide, setWide] = useState(false); // on a phone: the field instead of the icon
  const [at, setAt] = useState(-1);
  const [asked, setAsked] = useState(0); // how often the field was asked for with the icon or the / key
  const ask = () => { setWide(true); setAsked((n) => n + 1); };
  const box = useRef(null), field = useRef(null), entered = useRef(false);
  const wanted = text.trim();
  const address = wanted ? `/api/search?text=${encodeURIComponent(wanted)}` : null;
  const { data, from, error } = useServer(address);
  const results = !data || !wanted ? [] : [
    ...data.artists.map((a) => ({ name: a.name, picture: a.picture, round: true, about: `Artist, ${count(a.plays, "play")}`, to: "/artist", id: a.name })),
    ...data.songs.map((s) => ({ name: s.name, picture: s.cover, about: `${s.artist}, ${count(s.plays, "play")}`, to: "/song", id: trackId(s.uri) })),
  ];

  const close = () => { setOpen(false); setWide(false); setAt(-1); };
  const choose = (result) => {
    if (!result) return;
    setText(""); close(); field.current.blur();
    go(new URLSearchParams(location.search).get("period") ?? "all", result.to, result.id);
  };
  useEffect(() => {
    if (from !== address) return;
    setAt(-1);
    if (entered.current) choose(results[0]); // Enter was pressed before the answer came
    entered.current = false;
  }, [from]);
  useLayoutEffect(() => { if (asked) field.current.focus(); }, [asked]); // only now it is visible on a phone
  useLayoutEffect(() => {
    const slash = (event) => {
      if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey || event.target.closest?.("input, select, textarea")) return;
      event.preventDefault();
      ask();
    };
    addEventListener("keydown", slash);
    return () => removeEventListener("keydown", slash);
  }, []);

  const key = (event) => {
    if (event.key === "Escape") { if (text) setText(""); else { close(); field.current.blur(); } }
    else if (event.key === "Enter") { if (from === address) choose(results[Math.max(at, 0)]); else entered.current = true; }
    else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (results.length) setAt((at + (event.key === "ArrowDown" ? 1 : at < 0 ? 0 : -1) + results.length) % results.length);
    }
  };
  const showing = open && Boolean(wanted) && Boolean(data || error);
  const more = data && data.artist_count + data.song_count - results.length;
  const option = (result, i) => html`<li key=${result.to + result.id} id=${`result-${i}`} role="option" aria-selected=${i === at} onClick=${() => choose(result)}>
    <span class=${result.round ? "round" : ""}><${Picture} big src=${result.picture} /></span><span class="what"><b>${result.name}</b><span>${result.about}</span></span></li>`;
  return html`<div class=${wide ? "search wide" : "search"} role="search" ref=${box} onFocusOut=${(event) => !box.current.contains(event.relatedTarget) && close()}>
    <button type="button" class="glass" aria-label="Search" onClick=${ask}>
      <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><circle cx="10" cy="10" r="6.5" /><path d="M15 15l6 6" /></svg></button>
    <input ref=${field} type="search" role="combobox" aria-label="Search songs and artists" aria-expanded=${showing} aria-controls="results" aria-activedescendant=${at >= 0 ? `result-${at}` : null}
      aria-keyshortcuts="/" autocomplete="off" spellcheck=${false} placeholder="Search songs and artists" value=${text}
      onInput=${(event) => { setText(event.target.value); setOpen(true); entered.current = false; }} onFocus=${() => setOpen(true)} onKeyDown=${key} />
    ${showing && html`<div class="results" onMouseDown=${(event) => event.preventDefault()}>
      <ul id="results" role="listbox" aria-label="Results">${results.map(option)}</ul>
      ${error ? html`<p>${error}</p>` : results.length === 0 ? html`<p>Nothing in your history matches.</p>` : more > 0 && html`<p>And ${number(more)} more: type more to narrow it down.</p>`}
    </div>`}
  </div>`;
}
