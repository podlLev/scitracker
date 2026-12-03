import { $, STATUS_LABELS, api, guarded, h, query, start } from "/ui/js/common.js";

if (!(await start({ auth: "required" }))) throw new Error("redirecting to the login page");

let series = [];
let selected = null;

async function drawReading() {
  const stats = await api("/stats/reading");
  const count = (label, value) => h("div", { class: "count" }, h("b", {}, String(value)), h("span", {}, label));
  $("reading").replaceChildren(
    count("додано за 30 днів", stats.added),
    count("прочитано за 30 днів", stats.finished),
    ...Object.entries(STATUS_LABELS).map(([key, label]) => count(label, stats.by_status[key] ?? 0)),
  );
}

function drawTopics() {
  const box = $("topics");
  if (series.length === 0) {
    box.replaceChildren(h("p", { class: "empty" }, "Даних за цей період немає."));
    return;
  }
  const max = Math.max(1, ...series.map((s) => s.total));
  box.replaceChildren(...series.map((topic) => {
    const fill = h("div", { class: "fill" });
    fill.style.width = `${Math.round((topic.total / max) * 100)}%`; // CSSOM is allowed by the CSP
    return h("div", { class: "barline" },
      h("button", {
        type: "button", "aria-pressed": String(topic.topic_id === selected),
        onclick: () => select(topic.topic_id),
      }, topic.topic),
      h("div", { class: "track" }, fill),
      h("span", {}, String(topic.total)));
  }));
}

function monthName(month) {
  return new Date(`${month}-01T00:00:00`).toLocaleDateString("uk-UA", { month: "short" }).replace(".", "");
}

function drawMonths(topic) {
  const max = Math.max(1, ...topic.points.map((p) => p.count));
  $("months-title").textContent = `Динаміка: ${topic.topic}`;
  $("months").replaceChildren(...topic.points.map((point) => {
    const bar = h("div", { class: "bar-v", title: `${point.month}: ${point.count}` });
    bar.style.height = `${Math.round((point.count / max) * 100)}%`;
    return h("div", { class: "col" }, String(point.count), bar, monthName(point.month));
  }));
}

async function select(topicId) {
  selected = topicId;
  drawTopics();
  const topic = series.find((s) => s.topic_id === topicId);
  drawMonths(topic);
  const authors = await api(`/stats/top-authors${query({ topic: topicId, limit: 10 })}`);
  $("authors").replaceChildren(...(authors.authors.length
    ? authors.authors.map((a) => h("li", {}, `${a.author}: ${a.publications}`))
    : [h("li", { class: "muted" }, "Немає даних")]));
  $("detail").hidden = false;
}

await guarded(drawReading);
await guarded(async () => {
  const dynamics = await api("/stats/by-topic");
  series = dynamics.series.filter((s) => s.total > 0).sort((a, b) => b.total - a.total);
  drawTopics();
  if (series.length) await select(series[0].topic_id);
});
