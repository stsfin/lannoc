//! Phase 31.1 — Real WebRTC H.264 Video Track Peer for Z9 Remote Desktop (`webrtc-rs`).
//!
//! Exchanges SDP offer/answer and trickle ICE candidates with Z9 Control Center's
//! `/api/v56/rmm-agent/rd/rtc/agent-signal` relay. Respects `disabled: true` (off by default)
//! and falls back cleanly if ICE does not connect within ~6 seconds.

#![allow(dead_code)]

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;

#[cfg(feature = "rd-webrtc")]
pub struct RdWebRtcPeer {
    connected: Arc<AtomicBool>,
    stopped: Arc<AtomicBool>,
    sample_tx: tokio::sync::mpsc::Sender<(Vec<u8>, u64)>,
}

#[cfg(not(feature = "rd-webrtc"))]
pub struct RdWebRtcPeer;

#[cfg(not(feature = "rd-webrtc"))]
impl RdWebRtcPeer {
    pub fn start(_signal_url: String, _auth_hdr: String, _session_id: String, _offer_sdp: String) -> Self {
        Self
    }
    pub fn is_connected(&self) -> bool {
        false
    }
    pub fn send_h264(&self, _annex_b: Vec<u8>, _duration_ms: u64) -> bool {
        false
    }
    pub fn stop(&self) {}
}

