/** What Word, Excel and 한글 put on the clipboard, made into what the editor knows. The editor itself then drops every
 * other element, and all fonts and colours. */

/** A line of a list as Word writes it: a paragraph that only looks like one. */
export const WORD_ITEM = 'p[style*="mso-list"]';

export function cleanPasted(html: string): string {
  const doc = new DOMParser().parseFromString(html, "text/html");
  flattenTables(doc);
  wordLists(doc);
  const texts = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT);
  while (texts.nextNode()) texts.currentNode.nodeValue = texts.currentNode.nodeValue!.replace(/\u00a0/g, " ");
  return doc.body.innerHTML;
}

/** A table in a cell becomes its words: 한글 nests tables, a cell of the report cannot. */
function flattenTables(doc: Document) {
  for (let inner = doc.querySelector("td table, th table"); inner; inner = doc.querySelector("td table, th table")) {
    const words = doc.createElement("div");
    for (const row of inner.querySelectorAll("tr")) {
      const line = doc.createElement("p");
      line.textContent = [...row.children].map((c) => c.textContent?.trim()).filter(Boolean).join(" ");
      if (line.textContent) words.append(line);
    }
    inner.replaceWith(words);
  }
}

function wordLists(doc: Document) {
  let last: Element | null = null; // the line before, when this one goes on with its list
  let open: Element[] = []; // the lists it is in, by level
  for (const line of [...doc.querySelectorAll(WORD_ITEM)]) {
    const level = Number(line.getAttribute("style")!.match(/level(\d)/)?.[1] ?? 1);
    const mark = [...line.querySelectorAll("span")].find((s) => /mso-list:\s*ignore/i.test(s.getAttribute("style") ?? ""));
    const tag = /^\s*\(?[0-9a-z가-힣]+[.)]/i.test(mark?.textContent ?? "") ? "ol" : "ul";
    mark?.remove();
    if (!last || line.previousElementSibling !== last) open = [];
    open = open.slice(0, level);
    if (!open.length) {
      const list = doc.createElement(tag);
      line.before(list);
      open = [list];
    } else if (open.length < level && open.at(-1)!.lastElementChild) {
      const list = doc.createElement(tag);
      open.at(-1)!.lastElementChild!.append(list);
      open.push(list);
    }
    const item = doc.createElement("li");
    const words = doc.createElement("p");
    words.append(...line.childNodes);
    item.append(words);
    open.at(-1)!.append(item);
    last = open[0];
    line.remove();
  }
}
