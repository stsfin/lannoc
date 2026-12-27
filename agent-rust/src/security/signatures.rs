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
        if p.nonce.trim().is_empty() || self.seen_nonces.contains_key(&p.nonce) {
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
        if p.nonce.trim().is_empty() || self.seen_nonces.contains_key(&p.nonce) {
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
        if p.nonce.trim().is_empty() || self.seen_nonces.contains_key(&p.nonce) {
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

#[cfg(test)]
mod tests {
    use super::*;
    use ed25519_dalek::{Signer, SigningKey};

    fn now_sec() -> i64 {
        SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_secs() as i64
    }

    fn hmac_hex<T: Serialize>(key: &str, payload: &T) -> String {
        let canonical = serde_json::to_string(payload).unwrap();
        let mut mac = HmacSha256::new_from_slice(key.as_bytes()).unwrap();
        mac.update(canonical.as_bytes());
        hex::encode(mac.finalize().into_bytes())
    }

    fn ed25519_pair() -> (SigningKey, String) {
        let sk = SigningKey::from_bytes(&[7u8; 32]);
        let pk_hex = hex::encode(sk.verifying_key().to_bytes());
        (sk, pk_hex)
    }

    fn sign_ed25519<T: Serialize>(sk: &SigningKey, payload: &T) -> String {
        let canonical = serde_json::to_string(payload).unwrap();
        hex::encode(sk.sign(canonical.as_bytes()).to_bytes())
    }

    fn make_cmd(agent_id: &str, nonce: &str, issued_at: i64, expires_at: i64) -> CommandPayload {
        CommandPayload {
            agent_id: agent_id.to_string(),
            cmd_id: "cmd_1".to_string(),
            expires_at,
            issued_at,
            nonce: nonce.to_string(),
            script: "echo ok".to_string(),
            shell: "bash".to_string(),
            timeout_sec: 30,
        }
    }

    #[test]
    fn command_valid_hmac_and_ed25519_then_replay_rejected() {
        let mut guard = ReplayGuard::new();
        let key = "test-signing-key";
        let (sk, pk_hex) = ed25519_pair();
        let now = now_sec();
        let p = make_cmd("ag_1", "nonce-1", now, now + 45);
        let env = SignedCommandEnvelope {
            signature: hmac_hex(key, &p),
            ed25519_sig: sign_ed25519(&sk, &p),
            alg: "HMAC-SHA256".to_string(),
            payload: p,
        };
        assert!(guard.verify_and_record(key, &pk_hex, "ag_1", &env).is_ok());
        // Replay with same nonce must fail.
        let err = guard.verify_and_record(key, &pk_hex, "ag_1", &env).unwrap_err();
        assert!(err.contains("nonce"), "unexpected err: {err}");
    }

    #[test]
    fn command_wrong_sig_tampered_and_missing_ed25519_rejected() {
        let mut guard = ReplayGuard::new();
        let key = "test-signing-key";
        let (sk, pk_hex) = ed25519_pair();
        let now = now_sec();
        let p = make_cmd("ag_1", "nonce-2", now, now + 45);
        let good_hmac = hmac_hex(key, &p);
        let good_ed = sign_ed25519(&sk, &p);

        // Wrong HMAC
        let mut bad_hmac = SignedCommandEnvelope {
            payload: p.clone(),
            signature: "00".repeat(32),
            alg: "HMAC-SHA256".to_string(),
            ed25519_sig: good_ed.clone(),
        };
        assert!(guard.verify_and_record(key, &pk_hex, "ag_1", &bad_hmac).is_err());

        // Missing Ed25519 when pubkey is pinned
        bad_hmac.signature = good_hmac.clone();
        bad_hmac.ed25519_sig = String::new();
        let err = guard.verify_and_record(key, &pk_hex, "ag_1", &bad_hmac).unwrap_err();
        assert!(err.contains("Missing Ed25519"), "unexpected err: {err}");

        // Tampered script after signing
        let mut tampered_p = p.clone();
        tampered_p.script = "rm -rf /".to_string();
        let tampered = SignedCommandEnvelope {
            payload: tampered_p,
            signature: good_hmac,
            alg: "HMAC-SHA256".to_string(),
            ed25519_sig: good_ed,
        };
        assert!(guard.verify_and_record(key, &pk_hex, "ag_1", &tampered).is_err());
    }

    #[test]
    fn command_expired_ttl_empty_nonce_and_wrong_agent_rejected() {
        let mut guard = ReplayGuard::new();
        let key = "test-signing-key";
        let now = now_sec();

        // Wrong agent_id
        let p_ag = make_cmd("ag_other", "n-ag", now, now + 30);
        let env_ag = SignedCommandEnvelope { signature: hmac_hex(key, &p_ag), ed25519_sig: String::new(), alg: "HMAC-SHA256".to_string(), payload: p_ag };
        assert!(guard.verify_and_record(key, "", "ag_1", &env_ag).unwrap_err().contains("agent_id"));

        // Expired
        let p_exp = make_cmd("ag_1", "n-exp", now - 60, now - 5);
        let env_exp = SignedCommandEnvelope { signature: hmac_hex(key, &p_exp), ed25519_sig: String::new(), alg: "HMAC-SHA256".to_string(), payload: p_exp };
        assert!(guard.verify_and_record(key, "", "ag_1", &env_exp).unwrap_err().contains("expired"));

        // Excessive TTL (> 65s)
        let p_ttl = make_cmd("ag_1", "n-ttl", now, now + 120);
        let env_ttl = SignedCommandEnvelope { signature: hmac_hex(key, &p_ttl), ed25519_sig: String::new(), alg: "HMAC-SHA256".to_string(), payload: p_ttl };
        assert!(guard.verify_and_record(key, "", "ag_1", &env_ttl).unwrap_err().contains("TTL"));

        // Empty nonce
        let p_empty = make_cmd("ag_1", "", now, now + 30);
        let env_empty = SignedCommandEnvelope { signature: hmac_hex(key, &p_empty), ed25519_sig: String::new(), alg: "HMAC-SHA256".to_string(), payload: p_empty };
        assert!(guard.verify_and_record(key, "", "ag_1", &env_empty).unwrap_err().contains("nonce"));
    }

    #[test]
    fn update_and_uninstall_envelopes_verified_and_checked() {
        let mut guard = ReplayGuard::new();
        let key = "test-signing-key";
        let (sk, pk_hex) = ed25519_pair();
        let now = now_sec();

        // Update: valid then replay rejected
        let up = UpdatePayload {
            agent_id: "ag_1".to_string(),
            download_url: "https://192.0.2.1/agent".to_string(),
            expires_at: now + 40,
            issued_at: now,
            nonce: "upd-1".to_string(),
            sha256: "a".repeat(64),
            version: "5.39.1".to_string(),
        };
        let uenv = SignedUpdateEnvelope {
            signature: hmac_hex(key, &up),
            ed25519_sig: sign_ed25519(&sk, &up),
            alg: "HMAC-SHA256".to_string(),
            payload: up,
        };
        assert!(guard.verify_update(key, &pk_hex, "ag_1", &uenv).is_ok());
        assert!(guard.verify_update(key, &pk_hex, "ag_1", &uenv).is_err());
        assert!(guard.verify_update(key, &pk_hex, "ag_other", &uenv).is_err());

        // Uninstall: wrong action rejected, valid accepted, replay rejected
        let bad_un = UninstallPayload {
            action: "restart".to_string(),
            agent_id: "ag_1".to_string(),
            expires_at: now + 40,
            issued_at: now,
            nonce: "un-bad".to_string(),
        };
        let bad_un_env = SignedUninstallEnvelope {
            signature: hmac_hex(key, &bad_un),
            ed25519_sig: sign_ed25519(&sk, &bad_un),
            alg: "HMAC-SHA256".to_string(),
            payload: bad_un,
        };
        assert!(guard.verify_uninstall(key, &pk_hex, "ag_1", &bad_un_env).is_err());

        let un = UninstallPayload {
            action: "uninstall".to_string(),
            agent_id: "ag_1".to_string(),
            expires_at: now + 40,
            issued_at: now,
            nonce: "un-1".to_string(),
        };
        let un_env = SignedUninstallEnvelope {
            signature: hmac_hex(key, &un),
            ed25519_sig: sign_ed25519(&sk, &un),
            alg: "HMAC-SHA256".to_string(),
            payload: un,
        };
        assert!(guard.verify_uninstall(key, &pk_hex, "ag_1", &un_env).is_ok());
        assert!(guard.verify_uninstall(key, &pk_hex, "ag_1", &un_env).is_err());
    }
}
