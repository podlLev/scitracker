import {
  $, addToListControl, api, guarded, h, publicationCard, query, session, start,
} from "/ui/js/common.js";

await start();

const PAGE_SIZE = 10;
let cursor = null;

// The filters live in the address, so a search can be shared and the back button works.
function readAddress() {
  const params = new URLSearchParams(location.search);
  $("q").value = params.get("q") ?? "";
  $("author").value = params.get("author") ?? "";
  $("topic").value = params.get("topic") ?? "";
  $("feed").checked = params.get("feed") === "1" && Boolean(session.user);
  syncFilters();
}

function writeAddress() {
  const search = query({
    q: $("q").value.trim(),
    author: $("author").value.trim(),
    topic: $("topic").value,
    feed: $("feed").checked ? "1" : "",
  });
  history.replaceState(null, "", `/catalog${search}`);
}

function syncFilters() {
  const feed = $("feed").checked;
  for (const id of ["q", "author", "topic"]) $(id).disabled = feed;
}

async function load(reset) {
  if (reset) {
    cursor = null;
    $("results").replaceChildren();
    $("summary").textContent = "";
  }
  const page = $("feed").checked
    ? await api(`/feed${query({ cursor, limit: PAGE_SIZE })}`)
    : await api(`/publications${query({
      q: $("q").value.trim(),
      author: $("author").value.trim(),
      topic: $("topic").value,
      cursor,
      limit: PAGE_SIZE,
    })}`, { auth: false });
  const results = $("results");
  if (reset && page.items.length === 0) {
    results.append(h("p", { class: "empty" }, "Нічого не знайдено. Спробуйте змінити запит."));
  }
  for (const publication of page.items) {
    results.append(publicationCard(publication, addToListControl(publication)));
  }
  cursor = page.next_cursor;
  $("more").hidden = !page.next_cursor;
  if (reset && page.items.length) {
    $("summary").textContent = page.next_cursor ? "Показано перші результати." : `Знайдено: ${page.items.length}.`;
  }
}

await guarded(async () => {
  const topics = await api("/topics", { auth: false });
  for (const topic of topics) $("topic").append(h("option", { value: String(topic.id) }, topic.name));
});
$("feed-label").hidden = !session.user;
readAddress();

$("filters").addEventListener("submit", (event) => {
  event.preventDefault();
  writeAddress();
  guarded(() => load(true));
});
$("feed").addEventListener("change", () => {
  syncFilters();
  writeAddress();
  guarded(() => load(true));
});
$("more").addEventListener("click", () => guarded(() => load(false)));

await guarded(() => load(true));
