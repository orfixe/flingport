// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.IOException;

/** The text field focused on the TV, as the TV tells a paired remote: its whole text after every
 *  change, whoever typed it, and whether it is a password. What the TV sends is shown, a password
 *  too; dots sent in its place are not text. */
final class TvField {
    final String value;
    final boolean password;

    TvField(String value, boolean password) {
        this.value = value == null ? "" : value;
        this.password = password;
    }

    /** Dots in place of the text (some password fields): not text to show or to go on from. */
    boolean masked() {
        if (value.isEmpty()) return false;
        for (int i = 0; i < value.length(); i++) if ("\u2022\u25CF\u2219\u00B7*".indexOf(value.charAt(i)) < 0) return false;
        return true;
    }

    /** Android's inputType of the field (RemoteAppInfo.int2): a password? */
    static boolean isPassword(long inputType) {
        long cls = inputType & 0x0F, var = inputType & 0xFF0;
        return cls == 1 && (var == 0x80 || var == 0x90 || var == 0xE0) || cls == 2 && var == 0x10;
    }

    /** One message of the remote session. `now` itself: it says nothing about the field; null: the
     *  field closed (or there is none); else the field as it is after this message.
     *  Open: RemoteImeKeyInject (20) with text_field_status (2). Changed: RemoteImeShowRequest (22)
     *  with the status (2). Closed: a key inject without the status, or a RemoteImeBatchEdit (21)
     *  with no edit and no ime_counter. The keyboard shown again on the field it was closed on
     *  (`last`): the same empty batch edit with an ime_counter. */
    static TvField read(Proto.R m, TvField now) throws IOException { return read(m, now, null); }

    static TvField read(Proto.R m, TvField now, TvField last) throws IOException {
        Proto.R ime = m.msg(20);
        if (ime != null) {
            Proto.R st = ime.msg(2);
            if (st == null) return null;
            Proto.R app = ime.msg(1);
            // names the app and counts no field (both counters 0): an app that draws its own keyboard
            if (app != null && none(app.varint(1)) && none(st.varint(1)) && none(st.str(2))) return null;
            Long type = app == null ? null : app.varint(2);
            return new TvField(st.str(2), type != null && isPassword(type));
        }
        Proto.R show = m.msg(22);
        Proto.R st = show == null ? null : show.msg(2);
        if (st != null) return new TvField(st.str(2), now != null && now.password);
        Proto.R batch = m.msg(21);
        if (batch != null && !batch.has(3)) {
            Long ime1 = batch.varint(1);
            if (ime1 == null || ime1 == 0) return null;
            if (now == null && last != null) return last;
        }
        return now;
    }

    private static boolean none(Long n) { return n == null || n == 0; }
    private static boolean none(String t) { return t == null || t.isEmpty(); }
}
