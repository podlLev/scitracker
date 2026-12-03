// Shared code of every page: the API client, the session, the header and footer, cards.
// Everything that comes from the server (titles come from arXiv and Crossref!) is put into
// the page with textContent, never as HTML.

export const API = "/api/v1";
const TOKEN_KEY = "scitracker.token";
export const STATUS_LABELS = { to_read: "Хочу прочитати", reading: "Читаю", done: "Прочитано" };
export const session = { token: null, user: null };

export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value === true) node.setAttribute(key, "");
    else if (value !== false && value != null) node.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child != null && child !== false) node.append(child);
  }
  return node;
}

export const $ = (id) => document.getElementById(id);

function storage(action, value) {
  try {
    if (action === "get") return sessionStorage.getItem(TOKEN_KEY);
    if (action === "set") sessionStorage.setItem(TOKEN_KEY, value);
    if (action === "clear") sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    // storage may be blocked: the session then lasts until the page is left
  }
  return null;
}

// ----- notifications ------------------------------------------------------------------------

export function flash(message, kind = "ok") {
  let box = $("toasts");
  if (!box) {
    box = h("div", { class: "toasts", id: "toasts", "aria-live": "polite" });
    document.body.append(box);
  }
  const toast = h("div", { class: `toast ${kind === "error" ? "error" : ""}`, role: "status" }, message);
  box.append(toast);
  setTimeout(() => toast.remove(), kind === "error" ? 8000 : 3500);
}

export async function guarded(action) {
  try {
    return await action();
  } catch (error) {
    flash(error.message, "error");
    return undefined;
  }
}

// ----- API ----------------------------------------------------------------------------------

export class ApiError extends Error {
  constructor(status, problem) {
    super(problem?.detail || problem?.title || `Помилка ${status}`);
    this.status = status;
  }
}

export function loginUrl(next = `${location.pathname}${location.search}`) {
  return `/login?next=${encodeURIComponent(next)}`;
}

