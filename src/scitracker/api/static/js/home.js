import { $, api, guarded, h, publicationCard, query, session, start } from "/ui/js/common.js";

await start();

$("hero-search").addEventListener("submit", (event) => {
  event.preventDefault();
  location.assign(`/catalog${query({ q: $("hero-q").value.trim() })}`);
});

const actions = session.user
  ? [h("a", { class: "btn primary", href: "/my" }, "Відкрити мій список")]
  : [
    h("a", { class: "btn primary", href: "/login?mode=register" }, "Створити акаунт"),
    h("a", { class: "btn", href: "/catalog" }, "Переглянути каталог"),
  ];
$("hero-actions").append(...actions);

$("cta").append(
  h("h2", {}, session.user ? "Продовжуйте читати" : "Почніть вести власний список"),
  h("p", { class: "muted" }, session.user
    ? "Ваш читацький список і статистика чекають."
    : "Реєстрація безкоштовна й займає пів хвилини."),
  session.user
    ? h("a", { class: "btn primary large", href: "/my" }, "До мого списку")
    : h("a", { class: "btn primary large", href: "/login?mode=register" }, "Зареєструватися"),
);

await guarded(async () => {
  const page = await api("/publications?limit=3", { auth: false });
  $("latest").replaceChildren(
    ...(page.items.length
      ? page.items.map((publication) => publicationCard(publication))
      : [h("p", { class: "empty" }, "Каталог поки порожній.")]),
  );
});
