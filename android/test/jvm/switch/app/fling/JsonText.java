// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** JVM-only: the app's JSON reader for the org.json stand-in. */
public final class JsonText { public static Object parse(String s) { return WebOsProto.Json.parse(s); } }
