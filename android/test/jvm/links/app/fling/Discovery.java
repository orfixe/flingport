// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** JVM-only: just the entry of the TV list. */
final class Discovery {
    static final class Device {
        final String name, host, model, id;
        Device(String name, String host, String model) { this(name, host, model, null); }
        Device(String name, String host, String model, String id) { this.name = name; this.host = host; this.model = model; this.id = id; }
    }
}
