/* Z9 Control Center — The file manager of an endpoint (lannoc_file_relay.py): this computer on the left, the endpoint on the right. */
(() => {
  "use strict";

  const { t, esc, ico, toast, errorFrom, postJson, postConfirmed, saveFile } = window.LanMapCore;
  const API = "/api/v56/rmm-agent/fs/";

  const fmtSize = (n) => (n >= 1073741824 ? (n / 1073741824).toFixed(1) + " GB" : n >= 1048576 ? (n / 1048576).toFixed(1) + " MB" : n >= 1024 ? Math.round(n / 1024) + " KB" : n + " B");
  const b64 = (buf) => {
    const u = new Uint8Array(buf);
    let s = "";
    for (let i = 0; i < u.length; i += 32768) s += String.fromCharCode.apply(null, u.subarray(i, i + 32768));
    return btoa(s);
  };
  const unb64 = (text) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
  const b64Bytes = (text) => (text.length * 3) / 4 - (text.endsWith("==") ? 2 : text.endsWith("=") ? 1 : 0);

  // Folder names of one computer. "" is the list of its drives.
  function pathsOf(windows) {
    const sep = windows ? "\\" : "/";
    const isDrive = (p) => /^[A-Za-z]:\\$/.test(p);
    return {
      join: (dir, name) => (!dir ? name : dir.endsWith(sep) ? dir + name : dir + sep + name),
      parent(path) {
        const p = path.length > 1 && path.endsWith(sep) && !isDrive(path) ? path.slice(0, -1) : path;
        const i = p.lastIndexOf(sep);
        if (isDrive(p) || p === "/" || i < 0) return "";
        const up = p.slice(0, i) || "/";
        return /^[A-Za-z]:$/.test(up) ? up + "\\" : up;
      },
    };
  }

  // Where the files of the person at the endpoint are, as far as its last report tells who that is.
  function placesOf(ag) {
    const tel = ag.telemetry || {};
    const nameOf = (u) => String(typeof u === "string" ? u : u?.name || "");
    const accounts = Array.isArray(tel.user_accounts) ? tel.user_accounts : [];
    const person = (u) => nameOf(u) && !/^(administrator|guest|defaultaccount|wdagutilityaccount|wsiaccount|system|local service|network service)$/i.test(nameOf(u));
    const user = (nameOf(tel.logged_in_users?.[0]) || nameOf(accounts.find((u) => u?.active)) || nameOf(accounts.find(person))).replace(/^.*\\/, "").trim();
    const os = String(ag.os || "").toLowerCase();
    if (os === "windows") {
      const home = `C:\\Users\\${user || "Public"}`;
      return { home, desktop: `${home}\\Desktop` };
    }
    const all = os === "darwin" || os === "macos" ? "/Users" : "/home";
    const home = user === "root" && all === "/home" ? "/root" : user ? `${all}/${user}` : all;
    return { home, desktop: user ? `${home}/Desktop` : home };
  }

  const CSS = `
    .v69fm{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);gap:8px;align-items:stretch}
    .v69fm-col{border:1px solid var(--border);border-radius:8px;display:flex;flex-direction:column;min-height:0;height:min(64vh,620px);overflow:hidden}
    .v69fm-head{display:flex;gap:6px;align-items:center;padding:6px;border-bottom:1px solid var(--border);flex-wrap:wrap}
    .v69fm-head input{flex:1;min-width:120px;font-size:12px;padding:3px 6px}
    .v69fm-tree{border-bottom:1px solid var(--border);background:var(--panel2);padding:4px 6px;display:flex;flex-wrap:wrap;gap:4px;max-height:74px;overflow-y:auto;font-size:11.5px}
    .v69fm-tbtn{border:1px solid var(--border);background:var(--panel);color:var(--text);border-radius:5px;padding:2px 7px;cursor:pointer;font-size:11px;display:inline-flex;align-items:center;gap:4px;white-space:nowrap}
    .v69fm-tbtn:hover,.v69fm-tbtn.act{border-color:var(--accent,#38bdf8);background:rgba(56,189,248,.14)}
    .v69fm-cols{display:grid;grid-template-columns:20px minmax(0,1fr) 74px 86px 112px;gap:6px;padding:4px 8px;border-bottom:1px solid var(--border);background:var(--panel2);font-size:11px;font-weight:600;color:var(--muted);user-select:none}
    .v69fm-cols span[data-sort]{cursor:pointer}
    .v69fm-cols span[data-sort]:hover{color:var(--text)}
    .v69fm-list{overflow:auto;flex:1;font-size:12px}
    .v69fm-row{display:grid;grid-template-columns:20px minmax(0,1fr) 74px 86px 112px;gap:6px;padding:3px 8px;cursor:pointer;align-items:center;user-select:none}
    .v69fm-row:hover{background:var(--panel2)}
    .v69fm-row.sel{background:rgba(56,189,248,.18)}
    .v69fm-row span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .v69fm-row .sz,.v69fm-row .tm{color:var(--muted);font-size:11px;text-align:right}
    .v69fm-row .ft{color:var(--muted);font-size:11px}
    .v69fm-foot{border-top:1px solid var(--border);padding:4px 8px;font-size:11px;color:var(--muted);background:var(--panel2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .v69fm-mid{display:flex;flex-direction:column;justify-content:center;gap:10px}
    .v69fm-mid .btn{font-size:18px;padding:8px 12px}
    @media (max-width:760px){.v69fm{grid-template-columns:1fr}.v69fm-mid{flex-direction:row;justify-content:center}.v69fm-col{height:44vh}}`;

  const columnHtml = (side, head) => `
    <div class="v69fm-col" data-side="${side}">
      <div class="v69fm-head">${head}</div>
      <div class="v69fm-tree" style="display:none"></div>
      <div class="v69fm-cols">
        <span></span>
        <span data-sort="name">${esc(t("v79FmColFilename", "Filename"))}</span>
        <span data-sort="size" style="text-align:right">${esc(t("v79FmColSize", "Filesize"))}</span>
        <span data-sort="type">${esc(t("v79FmColType", "Filetype"))}</span>
        <span data-sort="mtime" style="text-align:right">${esc(t("v79FmColMod", "Last modified"))}</span>
      </div>
      <div class="v69fm-list" id="v69fm-${side}list"></div>
      <div class="v69fm-foot"></div>
    </div>`;

  function typeOf(e) {
    if (e.dir) return t("v79FmFolderType", "File folder");
    const m = String(e.name || "").match(/\.([A-Za-z0-9]{1,8})$/);
    return `${m ? `${m[1].toUpperCase()} ` : ""}${t("v79FmFileType", "File")}`;
  }

  // One side of the window: a sorted list with the selection of a file manager (click, Ctrl-click, Shift-click).
  function column(el, { onOpen, onUp, onPlace }) {
    const list = el.querySelector(".v69fm-list"), tree = el.querySelector(".v69fm-tree");
    let entries = [], rows = [], up = false, sort = { k: "name", d: 1 }, last = -1;
    const by = {
      name: (a, b) => String(a.name).localeCompare(String(b.name), undefined, { numeric: true, sensitivity: "base" }),
      size: (a, b) => (a.size || 0) - (b.size || 0),
      mtime: (a, b) => (a.mtime || 0) - (b.mtime || 0),
      type: (a, b) => typeOf(a).localeCompare(typeOf(b)),
    };
    const rowHtml = (e) => (e.parent
      ? `<div class="v69fm-row"><span>${ico("folder", 12)}</span><span>..</span></div>`
      : `<div class="v69fm-row"><span>${ico(e.dir ? "folder" : "file", 12)}</span><span title="${esc(e.name)}">${esc(e.name)}</span><span class="sz">${e.dir ? "" : fmtSize(e.size || 0)}</span><span class="ft">${esc(typeOf(e))}</span><span class="tm">${e.mtime ? esc(window.LanMapI18n.formatTs(e.mtime)) : ""}</span></div>`);
    function draw() {
      rows = entries.slice().sort((a, b) => (a.dir !== b.dir ? (a.dir ? -1 : 1) : by[sort.k](a, b) * sort.d));
      if (up) rows.unshift({ parent: true });
      last = -1;
      list.innerHTML = rows.map(rowHtml).join("") + (entries.length ? "" : `<div class="hint" style="padding:10px">${esc(t("v69FmEmpty", "Empty folder"))}</div>`);
      const files = entries.filter((e) => !e.dir);
      el.querySelector(".v69fm-foot").textContent = `${files.length} ${t("v79FmFilesWord", "files")} · ${entries.length - files.length} ${t("v79FmDirsWord", "directories")} · ${fmtSize(files.reduce((n, e) => n + (Number(e.size) || 0), 0))}`;
    }
    const rowEls = () => [...list.querySelectorAll(".v69fm-row")];
    const at = (ev) => rowEls().indexOf(ev.target.closest(".v69fm-row"));
    list.addEventListener("click", (ev) => {
      const i = at(ev);
      if (i < 0 || rows[i].parent) return;
      const [a, b] = ev.shiftKey && last >= 0 ? [Math.min(last, i), Math.max(last, i)] : [i, i];
      const one = !ev.shiftKey && (ev.ctrlKey || ev.metaKey);
      rowEls().forEach((r, j) => {
        if (one) { if (j === i) r.classList.toggle("sel"); }
        else r.classList.toggle("sel", j >= a && j <= b && !rows[j].parent);
      });
      last = i;
    });
    list.addEventListener("dblclick", (ev) => {
      const e = rows[at(ev)];
      if (e?.parent) onUp();
      else if (e?.dir) onOpen(e);
    });
    el.querySelector(".v69fm-cols").addEventListener("click", (ev) => {
      const k = ev.target.dataset.sort;
      if (!k) return;
      sort = { k, d: sort.k === k ? -sort.d : 1 };
      draw();
    });
    tree.addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-path]");
      if (b) onPlace(b.dataset.path);
    });
    return {
      list,
      show(newEntries, hasUp) { entries = newEntries; up = hasUp; draw(); },
      selected: () => rowEls().map((r, i) => (r.classList.contains("sel") ? rows[i] : null)).filter(Boolean),
      selectAll() { rowEls().forEach((r) => r.classList.add("sel")); },
      // The buttons above the list: [icon, text, folder].
      places(items) {
        tree.innerHTML = items.map(([icon, text, path]) => `<button type="button" class="v69fm-tbtn" data-path="${esc(path)}">${ico(icon, 11)} ${esc(text)}</button>`).join("");
        tree.style.display = "";
      },
      mark(dir) { tree.querySelectorAll("[data-path]").forEach((b) => b.classList.toggle("act", b.dataset.path.toLowerCase() === dir.toLowerCase())); },
    };
  }

  const quickPlaces = (home, paths, windows) => [
    ...(home ? [
      ["monitor", t("v79FmDesktop", "Desktop"), paths.join(home, "Desktop")],
      ["fileText", t("v79FmDocuments", "Documents"), paths.join(home, "Documents")],
      ["download", t("v79FmDownloads", "Downloads"), paths.join(home, "Downloads")],
    ] : []),
    ["cpu", windows ? t("v79FmThisPc", "This PC") : "/", ""],
  ];
  const drives = (entries) => entries.filter((e) => e.dir).map((e) => ["hardDrive", e.name, e.name]);

  // files: File objects to send, already chosen; remoteDir: the folder to begin in.
  async function open(ag, files = [], remoteDir = "") {
    const host = ag.hostname || ag.agent_id;
    let res;
    try { res = await postConfirmed(`${API}start`, { agent_id: ag.agent_id }, `${t("v69FmTitle", "Files")} (${host})`); }
    catch (e) { toast(e.message, "err"); return; }
    if (!res) return;

    const CHUNK = res.chunk || 524288;
    const isWin = res.os === "windows", linux = !isWin && !/^(darwin|mac)/i.test(ag.os || "");
    const paths = pathsOf(isWin);
    const canPickDir = typeof window.showDirectoryPicker === "function";
    let alive = true;
    async function ask(op, args = {}) {
      const r = await postJson(`${API}request`, { session_id: res.session_id, op, ...args });
      if (!r.ok) throw errorFrom(r);
      return r;
    }

    const el = document.createElement("div");
    el.style.cssText = "display:flex;flex-direction:column;gap:8px;width:100%;min-width:0;box-sizing:border-box";
    el.innerHTML = `<style>${CSS}</style>
      <div class="v69fm">
        ${columnHtml("l", `<strong style="font-size:12px">${ico("monitor", 12)} ${esc(t("v69FmLocal", "This computer"))}</strong>
          <span id="v79-comp-badge" class="v24-pill ok" style="display:none;font-size:10px"></span>
          ${canPickDir ? `<button type="button" class="btn xs" id="v69fm-lpick">${esc(t("v69FmOpenFolder", "Open folder…"))}</button>` : ""}
          <button type="button" class="btn xs" id="v69fm-lup" ${canPickDir ? "" : 'style="display:none"'} title="${esc(t("v69FmUp", "Up"))}">↑</button>
          <label class="btn xs" style="cursor:pointer">${esc(t("v69FmPickFiles", "Choose files…"))}<input type="file" id="v69fm-lfiles" multiple style="display:none"></label>
          <button type="button" class="btn xs" id="v79-comp-btn" style="display:none" title="${esc(t("v79CompBtnTip", "Install the non-enrolled Tech Companion helper to browse full local drives over HTTP (not needed if Z9 Control Center Agent is already installed)"))}">${ico("download", 11)} ${esc(t("v79CompBtn", "Tech Companion"))}</button>
          <span class="hint" id="v69fm-lpath" style="margin:0;font-size:11px;flex-basis:100%"></span>`)}
        <div class="v69fm-mid">
          <button type="button" class="btn" id="v69fm-up" title="${esc(t("v69FmSendTip", "Copy the selected files from this computer to the open remote folder"))}">→</button>
          <button type="button" class="btn" id="v69fm-down" title="${esc(t("v69FmGetTip", "Copy the selected remote files to this computer"))}">←</button>
        </div>
        ${columnHtml("r", `<strong style="font-size:12px">${ico("server", 12)} ${esc(host)}</strong>
          <button type="button" class="btn xs" id="v69fm-rup" title="${esc(t("v69FmUp", "Up"))}">↑</button>
          <input type="text" id="v69fm-rpath" spellcheck="false" placeholder="${esc(isWin ? "C:\\Users" : "/home")}">
          <button type="button" class="btn xs" id="v69fm-rgo">${esc(t("v69FmGo", "Open"))}</button>
          <button type="button" class="btn xs" id="v69fm-rmk">${esc(t("v69FmNewFolder", "New folder"))}</button>`)}
      </div>
      <div style="display:flex;align-items:center;gap:8px">
        <progress id="v69fm-prog" max="1" value="0" style="flex:1;height:10px;display:none"></progress>
        <span class="hint" id="v69fm-st" role="status" style="margin:0;font-size:11.5px"></span>
      </div>
      <div class="hint" style="font-size:11px;margin:0">${esc(canPickDir ? t("v69FmHint", "Click to select, Ctrl/Shift-click for several, double-click a folder to open it. Files are copied, never moved or deleted; every copy is written to the RMM audit log.") : (!window.isSecureContext ? t("v69FmHintHttp", "Opening local folders requires HTTPS (or localhost). Over plain HTTP, choose files to send and downloaded files go to your Downloads folder. Every copy is written to the RMM audit log.") : t("v69FmHintNoDir", "This browser cannot open local folders: choose files to send, and files you copy here go to your Downloads folder. Every copy is written to the RMM audit log.")))}</div>`;
    const $ = (id) => el.querySelector(`#${id}`);
    const prog = $("v69fm-prog");
    const status = (msg, bad) => { $("v69fm-st").textContent = msg; $("v69fm-st").style.color = bad ? "var(--danger,#ef4444)" : ""; };

    // --- The endpoint ---
    let rDir = "", rLoads = 0, connected = false;
    const right = column(el.querySelector('[data-side="r"]'), {
      onOpen: (e) => openRemote(paths.join(rDir, e.name)),
      onUp: () => openRemote(paths.parent(rDir)),
      onPlace: (dir) => openRemote(dir),
    });
    const quick = quickPlaces(placesOf(ag).home, paths, isWin);
    right.places(quick);
    // orDrives: show the drives when the folder can't be opened. said: the line to leave under the lists.
    async function openRemote(dir, { orDrives = false, said = "" } = {}) {
      const mine = ++rLoads; // an answer for a folder that the user has left again is not shown
      const gone = () => !alive || mine !== rLoads;
      status(connected ? t("v69FmLoading", "Loading…") : t("v69FmConnecting", "Starting the file helper on the endpoint (can take 20–30 seconds)…"));
      let r;
      try { r = await ask(dir ? "list" : "roots", dir ? { path: dir } : {}); }
      catch (e) {
        if (gone()) return;
        if (!connected && e.data?.pending) setTimeout(() => { if (!gone()) openRemote(dir, { orDrives, said }); }, 3000);
        else if (orDrives && dir) openRemote("");
        else status(e.message, true);
        return;
      }
      if (gone()) return;
      connected = true;
      rDir = dir;
      const entries = r.entries || [], total = Number(r.total || 0);
      if (!dir && entries.length) right.places([...quick, ...drives(entries)]);
      $("v69fm-rpath").value = dir;
      right.show(entries, Boolean(dir));
      right.mark(dir);
      status(said || (total > entries.length ? t("fmListCut", "Only the first {n} of {total} items are shown.", { n: entries.length, total })
        : dir ? `${entries.length} ${t("v69FmItems", "items")}` : t("v69FmReady", "Connected. Double-click a drive or folder to open it.")));
    }
    $("v69fm-rup").addEventListener("click", () => openRemote(paths.parent(rDir)));
    $("v69fm-rgo").addEventListener("click", () => openRemote($("v69fm-rpath").value.trim()));
    $("v69fm-rpath").addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); openRemote(ev.target.value.trim()); } });
    $("v69fm-rmk").addEventListener("click", async () => {
      const dir = rDir;
      if (!dir) { status(t("v69FmOpenFirst", "Open a remote folder first."), true); return; }
      const name = String((await window.LanMapUI.prompt(t("v69FmNewFolderQ", "Name of the new folder:"), "", { title: t("v69FmNewFolder", "New folder") })) || "").trim();
      if (!name) return;
      if (/[\\/]/.test(name)) { status(t("fmErrName", "The name of a folder can't contain / or \\."), true); return; }
      try { await ask("mkdir", { path: paths.join(dir, name) }); if (rDir === dir) openRemote(dir); } catch (e) { status(e.message, true); }
    });

    // --- This computer. What the list shows: "companion" (a folder through the Tech Companion), "folder" (one opened in
    // the browser), "files" (chosen files) or "" (nothing yet). Copies come from and go to what is shown. ---
    const comp = window.LanMapTechCompanion;
    let mode = "", cPaths = null, cDir = "", cWin = false, stack = [], lLoads = 0;
    const left = column(el.querySelector('[data-side="l"]'), {
      onOpen: (e) => (mode === "companion" ? openCompanion(cPaths.join(cDir, e.name)) : openHandles([...stack, e.handle])),
      onUp: upLocal,
      onPlace: (dir) => openCompanion(dir),
    });
    function showLocal(newMode, entries, title, hasUp) {
      mode = newMode;
      $("v69fm-lpath").textContent = title;
      left.show(entries, hasUp);
      left.mark(mode === "companion" ? cDir : "\0");
    }
    async function openCompanion(dir) {
      const mine = ++lLoads;
      let entries;
      try { entries = await comp.list(dir); } catch (e) { status(e.message, true); return; }
      if (mine !== lLoads) return;
      cDir = dir;
      showLocal("companion", entries, dir || (cWin ? t("v79FmThisPc", "This PC") : "/"), Boolean(dir));
    }
    async function openHandles(handles) {
      const mine = ++lLoads, out = [];
      try {
        for await (const [name, handle] of handles[handles.length - 1].entries()) {
          if (handle.kind === "directory") { out.push({ name, dir: true, handle }); continue; }
          try { const f = await handle.getFile(); out.push({ name, dir: false, size: f.size, mtime: Math.floor(f.lastModified / 1000), handle }); } catch (_) {}
        }
      } catch (e) { status(e.message, true); return; }
      if (mine !== lLoads) return;
      stack = handles;
      showLocal("folder", out, stack.map((h) => h.name).join(" / "), stack.length > 1);
    }
    function showChosen(list) {
      lLoads++;
      showLocal("files", [...list].map((file) => ({ name: file.name, dir: false, size: file.size, mtime: Math.floor(file.lastModified / 1000), file })), t("v69FmPicked", "Chosen files"), false);
      left.selectAll();
    }
    function upLocal() {
      if (mode === "folder" && stack.length > 1) openHandles(stack.slice(0, -1));
      else if (cPaths) openCompanion(mode === "companion" ? cPaths.parent(cDir) : cDir);
    }
    $("v69fm-lpick")?.addEventListener("click", async () => {
      let h;
      try { h = await window.showDirectoryPicker({ mode: "readwrite" }); } catch (_) { return; } // cancelled
      openHandles([h]);
    });
    $("v69fm-lup").addEventListener("click", upLocal);
    $("v69fm-lfiles").addEventListener("change", (ev) => { if (ev.target.files.length) showChosen(ev.target.files); });
    left.list.addEventListener("dragover", (ev) => { ev.preventDefault(); left.list.style.outline = "2px dashed #38bdf8"; });
    left.list.addEventListener("dragleave", () => { left.list.style.outline = "none"; });
    left.list.addEventListener("drop", (ev) => {
      ev.preventDefault();
      left.list.style.outline = "none";
      if (ev.dataTransfer?.files?.length) showChosen(ev.dataTransfer.files);
    });
    async function findCompanion() {
      const it = await comp.find();
      if (!alive) return;
      if (!it) {
        $("v79-comp-btn").style.display = "";
        $("v79-comp-btn").addEventListener("click", comp.showInstall);
        return;
      }
      cWin = it.os === "windows";
      cPaths = pathsOf(cWin);
      $("v79-comp-badge").textContent = it.mode === "agent" ? t("v79CompAgentDetected", "Agent Detected") : t("v79CompActive", "Companion");
      $("v79-comp-badge").style.display = $("v69fm-lup").style.display = "";
      let roots = [];
      try { roots = await comp.list(""); } catch (_) {}
      left.places([...quickPlaces(String(it.home || ""), cPaths, cWin), ...drives(roots)]);
      if (!mode) openCompanion("");
    }

    // --- Copying ---
    let busy = false;
    async function copying(job) {
      if (busy) return;
      busy = true;
      prog.value = 0;
      prog.style.display = "";
      try { await job(); } catch (e) { if (alive) status(e.message, true); }
      busy = false;
      prog.style.display = "none";
    }
    // One file, piece by piece. read(offset) gives { data (base64), n (bytes), size, eof }.
    async function pump(arrow, name, read, write) {
      for (let off = 0; ;) {
        const part = await read(off);
        if (!alive) throw new Error("closed");
        part.eof = part.eof || !part.n;
        await write(off, part);
        off += part.n;
        prog.value = part.size ? Math.min(1, off / part.size) : 1;
        status(`${arrow} ${name} · ${fmtSize(off)} / ${fmtSize(Math.max(off, part.size))}`);
        if (part.eof) return;
      }
    }
    const partOf = (r) => ({ data: r.data_b64 || "", n: b64Bytes(r.data_b64 || ""), size: r.size || 0, eof: Boolean(r.eof) });
    const fromFile = (f) => async (off) => {
      const buf = await f.slice(off, off + CHUNK).arrayBuffer();
      return { data: b64(buf), n: buf.byteLength, size: f.size, eof: off + buf.byteLength >= f.size };
    };
    // Whether files with these names may replace the ones that are there. Only Linux tells File and file apart.
    async function mayReplace(question, files, there, linux, cut = false) {
      const key = (n) => (linux ? n : n.toLowerCase());
      const names = new Set(there.map((e) => key(e.name)));
      const clash = files.filter((f) => names.has(key(f.name))).map((f) => f.name);
      const lines = [clash.length && [question, ...clash].join("\n"),
        cut && t("fmReplaceUnknownQ", "This folder has more items than can be checked. Files with the same name are replaced. Copy anyway?")].filter(Boolean);
      return !lines.length || window.LanMapUI.confirm(lines.join("\n\n"));
    }

    async function send() {
      const files = left.selected().filter((e) => !e.dir), dir = rDir, from = cDir;
      if (!files.length) { status(t("v69FmSelectLocal", "Select one or more files on the left first (folders are not copied)."), true); return; }
      if (!dir) { status(t("v69FmOpenFirst", "Open a remote folder first."), true); return; }
      const there = await ask("list", { path: dir });
      if (!(await mayReplace(t("v69FmOverwriteQ", "These already exist in the remote folder and will be replaced:"), files, there.entries || [], linux, Number(there.total || 0) > (there.entries || []).length))) return;
      for (const e of files) {
        const read = e.file || e.handle ? fromFile(e.file || (await e.handle.getFile()))
          : async (off) => partOf(await comp.read(cPaths.join(from, e.name), off, CHUNK));
        const path = paths.join(dir, e.name);
        await pump("→", e.name, read, (offset, p) => ask("write", { path, offset, data_b64: p.data, final: p.eof }));
      }
      const said = `✓ ${files.length} ${t("v69FmSent", "file(s) copied to")} ${dir}`;
      if (rDir === dir) openRemote(dir, { said }); else status(said);
    }

    // Where a file from the endpoint goes: { write(offset, part), fail() }.
    async function targetOf(to, name) {
      if (to.companion) return { write: (off, p) => comp.write(cPaths.join(to.companion, name), off, p.data, p.eof) };
      if (to.folder) {
        const w = await (await to.folder.getFileHandle(name, { create: true })).createWritable();
        return { write: async (off, p) => { await w.write(unb64(p.data)); if (p.eof) await w.close(); }, fail: () => w.abort() };
      }
      const parts = [];
      return { write(off, p) { parts.push(unb64(p.data)); if (p.eof) saveFile(name, new Blob(parts)); } };
    }
    async function get() {
      const files = right.selected().filter((e) => !e.dir), dir = rDir;
      if (!files.length) { status(t("v69FmSelectRemote", "Select one or more files on the right first (folders are not copied)."), true); return; }
      const to = { companion: mode === "companion" ? cDir : "", folder: mode === "folder" ? stack[stack.length - 1] : null };
      const there = [];
      if (to.companion) there.push(...await comp.list(to.companion));
      if (to.folder) for await (const name of to.folder.keys()) there.push({ name });
      if (!(await mayReplace(t("v69FmLocalOverwriteQ", "Replace the file on this computer?"), files, there, false))) return;
      for (const e of files) {
        const path = paths.join(dir, e.name), target = await targetOf(to, e.name);
        try { await pump("←", e.name, async (offset) => partOf(await ask("read", { path, offset, length: CHUNK })), target.write); }
        catch (err) { try { await target.fail?.(); } catch (_) {} throw err; } // no half a file
      }
      status(`✓ ${files.length} ${t("v69FmGot", "file(s) copied to this computer")}`);
      if (to.companion && mode === "companion" && cDir === to.companion) openCompanion(cDir);
      if (to.folder && mode === "folder" && stack[stack.length - 1] === to.folder) openHandles(stack);
    }
    $("v69fm-up").addEventListener("click", () => copying(send));
    $("v69fm-down").addEventListener("click", () => copying(get));

    window.LanMapUI.openModal({
      title: `${t("v69FmTitle", "Files")} — ${host}`, icon: "folder", maxWidth: "1220px", content: el,
      onClose: () => { alive = false; postJson(`${API}stop`, { session_id: res.session_id }).catch(() => {}); },
    });
    showLocal("", [], t("v69FmNoLocal", "Open a folder or choose files."), false);
    if (files.length) showChosen(files);
    findCompanion();
    openRemote(remoteDir, { orDrives: true });
  }

  window.LanMapFileManager = { open, placesOf };
})();
