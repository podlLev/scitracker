import { $, guarded, api, flash, signIn, start, session } from "/ui/js/common.js";

await start();

const params = new URLSearchParams(location.search);
// only a path on this site is accepted as the place to go next
const rawNext = params.get("next") ?? "/";
const next = rawNext.startsWith("/") && !rawNext.startsWith("//") ? rawNext : "/";
if (session.user) location.replace(next);

let mode = params.get("mode") === "register" ? "register" : "login";

function drawMode() {
  const registering = mode === "register";
  $("mode-login").setAttribute("aria-pressed", String(!registering));
  $("mode-register").setAttribute("aria-pressed", String(registering));
  $("submit").textContent = registering ? "Створити акаунт" : "Увійти";
  $("hint").hidden = !registering;
  $("password").setAttribute("autocomplete", registering ? "new-password" : "current-password");
  document.title = `${registering ? "Реєстрація" : "Вхід"} · scitracker`;
}

$("mode-login").addEventListener("click", () => { mode = "login"; drawMode(); });
$("mode-register").addEventListener("click", () => { mode = "register"; drawMode(); });
drawMode();

$("form").addEventListener("submit", (event) => {
  event.preventDefault();
  guarded(async () => {
    const body = { email: $("email").value.trim(), password: $("password").value };
    if (mode === "register") await api("/auth/register", { method: "POST", body, auth: false });
    const login = await api("/auth/login", { method: "POST", body, auth: false });
    $("password").value = "";
    await signIn(login.access_token);
    flash(mode === "register" ? "Акаунт створено." : "Ви увійшли.");
    location.assign(next);
  });
});
