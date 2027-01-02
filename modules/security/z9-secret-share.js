/* Z9 Control Center — Password manager: the page that a one-time link opens (secret-share.html), for people without an account. The key is in the part
 * of the address after "#", which a browser does not send. Looking at the page uses up no view, only the button does. */
(async () => {
  "use strict";

  const I18N = window.Z9I18n, C = window.Z9PasswordsCrypto;
  const t = (k, fb, p) => I18N.t(`ui.${k}`, fb).replace(/\{(\w+)\}/g, (m, x) => p?.[x] ?? m);
  const el = (id) => document.getElementById(id);
  const say = (text) => { el("text").textContent = text; };
  const id = new URLSearchParams(location.search).get("id") || "", key = location.hash.slice(1).trim();

  // The language chosen in Z9, or the first one of the browser that there is a file for.
  let kept = "";
  try { kept = localStorage.getItem("z9_lang_v1") || ""; } catch (_) { /* none */ }
  for (const tag of (kept ? [kept] : navigator.languages || []).flatMap((x) => [x.toLowerCase(), x.toLowerCase().split("-")[0]])) {
    if (tag === "en" || (/^[a-z]{2,3}(-[a-z]{2})?$/.test(tag) && await I18N.loadLangPack(tag))) { I18N.setLang(tag, { silent: true }); document.documentElement.lang = tag; break; }
  }

  const title = t("pwLinkTitle", "Somebody has sent you a secret");
  document.title = `${title} · Z9`;
  el("title").textContent = title;
  const gone = () => say(t("pwLinkGone", "This link no longer works. It has expired, was used up, or was revoked."));
  if (!C.isSecure()) { say(t("pwLinkHttps", "This page only works over HTTPS: your browser needs that to decrypt the secret.")); return; }
  // Before a view is used up: a link that lost its end in a mail still works once it is copied whole.
  if (!id || !/^[\w-]{43}$/.test(key)) { say(t("pwLinkCut", "This link is not complete. Copy all of it, also the part after #.")); return; }

  const ask = async (url, opts) => {
    const r = await fetch(url, opts), j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error_key ? t(j.error_key, j.error, j.error_params) : `HTTP ${r.status}`);
    return j;
  };
  const fail = (e) => say(e.message);
  const meta = await ask(`/api/passwords/share/meta?id=${encodeURIComponent(id)}`).catch((e) => { fail(e); return null; });
  if (!meta) return;
  if (!meta.available) { gone(); return; }
  const left = (n) => t("pwLinkLeft", "It can be shown {n} more times.", { n });
  say([meta.note, meta.remainingViews > 1 ? left(meta.remainingViews) : t("pwLinkOnce", "It can be shown once. Your browser decrypts it.")].filter(Boolean).join(" — "));
  const go = el("go");
  go.textContent = t("pwReveal", "Reveal");
  go.hidden = false;
  go.addEventListener("click", async () => {
    go.disabled = true;
    try {
      const got = await ask("/api/passwords/share/claim", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id }) });
      const { secret } = await C.decryptOneTimeShare(got.ciphertext, got.iv, key).catch(() => { throw new Error(t("pwLinkKey", "The end of this link does not fit the secret. Ask for a new link.")); });
      el("secret").textContent = secret;
      el("secret").hidden = false;
      say(got.remainingViews ? left(got.remainingViews) : t("pwLinkLast", "That was the last time. The secret is deleted from the server: copy it now."));
      const copy = go.cloneNode();
      copy.disabled = false;
      copy.textContent = t("copyBtn", "Copy");
      copy.addEventListener("click", async () => {
        try { await navigator.clipboard.writeText(secret); copy.textContent = t("copiedLabel", "Copied"); } catch (_) { getSelection().selectAllChildren(el("secret")); }
      });
      go.replaceWith(copy);
    } catch (e) { fail(e); go.disabled = false; }
  });
})();
