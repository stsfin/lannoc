//! Zero-Trust security primitives for LAN NOC Rust RMM Agent:
//! - Canonical HMAC-SHA256 command signature verification
//! - Strict <= 60s anti-replay TTL & nonce cache
//! - Constant-time digest comparison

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
