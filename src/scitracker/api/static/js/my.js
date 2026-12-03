import {
  $, STATUS_LABELS, api, flash, formatDate, formatDateTime, guarded, h, publicationUrl, query, start,
} from "/ui/js/common.js";

if (!(await start({ auth: "required" }))) throw new Error("redirecting to the login page");

const NEXT_STATUS = { to_read: "reading", reading: "done" };
const NEXT_LABELS = { reading: "Почати читати", done: "Позначити прочитаною" };
const publications = new Map(); // id -> publication, the list items only carry the id
let filter = new URLSearchParams(location.search).get("status") ?? "";
if (!(filter in STATUS_LABELS)) filter = "";
let cursor = null;
let counts = {};

// ----- filter chips -------------------------------------------------------------------------

async function loadCounts() {
  counts = (await api("/stats/reading")).by_status;
  drawChips();
}

function drawChips() {
  const total = Object.values(counts).reduce((sum, value) => sum + value, 0);
  const options = [["", "Усі", total], ...Object.entries(STATUS_LABELS).map(([key, label]) => [key, label, counts[key] ?? 0])];
  $("chips").replaceChildren(...options.map(([key, label, count]) => h("button", {
    type: "button", class: "chip", "aria-pressed": String(key === filter),
    onclick: () => {
      filter = key;
      history.replaceState(null, "", `/my${query({ status: key })}`);
      drawChips();
      guarded(() => load(true));
    },
  }, label, h("b", {}, String(count)))));
}

// ----- list ---------------------------------------------------------------------------------

async function load(reset) {
  if (reset) {
    cursor = null;
    $("items").replaceChildren();
  }
  const page = await api(`/reading-list${query({ status: filter, cursor, limit: 10 })}`);
  const missing = [...new Set(page.items.map((i) => i.publication_id))].filter((id) => !publications.has(id));
  for (const publication of await Promise.all(missing.map((id) => api(`/publications/${id}`, { auth: false })))) {
    publications.set(publication.id, publication);
  }
  if (reset && page.items.length === 0) {
    $("items").append(h("div", { class: "empty" },
      h("p", {}, "Тут поки порожньо."),
      h("a", { class: "btn primary", href: "/catalog" }, "Знайти публікації")));
  }
  for (const item of page.items) $("items").append(itemCard(item));
  cursor = page.next_cursor;
  $("more").hidden = !page.next_cursor;
}

function changed() {
  guarded(loadCounts);
}

function itemCard(item) {
  const publication = publications.get(item.publication_id);
  const panel = h("div", { class: "panel", hidden: true });
  const card = h("article", { class: "card" });
  const buttons = [];
  if (NEXT_STATUS[item.status]) {
    buttons.push(h("button", {
      type: "button", class: "small primary",
      onclick: () => guarded(async () => {
        const updated = await api(`/reading-list/${item.id}`, {
          method: "PATCH", body: { status: NEXT_STATUS[item.status] },
        });
        if (filter && filter !== updated.status) card.remove();
        else card.replaceWith(itemCard(updated));
        changed();
      }),
    }, NEXT_LABELS[NEXT_STATUS[item.status]]));
  }
  buttons.push(
    h("button", { type: "button", class: "small", onclick: () => togglePanel(panel, item, "history") }, "Історія"),
    h("button", { type: "button", class: "small", onclick: () => togglePanel(panel, item, "notes") }, "Нотатки"),
    h("button", {
      type: "button", class: "small danger",
      onclick: () => guarded(async () => {
        if (!confirm("Прибрати публікацію зі списку разом з історією та нотатками?")) return;
        await api(`/reading-list/${item.id}`, { method: "DELETE" });
        card.remove();
        flash("Видалено зі списку.");
        changed();
      }),
    }, "Видалити"),
  );
  const dates = [`додано ${formatDate(item.added_at)}`];
  if (item.finished_at) dates.push(`прочитано ${formatDate(item.finished_at)}`);
  card.append(
    h("h3", {}, publication
      ? h("a", { href: publicationUrl(publication.id) }, publication.title)
      : `Публікація №${item.publication_id}`),
    h("p", { class: "meta" }, h("span", { class: `badge ${item.status}` }, STATUS_LABELS[item.status]), ` ${dates.join(" · ")}`),
    h("div", { class: "row" }, buttons),
    panel,
  );
  return card;
}

async function togglePanel(panel, item, kind) {
  if (!panel.hidden && panel.dataset.kind === kind) {
    panel.hidden = true;
    return;
  }
  panel.dataset.kind = kind;
  panel.hidden = false;
  await guarded(() => (kind === "history" ? fillHistory(panel, item) : fillNotes(panel, item)));
}

async function fillHistory(panel, item) {
  const changes = await api(`/reading-list/${item.id}/history`);
  panel.replaceChildren(changes.length === 0
    ? h("p", { class: "muted small" }, "Змін статусу ще не було.")
    : h("ol", { class: "timeline" }, changes.map((c) => h(
      "li", {}, `${STATUS_LABELS[c.from_status]} → ${STATUS_LABELS[c.to_status]}, ${formatDateTime(c.changed_at)}`,
    ))));
}

async function fillNotes(panel, item) {
  const notes = await api(`/reading-list/${item.id}/notes`);
  const refresh = () => guarded(() => fillNotes(panel, item));
  const textarea = h("textarea", { maxlength: "10000", placeholder: "Нова нотатка", "aria-label": "Нова нотатка" });
  const add = h("button", {
    type: "button", class: "small primary",
    onclick: () => guarded(async () => {
      const text = textarea.value.trim();
      if (!text) return;
      await api(`/reading-list/${item.id}/notes`, { method: "POST", body: { text } });
      await fillNotes(panel, item);
    }),
  }, "Додати нотатку");
  panel.replaceChildren(...notes.map((note) => noteView(item, note, refresh)), textarea, h("div", { class: "row" }, add));
}

function noteView(item, note, refresh) {
  const box = h("div", { class: "note" });
  const show = () => box.replaceChildren(
    h("p", {}, note.text),
    h("div", { class: "row" },
      h("span", { class: "muted small" }, formatDateTime(note.created_at)),
      h("button", { type: "button", class: "small", onclick: edit }, "Змінити"),
      h("button", {
        type: "button", class: "small danger",
        onclick: () => guarded(async () => {
          await api(`/reading-list/${item.id}/notes/${note.id}`, { method: "DELETE" });
          await refresh();
        }),
      }, "Видалити")),
  );
  const edit = () => {
    const textarea = h("textarea", { maxlength: "10000", "aria-label": "Текст нотатки" });
    textarea.value = note.text;
    box.replaceChildren(
      textarea,
      h("div", { class: "row" },
        h("button", {
          type: "button", class: "small primary",
          onclick: () => guarded(async () => {
            const updated = await api(`/reading-list/${item.id}/notes/${note.id}`, {
              method: "PATCH", body: { text: textarea.value },
            });
            note.text = updated.text;
            show();
          }),
        }, "Зберегти"),
        h("button", { type: "button", class: "small", onclick: show }, "Скасувати")),
    );
  };
  show();
  return box;
}

$("more").addEventListener("click", () => guarded(() => load(false)));
await guarded(loadCounts);
await guarded(() => load(true));
