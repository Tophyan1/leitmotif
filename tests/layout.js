// What is wrong with the layout of the open page, as lines of text: text and pictures over each other, years without
// space between them, links and buttons that something covers, and sideways scrolling.
// Used by test_web_pages.py, in a window as high as the page.
() => {
  const found = new Set();
  const name = (element) => {
    const path = [];
    for (let e = element; e && e !== document.body && path.length < 3; e = e.parentElement) path.unshift([e.localName, ...e.classList].join("."));
    return path.join(" > ");
  };

  /** The part of the page in which an element can be seen: [left, top, right, bottom]. */
  const seen = new Map();
  function visible(element) {
    if (!element) return [-Infinity, -Infinity, Infinity, Infinity];
    if (seen.has(element)) return seen.get(element);
    let part = visible(element.parentElement);
    const { display, visibility, opacity, overflowX, clipPath } = getComputedStyle(element);
    if (display === "none" || visibility === "hidden" || opacity === "0" || clipPath !== "none") part = [0, 0, 0, 0];
    else if (overflowX !== "visible" && overflowX !== "clip") part = common(part, box(element.getBoundingClientRect()));
    seen.set(element, part);
    return part;
  }
  const box = ({ left, top, right, bottom }) => [left, top, right, bottom];
  const common = (a, b) => [Math.max(a[0], b[0]), Math.max(a[1], b[1]), Math.min(a[2], b[2]), Math.min(a[3], b[3])];
  const larger = ([left, top, right, bottom], size) => right - left > size && bottom - top > size;
  const closed = (element) => element.closest("details:not([open])") && !element.closest("summary");

  const things = [];
  const add = (element, rectangle, text) => {
    const part = common(rectangle, visible(element));
    if (larger(part, 1)) things.push({ element, part, text });
  };
  const texts = document.createTreeWalker(document.getElementById("app"), NodeFilter.SHOW_TEXT);
  while (texts.nextNode()) {
    const text = texts.currentNode.data.trim(), element = texts.currentNode.parentElement;
    if (!text || element.closest("option") || closed(element)) continue;
    const range = document.createRange(), size = parseFloat(getComputedStyle(element).fontSize);
    range.selectNodeContents(texts.currentNode);
    for (const line of range.getClientRects()) { // only as high as the letters, without the space between lines
      const middle = (line.top + line.bottom) / 2;
      add(element, [line.left, middle - size * 0.38, line.right, middle + size * 0.38], text.slice(0, 40));
    }
  }
  for (const picture of document.querySelectorAll("#app .picture")) add(picture, box(picture.getBoundingClientRect()), "a picture");
  things.sort((a, b) => a.part[1] - b.part[1]);
  things.forEach((one, i) => {
    for (let j = i + 1; j < things.length && things[j].part[1] < one.part[3]; j++) {
      const other = things[j];
      if (one.element !== other.element && larger(common(one.part, other.part), 2)) found.add(`"${one.text}" and "${other.text}" are over each other: ${name(one.element)}, ${name(other.element)}`);
    }
  });

  // Years in a row need some space between them, or they read as one number
  for (const row of document.querySelectorAll("#app :is(.year-ticks, .genre-years)")) {
    let before = null;
    for (const year of row.querySelectorAll(":scope > :is(span, a)")) {
      if (!/^\d+$/.test(year.innerText)) continue;
      const range = document.createRange();
      range.selectNodeContents(year);
      const { left, right } = range.getBoundingClientRect();
      if (before && left - before.right < 3) found.add(`"${before.text}" and "${year.innerText}" are too close together: ${name(year)}`);
      before = { right, text: year.innerText };
    }
  }

  // Not those for the mouse only, which lie behind or beside others on purpose, nor the dots of the timeline
  for (const element of document.querySelectorAll('#app :is(a, button, input, select, summary):not([tabindex="-1"], .dot)')) {
    const [line] = element.getClientRects();
    if (!line || closed(element)) continue;
    const x = (line.left + line.right) / 2, y = (line.top + line.bottom) / 2, [left, top, right, bottom] = visible(element);
    if (x <= left || x >= right || y <= top || y >= bottom) continue;
    const there = document.elementFromPoint(x, y);
    if (!element.contains(there)) found.add(`"${element.ariaLabel ?? element.innerText}" can't be pressed: ${name(element)}, but ${there ? name(there) : "nothing"}`);
  }
  if (document.documentElement.scrollWidth > innerWidth) found.add("The page scrolls sideways");
  return [...found];
}
