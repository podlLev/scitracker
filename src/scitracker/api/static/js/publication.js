import {
  $, addToListControl, api, externalLinks, formatDate, guarded, h, start,
} from "/ui/js/common.js";

await start();

const detail = $("detail");
const id = Number(new URLSearchParams(location.search).get("id"));

function notFound(message) {
  detail.replaceChildren(
    h("h1", {}, "Публікацію не знайдено"),
    h("p", { class: "muted" }, message),
    h("a", { class: "btn primary", href: "/catalog" }, "До каталогу"),
  );
  document.title = "Не знайдено · scitracker";
}

if (!Number.isInteger(id) || id < 1) {
  notFound("Невірне посилання.");
} else {
  await guarded(async () => {
    let publication;
    try {
      publication = await api(`/publications/${id}`, { auth: false });
    } catch (error) {
      if (error.status === 404 || error.status === 422) {
        notFound("Такої публікації немає в каталозі.");
        return;
      }
      throw error;
    }
    document.title = `${publication.title} · scitracker`;
    const facts = [
      ["Дата", formatDate(publication.published_on)],
      ["arXiv", publication.arxiv_id],
      ["DOI", publication.doi],
    ].filter(([, value]) => value);
    const status = h("p", { class: "muted small", id: "status" });
    detail.replaceChildren(
      h("h1", {}, publication.title),
      h("p", { class: "meta" }, publication.authors.join(", ") || "Автори не вказані"),
      facts.length
        ? h("p", { class: "meta" }, facts.map(([label, value]) => `${label}: ${value}`).join(" · "))
        : null,
      publication.abstract
        ? h("p", { class: "abstract" }, publication.abstract)
        : h("p", { class: "muted" }, "Анотація відсутня."),
      h("div", { class: "spread" },
        externalLinks(publication),
        h("div", { class: "row" },
          addToListControl(publication, () => {
            status.replaceChildren(h("a", { href: "/my" }, "Відкрити мій список →"));
          }),
          status)),
    );
  });
}
