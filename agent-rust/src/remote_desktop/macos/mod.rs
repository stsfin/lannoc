//! macOS Remote Desktop helper. Same protocol as the Windows helper: JPEG/tile/video frames and input
//! events over outbound HTTPS to LAN NOC `/api/v56/rmm-agent/rd/agent-sync`.
//!
//! The agent is a root LaunchDaemon, which cannot see the user's screen. The server's launch script starts
//! this helper inside the signed-in user's GUI session (`launchctl asuser <uid> sudo -u <user> ...`).
//!
//! macOS only lets it capture the screen and send mouse/keyboard input after a person at the Mac allows
//! **Screen Recording** and **Accessibility** for *LAN NOC Agent* in System Settings.

#[cfg(target_os = "macos")]
mod capture;
#[cfg(target_os = "macos")]
mod consent;
#[cfg(target_os = "macos")]
mod ffi;
#[cfg(target_os = "macos")]
mod input;
#[cfg(target_os = "macos")]
mod permissions;
#[cfg(target_os = "macos")]
pub mod sos;

#[cfg(target_os = "macos")]
pub use permissions::print_permission_check;

#[cfg(not(target_os = "macos"))]
pub fn print_permission_check() {
    println!();
}

/// Gives back the fresh copy that goes on with the session, when the user had to allow something first.
#[cfg(target_os = "macos")]
pub fn run_rd_helper(server: &str, token: &str, session_id: &str, operator: &str, reason: &str, require_consent: bool) -> Option<std::process::Child> {
    use base64::Engine as _;
    use jpeg_encoder::{ColorType, Encoder};
    use std::process::{Command, Stdio};
    use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
    use std::sync::{Arc, Mutex};
    use std::thread;
    use std::time::{Duration, Instant};

    use capture::{
        capture_jpeg_fallback, capture_rgb, encode_dirty_tiles, frame_hash, quality_profile,
        RD_QUALITY,
    };
    use consent::{ask_consent, spawn_mac_chat_reply, user_language};
    use ffi::{libc_geteuid, now_ms, AXIsProcessTrusted};
    use input::{apply_input, get_clipboard, RdSyncResp, RD_CODEC, RD_TARGET_FPS};
    use permissions::{fresh_permission_check, missing_permissions, open_screen_recording_settings};

    sos::end_with_the_app();
    // SAFETY: `geteuid()` takes no arguments.
    let euid = unsafe { libc_geteuid() };
    eprintln!("[lannoc-rd] session {}: starting (euid={}, consent={})", session_id, euid, require_consent);
    let client = match crate::tls_pin::server_client_builder().timeout(Duration::from_secs(15)).build() {
        Ok(c) => c,
        Err(e) => {
            eprintln!("[lannoc-rd] session {}: HTTP client build failed: {e}", session_id);
            return None;
        }
    };
    let sync_url = format!("{}/api/v56/rmm-agent/rd/agent-sync", server.trim_end_matches('/'));
    let auth = format!("Bearer {}", token);
    let send = |body: serde_json::Value| -> Option<RdSyncResp> {
        client.post(&sync_url).header("Authorization", &auth).json(&body).send().ok().and_then(|r| r.json::<RdSyncResp>().ok())
    };

    // Started as root: nobody is signed in (login window), so there is no screen to share and nobody to ask.
    if euid == 0 {
        eprintln!("[lannoc-rd] session {}: running as root (loginwindow), reporting locked", session_id);
        send(serde_json::json!({ "session_id": session_id, "status": "locked", "no_inputs": true, "desktop": "loginwindow" }));
        return None;
    }

    crate::rd_texts::use_language(&client, &sync_url, &auth, session_id, &user_language());
    let allowed = if require_consent { ask_consent(operator, reason) } else { Some(true) };
    if allowed != Some(true) {
        eprintln!("[lannoc-rd] session {}: consent denied, not answered, or dialog failed", session_id);
        let status = if allowed.is_none() { "no_answer" } else { "denied" };
        send(serde_json::json!({ "session_id": session_id, "status": status, "no_inputs": true }));
        return None;
    }

    // Missing permissions: tell the viewer (it shows the technician what the user has to switch on)
    // and wait. macOS applies a new Screen Recording permission only to a new process, so a fresh
    // `mac-perm-check` decides when to go on; then this helper starts a fresh copy of itself.
    let missing = missing_permissions(true);
    eprintln!("[lannoc-rd] session {}: missing permissions at start: {:?}", session_id, missing);
    if !missing.is_empty() {
        let started = Instant::now();
        let mut last: Vec<String> = missing.iter().map(|s| s.to_string()).collect();
        let mut settings_open = false;
        let mut unanswered = 0;
        loop {
            // One thing at a time: the settings window would cover macOS' question about Accessibility.
            if !settings_open && last.iter().any(|x| x == "screen") && !last.iter().any(|x| x == "accessibility") {
                open_screen_recording_settings();
                settings_open = true;
            }
            let resp = send(serde_json::json!({
                "session_id": session_id, "status": "active", "no_inputs": true, "capture_ok": false,
                "desktop": "console", "capture_error": format!("macos_permission:{}", last.join(",")),
            }));
            // A server that is gone cannot end the session: give up after about a minute without an answer.
            unanswered = if resp.is_some() { 0 } else { unanswered + 1 };
            if unanswered >= 20 || resp.as_ref().map(|r| r.stop).unwrap_or(false) || started.elapsed() > Duration::from_secs(15 * 60) {
                return None;
            }
            thread::sleep(Duration::from_secs(3));
            if let Some(mut now) = fresh_permission_check() {
                // Accessibility also applies to a running process. A fresh process has been seen to keep
                // reporting it as missing after the user switched it on (a new session then worked), so
                // trust this process's own answer too.
                // SAFETY: `AXIsProcessTrusted()` takes no arguments.
                if now.iter().any(|x| x == "accessibility") && unsafe { AXIsProcessTrusted() } {
                    now.retain(|x| x != "accessibility");
                }
                if now != last {
                    eprintln!("[lannoc-rd] session {}: still missing: {:?}", session_id, now);
                }
                if now.is_empty() {
                    eprintln!("[lannoc-rd] session {}: permissions granted, starting a fresh helper", session_id);
                    // Consent was already given for this session: the new copy must not ask again.
                    return Command::new(std::env::current_exe().ok()?)
                        .args([
                            "rd-helper", "--server", server, "--token", token, "--session-id", session_id,
                            "--operator", operator, "--reason", reason, "--pin-sha256", crate::tls_pin::current_pin(),
                        ])
                        .stdin(Stdio::null())
                        .stdout(Stdio::null())
                        .stderr(Stdio::null())
                        .spawn()
                        .ok();
                }
                last = now;
            }
        }
    }

    send(serde_json::json!({ "session_id": session_id, "status": "active", "no_inputs": true, "desktop": "console", "capture_error": "" }));

    // Keep the display awake while the session runs (and wake it now); ends with this process.
    let _ = Command::new("/usr/bin/caffeinate")
        .args(["-d", "-u", "-w", &std::process::id().to_string()])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn();

    let stop = Arc::new(AtomicBool::new(false));
    let last_input_ms = Arc::new(AtomicU64::new(0));
    let input_wake = Arc::new((Mutex::new(0u64), std::sync::Condvar::new()));
    // Clipboard text copied on the Mac goes to the operator; what was there before, and what the
    // operator pasted, does not.
    let last_clip = Arc::new(Mutex::new(get_clipboard().unwrap_or_default()));
    let rtc_peer: Arc<Mutex<Option<crate::rd_webrtc::RdWebRtcPeer>>> = Arc::new(Mutex::new(None));

    let input_thread = {
        let (client, url, auth, sid) = (client.clone(), sync_url.clone(), auth.clone(), session_id.to_string());
        let (stop, last_input_ms, last_clip, rtc_peer_in, input_wake_in) = (
            stop.clone(),
            last_input_ms.clone(),
            last_clip.clone(),
            rtc_peer.clone(),
            input_wake.clone(),
        );
        thread::spawn(move || {
            let mut fails = 0;
            while !stop.load(Ordering::SeqCst) {
                let resp = client
                    .post(&url)
                    .header("Authorization", &auth)
                    .timeout(Duration::from_secs(40))
                    .json(&serde_json::json!({ "session_id": sid, "wait": 20 }))
                    .send();
                match resp.ok().and_then(|r| r.json::<RdSyncResp>().ok()) {
                    Some(p) => {
                        fails = 0;
                        if p.stop {
                            stop.store(true, Ordering::SeqCst);
                            let (lk, cv) = &*input_wake_in;
                            if let Ok(mut g) = lk.lock() {
                                *g = g.wrapping_add(1);
                                cv.notify_all();
                            }
                            break;
                        }
                        let chat_url = url.replace("/rd/agent-sync", "/rd/agent-chat");
                        let rtc_url = url.replace("/rd/agent-sync", "/rd/rtc/agent-signal");
                        for ev in &p.inputs {
                            if ev.kind == "chat" {
                                spawn_mac_chat_reply(chat_url.clone(), auth.clone(), sid.clone(), ev.text.clone());
                            } else if ev.kind == "rtc_offer" {
                                let peer = crate::rd_webrtc::RdWebRtcPeer::start(
                                    rtc_url.clone(),
                                    auth.clone(),
                                    sid.clone(),
                                    ev.sdp.clone(),
                                );
                                if let Ok(mut g) = rtc_peer_in.lock() {
                                    *g = Some(peer);
                                }
                            } else {
                                apply_input(ev, &last_clip);
                            }
                        }
                        if !p.inputs.is_empty() {
                            last_input_ms.store(now_ms(), Ordering::SeqCst);
                            let (lk, cv) = &*input_wake_in;
                            if let Ok(mut g) = lk.lock() {
                                *g = g.wrapping_add(1);
                                cv.notify_all();
                            }
                        }
                    }
                    None => {
                        fails += 1;
                        if fails > 10 {
                            stop.store(true, Ordering::SeqCst);
                            let (lk, cv) = &*input_wake_in;
                            if let Ok(mut g) = lk.lock() {
                                *g = g.wrapping_add(1);
                                cv.notify_all();
                            }
                            break;
                        }
                        thread::sleep(Duration::from_secs(1));
                    }
                }
            }
        })
    };

    let deadline = Instant::now() + Duration::from_secs(4 * 3600);
    let mut last_hash = 0u64;
    let mut prev_rgb: Vec<u8> = Vec::new();
    let mut prev_dims: (usize, usize) = (0, 0);
    let mut tile_streak: u32 = 0;
    let mut hw_enc: Option<crate::video_enc::PersistentVideoEncoder> = None;
    let mut hw_enc_mode: u8 = 0;
    let mut was_rtc = false;
    let mut rtc_repeat = crate::rd_webrtc::RtcRepeat::default();
    let mut fps_win_start = Instant::now();
    let mut fps_frames: u32 = 0;
    let mut measured_fps: f32 = 0.0;
    let mut last_post = Instant::now() - Duration::from_secs(60);
    let mut last_change = Instant::now();
    let mut last_clip_check = Instant::now();
    let mut wake_seen: u64 = 0;
    while !stop.load(Ordering::SeqCst) && Instant::now() < deadline {
        let t0 = Instant::now();
        let mut body = serde_json::json!({ "session_id": session_id, "status": "active", "no_inputs": true, "desktop": "console" });
        let mut sent_relay_video = false;
        let mut send_now = last_post.elapsed() > Duration::from_secs(2);
        match capture_rgb() {
            Some((w, h, ow, oh, rgb, active_idx, disps)) => {
                let hash = frame_hash(&rgb)
                    ^ ((RD_QUALITY.load(Ordering::Relaxed) as u64 + 1) << 56)
                    ^ ((active_idx as u64 + 1) << 48)
                    ^ ((ow as u64) << 40);
                let (rtc_live, key_wanted) =
                    rtc_peer.lock().ok().and_then(|g| g.as_ref().map(|p| (p.is_connected(), p.key_wanted()))).unwrap_or((false, false));
                let rtc_h264 = rtc_live && hw_enc.as_ref().map_or(false, |e| e.codec() == crate::video_enc::VideoCodec::H264);
                let (rtc_due, rtc_restart) = rtc_repeat.check(rtc_h264, key_wanted, t0);
                if rtc_restart {
                    if let Some(ref mut enc) = hw_enc {
                        enc.stop();
                    }
                    if let Ok(g) = rtc_peer.lock() {
                        if let Some(ref p) = *g {
                            p.key_taken();
                        }
                    }
                }
                if hash != last_hash || rtc_due || last_post.elapsed() > Duration::from_secs(5) {
                    let q = quality_profile().1;
                    let req_codec = RD_CODEC.load(Ordering::Relaxed);
                    if req_codec != hw_enc_mode {
                        hw_enc_mode = req_codec;
                        hw_enc = match req_codec {
                            1 => crate::video_enc::detect_hw_encoder("h264"),
                            2 => crate::video_enc::detect_hw_encoder("vp9"),
                            3 => crate::video_enc::detect_hw_encoder("vp8"),
                            4 => crate::video_enc::detect_hw_encoder("auto"),
                            _ => None,
                        }
                        .map(|(vc, name)| crate::video_enc::PersistentVideoEncoder::new(vc, name));
                    }
                    let target_fps = RD_TARGET_FPS.load(Ordering::Relaxed).clamp(8, 60);
                    let sent_video = if let Some(ref mut enc) = hw_enc {
                        let br = match RD_QUALITY.load(Ordering::Relaxed) { 0 => 700, 2 => 2500, 3 => 4500, _ => 1500 };
                        let vc = enc.codec();
                        let enc_name = enc.encoder_name();
                        if rtc_live && vc == crate::video_enc::VideoCodec::H264 {
                            let frames = enc.encode_all(&rgb, ow, oh, target_fps, br);
                            if !frames.is_empty() {
                                if hash != last_hash {
                                    last_change = Instant::now();
                                }
                                last_hash = hash;
                                let mut gap = true;
                                if let Ok(g) = rtc_peer.lock() {
                                    if let Some(ref p) = *g {
                                        let dur = (1000 / target_fps as u64).max(16);
                                        gap = !frames.into_iter().all(|(chunk, _)| p.send_h264(chunk, dur));
                                    was_rtc = true;
                                    }
                                }
                                rtc_repeat.sent(t0);
                                if gap {
                                    enc.stop();
                                }
                                body["hw_encoder"] = serde_json::json!(enc_name);
                                body["transport_mode"] = serde_json::json!("webrtc");
                                body["width"] = serde_json::json!(w);
                                body["height"] = serde_json::json!(h);
                                body["out_width"] = serde_json::json!(ow);
                                body["out_height"] = serde_json::json!(oh);
                                body["active_monitor"] = serde_json::json!(active_idx);
                                body["capture_ok"] = serde_json::json!(true);
                                body["capture_error"] = serde_json::json!("");
                                true
                            } else {
                                false
                            }
                        } else {
                            // Persistent encoder over WebSocket / HTTP sync: zero per-frame process spawns.
                            // Every frame goes along: each builds on the one before it.
                            if was_rtc {
                                enc.stop(); // the viewer now needs a key frame to start from
                                was_rtc = false;
                            }
                            let frames = enc.encode_all(&rgb, ow, oh, target_fps, br);
                            if let Some((last, last_key)) = frames.last() {
                                if hash != last_hash {
                                    last_change = Instant::now();
                                }
                                last_hash = hash;
                                prev_rgb.clear();
                                prev_rgb.extend_from_slice(&rgb);
                                prev_dims = (ow, oh);
                                tile_streak = 0;
                                let b64 = |c: &[u8]| base64::engine::general_purpose::STANDARD.encode(c);
                                if frames.len() == 1 {
                                    body["video_chunk_b64"] = serde_json::json!(b64(last)); // also read by servers up to 5.39
                                } else {
                                    body["video_chunks"] = serde_json::json!(frames
                                        .iter()
                                        .map(|(c, key)| serde_json::json!({ "b64": b64(c), "key": key }))
                                        .collect::<Vec<_>>());
                                }
                                sent_relay_video = true;
                                body["video_codec"] = serde_json::json!(vc.as_str());
                                body["video_keyframe"] = serde_json::json!(last_key);
                                body["hw_encoder"] = serde_json::json!(enc_name);
                                body["width"] = serde_json::json!(w);
                                body["height"] = serde_json::json!(h);
                                body["out_width"] = serde_json::json!(ow);
                                body["out_height"] = serde_json::json!(oh);
                                body["active_monitor"] = serde_json::json!(active_idx);
                                body["monitors"] = serde_json::json!(disps
                                    .iter()
                                    .enumerate()
                                    .map(|(i, &(_, b))| {
                                        serde_json::json!({ "index": i, "width": b.size.width.round() as i32, "height": b.size.height.round() as i32, "primary": i == 0 })
                                    })
                                    .collect::<Vec<_>>());
                                body["capture_ok"] = serde_json::json!(true);
                                body["capture_error"] = serde_json::json!("");
                                send_now = true;
                                true
                            } else {
                                false
                            }
                        }
                    } else {
                        false
                    };
                    let can_tile = !sent_video && hash != last_hash && prev_dims == (ow, oh) && tile_streak < 25;
                    let sent_tiles = if can_tile {
                        if let Some(tiles) = encode_dirty_tiles(&prev_rgb, &rgb, ow, oh, q) {
                            last_change = Instant::now();
                            last_hash = hash;
                            prev_rgb.clear();
                            prev_rgb.extend_from_slice(&rgb);
                            tile_streak += 1;
                            body["tiles"] = serde_json::json!(tiles);
                            body["width"] = serde_json::json!(w);
                            body["height"] = serde_json::json!(h);
                            body["out_width"] = serde_json::json!(ow);
                            body["out_height"] = serde_json::json!(oh);
                            body["active_monitor"] = serde_json::json!(active_idx);
                            body["monitors"] = serde_json::json!(disps
                                .iter()
                                .enumerate()
                                .map(|(i, &(_, b))| {
                                    serde_json::json!({ "index": i, "width": b.size.width.round() as i32, "height": b.size.height.round() as i32, "primary": i == 0 })
                                })
                                .collect::<Vec<_>>());
                            body["capture_ok"] = serde_json::json!(true);
                            body["capture_error"] = serde_json::json!("");
                            send_now = true;
                            true
                        } else {
                            false
                        }
                    } else {
                        false
                    };
                    if !sent_video && !sent_tiles {
                        let mut out = Vec::with_capacity(131072);
                        if ow <= u16::MAX as usize
                            && oh <= u16::MAX as usize
                            && Encoder::new(&mut out, q).encode(&rgb, ow as u16, oh as u16, ColorType::Rgb).is_ok()
                        {
                            if hash != last_hash {
                                last_change = Instant::now();
                            }
                            last_hash = hash;
                            prev_rgb.clear();
                            prev_rgb.extend_from_slice(&rgb);
                            prev_dims = (ow, oh);
                            tile_streak = 0;
                            body["frame_b64"] =
                                serde_json::json!(base64::engine::general_purpose::STANDARD.encode(&out));
                            body["width"] = serde_json::json!(w);
                            body["height"] = serde_json::json!(h);
                            body["out_width"] = serde_json::json!(ow);
                            body["out_height"] = serde_json::json!(oh);
                            body["active_monitor"] = serde_json::json!(active_idx);
                            body["monitors"] = serde_json::json!(disps
                                .iter()
                                .enumerate()
                                .map(|(i, &(_, b))| {
                                    serde_json::json!({ "index": i, "width": b.size.width.round() as i32, "height": b.size.height.round() as i32, "primary": i == 0 })
                                })
                                .collect::<Vec<_>>());
                            body["capture_ok"] = serde_json::json!(true);
                            body["capture_error"] = serde_json::json!("");
                            send_now = true;
                        }
                    }
                }
            }
            None => match capture_jpeg_fallback() {
                Some((w, h, jpg)) => {
                    let hash = frame_hash(&jpg);
                    if hash != last_hash || last_post.elapsed() > Duration::from_secs(5) {
                        if hash != last_hash {
                            last_change = Instant::now();
                        }
                        last_hash = hash;
                        body["frame_b64"] = serde_json::json!(base64::engine::general_purpose::STANDARD.encode(&jpg));
                        body["width"] = serde_json::json!(w);
                        body["height"] = serde_json::json!(h);
                        body["capture_ok"] = serde_json::json!(true);
                        body["capture_error"] = serde_json::json!("");
                        send_now = true;
                    }
                }
                None => {
                    body["capture_ok"] = serde_json::json!(false);
                    body["capture_error"] = serde_json::json!("the screen could not be captured");
                }
            },
        }
        if last_clip_check.elapsed() > Duration::from_millis(1500) {
            last_clip_check = Instant::now();
            if let Some(txt) = get_clipboard() {
                if let Ok(mut c) = last_clip.lock() {
                    if !txt.is_empty() && *c != txt {
                        *c = txt.clone();
                        body["clipboard"] = serde_json::json!(txt);
                        send_now = true;
                    }
                }
            }
        }
        if send_now {
            fps_frames = fps_frames.saturating_add(1);
            let win_sec = fps_win_start.elapsed().as_secs_f32();
            if win_sec >= 1.5 {
                measured_fps = (fps_frames as f32 / win_sec).min(60.0);
                fps_frames = 0;
                fps_win_start = Instant::now();
            }
            body["actual_fps"] = serde_json::json!((measured_fps * 10.0).round() / 10.0);
            last_post = Instant::now();
            match send(body) {
                Some(p) if p.stop => break,
                Some(_) => {}
                None => {
                    if let (true, Some(enc)) = (sent_relay_video, hw_enc.as_mut()) {
                        enc.stop(); // these frames are lost: go on from a new key frame
                    }
                    thread::sleep(Duration::from_millis(500));
                }
            }
        }
        let busy = now_ms().saturating_sub(last_input_ms.load(Ordering::SeqCst)) < 3000
            || last_change.elapsed() < Duration::from_secs(2);
        let tfps = RD_TARGET_FPS.load(Ordering::Relaxed).clamp(8, 60) as u64;
        let busy_ms = if hw_enc.is_some() { (1000 / tfps).max(16) } else { (1000 / tfps.min(30)).max(33) };
        let interval = Duration::from_millis(if busy { busy_ms } else { 250 });
        if let Some(rest) = interval.checked_sub(t0.elapsed()) {
            let (lk, cv) = &*input_wake;
            if let Ok(g) = lk.lock() {
                let g = if *g == wake_seen {
                    match cv.wait_timeout(g, rest) {
                        Ok((g2, _)) => g2,
                        Err(e) => e.into_inner().0,
                    }
                } else {
                    g
                };
                wake_seen = *g;
            }
        }
        // Input ends the wait early, but never makes more pictures than the chosen FPS.
        if let Some(rest) = Duration::from_millis(busy_ms).checked_sub(t0.elapsed()) {
            thread::sleep(rest);
        }
    }
    stop.store(true, Ordering::SeqCst);
    send(serde_json::json!({ "session_id": session_id, "status": "ended", "no_inputs": true }));
    let _ = input_thread.join();
    None
}

/// Escape text for inclusion inside an AppleScript double-quoted string literal.
#[cfg_attr(not(target_os = "macos"), allow(dead_code))]
pub(crate) fn escape_applescript_str(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for ch in s.chars() {
        match ch {
            '\\' => out.push_str("\\\\"),
            '"' => out.push_str("\\\""),
            '\r' => {}
            '\n' => out.push_str("\\n"),
            '\0' => {}
            c => out.push(c),
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::escape_applescript_str;

    #[test]
    fn escape_applescript_str_handles_quotes_backslashes_and_newlines() {
        assert_eq!(escape_applescript_str("hello"), "hello");
        assert_eq!(escape_applescript_str(r#"say "hi""#), r#"say \"hi\""#);
        assert_eq!(escape_applescript_str("a\\b\r\nc\0"), r#"a\\b\nc"#);
    }
}
