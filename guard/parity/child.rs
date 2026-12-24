// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
//! A program without a signature, for guard/parity: what the guard has to judge.
//!   child sleep <s> [<file>]            write its pid into <file> and wait
//!   child burn <s> <threads>            keep <threads> cores busy
//!   child run <s> <exe> [<arg>…]        start another program, then wait
//!   child later <s> <exe> [<arg>…]      wait, start another program, wait again
use std::time::{Duration, Instant};

fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let secs = Duration::from_secs(a.get(1).and_then(|s| s.parse().ok()).unwrap_or(30));
    let start = || {
        let _ = std::process::Command::new(&a[2]).args(&a[3..]).spawn();
    };
    match a.first().map(String::as_str) {
        Some("burn") => {
            let end = Instant::now() + secs;
            for _ in 0..a[2].parse::<u32>().unwrap() {
                std::thread::spawn(move || while Instant::now() < end { std::hint::spin_loop() });
            }
        }
        Some("run") => start(),
        Some("later") => {
            std::thread::sleep(secs);
            start();
        }
        _ => {
            if let Some(f) = a.get(2) {
                let _ = std::fs::write(f, std::process::id().to_string());
            }
        }
    }
    std::thread::sleep(secs);
}
