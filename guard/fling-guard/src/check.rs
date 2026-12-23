// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
//! Signature check and the full comparison of an install with its signed list.

use crate::manifest::{self, Manifest};
use minisign_verify::{PublicKey, Signature};
use std::fs;
use std::path::Path;

/// The release public keys (minisign). Only files signed with a matching secret key, which never
/// leaves the maintainer's hands, pass. The second one is the spare: it is kept offline and
/// signs only when the first is lost or stolen (SECURITY.md, "The spare key"). A slot whose
/// file has nothing but a comment is empty and accepts nothing.
const PUBLIC_KEYS: [(&str, &str); 2] = [
    ("release key", include_str!("../../../security/fling-release.pub")),
    ("spare release key", include_str!("../../../security/fling-spare.pub")),
];

/// Built by the official release script (`FLING_OFFICIAL=1 cargo build`): such a guard
/// treats a missing or broken signature as tampering. A guard built by anyone else only
/// reports.
pub const OFFICIAL: bool = option_env!("FLING_OFFICIAL").is_some();

/// The key in a .pub file. `None`: an empty slot. A slot with anything but exactly one good key is
/// an error, never a key: a damaged file must not become something that can be signed for.
fn public_key(text: &str) -> Result<Option<PublicKey>, String> {
    let lines: Vec<&str> = text
        .lines()
        .map(str::trim)
        .filter(|l| !l.is_empty() && !l.starts_with("untrusted comment:"))
        .collect();
    match lines.as_slice() {
        [] => Ok(None),
        // "RWQAAA…": a key of zeros, which signatures can be made up for without any secret
        [b64] if b64.contains("AAAAAAAAAAAAAAAAAAAA") => Err("public key: zeros".into()),
        [b64] => PublicKey::from_base64(b64).map(Some).map_err(|e| format!("public key: {e}")),
        _ => Err("public key: more than one".into()),
    }
}

