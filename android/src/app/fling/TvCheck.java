// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.function.Function;

/** "Check connection": what came of it in words, what to do next, and a report without a name or an address
 *  in it. The checks before it only connect; no key, no power, nothing turned on (MainActivity.showCheck).
 *  No Android here: test/TvCheckCheck.java. */
final class TvCheck {
    /** What the one button under the answer does. */
    static final int NOTHING = 0, NETWORK = 1, RETRY = 2, PAIR = 3, ALLOW = 4, DEBUG = 5;

    static final class Facts {
        TvCaps.Facts tv;
        /** Port → whether it took a connection just now. */
        Map<Integer, Boolean> ports;
        /** Why the TV can't be reached, as the phone sees its networks (Lan.why); null: it can't tell. */
        String why;
        /** The phone itself is on no home network, or on another one: the TV isn't to blame. */
        boolean network;
        String askText;                                    // what to press on the TV, when its remote asks there
    }

    final boolean answers;
    final int next;
    final String text, report;

    /** What the operations are called; one row each, in this order. */
    private static final String[][] NAMES = {{TvCaps.REMOTE, "Пульт"}, {TvCaps.OFF, "Питание"}, {TvCaps.VOLSTEP, "Громкость"},
            {TvCaps.APPS, "Приложения"}, {TvCaps.INPUTS, "Источник"}, {TvCaps.MEDIA, "Воспроизведение"}, {TvCaps.CAST, "Файл на ТВ"}, {TvCaps.SLEEP, "Таймер сна"}};

    TvCheck(Facts f, Function<String, String> t, String about) {
        boolean any = f.tv.ir;
        for (Boolean b : f.ports.values()) any |= b;
        answers = any;
        f.tv.reachable = any;
        String remote = TvCaps.state(f.tv, TvCaps.REMOTE);
        next = !any ? (f.network ? NETWORK : RETRY)
                : TvCaps.ASK.equals(remote) ? (f.tv.link != null ? ALLOW : f.tv.noRemote ? DEBUG : PAIR)
                : TvCaps.DOWN.equals(remote) ? RETRY : NOTHING;
        StringBuilder s = new StringBuilder();
        if (!any) s.append(f.why != null ? f.why : t.apply("ТВ не отвечает. Он включён и в той же сети?"));
        else {
            if (!f.tv.ir) s.append(t.apply("ТВ отвечает."));
            if (next == ALLOW && f.askText != null) s.append(' ').append(f.askText).append('.');
            else if (next == PAIR) s.append(' ').append(t.apply("Сначала нажмите «Связать»")).append('.');
            row(s, f.tv, t, "Работает: %s", TvCaps.YES);
            row(s, f.tv, t, "Не проверено: %s", TvCaps.UNKNOWN);
            row(s, f.tv, t, "Нужно разрешение: %s", TvCaps.ASK);
            row(s, f.tv, t, "Сейчас не отвечает: %s", TvCaps.DOWN);
            row(s, f.tv, t, "Нет на этом ТВ: %s", TvCaps.NO);
        }
        text = s.toString().trim();
        StringBuilder r = new StringBuilder("FlingPort connection check\n").append(about).append('\n');
        r.append("kind: ").append(f.tv.ir ? "infrared" : f.tv.link != null ? f.tv.link : "android/cast").append(", remote: ")
                .append(f.tv.link != null ? f.tv.linkState : f.tv.up ? "up" : f.tv.paired ? "paired" : "not paired").append(", adb: ").append(f.tv.adb).append('\n');
        for (Map.Entry<Integer, Boolean> p : f.ports.entrySet()) r.append("port ").append(p.getKey()).append(p.getValue() ? ": open\n" : ": no answer\n");
        for (String op : TvCaps.OPS) r.append(op).append(": ").append(TvCaps.state(f.tv, op)).append('\n');
        report = r.toString();
    }

    private static void row(StringBuilder s, TvCaps.Facts f, Function<String, String> t, String head, String want) {
        List<String> in = new ArrayList<>();
        for (String[] n : NAMES) if (TvCaps.state(f, n[0]).equals(want)) in.add(t.apply(n[1]));
        if (!in.isEmpty()) s.append(s.length() == 0 ? "" : "\n").append(t.apply(head).replace("%s", String.join(", ", in)));
    }
}
