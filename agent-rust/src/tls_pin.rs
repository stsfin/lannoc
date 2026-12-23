//! Certificate pinning for a LAN NOC server with a self-signed certificate.
//!
//! `enroll --pin-sha256 <hex>` stores the pin in config.json. With a pin, every connection to the server
//! accepts exactly the certificate whose public key (SHA-256 of the SubjectPublicKeyInfo, which stays the
//! same when LAN NOC renews its self-signed certificate) or whole certificate (SHA-256 of the DER) matches.
//! The usual public CA check is then not used: that is what lets a self-signed certificate work. TLS
//! handshake signatures are still verified. Without a pin nothing changes (normal web PKI).

use std::sync::{Arc, OnceLock};

use reqwest::blocking::ClientBuilder;
use rustls::client::danger::{HandshakeSignatureValid, ServerCertVerified, ServerCertVerifier};
use rustls::crypto::{verify_tls12_signature, verify_tls13_signature, CryptoProvider};
use rustls::pki_types::{CertificateDer, ServerName, UnixTime};
use rustls::{DigitallySignedStruct, SignatureScheme};
use sha2::{Digest, Sha256};

static PIN: OnceLock<String> = OnceLock::new();

/// Set once at start-up (from the enroll argument or config.json). Ignored unless it is 64 hex digits.
pub fn set_pin(pin: &str) {
    let p: String = pin.chars().filter(|c| c.is_ascii_hexdigit()).collect::<String>().to_lowercase();
    if p.len() == 64 {
        let _ = PIN.set(p);
    }
}

/// The pin in use, for a helper this process starts; empty without one.
#[cfg(target_os = "macos")]
pub fn current_pin() -> &'static str {
    PIN.get().map(String::as_str).unwrap_or("")
}

/// A client builder for talking to the LAN NOC server: pinned when a pin is set.
pub fn server_client_builder() -> ClientBuilder {
    let b = reqwest::blocking::Client::builder();
    match PIN.get() {
        Some(pin) => b.use_preconfigured_tls(pinned_config(pin)),
        None => b,
    }
}

fn pinned_config(pin: &str) -> rustls::ClientConfig {
    #[allow(deprecated)] // ring has no post-quantum key exchange; reqwest itself uses the same provider
    let provider = Arc::new(rustls::crypto::ring::default_provider());
    let verifier = Arc::new(PinVerifier { pin: pin.to_string(), provider: provider.clone() });
    rustls::ClientConfig::builder_with_provider(provider)
        .with_safe_default_protocol_versions()
        .expect("TLS protocol versions")
        .dangerous()
        .with_custom_certificate_verifier(verifier)
        .with_no_client_auth()
}

#[derive(Debug)]
struct PinVerifier {
    pin: String,
    provider: Arc<CryptoProvider>,
}

impl ServerCertVerifier for PinVerifier {
    fn verify_server_cert(
        &self,
        end_entity: &CertificateDer<'_>,
        _intermediates: &[CertificateDer<'_>],
        _server_name: &ServerName<'_>,
        _ocsp: &[u8],
        _now: UnixTime,
    ) -> Result<ServerCertVerified, rustls::Error> {
        let der = end_entity.as_ref();
        let cert_hash = hex::encode(Sha256::digest(der));
        let spki_hash = spki(der).map(|s| hex::encode(Sha256::digest(s))).unwrap_or_default();
        if cert_hash == self.pin || spki_hash == self.pin {
            Ok(ServerCertVerified::assertion())
        } else {
            Err(rustls::Error::General("server certificate does not match the pinned SHA-256".into()))
        }
    }

    fn verify_tls12_signature(
        &self,
        message: &[u8],
        cert: &CertificateDer<'_>,
        dss: &DigitallySignedStruct,
    ) -> Result<HandshakeSignatureValid, rustls::Error> {
        verify_tls12_signature(message, cert, dss, &self.provider.signature_verification_algorithms)
    }

    fn verify_tls13_signature(
        &self,
        message: &[u8],
        cert: &CertificateDer<'_>,
        dss: &DigitallySignedStruct,
    ) -> Result<HandshakeSignatureValid, rustls::Error> {
        verify_tls13_signature(message, cert, dss, &self.provider.signature_verification_algorithms)
    }

    fn supported_verify_schemes(&self) -> Vec<SignatureScheme> {
        self.provider.signature_verification_algorithms.supported_schemes()
    }
}

/// One DER element at the start of `b`: (tag, whole element, contents).
fn tlv(b: &[u8]) -> Option<(u8, &[u8], &[u8])> {
    let tag = *b.first()?;
    let first = *b.get(1)? as usize;
    let (len, hdr) = if first < 0x80 {
        (first, 2)
    } else {
        let n = first & 0x7f;
        if n == 0 || n > 4 {
            return None;
        }
        let mut l = 0usize;
        for i in 0..n {
            l = (l << 8) | *b.get(2 + i)? as usize;
        }
        (l, 2 + n)
    };
    let end = hdr.checked_add(len)?;
    if end > b.len() {
        return None;
    }
    Some((tag, &b[..end], &b[hdr..end]))
}

/// The SubjectPublicKeyInfo element of an X.509 certificate.
fn spki(cert: &[u8]) -> Option<&[u8]> {
    let (_, _, cert_body) = tlv(cert)?;
    let (_, _, tbs) = tlv(cert_body)?;
    let mut rest = tbs;
    let (tag, el, _) = tlv(rest)?;
    if tag == 0xA0 {
        rest = &rest[el.len()..]; // [0] version
    }
    // serialNumber, signature, issuer, validity, subject, then subjectPublicKeyInfo
    for _ in 0..5 {
        let (_, el, _) = tlv(rest)?;
        rest = &rest[el.len()..];
    }
    let (tag, el, _) = tlv(rest)?;
    if tag == 0x30 { Some(el) } else { None }
}
