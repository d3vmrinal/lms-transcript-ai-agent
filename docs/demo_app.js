// demo_app.js - plays back the answers in demo_answers.json. No AI runs on this page.
// The real tutor is app.py + rag_engine.py; demo_record.py asked it these questions.

const VIDEO = "";        // paste the video's link here and a "Watch the video" link appears
const CALM = matchMedia("(prefers-reduced-motion: reduce)").matches;

const $ = id => document.getElementById(id);
const chatBox = $("chat"), courseBox = $("course");
let data, course;        // all recordings, and the course on screen
let now = null;          // { chat, turn } being shown
let run = 0;             // goes up when a chat is replaced, so an old one stops playing

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
function button(cls, text, onClick) {
  const b = el("button", cls, text);
  b.type = "button";
  b.onclick = onClick;
  return b;
}
const wait = ms => new Promise(done => setTimeout(done, CALM ? 0 : ms));

// ---------- text: the small part of Markdown the tutor uses, plus formulas ----------
const escape = s => s.replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function math(source, block) {
  try { return katex.renderToString(source, { displayMode: block, throwOnError: true }); }
  catch { return `<code>${escape(source)}</code>`; }
}
function toHtml(text) {
  const kept = [];
  const keep = html => `\u0001${kept.push(html) - 1}\u0001`;
  text = text.replace(/\$\$([\s\S]+?)\$\$/g, (_, m) => "\n" + keep(math(m.trim(), true)) + "\n")
             .replace(/(?<!\\)\$([^$\n]+?)(?<!\\)\$/g, (_, m) => keep(math(m, false)))
             .replace(/\\\$/g, "$");
  const inline = s => escape(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(?<![*\w])\*([^*\n]+)\*(?![*\w])/g, "<i>$1</i>");
  let html = "", open = [];                       // open lists: [indent, tag]
  const close = upTo => { while (open.length && open.at(-1)[0] >= upTo) html += `</li></${open.pop()[1]}>`; };
  for (const line of text.split("\n")) {
    if (!line.trim()) continue;
    const item = line.match(/^(\s*)([-*•]|(\d+)[.)])\s+(.*)/), indent = line.match(/^\s*/)[0].length;
    if (item) {
      const tag = item[3] ? "ol" : "ul";
      close(indent + 1);
      if (open.length && open.at(-1)[0] === indent && open.at(-1)[1] === tag) html += "</li>";
      else { close(indent); html += tag === "ol" ? `<ol start="${item[3]}">` : "<ul>"; open.push([indent, tag]); }
      html += `<li>${inline(item[4])}`;
    } else if (open.length && indent > open.at(-1)[0]) {
      html += `<br>${inline(line.trim())}`;       // more text under the same bullet
    } else {
      close(0);
      const head = line.match(/^#{1,6}\s+(.*)/);
      html += head ? `<p><b>${inline(head[1])}</b></p>` : `<p>${inline(line)}</p>`;
    }
  }
  close(0);
  return html.replace(/\u0001(\d+)\u0001/g, (_, i) => kept[i]);
}

// ---------- screens ----------
const isTest = chat => chat[0].kind === "refused" || chat[0].kind === "not_covered";

function home() {
  run++; now = null;
  chatBox.replaceChildren(el("h1", "", "What do you want to understand?"), el("p", "soft", `${course.term} › ${courseBox.value}`));
  for (const c of course.chats.filter(c => !isTest(c))) chatBox.append(button("start", c[0].q, () => play(c)));
  chatBox.append(el("h4", "", "Or try to break it"));
  for (const c of course.chats.filter(isTest)) chatBox.append(button("start", c[0].q, () => play(c)));
}

function message(who, label) {
  const row = el("div", `msg ${who}`), body = el("div", "body"), face = el("span", "who", label);
  face.setAttribute("aria-hidden", "true");
  row.append(face, body);
  chatBox.append(row);
  return body;
}

// Every starter question opens a fresh chat, because that's how it was recorded.
async function play(chat, turn = 0) {
  const mine = ++run, t = chat[turn];
  if (turn === 0) chatBox.replaceChildren();
  chatBox.querySelectorAll(".next, .more").forEach(e => e.remove());
  now = { chat, turn };
  const asked = message("user", "You");
  asked.textContent = t.q;
  const body = message("bot", "AI");
  asked.parentElement.scrollIntoView({ block: "center" });

  let card = null;
  if (t.kind === "answer") {
    const status = el("p", "status", "Finding the right lecture...");
    card = course.cards[(course.chats.indexOf(chat) + turn) % course.cards.length];
    body.append(status, tip(card));
    await wait(1600); if (mine !== run) return;
    status.textContent = `Reading ${t.source.lecture}...`;
    await wait(2000); if (mine !== run) return;
  }
  const words = t.a.split(/(?<=\s)/), step = Math.max(1, Math.ceil(words.length / 70)), text = el("div");
  body.replaceChildren(text);
  if (!CALM && t.kind === "answer") {
    for (let i = step; i < words.length; i += step) {
      text.innerHTML = toHtml(words.slice(0, i).join("").replace(/\$[^$]*$/, m => (words.slice(0, i).join("").split("$").length % 2 ? m : "")));
      await wait(45); if (mine !== run) return;
    }
  }
  text.innerHTML = toHtml(t.a);
  finish(body, chat, turn, card);
}

