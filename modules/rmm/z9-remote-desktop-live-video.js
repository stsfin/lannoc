/* Z9 Control Center — Remote Desktop, live video straight from the endpoint (WebRTC), when an administrator has turned it on. */
(() => {
  "use strict";

  const { t, fetchJson, postJson, rmmHeaders } = window.Z9Core;
  const WAIT_MS = 4000; // the picture through the server goes on meanwhile

  function liveVideo(rd) {
    const { img, video } = rd;
    const url = `${rd.api}rtc/signal`;
    let pc = null, shared = false;

    function hide() {
      rd.liveVideo = false;
      video.srcObject = null;
      video.style.display = "none";
    }
    // Back to the picture that comes through the server.
    function end(conn, sid, state) {
      if (pc !== conn) return;
      pc = null;
      try { conn.close(); } catch (_) {}
      hide();
      if (img.src) img.style.display = "block";
      rd.codec("");
      if (rd.active && sid === rd.sid) postJson(url, { ...rd.who(), kind: "state", state }).catch(() => {});
    }

    async function start() {
      const sid = rd.sid;
      const here = () => rd.active && rd.sid === sid;
      const signal = (body) => postJson(url, { ...rd.who(), ...body });
      const answers = (since) => fetchJson(`${url}?${rd.whoQs()}&since_ice=${since}`, { headers: rmmHeaders() });
      let init;
      try { init = await answers(0); } catch (_) { return; } // turned off
      if (!here()) return;
      const conn = pc = new RTCPeerConnection({ iceServers: init.ice_servers || [] });
      let stream = null;
      const show = () => {
        if (pc !== conn || !stream || conn.connectionState !== "connected") return; // a track without a connection is a black picture
        video.srcObject = stream;
        video.style.display = "block";
        img.style.display = "none";
        rd.placeholder("");
        rd.liveVideo = true;
        rd.codec(`WebRTC H.264 · ${t("rdLiveFpsN", "{n} FPS", { n: rd.fps })}`, true);
      };
      conn.ontrack = (ev) => { stream = ev.streams?.[0] || new MediaStream([ev.track]); show(); };
      conn.onconnectionstatechange = () => {
        if (conn.connectionState === "connected") { show(); if (here()) signal({ kind: "state", state: "connected" }).catch(() => {}); }
        else if (conn.connectionState === "failed" || conn.connectionState === "disconnected") end(conn, sid, "failed");
      };
      conn.onicecandidate = (ev) => {
        if (ev.candidate && here()) signal({ kind: "ice", candidate: ev.candidate.toJSON ? ev.candidate.toJSON() : ev.candidate }).catch(() => {});
      };
      try {
        conn.addTransceiver("video", { direction: "recvonly" });
        const offer = await conn.createOffer();
        await conn.setLocalDescription(offer);
        await signal({ kind: "offer", sdp: offer.sdp });
        const early = [], until = Date.now() + WAIT_MS;
        let iceSeq = 0;
        while (here() && pc === conn && Date.now() < until && conn.connectionState !== "connected") {
          await new Promise((r) => setTimeout(r, 500));
          if (!here()) break;
          const st = await answers(iceSeq).catch(() => null);
          if (!st || st.stop) break;
          if (st.answer?.sdp && !conn.currentRemoteDescription) await conn.setRemoteDescription({ type: "answer", sdp: st.answer.sdp });
          for (const c of st.ice_candidates || []) {
            iceSeq = Math.max(iceSeq, Number(c.seq || 0));
            if (c.candidate) early.push(c.candidate);
          }
          // Candidates can only be used once the answer is there.
          while (conn.currentRemoteDescription && early.length) { try { await conn.addIceCandidate(early.shift()); } catch (_) {} }
        }
      } catch (e) { console.warn("Remote Desktop WebRTC:", e); }
      if (conn.connectionState !== "connected") end(conn, sid, "fallback_ws");
    }

    function drop() {
      const conn = pc;
      pc = null;
      try { conn?.close(); } catch (_) {}
      hide();
    }
    return {
      // Only with an agent that can do it: no wait on older ones, and no STUN server is asked while it is turned off.
      connected() { if (!shared && !rd.ag.joined && (rd.ag.features || []).includes("rd-webrtc") && typeof RTCPeerConnection === "function") start(); },
      // The others see only what comes through the server, so from then on it all does.
      apply(p) {
        shared = Boolean(p.shared || p.recording);
        if (shared && pc) end(pc, rd.sid, "fallback_ws");
      },
      reset: drop,
      close: drop,
    };
  }

  window.Z9RemoteDesktopParts.liveVideo = liveVideo;
})();