#[cfg(feature = "rd-webrtc")]
impl RdWebRtcPeer {
    pub fn start(signal_url: String, auth_hdr: String, session_id: String, offer_sdp: String) -> Self {
        let connected = Arc::new(AtomicBool::new(false));
        let stopped = Arc::new(AtomicBool::new(false));
        let (sample_tx, mut sample_rx) = tokio::sync::mpsc::channel::<(Vec<u8>, u64)>(120);

        let conn_c = connected.clone();
        let stop_c = stopped.clone();
        std::thread::spawn(move || {
            // reqwest's blocking client panics when it is used (or its last copy dropped) inside an async
            // runtime: build it and make the first request here, on this plain thread, and keep one copy
            // alive until the runtime has shut down. Inside the runtime it is only used via spawn_blocking.
            let http = match crate::tls_pin::server_client_builder()
                .timeout(std::time::Duration::from_secs(10))
                .build()
            {
                Ok(c) => c,
                Err(_) => return,
            };
            // 1. Fetch ICE servers, the full offer, and check that WebRTC is enabled on the server.
            let poll_url = format!("{signal_url}?session_id={session_id}&since_ice=0");
            let init_val: serde_json::Value = match http
                .get(&poll_url)
                .header("Authorization", &auth_hdr)
                .send()
                .ok()
                .and_then(|r| r.json().ok())
            {
                Some(v) => v,
                None => return,
            };
            if init_val.get("disabled").and_then(|v| v.as_bool()).unwrap_or(false)
                || !init_val.get("ok").and_then(|v| v.as_bool()).unwrap_or(false)
            {
                return;
            }
            // The offer in the poll is complete; the copy in the input event is cut at 16 KB.
            let polled_sdp = init_val
                .get("offer")
                .and_then(|o| o.get("sdp"))
                .and_then(|s| s.as_str())
                .unwrap_or("")
                .to_string();
            let sdp_str = if !polled_sdp.trim().is_empty() { polled_sdp } else { offer_sdp };
            if sdp_str.trim().is_empty() {
                return;
            }
            let http_keep = http.clone();
            let rt = match tokio::runtime::Builder::new_multi_thread()
                .worker_threads(2)
                .enable_all()
                .build()
            {
                Ok(r) => r,
                Err(_) => return,
            };
            rt.block_on(async move {
                use bytes::Bytes;
                use std::time::{Duration, Instant};
                use webrtc::api::interceptor_registry::register_default_interceptors;
                use webrtc::api::media_engine::{MediaEngine, MIME_TYPE_H264};
                use webrtc::api::APIBuilder;
                use webrtc::ice_transport::ice_candidate::RTCIceCandidateInit;
                use webrtc::ice_transport::ice_server::RTCIceServer;
                use webrtc::interceptor::registry::Registry;
                use webrtc::media::Sample;
                use webrtc::peer_connection::configuration::RTCConfiguration;
                use webrtc::peer_connection::peer_connection_state::RTCPeerConnectionState;
                use webrtc::peer_connection::sdp::session_description::RTCSessionDescription;
                use webrtc::rtp_transceiver::rtp_codec::RTCRtpCodecCapability;
                use webrtc::track::track_local::track_local_static_sample::TrackLocalStaticSample;
                use webrtc::track::track_local::TrackLocal;

                let mut ice_servers: Vec<RTCIceServer> = Vec::new();
                if let Some(arr) = init_val.get("ice_servers").and_then(|v| v.as_array()) {
                    for item in arr {
                        let urls: Vec<String> = if let Some(uarr) = item.get("urls").and_then(|v| v.as_array()) {
                            uarr.iter().filter_map(|x| x.as_str().map(|s| s.to_string())).collect()
                        } else if let Some(us) = item.get("urls").and_then(|v| v.as_str()) {
                            vec![us.to_string()]
                        } else {
                            Vec::new()
                        };
                        if !urls.is_empty() {
                            ice_servers.push(RTCIceServer {
                                urls,
                                username: item.get("username").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                                credential: item.get("credential").and_then(|v| v.as_str()).unwrap_or("").to_string(),
                                ..Default::default()
                            });
                        }
                    }
                }

                // 2. Build WebRTC API + PeerConnection + H.264 video track.
                let mut m = MediaEngine::default();
                if m.register_default_codecs().is_err() {
                    return;
                }
                let mut reg = Registry::new();
                reg = match register_default_interceptors(reg, &mut m) {
                    Ok(r) => r,
                    Err(_) => return,
                };
                let api = APIBuilder::new()
                    .with_media_engine(m)
                    .with_interceptor_registry(reg)
                    .build();
                let pc = match api
                    .new_peer_connection(RTCConfiguration {
                        ice_servers,
                        ..Default::default()
                    })
                    .await
                {
                    Ok(p) => Arc::new(p),
                    Err(_) => return,
                };

                let video_track = Arc::new(TrackLocalStaticSample::new(
                    RTCRtpCodecCapability {
                        mime_type: MIME_TYPE_H264.to_owned(),
                        ..Default::default()
                    },
                    "video".to_owned(),
                    "z9-rd".to_owned(),
                ));
                if pc
                    .add_track(Arc::clone(&video_track) as Arc<dyn TrackLocal + Send + Sync>)
                    .await
                    .is_err()
                {
                    let _ = pc.close().await;
                    return;
                }

                // 3. Trickle local ICE candidates to server relay.
                let sig_ice = signal_url.clone();
                let auth_ice = auth_hdr.clone();
                let sid_ice = session_id.clone();
                let http_ice = http.clone();
                pc.on_ice_candidate(Box::new(move |cand_opt| {
                    let sig_u = sig_ice.clone();
                    let au = auth_ice.clone();
                    let si = sid_ice.clone();
                    let cli = http_ice.clone();
                    Box::pin(async move {
                        if let Some(c) = cand_opt {
                            if let Ok(init) = c.to_json() {
                                let body = serde_json::json!({
                                    "session_id": si,
                                    "kind": "ice",
                                    "candidate": {
                                        "candidate": init.candidate,
                                        "sdpMid": init.sdp_mid,
                                        "sdpMLineIndex": init.sdp_mline_index,
                                    }
                                });
                                let _ = tokio::task::spawn_blocking(move || {
                                    let _ = cli.post(&sig_u).header("Authorization", &au).json(&body).send();
                                })
                                .await;
                            }
                        }
                    })
                }));

                let conn_st = conn_c.clone();
                let stop_st = stop_c.clone();
                pc.on_peer_connection_state_change(Box::new(move |st| {
                    match st {
                        RTCPeerConnectionState::Connected => conn_st.store(true, Ordering::SeqCst),
                        RTCPeerConnectionState::Failed
                        | RTCPeerConnectionState::Disconnected
                        | RTCPeerConnectionState::Closed => {
                            conn_st.store(false, Ordering::SeqCst);
                            stop_st.store(true, Ordering::SeqCst);
                        }
                        _ => {}
                    }
                    Box::pin(async {})
                }));

                // 4. Set remote offer, create & post SDP answer.
                let offer = match RTCSessionDescription::offer(sdp_str) {
                    Ok(o) => o,
                    Err(_) => {
                        let _ = pc.close().await;
                        return;
                    }
                };
                if pc.set_remote_description(offer).await.is_err() {
                    let _ = pc.close().await;
                    return;
                }
                let answer = match pc.create_answer(None).await {
                    Ok(a) => a,
                    Err(_) => {
                        let _ = pc.close().await;
                        return;
                    }
                };
                if pc.set_local_description(answer.clone()).await.is_err() {
                    let _ = pc.close().await;
                    return;
                }
                let ans_body = serde_json::json!({
                    "session_id": session_id,
                    "kind": "answer",
                    "sdp": answer.sdp,
                });
                {
                    let (cli, u, au) = (http.clone(), signal_url.clone(), auth_hdr.clone());
                    let _ = tokio::task::spawn_blocking(move || {
                        let _ = cli.post(&u).header("Authorization", &au).json(&ans_body).send();
                    })
                    .await;
                }

                // 5. Poll remote ICE candidates until connected (or ~6 s timeout -> clean fallback).
                let pc_ice = pc.clone();
                let stop_ice = stop_c.clone();
                let conn_ice = conn_c.clone();
                let sig_p = signal_url.clone();
                let auth_p = auth_hdr.clone();
                let sid_p = session_id.clone();
                let http_p = http.clone();
                tokio::spawn(async move {
                    let mut since_ice: u64 = 0;
                    let deadline = Instant::now() + Duration::from_secs(6);
                    while !stop_ice.load(Ordering::SeqCst) && Instant::now() < deadline {
                        let u = format!("{sig_p}?session_id={sid_p}&since_ice={since_ice}");
                        let cli = http_p.clone();
                        let au = auth_p.clone();
                        let res = tokio::task::spawn_blocking(move || {
                            cli.get(&u).header("Authorization", &au).send().ok().and_then(|r| r.json::<serde_json::Value>().ok())
                        })
                        .await
                        .ok()
                        .flatten();
                        if let Some(v) = res {
                            if v.get("stop").and_then(|s| s.as_bool()).unwrap_or(false)
                                || v.get("disabled").and_then(|s| s.as_bool()).unwrap_or(false)
                            {
                                stop_ice.store(true, Ordering::SeqCst);
                                break;
                            }
                            if let Some(cands) = v.get("ice_candidates").and_then(|c| c.as_array()) {
                                for item in cands {
                                    if let Some(sq) = item.get("seq").and_then(|s| s.as_u64()) {
                                        since_ice = since_ice.max(sq);
                                    }
                                    if let Some(co) = item.get("candidate") {
                                        if let Some(cs) = co.get("candidate").and_then(|s| s.as_str()) {
                                            let init = RTCIceCandidateInit {
                                                candidate: cs.to_string(),
                                                sdp_mid: co.get("sdpMid").and_then(|s| s.as_str()).map(|s| s.to_string()),
                                                sdp_mline_index: co.get("sdpMLineIndex").and_then(|s| s.as_u64()).map(|n| n as u16),
                                                username_fragment: None,
                                            };
                                            let _ = pc_ice.add_ice_candidate(init).await;
                                        }
                                    }
                                }
                            }
                        }
                        if conn_ice.load(Ordering::SeqCst) {
                            break;
                        }
                        tokio::time::sleep(Duration::from_millis(300)).await;
                    }
                    if !conn_ice.load(Ordering::SeqCst) {
                        stop_ice.store(true, Ordering::SeqCst);
                    }
                });

                // 6. Pump H.264 Annex-B samples into the WebRTC RTP video track while connected.
                while !stop_c.load(Ordering::SeqCst) {
                    match tokio::time::timeout(Duration::from_millis(250), sample_rx.recv()).await {
                        Ok(Some((data, dur_ms))) => {
                            if conn_c.load(Ordering::SeqCst) {
                                let _ = video_track
                                    .write_sample(&Sample {
                                        data: Bytes::from(data),
                                        duration: Duration::from_millis(dur_ms.clamp(10, 500)),
                                        ..Default::default()
                                    })
                                    .await;
                            }
                        }
                        Ok(None) => break,
                        Err(_) => {}
                    }
                }
                conn_c.store(false, Ordering::SeqCst);
                let _ = pc.close().await;
            });
            // Shut the runtime down here, outside async code, before the last client copy goes.
            drop(rt);
            drop(http_keep);
        });

        Self {
            connected,
            stopped,
            sample_tx,
        }
    }

    pub fn is_connected(&self) -> bool {
        self.connected.load(Ordering::SeqCst) && !self.stopped.load(Ordering::SeqCst)
    }

    /// Queue one H.264 access unit. Returns false when it could not be queued: the stream then has a
    /// gap, and the caller must restart the encoder so the next frame is a keyframe.
    pub fn send_h264(&self, annex_b: Vec<u8>, duration_ms: u64) -> bool {
        self.is_connected() && self.sample_tx.try_send((annex_b, duration_ms)).is_ok()
    }

    pub fn stop(&self) {
        self.stopped.store(true, Ordering::SeqCst);
        self.connected.store(false, Ordering::SeqCst);
    }
}

#[cfg(feature = "rd-webrtc")]
impl Drop for RdWebRtcPeer {
    fn drop(&mut self) {
        self.stop();
    }
}