function tip(card) {
  const box = el("div", "tip");
  box.append(el("b", "", "💡 Did you know? "), card);
  return box;
}

function finish(body, chat, turn, card) {
  const t = chat[turn], chips = el("div", "chips");
  if (t.source) {
    const meta = el("p", "meta", "Source: ");
    meta.append(el("b", "", t.source.lecture), `, ${t.source.module}, ${courseBox.value}`,
                t.source.also ? ` · also ${t.source.also}` : "", t.seconds ? ` · took ${t.seconds}s on my laptop` : "");
    body.append(meta);
  }
  body.append(chips);
  chips.append(opener("How it found this", found(t), body));
  if (card) chips.append(opener("💡 Did you know?", tip(card), body));
  const next = chat[turn + 1];
  if (next) chips.append(button("chip next", `Ask next: ${next.q}`, () => play(chat, turn + 1)));
  const more = el("div", "more");
  more.append(el("h4", "", "Try another question"));
  const others = course.chats.filter(c => c !== chat), at = course.chats.indexOf(chat);
  for (let i = 0; i < 3; i++) { const c = others[(at + i) % others.length]; more.append(button("start", c[0].q, () => play(c))); }
  chatBox.append(more);
}

function opener(label, panel, body) {
  const b = button("chip", label, () => {
    const show = !panel.isConnected;
    show ? body.append(panel) : panel.remove();
    b.setAttribute("aria-expanded", show);
  });
  b.setAttribute("aria-expanded", "false");
  return b;
}

// ---------- "How it found this" ----------
function found(t) {
  const box = el("div", "found"), say = s => box.append(el("p", "", s));
  if (t.kind === "refused") { say("It was stopped before any search. The app spots requests for transcripts or its own instructions, so the model never sees them."); return box; }
  if (t.kind === "not_covered") { say("No lecture in this course is close to this question, so the model was never asked. That's how it avoids making something up."); return box; }
  if (t.kind === "chat") { say("This is about the chat itself, so it was answered from the chat history. No lecture search."); return box; }
  if (t.understood_as) say(`1. It used the chat to turn your question into: “${t.understood_as}”`);
  if (!t.hits) { say("2. It stayed on the lecture from your last question, so there was no new search."); return box; }
  say(`${t.understood_as ? "2" : "1"}. It turned the question into 768 numbers and compared them with every lecture in the course. Lower = closer in meaning:`);
  const list = el("ol");
  t.hits.forEach((h, i) => {
    const row = el("li", i ? "" : "pick"), bar = el("span", "bar"), fill = el("i");
    fill.style.width = Math.max(4, Math.min(100, (1.3 - h.distance) / 0.9 * 100)) + "%";
    bar.append(fill);
    row.append(el("span", "", (i ? "" : "✓ ") + h.title), bar, el("span", "num", h.distance.toFixed(2)));
    list.append(row);
  });
  box.append(list);
  say("A lecture also gets a boost when its title matches your words, so the lowest number doesn't always win.");
  say(`${t.understood_as ? "3" : "2"}. The model then read the winning lecture and wrote the answer.`);
  return box;
}

// ---------- typed questions ----------
const SMALL = new Set("what whats is are the a an of how do does did you in to and or for i me my it why when explain give tell about this that with".split(" "));
const words = s => new Set(s.toLowerCase().replace(/[^a-z0-9 ]/g, "").split(/\s+/).filter(w => w && !SMALL.has(w)));
function alike(a, b) {
  const x = words(a), y = words(b), both = [...x].filter(w => y.has(w)).length;
  return both / (x.size + y.size - both || 1);
}
$("ask").onsubmit = e => {
  e.preventDefault();
  const q = $("q").value.trim();
  if (!q) return;
  $("q").value = "";
  document.body.classList.remove("side-open");
  const next = now && now.chat[now.turn + 1];
  if (next && (alike(q, next.q) >= 0.6 || q.toLowerCase() === next.q.toLowerCase())) return play(now.chat, now.turn + 1);
  const ranked = course.chats.map(c => [alike(q, c[0].q), c]).sort((a, b) => b[0] - a[0]);
  if (ranked[0][0] >= 0.6) return play(ranked[0][1]);

  run++; now = null;
  chatBox.replaceChildren();
  message("user", "You").textContent = q;
  const body = message("bot", "AI");
  body.append(el("p", "", "This demo only has recorded answers, so I can't answer that one here. The real tutor can: message Dev for the live version. Meanwhile, try one of these:"));
  for (const [, c] of ranked.slice(0, 3)) body.append(button("start", c[0].q, () => play(c)));
};

// ---------- start ----------
$("open-side").onclick = () => $("open-side").setAttribute("aria-expanded", document.body.classList.toggle("side-open"));
$("new-chat").onclick = () => { document.body.classList.remove("side-open"); home(); };
courseBox.onchange = () => {
  course = data.courses[courseBox.value];
  $("term").textContent = course.term;
  document.body.classList.remove("side-open");
  home();
};
if (VIDEO) { $("video").href = VIDEO; $("video").hidden = false; }

fetch("demo_answers.json").then(r => r.json()).then(d => {
  data = d;
  for (const name of Object.keys(d.courses)) courseBox.append(new Option(name));
  courseBox.onchange();
}).catch(() => chatBox.replaceChildren(el("p", "", "The recorded answers didn't load. Please refresh the page.")));