export async function api(path, { method = "GET", body, auth = true, withStatus = false } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (auth && session.token) headers.Authorization = `Bearer ${session.token}`;
  let response;
  try {
    response = await fetch(`${API}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, { detail: "Немає зв'язку із сервером." });
  }
  if (response.status === 204) return withStatus ? { status: 204, data: null } : null;
  let data = null;
  try {
    data = await response.json();
  } catch {
    // an empty or non-JSON body: the status code alone is reported
  }
  if (!response.ok) {
    if (response.status === 401 && session.user) {
      endSession();
      location.assign(loginUrl());
    }
    if (response.status === 422 && Array.isArray(data?.errors) && data.errors.length) {
      throw new ApiError(422, { detail: data.errors.map((e) => e.message).join("; ") });
    }
    throw new ApiError(response.status, data);
  }
  return withStatus ? { status: response.status, data } : data;
}

export function query(params) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== "" && value != null) search.set(key, value);
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

// ----- session ------------------------------------------------------------------------------

export function endSession() {
  session.token = null;
  session.user = null;
  storage("clear");
}

export async function signIn(token) {
  session.token = token;
  try {
    session.user = await api("/me");
  } catch (error) {
    endSession();
    throw error;
  }
  storage("set", token);
}

// Restores the session, draws the header and footer. Returns false if the page needs a
// signed-in user and the browser is being sent to the login page.
export async function start({ auth = "optional" } = {}) {
  const saved = storage("get");
  if (saved) {
    try {
      await signIn(saved);
    } catch {
      endSession();
    }
  }
  if (auth === "required" && !session.user) {
    location.replace(loginUrl());
    return false;
  }
  drawChrome();
  return true;
}

const NAV = [
  ["/", "Головна"],
  ["/catalog", "Каталог"],
  ["/my", "Мій список"],
  ["/analytics", "Аналітика"],
];

function drawChrome() {
  const here = location.pathname.replace(/\/$/, "") || "/";
  const who = h("div", { class: "who" });
  if (session.user) {
    who.append(
      h("span", {}, session.user.email + (session.user.role === "admin" ? " (адмін)" : "")),
      h("button", {
        type: "button", class: "small",
        onclick: () => { endSession(); location.assign("/"); },
      }, "Вийти"),
    );
  } else {
    who.append(h("a", { class: "btn small primary", href: loginUrl() }, "Увійти"));
  }
  $("site-header").replaceChildren(h(
    "div", { class: "wrap bar" },
    h("a", { class: "brand", href: "/" }, brandIcon(), "scitracker"),
    h("nav", { class: "nav", "aria-label": "Основна навігація" },
      NAV.map(([href, label]) => h("a", { href, "aria-current": href === here ? "page" : null }, label))),
    who,
  ));
  $("site-footer").replaceChildren(h(
    "div", { class: "wrap" },
    h("span", {}, "scitracker: трекер наукових публікацій з arXiv і Crossref"),
    h("nav", {},
      h("a", { href: "/docs" }, "Документація API"),
      h("a", { href: "https://github.com/podlLev/scitracker", target: "_blank", rel: "noopener noreferrer" }, "GitHub")),
  ));
}

function brandIcon() {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", "24");
  svg.setAttribute("height", "24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", "M4 5a2 2 0 0 1 2-2h12v16H6a2 2 0 0 0-2 2zM4 21V5M9 8h5M9 12h5");
  svg.append(path);
  return svg;
}

// ----- formatting and links -----------------------------------------------------------------

export function safeUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : null;
  } catch {
    return null;
  }
}

export const formatDate = (value) => (value ? new Date(value).toLocaleDateString("uk-UA") : "");
export const formatDateTime = (value) =>
  new Date(value).toLocaleString("uk-UA", { dateStyle: "short", timeStyle: "short" });

export function publicationUrl(id) {
  return `/publication?id=${encodeURIComponent(id)}`;
}

export function externalLinks(publication) {
  const links = [];
  const url = publication.url && safeUrl(publication.url);
  const attrs = { target: "_blank", rel: "noopener noreferrer" };
  if (url) links.push(h("a", { href: url, ...attrs }, "Джерело"));
  if (publication.arxiv_id) {
    links.push(h("a", { href: `https://arxiv.org/abs/${encodeURIComponent(publication.arxiv_id)}`, ...attrs },
      `arXiv:${publication.arxiv_id}`));
  }
  if (publication.doi) {
    links.push(h("a", { href: `https://doi.org/${encodeURI(publication.doi)}`, ...attrs }, `DOI ${publication.doi}`));
  }
  return h("div", { class: "links" }, links);
}

export function authorsLine(publication, limit = 6) {
  const names = publication.authors.slice(0, limit).join(", ");
  return names + (publication.authors.length > limit ? " та ін." : "");
}

export function metaLine(publication) {
  return [authorsLine(publication), formatDate(publication.published_on)].filter(Boolean).join(" · ");
}

export function publicationCard(publication, extra) {
  return h(
    "article", { class: "card" },
    h("h3", {}, h("a", { href: publicationUrl(publication.id) }, publication.title)),
    h("p", { class: "meta" }, metaLine(publication)),
    publication.abstract ? h("p", { class: "abstract clamp" }, publication.abstract) : null,
    h("div", { class: "spread" }, externalLinks(publication), extra),
  );
}

// "Add to my list": a button for a signed-in user, a link to the login page for a guest.
export function addToListControl(publication, onAdded) {
  if (!session.user) {
    return h("a", { class: "btn small", href: loginUrl() }, "Увійдіть, щоб додати");
  }
  const button = h("button", { type: "button", class: "small primary" }, "Додати до списку");
  button.addEventListener("click", () => guarded(async () => {
    button.disabled = true;
    try {
      const { status, data } = await api("/reading-list", {
        method: "POST", body: { publication_id: publication.id }, withStatus: true,
      });
      flash(status === 201
        ? "Додано до вашого списку."
        : `Вже у списку, статус: ${STATUS_LABELS[data.status]}.`);
      if (onAdded) onAdded(data);
    } finally {
      button.disabled = false;
    }
  }));
  return button;
}
