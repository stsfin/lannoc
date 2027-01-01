//! Native Windows Remote Desktop helper (zero PowerShell, zero AMSI triggers).
//! Captures primary desktop via Win32 GDI BitBlt/GetDIBits, encodes JPEG with jpeg-encoder,
//! displays native Win32 MessageBoxW consent dialog when required, and relays frames/inputs
//! over outbound HTTPS to LAN NOC `/api/v56/rmm-agent/rd/agent-sync`.

#[cfg(windows)]
mod capture;
#[cfg(windows)]
mod chat;
#[cfg(windows)]
mod ffi;
#[cfg(windows)]
mod input;
#[cfg(windows)]
pub mod sos;
#[cfg(windows)]
mod spawn;
#[cfg(windows)]
mod users;

#[cfg(windows)]
pub use spawn::spawn_rd_helper_in_active_session;

/// For a helper that goes on with a session in the Windows session of another user.
#[cfg(windows)]
pub fn follow_on(follows: bool, ask_each: bool) {
    users::FOLLOWS.store(follows, std::sync::atomic::Ordering::SeqCst);
    users::ASK_EACH.store(ask_each, std::sync::atomic::Ordering::SeqCst);
}

#[cfg(windows)]
pub fn run_rd_helper(
    server: &str,
    token: &str,
    session_id: &str,
    operator: &str,
    reason: &str,
    require_consent: bool,
    probe_file: Option<&str>,
) {
    use base64::Engine as _;
    use jpeg_encoder::{ColorType, Encoder};
    use std::sync::atomic::{AtomicBool, AtomicU32, AtomicU64, Ordering};
    use std::sync::Arc;
    use std::thread;
    use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

    use capture::{
        capture_err, capture_rgb, encode_dirty_tiles, frame_hash, quality_profile, CAPTURE_OK,
        RD_QUALITY,
    };
    use chat::{close_win_chat_popup, ensure_win_chat_popup};
    use ffi::{
        attach_input_desktop, input_desktop_name, mouse_event, now_ms, running_as_system,
        session_moved, to_wide, FreeConsole, GetClipboardSequenceNumber, GetConsoleWindow,
        GetProcAddress, LoadLibraryA, MessageBoxW, SetProcessDPIAware, SetThreadExecutionState,
        ShowWindow,
    };
    use input::{
        apply_input, get_clipboard, set_privacy_curtain, RdSyncResp, RD_CODEC, RD_PRIVACY,
        RD_TARGET_FPS,
    };

    // SAFETY: Detaches any inherited console window and sets per-monitor DPI awareness v2 (falling back
    // to `SetProcessDPIAware`). `SetProcessDpiAwarenessContext` has signature `BOOL WINAPI (DPI_AWARENESS_CONTEXT)`.
    unsafe {
        // The helper is a console program: when it is started in the user's session (scheduled-task
        // fallback) a terminal window appears, and closing it would end the session. Detach from it.
        let con = GetConsoleWindow();
        if con != 0 {
            ShowWindow(con, 0); // SW_HIDE
            FreeConsole();
        }
        // Without this, Windows gives a scaled-down picture of screens set to 125 % / 150 % scaling.
        let u32dll = LoadLibraryA(b"user32.dll\0".as_ptr());
        let set_ctx = if u32dll != 0 {
            GetProcAddress(u32dll, b"SetProcessDpiAwarenessContext\0".as_ptr())
        } else {
            0
        };
        let mut aware = false;
        if set_ctx != 0 {
            let f: extern "system" fn(isize) -> i32 = std::mem::transmute(set_ctx);
            aware = f(-4) != 0; // DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
        }
        if !aware {
            SetProcessDPIAware();
        }
    }

    let client = match crate::tls_pin::server_client_builder()
        .timeout(Duration::from_secs(15))
        .build()
    {
        Ok(c) => c,
        Err(_) => return,
    };
    let sync_url = format!("{}/api/v56/rmm-agent/rd/agent-sync", server.trim_end_matches('/'));
    let auth_hdr = format!("Bearer {}", token);

    // Diagnostics: capture for 60 s without any server, and log each attempt to a file.
    if let Some(path) = probe_file {
        use std::io::Write as _;
        let mut f = match std::fs::OpenOptions::new().create(true).append(true).open(path) {
            Ok(f) => f,
            Err(_) => return,
        };
        let _ = writeln!(f, "probe: session {}, as SYSTEM {}", users::own_session(), running_as_system());
        for _ in 0..60 {
            let t = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs() % 86400).unwrap_or(0);
            let line = match capture_rgb() {
                Some((w, h, _, _, rgb, _, _)) => {
                    let n = (rgb.len() / 3).max(1) as u64;
                    let sum: u64 = rgb.iter().map(|&b| b as u64).sum();
                    format!("{w}x{h} ok={} avg={} err='{}'", CAPTURE_OK.load(Ordering::Relaxed), sum / (n * 3), capture_err())
                }
                None => format!("no frame err='{}'", capture_err()),
            };
            let _ = writeln!(f, "{:02}:{:02}:{:02} desktop={} {line}", t / 3600, t / 60 % 60, t % 60, input_desktop_name());
            let _ = f.flush();
            thread::sleep(Duration::from_secs(1));
        }
        return;
    }

    let say = |status: &str| {
        let _ = client
            .post(&sync_url)
            .header("Authorization", &auth_hdr)
            .json(&serde_json::json!({ "session_id": session_id, "status": status, "no_inputs": true }))
            .send();
    };
    if require_consent && users::FOLLOWS.load(Ordering::SeqCst) {
        // The screen went to another user, who has not agreed yet. They may still be signing in.
        say("pending_consent");
        let until = Instant::now() + Duration::from_secs(60);
        while !input_desktop_name().eq_ignore_ascii_case("default") && Instant::now() < until {
            thread::sleep(Duration::from_secs(1));
        }
    }
    crate::rd_texts::use_language(&client, &sync_url, &auth_hdr, session_id, &users::language_of(users::own_session()));

    if require_consent {
        // On the lock / sign-in screen the consent box would open on the hidden user desktop and wait
        // forever. Showing it on the lock screen would let anyone at the machine approve, so report it.
        let desk = input_desktop_name();
        if !desk.is_empty() && !desk.eq_ignore_ascii_case("default") {
            say("locked");
            return;
        }
        let default_body = format!(
            "Z9 Control Center Remote Desktop request from {}.\nReason: {}\n\nAllow remote screen viewing and control?",
            operator, reason
        );
        let msg = to_wide(&crate::rd_texts::get("consent_body", &default_body));
        let cap = to_wide(&crate::rd_texts::get("consent_title", "Z9 Control Center Remote Access Confirmation"));
        // MB_YESNO | MB_ICONQUESTION | MB_TOPMOST | MB_SETFOREGROUND
        // On its own thread: a thread that has owned a window can never switch desktops again, and the
        // capture thread must be able to follow the screen to the lock screen after the user approves.
        let ans = thread::spawn(move || {
            // SAFETY: `msg` and `cap` are NUL-terminated UTF-16 buffers owned by this thread.
            unsafe { MessageBoxW(0, msg.as_ptr(), cap.as_ptr(), 0x04 | 0x20 | 0x40000 | 0x10000) }
        })
        .join()
        .unwrap_or(0);
        if ans != 6 {
            say("denied");
            return;
        }
        users::ASK_EACH.store(true, Ordering::SeqCst);
    }

    say("active");

    let stop = Arc::new(AtomicBool::new(false));
    let last_input_ms = Arc::new(AtomicU64::new(0));
    let input_wake = Arc::new((std::sync::Mutex::new(0u64), std::sync::Condvar::new()));
    // Clipboard changes made by the remote user are sent to the operator; the text on the clipboard
    // before the session started, and text the operator pasted, are not.
    // SAFETY: `GetClipboardSequenceNumber` takes no arguments.
    let clip_seen = Arc::new(AtomicU32::new(unsafe { GetClipboardSequenceNumber() }));
    let rtc_peer: Arc<std::sync::Mutex<Option<crate::rd_webrtc::RdWebRtcPeer>>> =
        Arc::new(std::sync::Mutex::new(None));

    // Input thread: long-polls the server so clicks and keys are applied at once, not after the next frame.
    let input_thread = {
        let (client, url, auth, sid) = (client.clone(), sync_url.clone(), auth_hdr.clone(), session_id.to_string());
        let (stop, last_input_ms, clip_seen, rtc_peer_in, input_wake_in) = (
            stop.clone(),
            last_input_ms.clone(),
            clip_seen.clone(),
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
                        if !p.inputs.is_empty() {
                            let _ = attach_input_desktop();
                            let chat_url = url.replace("/rd/agent-sync", "/rd/agent-chat");
                            let rtc_url = url.replace("/rd/agent-sync", "/rd/rtc/agent-signal");
                            for ev in &p.inputs {
                                if ev.kind == "chat" {
                                    ensure_win_chat_popup(&chat_url, &auth, &sid);
                                } else if ev.kind == "session" {
                                    // On its own thread: the other user may take a while to answer.
                                    let (client, url, auth, sid) = (client.clone(), url.clone(), auth.clone(), sid.clone());
                                    let wanted = ev.wts_session_id;
                                    thread::spawn(move || users::switch_to(&client, &url, &auth, &sid, wanted));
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
                                    apply_input(ev, &clip_seen);
                                }
                            }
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

    // A screen the power settings switched off gives black frames until someone moves the mouse:
    // switch it on now and keep it on while the session runs (cleared when this process exits).
    // ES_CONTINUOUS | ES_DISPLAY_REQUIRED | ES_SYSTEM_REQUIRED
    // SAFETY: Scalar Win32 flags only.
    unsafe {
        SetThreadExecutionState(0x8000_0000 | 0x2 | 0x1);
        mouse_event(0x0001, 1, 0, 0, 0); // MOUSEEVENTF_MOVE, one pixel and back
        mouse_event(0x0001, (-1i32) as u32, 0, 0, 0);
    }

    let as_system = running_as_system();
    let deadline = Instant::now() + Duration::from_secs(4 * 3600);
    let mut last_hash: u64 = 0;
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
    let mut last_session_check = Instant::now();
    let mut last_report = None::<Instant>;
    let mut wake_seen: u64 = 0;
    let mut handed_over = false;
    while !stop.load(Ordering::SeqCst) && Instant::now() < deadline {
        let t0 = Instant::now();
        let picked = users::take_picked();
        if picked.is_some() || last_session_check.elapsed() > Duration::from_secs(3) {
            last_session_check = Instant::now();
            if picked.is_some() || session_moved() {
                // Start a helper in the session that was picked or has the screen now, for the same remote desktop
                // session, and leave without ending it: the viewer just gets the new frames. When the session asked
                // for consent, a user who was not asked yet is asked by that helper.
                let consent = match (users::ASK_EACH.load(Ordering::SeqCst), picked.is_some()) {
                    (false, _) => "",
                    (true, true) => " --ask-each",
                    (true, false) => " --ask-each --require-consent",
                };
                let tail = format!(
                    "rd-helper --follows{consent} --server {} --token {} --session-id {} --operator {} --reason {}",
                    quote_win_arg(server),
                    quote_win_arg(token),
                    quote_win_arg(session_id),
                    quote_win_arg(operator),
                    quote_win_arg(reason),
                );
                if spawn::spawn_rd_helper_in_session(picked, &tail, None).is_ok() {
                    close_win_chat_popup();
                    handed_over = true;
                    break;
                }
            }
        }
        let mut body = serde_json::json!({ "session_id": session_id, "status": "active", "no_inputs": true });
        let mut sent_relay_video = false;
        let mut send = last_post.elapsed() > Duration::from_secs(2); // heartbeat: also how a stop is noticed
        if let Some((w, h, ow, oh, rgb, active_idx, mons)) = capture_rgb() {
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
                        // Ordered WebRTC RTP track: delta frames are fine here, as long as none is skipped.
                        let frames = enc.encode_all(&rgb, ow as usize, oh as usize, target_fps, br);
                        if !frames.is_empty() {
                            if hash != last_hash {
                                last_change = Instant::now();
                            }
                            last_hash = hash;
                            // Send every frame in order; if one cannot be queued, restart the encoder so the
                            // stream picks up again from a keyframe instead of smearing.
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
                        let frames = enc.encode_all(&rgb, ow as usize, oh as usize, target_fps, br);
                        if let Some((last, last_key)) = frames.last() {
                            if hash != last_hash {
                                last_change = Instant::now();
                            }
                            last_hash = hash;
                            prev_rgb.clear();
                            prev_rgb.extend_from_slice(&rgb);
                            prev_dims = (ow as usize, oh as usize);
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
                            body["monitors"] = serde_json::json!(mons
                                .iter()
                                .enumerate()
                                .map(|(i, &(mx, my, mw, mh))| {
                                    serde_json::json!({ "index": i, "width": mw, "height": mh, "primary": mx == 0 && my == 0 })
                                })
                                .collect::<Vec<_>>());
                            send = true;
                            true
                        } else {
                            false
                        }
                    }
                } else {
                    false
                };
                let can_tile = !sent_video && hash != last_hash && prev_dims == (ow as usize, oh as usize) && tile_streak < 25;
                let sent_tiles = if can_tile {
                    if let Some(tiles) = encode_dirty_tiles(&prev_rgb, &rgb, ow as usize, oh as usize, q) {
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
                        body["monitors"] = serde_json::json!(mons
                            .iter()
                            .enumerate()
                            .map(|(i, &(mx, my, mw, mh))| {
                                serde_json::json!({ "index": i, "width": mw, "height": mh, "primary": mx == 0 && my == 0 })
                            })
                            .collect::<Vec<_>>());
                        send = true;
                        true
                    } else {
                        false
                    }
                } else {
                    false
                };
                if !sent_video && !sent_tiles {
                    let mut out = Vec::with_capacity(131072);
                    if Encoder::new(&mut out, q).encode(&rgb, ow as u16, oh as u16, ColorType::Rgb).is_ok() {
                        if hash != last_hash {
                            last_change = Instant::now();
                        }
                        last_hash = hash;
                        prev_rgb.clear();
                        prev_rgb.extend_from_slice(&rgb);
                        prev_dims = (ow as usize, oh as usize);
                        tile_streak = 0;
                        body["frame_b64"] =
                            serde_json::json!(base64::engine::general_purpose::STANDARD.encode(&out));
                        body["width"] = serde_json::json!(w);
                        body["height"] = serde_json::json!(h);
                        body["out_width"] = serde_json::json!(ow);
                        body["out_height"] = serde_json::json!(oh);
                        body["active_monitor"] = serde_json::json!(active_idx);
                        body["monitors"] = serde_json::json!(mons
                            .iter()
                            .enumerate()
                            .map(|(i, &(mx, my, mw, mh))| {
                                serde_json::json!({ "index": i, "width": mw, "height": mh, "primary": mx == 0 && my == 0 })
                            })
                            .collect::<Vec<_>>());
                        send = true;
                    }
                }
            }
        }
        // SAFETY: `GetClipboardSequenceNumber` takes no arguments.
        let seq = unsafe { GetClipboardSequenceNumber() };
        if seq != clip_seen.load(Ordering::SeqCst) {
            clip_seen.store(seq, Ordering::SeqCst);
            if let Some(txt) = get_clipboard() {
                if !txt.is_empty() {
                    body["clipboard"] = serde_json::json!(txt);
                    send = true;
                }
            }
        }
        if send {
            body["capture_ok"] = serde_json::json!(CAPTURE_OK.load(Ordering::Relaxed));
            body["capture_error"] = serde_json::json!(capture_err());
            body["desktop"] = serde_json::json!(input_desktop_name());
            body["as_system"] = serde_json::json!(as_system);
            if last_report.map_or(true, |t| t.elapsed() > Duration::from_secs(5)) {
                last_report = Some(Instant::now());
                if let Some(list) = users::report() {
                    body["wts_sessions"] = list;
                    body["active_wts_session"] = serde_json::json!(users::own_session());
                }
            }
            body["privacy_curtain"] = serde_json::json!(RD_PRIVACY.load(Ordering::Relaxed));
            fps_frames = fps_frames.saturating_add(1);
            let win_sec = fps_win_start.elapsed().as_secs_f32();
            if win_sec >= 1.5 {
                measured_fps = (fps_frames as f32 / win_sec).min(60.0);
                fps_frames = 0;
                fps_win_start = Instant::now();
            }
            body["actual_fps"] = serde_json::json!((measured_fps * 10.0).round() / 10.0);
            let resp = client.post(&sync_url).header("Authorization", &auth_hdr).json(&body).send();
            last_post = Instant::now();
            match resp.ok().and_then(|r| r.json::<RdSyncResp>().ok()) {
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
    if RD_PRIVACY.load(Ordering::Relaxed) {
        set_privacy_curtain(false);
    }
    if handed_over {
        // The new helper owns the session now; don't wait for this one's input poll (it would swallow input).
        return;
    }

    let _ = client
        .post(&sync_url)
        .header("Authorization", &auth_hdr)
        .json(&serde_json::json!({ "session_id": session_id, "status": "ended", "no_inputs": true }))
        .send();
    let _ = input_thread.join();
}

#[cfg(not(windows))]
pub fn spawn_rd_helper_in_active_session(_args_tail: &str, _hop_cmd: Option<&str>) -> Result<u32, String> {
    Err("rd-spawn is only supported on Windows".to_string())
}

#[cfg(not(windows))]
pub fn run_rd_helper(
    _server: &str,
    _token: &str,
    _session_id: &str,
    _operator: &str,
    _reason: &str,
    _require_consent: bool,
    _probe_file: Option<&str>,
) {
    eprintln!("rd-helper is only supported on Windows");
}

/// Quote a single argument for a Windows `CreateProcessW` / `CommandLineToArgvW` command line.
/// Strips CR/LF/NUL control characters and escapes embedded quotes and trailing backslashes so
/// an argument cannot break out of quotes and inject extra CLI flags.
#[cfg_attr(not(windows), allow(dead_code))]
pub(crate) fn quote_win_arg(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    let mut backslashes = 0usize;
    for ch in s.chars() {
        if matches!(ch, '\0' | '\r' | '\n') {
            continue;
        }
        if ch == '\\' {
            backslashes += 1;
        } else if ch == '"' {
            for _ in 0..(backslashes * 2 + 1) {
                out.push('\\');
            }
            out.push('"');
            backslashes = 0;
        } else {
            for _ in 0..backslashes {
                out.push('\\');
            }
            out.push(ch);
            backslashes = 0;
        }
    }
    for _ in 0..(backslashes * 2) {
        out.push('\\');
    }
    out.push('"');
    out
}

#[cfg(test)]
mod tests {
    use super::quote_win_arg;

    #[test]
    fn quote_win_arg_escapes_quotes_and_trailing_backslashes() {
        assert_eq!(quote_win_arg("abc-123"), "\"abc-123\"");
        assert_eq!(quote_win_arg("hello world"), "\"hello world\"");
        assert_eq!(quote_win_arg(r#"DOMAIN\"#), r#""DOMAIN\\""#);
        assert_eq!(quote_win_arg(r#"a"b"#), r#""a\"b""#);
        assert_eq!(quote_win_arg("line1\r\nline2\0"), "\"line1line2\"");
    }
}
