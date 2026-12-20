//! Zero-Trust security primitives for Z9 Control Center Rust RMM Agent:
//! - Asymmetric Ed25519 command/update/uninstall verification (ed25519-dalek)
//! - Canonical HMAC-SHA256 fallback verification
//! - Strict <= 60s anti-replay TTL & nonce cache
//! - Constant-time digest comparison

use ed25519_dalek::{Signature, VerifyingKey};
use hmac::{Hmac, Mac};
use serde::{Deserialize, Serialize};
use sha2::Sha256;
use std::collections::HashMap;
use std::time::{SystemTime, UNIX_EPOCH};

type HmacSha256 = Hmac<Sha256>;

pub const MAX_COMMAND_TTL_SEC: i64 = 60;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SignedCommandEnvelope {
    pub payload: CommandPayload,
    pub signature: String,
    pub alg: String,
    #[serde(default)]
    pub ed25519_sig: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CommandPayload {
    pub agent_id: String,
    pub cmd_id: String,
    pub expires_at: i64,
    pub issued_at: i64,
    pub nonce: String,
    pub script: String,
    pub shell: String,
    pub timeout_sec: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SignedUpdateEnvelope {
    pub payload: UpdatePayload,
    pub signature: String,
    pub alg: String,
    #[serde(default)]
    pub ed25519_sig: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UpdatePayload {
    pub agent_id: String,
    pub download_url: String,
    pub expires_at: i64,
    pub issued_at: i64,
    pub nonce: String,
    pub sha256: String,
    pub version: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SignedUninstallEnvelope {
    pub payload: UninstallPayload,
    pub signature: String,
    pub alg: String,
    #[serde(default)]
    pub ed25519_sig: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UninstallPayload {
    pub action: String,
    pub agent_id: String,
    pub expires_at: i64,
    pub issued_at: i64,
    pub nonce: String,
}

pub struct ReplayGuard {
    seen_nonces: HashMap<String, i64>,
}

impl ReplayGuard {
    pub fn new() -> Self {
        Self {
            seen_nonces: HashMap::new(),
        }
    }

    pub fn verify_and_record(
        &mut self,
        signing_key: &str,
        ed25519_pubkey: &str,
        expected_agent_id: &str,
        env: &SignedCommandEnvelope,
    ) -> Result<(), String> {
        let now = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map_err(|e| e.to_string())?
            .as_secs() as i64;

        // Prune expired nonces
        self.seen_nonces.retain(|_, exp| *exp >= now);

        let p = &env.payload;
        if p.agent_id != expected_agent_id {
            return Err("Command agent_id mismatch".into());
        }
        if p.expires_at < now {
            return Err("Command expired (anti-replay window exceeded)".into());
        }
        if (p.expires_at - p.issued_at) > (MAX_COMMAND_TTL_SEC + 5) {
            return Err("Command TTL exceeds 60s anti-replay limit".into());
        }
        if self.seen_nonces.contains_key(&p.nonce) {
            return Err("Duplicate command nonce rejected (replay attempt)".into());
        }

        // Canonical sorted-key JSON matching Python's json.dumps(..., sort_keys=True, separators=(",", ":"))
        let canonical = serde_json::to_string(p).map_err(|e| e.to_string())?;
        verify_ed25519_if_present(ed25519_pubkey, &canonical, &env.ed25519_sig)?;
        let mut mac =
            HmacSha256::new_from_slice(signing_key.as_bytes()).map_err(|e| e.to_string())?;
        mac.update(canonical.as_bytes());
        let expected_sig = hex::encode(mac.finalize().into_bytes());

        if !constant_time_eq(expected_sig.as_bytes(), env.signature.as_bytes()) {
            return Err("Invalid HMAC-SHA256 command signature".into());
        }

        self.seen_nonces.insert(p.nonce.clone(), p.expires_at + 10);
        Ok(())
    }

    pub fn verify_update(
        &mut self,
        signing_key: &str,
        ed25519_pubkey: &str,
        expected_agent_id: &str,
        env: &SignedUpdateEnvelope,
    ) -> Result<(), String> {
        let now = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map_err(|e| e.to_string())?
            .as_secs() as i64;
        self.seen_nonces.retain(|_, exp| *exp >= now);
        let p = &env.payload;
        if p.agent_id != expected_agent_id {
            return Err("Update agent_id mismatch".into());
        }
        if p.expires_at < now || (p.expires_at - p.issued_at) > (MAX_COMMAND_TTL_SEC + 5) {
            return Err("Update envelope expired or TTL invalid".into());
        }
        if self.seen_nonces.contains_key(&p.nonce) {
            return Err("Duplicate update nonce rejected".into());
        }
        let canonical = serde_json::to_string(p).map_err(|e| e.to_string())?;
        verify_ed25519_if_present(ed25519_pubkey, &canonical, &env.ed25519_sig)?;
        let mut mac =
            HmacSha256::new_from_slice(signing_key.as_bytes()).map_err(|e| e.to_string())?;
        mac.update(canonical.as_bytes());
        let expected_sig = hex::encode(mac.finalize().into_bytes());
        if !constant_time_eq(expected_sig.as_bytes(), env.signature.as_bytes()) {
            return Err("Invalid HMAC-SHA256 update signature".into());
        }
        self.seen_nonces.insert(p.nonce.clone(), p.expires_at + 10);
        Ok(())
    }

    pub fn verify_uninstall(
        &mut self,
        signing_key: &str,
        ed25519_pubkey: &str,
        expected_agent_id: &str,
        env: &SignedUninstallEnvelope,
    ) -> Result<(), String> {
        let now = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map_err(|e| e.to_string())?
            .as_secs() as i64;
        self.seen_nonces.retain(|_, exp| *exp >= now);
        let p = &env.payload;
        if p.action != "uninstall" || p.agent_id != expected_agent_id {
            return Err("Uninstall payload action/agent_id mismatch".into());
        }
        if p.expires_at < now || (p.expires_at - p.issued_at) > (MAX_COMMAND_TTL_SEC + 5) {
            return Err("Uninstall envelope expired or TTL invalid".into());
        }
        if self.seen_nonces.contains_key(&p.nonce) {
            return Err("Duplicate uninstall nonce rejected".into());
        }
        let canonical = serde_json::to_string(p).map_err(|e| e.to_string())?;
        verify_ed25519_if_present(ed25519_pubkey, &canonical, &env.ed25519_sig)?;
        let mut mac =
            HmacSha256::new_from_slice(signing_key.as_bytes()).map_err(|e| e.to_string())?;
        mac.update(canonical.as_bytes());
        let expected_sig = hex::encode(mac.finalize().into_bytes());
        if !constant_time_eq(expected_sig.as_bytes(), env.signature.as_bytes()) {
            return Err("Invalid HMAC-SHA256 uninstall signature".into());
        }
        self.seen_nonces.insert(p.nonce.clone(), p.expires_at + 10);
        Ok(())
    }
}

/// Strictly verify the Ed25519 signature once the server's public key is pinned.
/// With a pinned key the signature is required: anyone holding only the HMAC key could otherwise strip it
/// and fall back to HMAC. Agents with no pinned key (older servers) keep HMAC-only verification.
fn verify_ed25519_if_present(pinned_pubkey_hex: &str, canonical: &str, sig_hex: &str) -> Result<(), String> {
    let pk_hex = pinned_pubkey_hex.trim();
    let sg_hex = sig_hex.trim();
    if pk_hex.is_empty() {
        return Ok(());
    }
    if sg_hex.is_empty() {
        return Err("Missing Ed25519 signature: the server's Ed25519 key is pinned".to_string());
    }
    let pk_bytes = hex::decode(pk_hex).map_err(|_| "Invalid pinned Ed25519 public key hex".to_string())?;
    let pk_arr: [u8; 32] = pk_bytes
        .try_into()
        .map_err(|_| "Pinned Ed25519 public key must be 32 bytes".to_string())?;
    let vk = VerifyingKey::from_bytes(&pk_arr)
        .map_err(|_| "Invalid Ed25519 verifying key".to_string())?;

    let sig_bytes = hex::decode(sg_hex).map_err(|_| "Invalid Ed25519 signature hex".to_string())?;
    let sig_arr: [u8; 64] = sig_bytes
        .try_into()
        .map_err(|_| "Ed25519 signature must be 64 bytes".to_string())?;
    let sig = Signature::from_bytes(&sig_arr);
    vk.verify_strict(canonical.as_bytes(), &sig)
        .map_err(|_| "Invalid Ed25519 command signature".to_string())
}

pub fn sha256_hex(bytes: &[u8]) -> String {
    use sha2::Digest;
    hex::encode(Sha256::digest(bytes))
}

fn constant_time_eq(a: &[u8], b: &[u8]) -> bool {
    if a.len() != b.len() {
        return false;
    }
    let mut diff = 0u8;
    for (x, y) in a.iter().zip(b.iter()) {
        diff |= x ^ y;
    }
    diff == 0
}