/// Which of `keys` signed this, and the trusted comment.
fn verify_with(keys: &[(&'static str, &str)], data: &[u8], sig_text: &str) -> Result<(&'static str, String), String> {
    let sig = Signature::decode(sig_text).map_err(|e| format!("signature: {e}"))?;
    let mut why = "no public key".to_string();
    for (name, text) in keys {
        match public_key(text) {
            Ok(None) => {}
            Err(e) => why = format!("{name}: {e}"),
            Ok(Some(pk)) => {
                if pk.verify(data, &sig, false).is_ok() {
                    return Ok((name, sig.trusted_comment().to_string()));
                }
                why = "the signature does not match".into();
            }
        }
    }
    Err(why)
}

/// Verify a minisign signature with the release keys; returns the key's name and the trusted comment.
pub fn verify_by(data: &[u8], sig_text: &str) -> Result<(&'static str, String), String> {
    verify_with(&PUBLIC_KEYS, data, sig_text)
}

/// Verify a minisign signature with the release keys; returns the trusted comment.
pub fn verify(data: &[u8], sig_text: &str) -> Result<String, String> {
    verify_by(data, sig_text).map(|(_, tc)| tc)
}

pub enum Load {
    /// no fling.manifest: a build from source
    Unlisted,
    /// a list without a valid release signature
    Unsigned(Manifest, String),
    Signed(Manifest),
}

/// Read the list of `dir` and check its signature (fast: no file is hashed here).
pub fn load(dir: &Path) -> Result<Load, String> {
    let text = match fs::read(dir.join(manifest::MANIFEST)) {
        Ok(t) => t,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(Load::Unlisted),
        Err(e) => return Err(format!("{}: {e}", manifest::MANIFEST)),
    };
    // the signature first: nothing of an unsigned list is trusted, not even its syntax
    let verdict = match fs::read_to_string(dir.join(manifest::SIGNATURE)) {
        Ok(sig) => verify(&text, &sig),
        Err(_) => Err("no signature".into()),
    };
    let m = manifest::parse(std::str::from_utf8(&text).map_err(|_| "manifest is not UTF-8")?)
        .map_err(|e| match &verdict {
            Err(v) => format!("{e} ({v})"),
            Ok(_) => e,
        })?;
    match verdict {
        Ok(tc) if tc == m.trusted_comment() => Ok(Load::Signed(m)),
        Ok(tc) => Ok(Load::Unsigned(m, format!("signed for something else: {tc:?}"))),
        Err(e) => Ok(Load::Unsigned(m, e)),
    }
}

#[derive(Default)]
pub struct Report {
    /// listed files whose contents differ
    pub changed: Vec<String>,
    /// files that are not in the list
    pub foreign: Vec<String>,
    /// listed files that are gone (a broken install, not by itself a danger)
    pub missing: Vec<String>,
}

impl Report {
    pub fn tampered(&self) -> bool {
        !self.changed.is_empty() || !self.foreign.is_empty()
    }
}

/// Hash every file of the install and compare with the list.
pub fn compare(dir: &Path, m: &Manifest) -> Result<Report, String> {
    let mut r = Report::default();
    let present = manifest::walk(dir).map_err(|e| format!("reading {}: {e}", dir.display()))?;
    let mut seen = std::collections::HashSet::new();
    for rel in &present {
        let key = rel.to_lowercase();
        if manifest::is_not_listed(&key) {
            continue;
        }
        match m.files.get(&key) {
            None => r.foreign.push(rel.clone()),
            Some(want) => {
                seen.insert(key);
                match manifest::sha256_file(&dir.join(rel)) {
                    Ok(got) if &got == want => {}
                    _ => r.changed.push(rel.clone()),
                }
            }
        }
    }
    for k in m.files.keys() {
        if !seen.contains(k) {
            r.missing.push(k.clone());
        }
    }
    r.missing.sort();
    Ok(r)
}

#[cfg(test)]
mod tests {
    //! Throw-away keys, made for each run.
    use super::*;
    use minisign::KeyPair;
    use std::io::Cursor;

    const EMPTY: &str = "untrusted comment: empty\n";

    fn pair() -> (KeyPair, String) {
        let k = KeyPair::generate_unencrypted_keypair().unwrap();
        let text = k.pk.to_box().unwrap().to_string();
        (k, text)
    }

    fn sign(k: &KeyPair, data: &[u8]) -> String {
        minisign::sign(None, &k.sk, Cursor::new(data), Some("fling-release version=9.9.9"), None).unwrap().to_string()
    }

    #[test]
    fn either_key_is_enough() {
        let ((a, a_pub), (b, b_pub)) = (pair(), pair());
        let keys = [("release key", a_pub.as_str()), ("spare release key", b_pub.as_str())];
        for (k, name) in [(&a, "release key"), (&b, "spare release key")] {
            let got = verify_with(&keys, b"list", &sign(k, b"list")).unwrap();
            assert_eq!(got, (name, "fling-release version=9.9.9".to_string()));
            assert!(verify_with(&keys, b"lisT", &sign(k, b"list")).is_err());
        }
    }

    #[test]
    fn a_third_key_is_refused() {
        let ((_, a_pub), (_, b_pub), (c, _)) = (pair(), pair(), pair());
        assert!(verify_with(&[("a", &a_pub), ("b", &b_pub)], b"list", &sign(&c, b"list")).is_err());
    }

    #[test]
    fn an_empty_slot_accepts_nothing() {
        let ((a, a_pub), (b, _)) = (pair(), pair());
        let keys = [("a", a_pub.as_str()), ("b", EMPTY)];
        assert!(verify_with(&keys, b"list", &sign(&a, b"list")).is_ok());
        assert!(verify_with(&keys, b"list", &sign(&b, b"list")).is_err());
        assert!(verify_with(&[("a", EMPTY), ("b", "")], b"list", &sign(&a, b"list")).is_err());
    }

    #[test]
    fn a_retired_key_is_refused() {
        let ((old, _), (spare, spare_pub), (_, new_pub)) = (pair(), pair(), pair());
        let keys = [("release key", spare_pub.as_str()), ("spare release key", new_pub.as_str())];
        assert!(verify_with(&keys, b"list", &sign(&spare, b"list")).is_ok());
        assert!(verify_with(&keys, b"list", &sign(&old, b"list")).is_err());
    }

    #[test]
    fn a_damaged_slot_is_not_a_key_and_does_not_spoil_the_other() {
        let ((a, a_pub), (_, b_pub)) = (pair(), pair());
        let zeros = format!("RWQ{}", "A".repeat(53));
        for bad in [zeros.clone(), "RWQxyz".into(), "placeholder".into(), format!("{a_pub}{b_pub}")] {
            assert!(!matches!(public_key(&bad), Ok(Some(_))), "{bad}");
            assert!(verify_with(&[("a", &bad), ("b", &a_pub)], b"list", &sign(&a, b"list")).is_ok());
            assert!(verify_with(&[("a", &bad)], b"list", &sign(&a, b"list")).is_err());
        }
    }

    /// What is built in: the release key is a key, the spare slot is a key or empty, and they differ.
    #[test]
    fn the_built_in_slots_are_sound() {
        assert!(matches!(public_key(PUBLIC_KEYS[0].1), Ok(Some(_))));
        assert!(public_key(PUBLIC_KEYS[1].1).is_ok());
        let line = |t: &str| t.lines().find(|l| l.starts_with("RW")).map(str::to_string);
        assert_ne!(line(PUBLIC_KEYS[0].1), line(PUBLIC_KEYS[1].1));
    }
}
