/* Z9 Control Center — A field for text with formatting: bold, lists, links and pictures, shown as they will look. The field answers to the same
 * names as a <textarea> (value, selectionStart, selectionEnd, setRangeText), so that helpers for plain text work on it too. Its "html" is the
 * text with formatting. What the server keeps of that is decided in modules/rmm/z9_ticket_format.py, not here. */
(() => {
  "use strict";

  const { t, esc, ico, toast, press } = window.Z9Core;
  const MAX_PICTURE = 5 * 1024 * 1024;
  const BLOCKS = new Set(["DIV", "P", "UL", "OL", "LI", "BLOCKQUOTE", "PRE", "H1", "H2", "H3", "H4", "H5", "H6", "TABLE", "TBODY", "THEAD", "TR", "HR"]);
  const KEEP = new Set(["P", "DIV", "BR", "B", "STRONG", "I", "EM", "U", "S", "A", "UL", "OL", "LI", "BLOCKQUOTE", "PRE", "CODE", "H1", "H2", "H3", "H4"]);
  const AWAY = new Set(["SCRIPT", "STYLE", "HEAD", "TITLE", "SVG", "MATH", "IFRAME", "OBJECT", "NOSCRIPT", "TEMPLATE", "SELECT", "TEXTAREA", "BUTTON"]);

  const ARTICLE = new Set(["heading", "code", "markdown"]); // for long texts only
  const TOOLS = () => [
    ["heading", "heading", t("edHeading", "Heading")], ["bold", "bold", t("edBold", "Bold")], ["italic", "italic", t("edItalic", "Italic")], ["insertUnorderedList", "list", t("edList", "List")],
    ["insertOrderedList", "listOrdered", t("edNumbers", "Numbered list")], ["code", "code", t("edCode", "Commands or code")], ["link", "link", t("edLink", "Link")], ["picture", "image", t("edPicture", "Picture")],
    ["color", "palette", t("edColor", "Color of the text")], ["removeFormat", "removeFormatting", t("edClear", "Remove formatting")],
    ["markdown", "fileCode", t("edMarkdown", "Paste as Markdown")],
  ];

  // The field as HTML. color: also offer a color for the text. article: also headings, code and Markdown.
  // hint: what stands in the empty field.
  function field({ id, label, rows = 6, color = false, article = false, hint = label }) {
    return `<div class="z9-editor" data-editor>
      <div class="z9-editor-tools" role="toolbar" aria-label="${esc(t("edTools", "Formatting"))}" aria-controls="${id}">
        ${TOOLS().filter(([cmd]) => (color || cmd !== "color") && (article || !ARTICLE.has(cmd))).map(([cmd, icon, name]) => `<button type="button" class="btn xs" data-cmd="${cmd}" title="${esc(name)}" aria-label="${esc(name)}">${ico(icon, 13, true)}</button>`).join("")}
        <input type="file" accept="image/png,image/jpeg,image/gif,image/webp" data-file hidden />${color ? '<input type="color" data-color hidden />' : ""}</div>
      <div id="${id}" class="z9-editor-text z9-rich" contenteditable="true" role="textbox" aria-multiline="true" aria-label="${esc(label)}" data-placeholder="${esc(hint)}" data-i18n-skip style="min-height:${rows * 1.5}em"></div></div>`;
  }

  // --- text and places ------------------------------------------------------------------------------------------------------
  // The text of the field in pieces, each with the node that it comes from. "- " before an item of a list has none.
  function pieces(root) {
    const out = [];
    let at = 0, fresh = true, wait = false;
    const put = (node, text) => { out.push({ node, from: at, text }); at += text.length; };
    const line = () => { if (wait) { put(null, "\n"); wait = false; } };
    const walk = (parent) => {
      for (const node of parent.childNodes) {
        if (node.nodeType === 3) {
          if (!node.data) continue;
          line();
          put(node, node.data.replace(/\u00a0/g, " "));
          fresh = false;
        } else if (node.nodeName === "BR") {
          line();
          const filler = !node.nextSibling && (parent === root || BLOCKS.has(parent.nodeName)); // it only keeps an empty line open
          if (filler) fresh = false;
          else { put(node, "\n"); fresh = true; }
        } else if (node.nodeName === "IMG") {
          line();
          put(node, `[${node.alt || t("edPicture", "Picture")}]`);
          fresh = false;
        } else if (node.nodeType === 1) {
          const block = BLOCKS.has(node.nodeName);
          if (block && !fresh) { wait = true; fresh = true; }
          if (node.nodeName === "LI") {
            line();
            const items = [...parent.children].filter((x) => x.nodeName === "LI");
            put(null, parent.nodeName === "OL" ? `${(Number(parent.getAttribute("start")) || 1) + items.indexOf(node)}. ` : "- ");
            fresh = false;
          }
          walk(node);
          if (block && !fresh) { wait = true; fresh = true; }
        }
      }
    };
    walk(root);
    return out;
  }

  const textOf = (root) => pieces(root).map((p) => p.text).join("");

  // Where this place of the page is in the text.
  function offsetOf(root, node, offset) {
    const all = pieces(root);
    const here = all.find((p) => p.node === node && node.nodeType === 3);
    if (here) return here.from + Math.min(offset, here.text.length);
    const range = document.createRange();
    range.setStart(root, 0);
    range.setEnd(node, offset);
    let at = 0;
    for (const p of all) if (p.node && range.comparePoint(p.node.parentNode, [...p.node.parentNode.childNodes].indexOf(p.node)) <= 0 && !(p.node.parentNode === node && [...node.childNodes].indexOf(p.node) >= offset)) at = p.from + p.text.length;
    return at;
  }

  function placeOf(root, at) {
    const all = pieces(root).filter((p) => p.node);
    const p = all.find((x) => at <= x.from + x.text.length);
    if (!p) return [root, root.childNodes.length];
    if (p.node.nodeType === 3) return [p.node, Math.max(0, at - p.from)];
    return [p.node.parentNode, [...p.node.parentNode.childNodes].indexOf(p.node) + (at > p.from ? 1 : 0)];
  }

  // --- HTML -------------------------------------------------------------------------------------------------------------------
  // Plain text as HTML. Lines that begin with "- " or "1. " become a list: so an AI can write one.
  function fromText(text) {
    let html = "", open = "";
    const list = (tag, start) => { if (open !== tag) { html += `${open ? `</${open}>` : ""}${tag ? `<${tag}${start > 1 ? ` start="${start}"` : ""}>` : ""}`; open = tag; } };
    for (const line of String(text || "").split("\n")) {
      const dot = /^\s*[-*•] (.+)$/.exec(line), number = /^\s*(\d{1,3})[.)] (.+)$/.exec(line);
      if (dot) { list("ul"); html += `<li>${esc(dot[1])}</li>`; }
      else if (number) { list("ol", Number(number[1])); html += `<li>${esc(number[2])}</li>`; }
      else { list(""); html += `<div>${esc(line) || "<br>"}</div>`; }
    }
    list("");
    return text ? html : "";
  }

  // What is pasted brings no styles, and no pictures from the internet.
  function clean(source) {
    const from = new DOMParser().parseFromString(source, "text/html").body;
    const walk = (node) => [...node.childNodes].map((x) => {
      if (x.nodeType === 3) return esc(x.data);
      if (x.nodeType !== 1 || AWAY.has(x.nodeName.toUpperCase())) return "";
      if (x.nodeName === "IMG" && x.dataset.pic && URL.parse?.(x.getAttribute("src"), location.href)?.origin === location.origin) { // cut out here
        return `<img src="${esc(x.getAttribute("src"))}" data-pic="${esc(x.dataset.pic)}" alt="${esc(x.alt)}">`;
      }
      if (x.nodeName === "IMG") return /^data:image\/(png|jpeg|gif|webp);base64,/.test(x.getAttribute("src") || "") ? picture(x.getAttribute("src"), x.alt) : "";
      if (x.nodeName === "BR") return "<br>";
      const inner = walk(x);
      const bold = x.style?.fontWeight, tag = x.nodeName.toLowerCase();
      if (x.nodeName === "B" && bold === "normal") return inner; // Google Docs puts one around everything
      if (x.nodeName === "SPAN" && (bold === "bold" || Number(bold) >= 600)) return `<b>${inner}</b>`;
      if (x.nodeName === "A") { const url = address(x.getAttribute("href")); return url ? `<a href="${esc(url)}">${inner}</a>` : inner; }
      return KEEP.has(x.nodeName) ? `<${tag}>${inner}</${tag}>` : BLOCKS.has(x.nodeName) ? `<div>${inner}</div>` : inner;
    }).join("");
    return walk(from);
  }

  // A web address, mail address or phone number that may be a link, or "". Somebody who types "z9.example" means a web page.
  function address(raw) {
    const url = String(raw || "").trim();
    if (/^(https?:\/\/|mailto:|tel:)\S+$/i.test(url)) return url;
    if (/^[^\s@/:]+@[^\s@/:]+\.[^\s@/:]+$/.test(url)) return `mailto:${url}`;
    return /^[^\s:/]+\.[^\s:/]{2,}([/?#]\S*)?$/.test(url) ? `https://${url}` : "";
  }

  const picture = (src, alt) => `<img src="${esc(src)}" alt="${esc(alt || t("edPicture", "Picture"))}">`;

  // --- the living field --------------------------------------------------------------------------------------------------------
  // max: the most characters. maxPicture: the most bytes. markdown: makes HTML of Markdown, for the button of an article. Returns the field.
  function wake(box, id, { max = 2000, maxPicture = MAX_PICTURE, markdown = null } = {}) {
    const el = box.querySelector(`#${id}`), frame = el.closest("[data-editor]");
    let last = null; // where the cursor was, for a button that takes it away
    const isEmpty = () => !el.textContent && !el.querySelector("img, li, h3, pre"); // a list or heading can be there before its text
    const changed = () => { el.classList.toggle("is-empty", isEmpty()); };
    const typed = () => el.dispatchEvent(new Event("input", { bubbles: true }));
    const range = () => {
      const s = window.getSelection();
      if (s.rangeCount && el.contains(s.getRangeAt(0).commonAncestorContainer)) last = s.getRangeAt(0).cloneRange();
      return last && el.contains(last.commonAncestorContainer) ? last : null;
    };
    const select = (r) => { const s = window.getSelection(); s.removeAllRanges(); s.addRange(r); last = r.cloneRange(); };
    const back = () => {
      const r = range();
      el.focus();
      if (r) select(r);
      else { const end = document.createRange(); end.selectNodeContents(el); end.collapse(false); select(end); }
    };
    const run = (cmd, value) => { back(); document.execCommand("styleWithCSS", false, cmd === "foreColor"); document.execCommand(cmd, false, value); changed(); };
    const edge = (which) => { const r = range(); return r ? offsetOf(el, r[`${which}Container`], r[`${which}Offset`]) : textOf(el).length; };
    const set = (html) => { el.innerHTML = html; last = null; changed(); };

    Object.defineProperties(el, {
      value: { configurable: true, get: () => textOf(el), set: (text) => set(fromText(text)) },
      html: { configurable: true, get: () => (textOf(el).trim() ? el.innerHTML : ""), set },
      selectionStart: { configurable: true, get: () => edge("start") },
      selectionEnd: { configurable: true, get: () => edge("end") },
    });
    el.setRangeText = (text, from, to) => {
      const r = document.createRange();
      r.setStart(...placeOf(el, from));
      r.setEnd(...placeOf(el, to));
      r.deleteContents();
      const node = document.createTextNode(text);
      r.insertNode(node);
      r.setStart(node, text.length);
      r.collapse(true);
      select(r);
      changed();
    };
    // Other words for all of the text, or for a part of it. The pictures stay.
    el.rewrite = (text, from, to) => {
      if (from > 0 || to < textOf(el).length) { el.setRangeText(text.slice(0, max), from, to); return; }
      const pictures = [...el.querySelectorAll("img")];
      for (const p of pictures) text = text.replace(`[${p.alt}]`, "");
      set(fromText(text.trim().slice(0, max)) + pictures.map((p) => p.outerHTML).join(""));
    };

    function addPicture(file) {
      if (!/^image\/(png|jpeg|gif|webp)$/.test(file.type) || file.size > maxPicture) { toast(t("tktErrPicture", "This is no PNG, JPEG, GIF or WebP picture, or it is too large."), "err"); return; }
      const reader = new FileReader();
      reader.onload = () => { run("insertHTML", picture(reader.result, file.name)); typed(); };
      reader.readAsDataURL(file);
    }

    async function addLink() {
      const r = range(), link = r?.startContainer.parentElement?.closest("a");
      const given = await window.Z9UI.prompt(t("edLinkAsk", "Address of the link"), link && el.contains(link) ? link.getAttribute("href") : "");
      if (given === null || given === undefined) return;
      const url = address(given);
      if (!url && given.trim()) { toast(t("edLinkBad", "This is not an address of a web page, an e-mail address or a phone number (tel:)."), "err"); return; }
      if (r) { el.focus(); select(r); } else back();
      if (link && el.contains(link)) { if (url) link.setAttribute("href", url); else link.replaceWith(...link.childNodes); }
      else if (url && window.getSelection().isCollapsed) run("insertHTML", `<a href="${esc(url)}">${esc(given.trim())}</a>`);
      else if (url) run("createLink", url);
      typed();
    }

    // The line with the cursor becomes this kind of block, or plain text again.
    function block(...tags) {
      const at = range()?.startContainer, here = (at?.nodeType === 1 ? at : at?.parentElement)?.closest(tags.join());
      const inside = here && el.contains(here);
      if (inside && here.nodeName === "PRE") leaveCode(here); else run("formatBlock", inside ? "DIV" : tags[0]);
      typed();
    }

    // A browser would put the plain line into the code. So the code ends above it, and begins again below it.
    function leaveCode(pre) {
      const plain = (part) => { part.querySelectorAll("br").forEach((br) => br.replaceWith("\n")); return part.textContent; };
      const r = range(), before = document.createRange();
      before.setStart(pre, 0);
      before.setEnd(r.startContainer, r.startOffset);
      const filler = pre.lastChild?.nodeName === "BR" ? 1 : 0, lines = plain(pre.cloneNode(true)).split("\n");
      if (filler && lines.length > 1) lines.pop(); // the last one only keeps an empty line open
      const n = Math.min(plain(before.cloneContents()).split("\n").length, lines.length) - 1;
      const code = (some) => { const p = document.createElement("pre"); p.textContent = some.join("\n"); return some.length ? [p] : []; };
      const line = document.createElement("div");
      line.append(lines[n] || document.createElement("br"));
      pre.replaceWith(...code(lines.slice(0, n)), line, ...code(lines.slice(n + 1)));
      const end = document.createRange();
      end.selectNodeContents(line);
      end.collapse(!lines[n]);
      el.focus();
      select(end);
    }

    function askMarkdown() {
      const at = range(); // the window takes the cursor away, and gives it back at the beginning
      window.Z9UI.openModal({
        title: t("edMarkdown", "Paste as Markdown"), icon: "fileText", maxWidth: "640px",
        bodyHtml: `<label class="hint" for="${id}-md" style="display:block;margin:0 0 8px">${esc(t("edMarkdownHint", "Paste Markdown here or choose a file. It goes into the text where the cursor is, with its formatting."))}</label>
          <textarea id="${id}-md" rows="14" maxlength="${max}" data-i18n-skip spellcheck="false" style="width:100%;font-family:ui-monospace,Consolas,monospace;font-size:12px"></textarea>`,
        footerHtml: `<button type="button" class="btn xs" data-md-file style="margin-inline-end:auto">${esc(t("filesPickFiles", "Choose files…"))}</button><input type="file" accept=".md,.markdown,.txt,text/markdown,text/plain" hidden /><button type="button" class="btn xs" data-md-no>${esc(t("cancelBtn", "Cancel"))}</button><button type="button" class="btn xs primary" data-md-yes>${esc(t("edInsert", "Insert"))}</button>`,
        onMount: (bd, close) => {
          const area = bd.querySelector("textarea"), from = bd.querySelector("input[type=file]");
          bd.querySelector("[data-md-file]").addEventListener("click", () => from.click());
          from.addEventListener("change", async () => {
            const text = from.files[0] ? await from.files[0].text() : "";
            from.value = "";
            if (text.length > max) toast(t("psaErrValueLong", "This value is too long: the limit is {max} characters.", { max }), "err");
            else if (text) area.value = text;
          });
          bd.querySelector("[data-md-no]").addEventListener("click", close);
          press(bd.querySelector("[data-md-yes]"), async () => {
            if (!area.value.trim()) { area.focus(); return; }
            if (area.value.length + textOf(el).length > max) throw new Error(t("psaErrValueLong", "This value is too long: the limit is {max} characters.", { max }));
            const html = await markdown(area.value);
            close();
            if (at) { el.focus(); select(at); }
            if (textOf(el).trim()) run("insertHTML", html); else el.html = html;
            typed();
          });
          area.focus();
        },
      });
    }

    frame.addEventListener("mousedown", (e) => { if (e.target.closest("[data-cmd]")) e.preventDefault(); }); // the field keeps the cursor
    const file = frame.querySelector("[data-file]"), color = frame.querySelector("[data-color]");
    frame.querySelectorAll("[data-cmd]").forEach((b) => b.addEventListener("click", () => {
      const cmd = b.dataset.cmd;
      range();
      if (cmd === "picture") file.click();
      else if (cmd === "color") color.click();
      else if (cmd === "link") addLink();
      else if (cmd === "heading") block("H3", "H4");
      else if (cmd === "code") block("PRE");
      else if (cmd === "markdown") askMarkdown();
      else {
        run(cmd);
        if (cmd === "removeFormat") run("unlink");
        typed();
      }
    }));
    file.addEventListener("change", () => { if (file.files[0]) addPicture(file.files[0]); file.value = ""; });
    color?.addEventListener("change", () => { run("foreColor", color.value); typed(); });

    el.addEventListener("beforeinput", (e) => {
      if (e.inputType.startsWith("insert") && e.inputType !== "insertFromPaste" && window.getSelection().isCollapsed && textOf(el).length >= max) e.preventDefault();
    });
    el.addEventListener("paste", (e) => {
      e.preventDefault();
      const data = e.clipboardData, html = data.getData("text/html"), plain = data.getData("text/plain");
      const shot = [...data.files].find((f) => f.type.startsWith("image/"));
      if (shot && !plain) { addPicture(shot); return; }
      const room = max - textOf(el).length + String(window.getSelection()).length;
      if (html && plain.length <= room) run("insertHTML", clean(html));
      else run("insertText", plain.slice(0, Math.max(0, room)));
      typed();
    });
    el.addEventListener("drop", (e) => {
      const files = [...e.dataTransfer.files];
      e.preventDefault(); // else the page would be left for the file, or foreign formatting would come in
      if (files.length === 1 && files[0].type.startsWith("image/")) addPicture(files[0]);
      else if (files.length) frame.dispatchEvent(new CustomEvent("z9:files", { detail: files })); // for whoever takes files
      else { run("insertText", e.dataTransfer.getData("text/plain").slice(0, Math.max(0, max - textOf(el).length))); typed(); }
    });
    el.addEventListener("keyup", range);
    el.addEventListener("mouseup", range);
    el.addEventListener("blur", range);
    el.addEventListener("input", () => { if (isEmpty()) el.innerHTML = ""; changed(); });
    document.execCommand("defaultParagraphSeparator", false, "div");
    changed();
    return el;
  }

  window.Z9TextEditor = { field, wake, fromText };
})();
