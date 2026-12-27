/* Z9 Control Center — Remote Desktop, files dropped on the picture: small ones go straight to the remote Desktop, the rest through the file manager. */
(() => {
  "use strict";

  const { t, toast, postConfirmed } = window.LanMapCore;
  // A small file travels base64-encoded inside one signed script (the server caps scripts at 24,000 characters).
  const SMALL = 12 * 1024, MOST_SMALL = 5, LARGEST = 25 * 1024 * 1024;

  // The script that writes one file to the Desktop. A file of the same name stays: the new one gets a number.
  // name and dir hold no quotes, $ or backticks.
  function dropScript(windows, dir, name, b64) {
    const dot = name.lastIndexOf(".");
    const [base, ext] = dot > 0 ? [name.slice(0, dot), name.slice(dot)] : [name, ""];
    return windows
      ? `$ErrorActionPreference = 'Stop'; $dir = [Environment]::GetFolderPath('CommonDesktopDirectory'); $dst = Join-Path $dir '${base}${ext}'; $n = 1; while (Test-Path -LiteralPath $dst) { $dst = Join-Path $dir ('${base} (' + $n + ')${ext}'); $n++ }; [IO.File]::WriteAllBytes($dst, [Convert]::FromBase64String('${b64}')); Write-Output "UPLOADED=$dst"`
      : `D='${dir}'; mkdir -p "$D" 2>/dev/null || exit 1; DST="$D/${base}${ext}"; N=1; while [ -e "$DST" ]; do DST="$D/${base} ($N)${ext}"; N=$((N+1)); done; printf '%s' '${b64}' | base64 -d > "$DST" || exit 1; chown "$(stat -f %u:%g "$D" 2>/dev/null || stat -c %u:%g "$D")" "$DST"; echo "UPLOADED=$DST"`;
  }

  function fileDrop(rd) {
    const { ag, stage } = rd;
    const overlay = rd.$("v86-rd-drop-ovl");
    const desktop = window.LanMapFileManager.placesOf(ag).desktop;
    const hasFiles = (ev) => ev.dataTransfer?.types?.includes("Files");
    let depth = 0;
    const mark = (n) => { depth = Math.max(0, n); overlay.style.display = depth ? "flex" : "none"; };

    function openFileManager(files) {
      if (!(ag.features || []).includes("fs-helper")) { toast(t("v69FmNeedsUpdate", "This agent has no file manager yet. Update the agent first."), "err"); return; }
      if (files.some((f) => f.size > LARGEST)) { toast(t("v87RdDropMax", "Max drag-and-drop file size is 25 MB"), "err"); return; }
      toast(t("v78RdDropOpenFm", "Opening File Manager to transfer {name}…", { name: files.map((f) => f.name).join(", ") }), "ok");
      window.LanMapFileManager.open(ag, files, desktop);
    }
    async function sendSmall(files) {
      const { follow, failText, isWindows } = window.LanNocEpTools;
      const windows = isWindows(ag.os || ag.os_name);
      for (const f of files) {
        const name = f.name.replace(/[^A-Za-z0-9._ -]/g, "_").slice(0, 120) || "upload.bin";
        try {
          const b64 = btoa(String.fromCharCode(...new Uint8Array(await f.arrayBuffer())));
          const sent = await postConfirmed("/api/v56/rmm-agent/dispatch", {
            agent_id: ag.agent_id, shell: windows ? "powershell" : "bash", script: dropScript(windows, desktop.replace(/['"`$\\]/g, ""), name, b64),
            script_name: `[RD Drop] ${name}`, timeout_sec: 60,
          }, t("v86RdDropTitle", "Drop file to upload to remote endpoint"));
          if (!sent) return;
          const done = await follow(ag.agent_id, sent.command?.cmd_id || "", null, 3);
          const there = done?.output.match(/UPLOADED=(.+)/)?.[1].trim().split(/[\\/]/).pop() || name;
          if (done?.ok) toast(t("v86RdDropOk", "Uploaded {name} to remote endpoint.", { name: there }), "ok");
          else toast(`${name}: ${failText(done)}`, "err");
        } catch (e) { toast(`${name}: ${e.message}`, "err"); }
      }
    }

    stage.addEventListener("dragenter", (ev) => { if (hasFiles(ev)) { ev.preventDefault(); mark(depth + 1); } });
    stage.addEventListener("dragover", (ev) => { if (hasFiles(ev)) { ev.preventDefault(); ev.dataTransfer.dropEffect = "copy"; } });
    stage.addEventListener("dragleave", (ev) => { if (hasFiles(ev)) mark(depth - 1); });
    stage.addEventListener("drop", async (ev) => {
      ev.preventDefault();
      mark(0);
      const files = [...(ev.dataTransfer?.files || [])];
      if (!files.length) return;
      const small = files.length <= MOST_SMALL && files.every((f) => f.size <= SMALL);
      // Fullscreen shows only the remote screen: the file manager and the question for the PIN would be behind it.
      if (document.fullscreenElement && (!small || !window.LanMapStepUp.token())) await document.exitFullscreen().catch(() => {});
      if (small) sendSmall(files); else openFileManager(files);
    });
  }

  window.LanMapRemoteDesktopParts.fileDrop = fileDrop;
})();
