// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.Activity;
import android.app.Dialog;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.drawable.ColorDrawable;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.text.InputType;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.net.InetAddress;
import java.net.Socket;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** The TV chooser, as on the PC: opening it starts a search at once, a radar runs while
 *  Flingport looks, and every TV is a card (name, model, address, what answers: Cast, remote,
 *  ADB, the TV's own remote; online dot, delay over Tailscale). Three sources in one place:
 *    • at home — mDNS (Chromecast / Google TV) and SSDP (Samsung, LG webOS), as before;
 *    • ADB — devices on this Wi‑Fi with network debugging on port 5555 that aren't a Cast
 *      device (a Fire TV, an Android box): LIVE and the ADB tools work with them;
 *    • Tailscale — TVs added by their tailnet address, checked and timed on every search.
 *  Android can't list the tailnet's devices (the Tailscale app keeps that to itself), so a
 *  tailnet TV is added once by its 100.x address or MagicDNS name, right here. */
final class DevicePicker {
    interface Host {
        List<Discovery.Device> devices();               // discovered + Samsung + added by hand
        String current();                               // selected host, or null
        boolean paired(String host);                    // Android TV remote paired
        TvLinks links();                                // TVs with a remote of their own (Samsung, LG webOS)
        boolean manual(Discovery.Device d);
        void select(Discovery.Device d);
        void addByAddress(String text);                 // checks it, names it, saves it, selects it
        void addAdbOnly(String host, String name);      // a device that only answers ADB
        void forget(Discovery.Device d);
        boolean renamed(Discovery.Device d);            // has a name given here ("Reset" takes it back)
        void rename(Discovery.Device d, String name);   // empty: back to the TV's own name
        AdbWho adbWho(String ip);                       // off the main thread: what the device says it is; null when it doesn't know this phone
        void adbFound(String ip);                       // the sweep found ADB here: a saved TV at a new address?
        void rescan();                                  // restart mDNS + SSDP
        void closed();                                  // the search is not needed any more
        void tailscaleHelp();                           // install / open Tailscale
        IrRemote ir();                                  // the phone's IR emitter (IR TVs only when it has one)
        void irChanged(Discovery.Device select);        // an IR TV added (select it) or renamed (null)
    }

    private static final int SEARCH_MS = 10_000;

    /** What the list knows about a TV without asking the network. Read off the main thread. */
    private static final class Tv {
        final Discovery.Device d;
        boolean ir, manual, paired;
        String irLabel, own;                            // the TV's own remote: "Samsung Remote ✓"
        int[] ports;
        Tv(Discovery.Device d) { this.d = d; }
        boolean tail() { return Tailnet.isTailnetHost(d.host); }
    }

    /** TvFinder's network: every socket through Lan, all of them closed with the window. */
    private static final class Wire implements TvFinder.Net {
        private final Set<Socket> open = ConcurrentHashMap.newKeySet();
        private volatile boolean closed;

        @Override public long ask(String host, int port, int timeoutMs) { return ask(host, port, timeoutMs, Lan.sure(host)); }
        @Override public long adb(String ip, int timeoutMs) { return ask(ip, TalkBack.ADB_PORT, timeoutMs, false); }
        @Override public boolean honest(String own) { return Tailnet.honest(own); }

        private long ask(String host, int port, int timeoutMs, boolean connectIsEnough) {
            Socket s = null;
            try {
                s = Lan.socket(host);
                open.add(s);
                if (closed) return -1;
                return connectIsEnough ? TalkBack.connectMs(s, host, port, timeoutMs) : TalkBack.ms(s, host, port, timeoutMs, timeoutMs);
            } catch (java.io.IOException e) {
                return -1;
            } finally {
                if (s != null) { open.remove(s); Tls.closeQuietly(s); }
            }
        }

        @Override public void close() {
            closed = true;
            for (Socket s : open) Tls.closeQuietly(s);
        }
    }

    private final Activity a;
    private final Ui ui;
    private final Host host;
    private final Dialog dlg;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final TvFinder finder = new TvFinder(new Wire(), Executors.newFixedThreadPool(TvFinder.AT_ONCE),
            (ms, r) -> main.postDelayed(r, ms), this::draw);
    private final ExecutorService reader = Executors.newSingleThreadExecutor(), names = Executors.newFixedThreadPool(4);
    private final Map<String, String> adbName = new HashMap<>();   // ADB device → what it is called
    private final Map<String, AdbWho> adbWho = new HashMap<>();    // host → what it said about itself (it knows this phone)
    private List<Tv> tvs = new ArrayList<>();
    private boolean tailscale;                                     // the app is installed
    private volatile int reads;
    private boolean closed, touched;                               // a finger is on the list

    private Radar radar;
    private TextView searchTitle, searchHint, againBtn, addHint;
    private LinearLayout homeList, adbList, tailList, tailState, irList;
    private View homeEmpty, adbBox;
    private EditText addField;
    private boolean adding;                                       // an address check is running

    private DevicePicker(Activity a, Ui ui, Host host) {
        this.a = a; this.ui = ui; this.host = host;
        dlg = new Dialog(a, android.R.style.Theme_DeviceDefault_NoActionBar);
        dlg.requestWindowFeature(Window.FEATURE_NO_TITLE);
        dlg.setContentView(build());
        Window w = dlg.getWindow();
        if (w != null) {
            w.setBackgroundDrawable(new ColorDrawable(ui.page));
            w.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
            w.setStatusBarColor(ui.page);
            w.setNavigationBarColor(ui.page);
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                w.getDecorView();
                android.view.WindowInsetsController c = w.getInsetsController();
                if (c != null) {
                    int light = android.view.WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                            | android.view.WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                    c.setSystemBarsAppearance(ui.dark ? 0 : light, light);
                }
            }
        }
        dlg.setOnDismissListener(d -> { closed = true; finder.close(); reader.shutdownNow(); names.shutdownNow(); radar.stop(); host.closed(); if (open == this) open = null; });
    }

    private static DevicePicker open;

    static void show(Activity a, Ui ui, Host host) {
        if (open != null) return;
        open = new DevicePicker(a, ui, host);
        open.dlg.show();
        open.search();
    }

    /** The host's TV list changed (a search result came in): redraw the cards. */
    static void changed() { if (open != null) open.read(); }

    /** An error while the chooser is open (adding by address): shown under the field. */
    static boolean error(String m) {
        if (open == null || !open.adding) return false;           // only the address being added
        open.adding = false;
        open.addHint.setText(m);
        open.addHint.setTextColor(open.ui.red);
        return true;
    }

    /** A TV was picked or added: close the chooser. */
    static void close() { if (open != null) open.dlg.dismiss(); }

    // ------------------------------------------------------------ layout

    private View build() {
        ScrollView sv = new ScrollView(a) {
            @Override public boolean dispatchTouchEvent(MotionEvent e) {
                int m = e.getActionMasked();
                touched = m != MotionEvent.ACTION_UP && m != MotionEvent.ACTION_CANCEL;
                return super.dispatchTouchEvent(e);
            }
        };
        sv.setFillViewport(true);
        sv.setOnApplyWindowInsetsListener((v, ins) -> {          // edge to edge: keep clear of the bars
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets b = ins.getInsets(android.view.WindowInsets.Type.systemBars() | android.view.WindowInsets.Type.ime());
                v.setPadding(b.left, b.top, b.right, b.bottom);
            } else {
                v.setPadding(ins.getSystemWindowInsetLeft(), ins.getSystemWindowInsetTop(), ins.getSystemWindowInsetRight(), ins.getSystemWindowInsetBottom());
            }
            return ins;
        });
        LinearLayout root = ui.col();
        root.setPadding(ui.dp(16), ui.dp(12), ui.dp(16), ui.dp(24));
        sv.addView(root);

        // header: back, title, search again
        LinearLayout name = ui.row();
        View back = ui.key("back", null, 40, false, v -> dlg.dismiss());
        back.setContentDescription(L.t("Назад"));
        name.addView(back);
        TextView title = ui.new Fit(L.t("Телевизоры"), 26, ui.fg, true, 1);
        title.setPadding(ui.dp(12), 0, 0, 0);
        name.addView(title, Ui.lpW(1));
        againBtn = ui.text(L.t("Искать снова"), 14, ui.accent, true);
        againBtn.setPadding(ui.dp(14), ui.dp(8), ui.dp(14), ui.dp(8));
        againBtn.setBackground(ui.rippleRound(ui.accA(0.12f), 18));
        againBtn.setOnClickListener(v -> { search(); sweep(); });
        // a narrow screen with a large font: "Искать снова" under the title, not "Телев-изоры" beside it
        LinearLayout head = ui.new Beside(name, new TextView[]{title}, 40, againBtn, 0, false);
        root.addView(head, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 14));

        // searching: radar + text
        LinearLayout searching = ui.row();
        searching.setGravity(Gravity.CENTER_VERTICAL);
        radar = new Radar(a);
        searching.addView(radar, Ui.lp(ui.dp(64), ui.dp(64)));
        LinearLayout st = ui.col();
        st.setPadding(ui.dp(14), 0, 0, 0);
        searchTitle = ui.text("", 16, ui.fg, true);
        searchHint = ui.text("", 13, ui.fgA(0.55f), false);
        searchHint.setPadding(0, ui.dp(3), 0, 0);
        st.addView(searchTitle);
        st.addView(searchHint);
        searching.addView(st, Ui.lpW(1));
        root.addView(searching, ui.margins(Ui.lp(-1, -2), 4, 0, 0, 16));

        // at home
        root.addView(ui.label(L.t("Wi‑Fi")), ui.margins(Ui.lp(-1, -2), 12, 4, 12, 8));
        homeList = ui.col();
        root.addView(homeList, Ui.lp(-1, -2));
        LinearLayout empty = ui.card();
        empty.setPadding(ui.dp(14), ui.dp(12), ui.dp(14), ui.dp(12));
        empty.addView(ui.text(L.t("Телевизоры не найдены"), 15, ui.fg, true));
        String[] steps = {
                L.t("ТВ включён и подключён к той же сети Wi‑Fi, что и телефон. Гостевая сеть не подходит."),
                L.t("VPN на телефоне выключен."),
                L.t("Android TV и Google TV: Настройки → Система → Об устройстве → 7 раз «Сборка ОС Android TV». Затем Система → Для разработчиков → «Отладка по USB» или «Отладка по Wi‑Fi»."),
                L.t("Не появился — введите адрес ТВ ниже.")};
        for (int i = 0; i < steps.length; i++) {
            TextView line = ui.text((i + 1) + ". " + steps[i], 14, ui.fgA(0.75f), false);
            line.setPadding(0, ui.dp(8), 0, 0);
            empty.addView(line);
            if (i == 2) {
                android.widget.ImageView pic = new android.widget.ImageView(a);
                pic.setAdjustViewBounds(true);
                Motion.picture(pic, MainActivity.howtoAnim(a));
                pic.setClipToOutline(true);
                pic.setBackground(ui.round(0xFF000000, 12));
                empty.addView(pic, ui.margins(Ui.lp(-1, -2), 0, 10, 0, 2));
            }
        }
        homeEmpty = empty;
        root.addView(empty, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 8));

        // ADB-only devices
        LinearLayout ab = ui.col();
        ab.addView(ui.label(L.t("Android с отладкой")), ui.margins(Ui.lp(-1, -2), 12, 12, 12, 8));
        adbList = ui.col();
        ab.addView(adbList, Ui.lp(-1, -2));
        adbBox = ab;
        root.addView(ab, Ui.lp(-1, -2));

        // infrared: only on phones with an emitter
        if (host.ir().available()) {
            root.addView(ui.label(L.t("ИК-пульт")), ui.margins(Ui.lp(-1, -2), 12, 12, 12, 8));
            irList = ui.col();
            root.addView(irList, Ui.lp(-1, -2));
            Ui.Row add = ui.row(L.t("Добавить по ИК"), "tv_plus", null, true,
                    v -> IrUi.add(a, ui, host.ir(), d -> { dlg.dismiss(); host.irChanged(d); }));
            LinearLayout ac = ui.card();
            ac.addView(add);
            root.addView(ac, Ui.lp(-1, -2));
        }

        // Tailscale
        root.addView(ui.label("Tailscale"), ui.margins(Ui.lp(-1, -2), 12, 12, 12, 8));
        tailState = ui.col();
        root.addView(tailState, Ui.lp(-1, -2));
        tailList = ui.col();
        root.addView(tailList, Ui.lp(-1, -2));

        // add by address (LAN IP, tailnet IP or MagicDNS name)
        root.addView(ui.label(L.t("Добавить по адресу")), ui.margins(Ui.lp(-1, -2), 12, 12, 12, 8));
        LinearLayout addCard = ui.card();
        addCard.setPadding(ui.dp(12), ui.dp(12), ui.dp(12), ui.dp(12));
        LinearLayout ar = ui.row();
        ar.setGravity(Gravity.CENTER_VERTICAL);
        addField = ui.field("192.168.1.50", false);
        addField.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        addField.setImeOptions(EditorInfo.IME_ACTION_DONE);
        addField.setSingleLine(true);
        addField.setOnEditorActionListener((v, id, e) -> {
            if (id == EditorInfo.IME_ACTION_DONE || (e != null && e.getKeyCode() == KeyEvent.KEYCODE_ENTER)) { add(); return true; }
            return false;
        });
        ar.addView(addField, Ui.lpW(1));
        TextView addBtn = ui.text(L.t("Добавить"), 15, ui.onAccent, true);
        addBtn.setPadding(ui.dp(16), ui.dp(10), ui.dp(16), ui.dp(10));
        addBtn.setBackground(ui.rippleRound(ui.accent, 10));
        addBtn.setOnClickListener(v -> add());
        ar.addView(addBtn, ui.margins(Ui.lp(-2, -2), 8, 0, 0, 0));
        addCard.addView(ar);
        addHint = ui.text(L.t("Адрес из настроек сети ТВ"), 12, ui.fgA(0.5f), false);
        addHint.setPadding(ui.dp(2), ui.dp(8), 0, 0);
        addCard.addView(addHint);
        root.addView(addCard, Ui.lp(-1, -2));
        return sv;
    }

    // ------------------------------------------------------------ search

    private void search() {
        radar.start();
        host.rescan();
        finder.start(SEARCH_MS);
        read();
    }

    /** ADB devices around the phone: a scan of the whole /24, so only when the person asks for more. */
    private void sweep() { finder.sweep(Lan.ipv4()); }

    /** The TVs and what is saved about them, read off the main thread; then the new ones are asked. */
    private void read() {
        if (closed) return;
        final int mine = ++reads;
        final List<Discovery.Device> all = new ArrayList<>(host.devices());
        reader.execute(() -> {
            if (mine != reads) return;                           // a newer list is on its way
            final boolean ts = Tailnet.installed(a);
            final List<Tv> out = new ArrayList<>();
            for (Discovery.Device d : all) out.add(tv(d));
            main.post(() -> {
                if (closed || mine != reads) return;
                tvs = out;
                tailscale = ts;
                for (Tv t : out) if (!t.ir) finder.look(t.d.host, t.ports, t.tail());
                draw();
            });
        });
    }

    private Tv tv(Discovery.Device d) {
        Tv t = new Tv(d);
        t.ir = host.ir().handles(d.host);
        t.manual = host.manual(d);
        if (t.ir) { t.irLabel = host.ir().label(d.host); return t; }
        TvLink own = host.links().of(d.host);
        if (own != null) t.own = own.tag() + (own.allowed(d.host) ? " ✓" : "");
        else t.paired = host.paired(d.host);
        int[] more = own == null ? new int[0] : own.ports();
        t.ports = java.util.Arrays.copyOf(new int[]{8009, 6466, 5555}, 3 + more.length);      // Cast, remote, ADB
        System.arraycopy(more, 0, t.ports, 3, more.length);
        return t;
    }

    /** A device the look for ADB found: the router's name for it, then its own (its maker and model, a TV
     *  or a phone) when it already knows this phone; nothing shows on its screen. */
    private void askWho(String ip) {
        adbName.put(ip, L.t("Устройство Android"));
        names.execute(() -> {
            String n = null;
            try {
                n = InetAddress.getByName(ip).getCanonicalHostName();
                n = n.equals(ip) ? null : n.replaceAll("\\.(lan|local|home|localdomain)$", "");
            } catch (Exception ignored) {}
            named(ip, n, null);
            AdbWho w = host.adbWho(ip);
            if (w != null) named(ip, w.name, w);
        });
    }

    private void named(String ip, String name, AdbWho who) {
        if (name == null) return;
        main.post(() -> {
            adbName.put(ip, name);
            if (who != null) adbWho.put(ip, who);
            finder.changed();
        });
    }

    private void add() {
        String t = addField.getText().toString().trim();
        if (t.isEmpty()) { addField.requestFocus(); return; }
        addHint.setText(L.f("Проверяю %s…", t));
        addHint.setTextColor(ui.fgA(0.5f));
        adding = true;
        host.addByAddress(t);
    }

    // ------------------------------------------------------------ cards

    /** One card, as it is to be shown. */
    private static final class Row {
        final Discovery.Device d;
        String pic, sub, tags = "";
        boolean current, adbOnly, cross;
        int dot;                                        // 1 answers now, -1 doesn't, 0 not known yet
        Row(Discovery.Device d) { this.d = d; }
        boolean same(Row o) {
            return d.name.equals(o.d.name) && pic.equals(o.pic) && sub.equals(o.sub) && tags.equals(o.tags)
                    && current == o.current && adbOnly == o.adbOnly && cross == o.cross && dot == o.dot;
        }
    }

    /** What changed is redrawn; not under a finger: that would take its tap away. */
    private void draw() {
        if (closed) return;
        if (touched) { finder.changed(); return; }
        Map<String, Row> rows = new LinkedHashMap<>();
        List<Row> home = new ArrayList<>(), tail = new ArrayList<>(), irs = new ArrayList<>(), adb = new ArrayList<>();
        Map<String, Tv> of = new HashMap<>();
        int online = 0;
        for (Tv t : tvs) { of.put(t.d.host, t); rows.put(t.d.host, row(t)); }
        for (String h : finder.adb()) {
            if (!adbName.containsKey(h)) {
                askWho(h);
                if (!of.containsKey(h)) host.adbFound(h);         // its card moves here if it is a saved TV
            }
            if (!rows.containsKey(h)) rows.put(h, adbRow(h));      // not already a TV's card
        }
        for (String h : finder.order(rows.keySet())) {
            Row r = rows.get(h);
            Tv t = of.get(h);
            if (r.dot > 0) online++;
            (t == null ? adb : t.ir ? irs : t.tail() ? tail : home).add(r);
        }
        boolean s = finder.searching();
        if (!s) radar.stop();
        againBtn.setEnabled(!s);
        againBtn.setAlpha(s ? 0.5f : 1f);
        int state = TvFinder.state(s, online, Lan.here(), Lan.blocked());
        searchTitle.setText(state == TvFinder.SEARCHING ? L.t("Ищу телевизоры…") : state == TvFinder.FOUND ? L.f("Найдено: %d", online)
                : state == TvFinder.NO_WIFI ? L.t("Телефон не подключён к Wi‑Fi.") : L.t("Телевизоры не найдены"));
        searchHint.setText(s ? L.t("До 10 секунд") : state == TvFinder.FOUND ? L.t("Нажатие — выбрать, удержание — переименовать")
                : state == TvFinder.BLOCKED ? L.t(MainActivity.VPN_BLOCKS)
                : home.isEmpty() ? L.t("Ниже — что проверить.") : L.t("ТВ из списка не отвечают: выключены или спят."));

        if (irList != null) place(irList, irs);
        place(homeList, home);
        homeEmpty.setVisibility(home.isEmpty() && !s ? View.VISIBLE : View.GONE);
        place(adbList, adb);
        adbBox.setVisibility(adb.isEmpty() ? View.GONE : View.VISIBLE);
        String ts = tailscale + " " + Lan.tailscale();
        if (!ts.equals(tailState.getTag())) {
            tailState.setTag(ts);
            tailState.removeAllViews();
            tailState.addView(tailnetStatus(), ui.margins(Ui.lp(-1, -2), 0, 0, 0, 8));
        }
        place(tailList, tail);
    }

    /** The list's cards become these: one that shows the same stays the view it is. */
    private void place(LinearLayout list, List<Row> rows) {
        Set<String> hosts = new HashSet<>();
        for (Row r : rows) hosts.add(r.d.host);
        for (int i = list.getChildCount() - 1; i >= 0; i--) if (!hosts.contains(((Row) list.getChildAt(i).getTag()).d.host)) list.removeViewAt(i);
        for (int i = 0; i < rows.size(); i++) {
            Row r = rows.get(i), was = i < list.getChildCount() ? (Row) list.getChildAt(i).getTag() : null;
            boolean here = was != null && was.d.host.equals(r.d.host);
            if (here && was.same(r)) continue;
            if (here) list.removeViewAt(i);
            View c = card(r);
            c.setTag(r);
            list.addView(c, i, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 8));
        }
    }

    private Row row(Tv t) {
        Discovery.Device d = t.d;
        Row r = new Row(d);
        r.current = d.host.equals(host.current());
        r.cross = t.manual;
        if (t.ir) { r.pic = "waves"; r.sub = L.t("ИК") + " · " + t.irLabel; return r; }
        r.pic = "tv_play";
        String model = d.model == null || "manual".equals(d.model) ? "" : d.model;
        r.sub = model.isEmpty() || model.equals(d.name) ? d.host : model + " · " + d.host;
        TvFinder.Probe p = finder.probe(d.host);
        Set<Integer> on = p == null ? new HashSet<>() : p.ports;
        r.dot = p == null ? 0 : p.any() ? 1 : -1;
        // what answers: Cast · remote · ADB, plus pairing and origin. The protocols by their real
        // names: the TV's own (Samsung Remote, LG webOS) — ✓ once the TV has allowed this phone
        List<String> tags = new ArrayList<>();
        if (on.contains(8009)) tags.add("Cast");
        if (t.own != null) tags.add(t.own);
        else if (t.paired) tags.add(L.t("Пульт") + " ✓");                  // short: three tags fit one line
        else if (on.contains(6466)) tags.add(L.t("Пульт"));
        if (on.contains(5555)) tags.add("ADB");
        if (t.tail()) tags.add(r.dot > 0 ? "Tailscale · " + p.ms + " " + L.t("мс") : "Tailscale");
        else if (t.manual) tags.add(L.t("вручную"));
        r.tags = String.join("  ·  ", tags);
        return r;
    }

    private Row adbRow(String h) {
        AdbWho who = adbWho.get(h);
        Row r = new Row(new Discovery.Device(adbName.get(h), h, "adb"));
        r.adbOnly = true;
        r.dot = 1;
        r.pic = who == null ? "devices" : who.kind == AdbWho.TV ? "tv_play" : "phone";   // not known yet: neither a TV nor a phone
        r.sub = who == null || who.model == null || who.model.equals(who.name) ? h : who.model + " · " + h;
        r.tags = who != null ? "ADB ✓" : "ADB";
        return r;
    }

    private View tailnetStatus() {
        boolean inst = tailscale, on = inst && Lan.tailscale();
        LinearLayout c = ui.card();
        LinearLayout r = ui.row();
        r.setGravity(Gravity.CENTER_VERTICAL);
        r.setPadding(ui.dp(14), ui.dp(12), ui.dp(8), ui.dp(12));
        View dot = new View(a);
        dot.setBackground(ui.oval(on ? ui.green : inst ? ui.orange : ui.fgA(0.3f)));
        r.addView(dot, Ui.lp(ui.dp(8), ui.dp(8)));
        LinearLayout t = ui.col();
        t.setPadding(0, 0, ui.dp(8), 0);
        TextView name = ui.text(!inst ? L.t("Tailscale не установлен") : on ? L.t("Tailscale включён") : L.t("Tailscale выключен"), 15, ui.fg, false);
        t.addView(name);
        TextView h = ui.text(!inst ? L.t("Для управления вне дома")
                : on ? L.t("Добавьте ТВ по адресу ниже")
                : L.t("Для управления вне дома"), 12, ui.fgA(0.5f), false);
        h.setPadding(0, ui.dp(2), 0, 0);
        t.addView(h);
        TextView b = ui.text(!inst ? L.t("Установить") : L.t("Открыть"), 14, ui.accent, true);
        b.setPadding(ui.dp(10), ui.dp(8), ui.dp(10), ui.dp(8));
        b.setBackground(ui.rippleRound(0, 10));
        b.setOnClickListener(v -> host.tailscaleHelp());
        // the button under the text when the text would be left a column a few letters wide
        r.addView(ui.new Beside(t, new TextView[]{name, h}, 8, b, 0.6f, false), ui.margins(Ui.lpW(1), 12, 0, 0, 0));
        c.addView(r);
        return c;
    }

    private View card(Row w) {
        final Discovery.Device d = w.d;
        LinearLayout c = ui.card();
        if (w.current) c.setBackground(ui.round(ui.accA(0.14f), 14));
        LinearLayout r = ui.row();
        r.setGravity(Gravity.CENTER_VERTICAL);
        r.setPadding(ui.dp(14), ui.dp(12), ui.dp(10), ui.dp(12));
        r.addView(ui.icon(w.pic, w.current ? ui.accent : ui.fgA(0.7f), 24), Ui.lp(ui.dp(26), ui.dp(26)));
        LinearLayout t = ui.col();
        t.setPadding(ui.dp(12), 0, ui.dp(8), 0);
        t.addView(line(d.name, 16, ui.fg, true, 0));
        t.addView(line(w.sub, 12, ui.fgA(0.55f), false, 2));
        if (!w.tags.isEmpty()) t.addView(line(w.tags, 12, ui.accent, false, 4));
        r.addView(t, Ui.lpW(1));
        // online: green answers now, red doesn't, nothing while unknown
        if (w.dot != 0) {
            View dot = new View(a);
            dot.setBackground(ui.oval(w.dot > 0 ? ui.green : ui.red));
            dot.setContentDescription(w.dot > 0 ? L.t("В сети") : L.t("Не в сети"));
            r.addView(dot, ui.margins(Ui.lp(ui.dp(8), ui.dp(8)), 4, 0, 6, 0));
        }
        if (w.current) {
            TextView mark = ui.text("✓", 18, ui.accent, true);
            mark.setContentDescription(L.t("Сейчас выбран"));
            mark.setPadding(ui.dp(6), 0, ui.dp(6), 0);
            r.addView(mark);
        }
        if (w.cross) {
            TextView x = ui.text("✕", 15, ui.fgA(0.55f), false);
            x.setGravity(Gravity.CENTER);
            x.setContentDescription(L.t("Убрать из списка"));
            x.setBackground(ui.rippleOval(0));
            x.setOnClickListener(v -> { host.forget(d); read(); });
            r.addView(x, Ui.lp(ui.dp(36), ui.dp(36)));
        }
        c.addView(r);
        c.setOnClickListener(v -> {
            if (w.adbOnly) host.addAdbOnly(d.host, d.name); else host.select(d);
            dlg.dismiss();
        });
        if (!w.adbOnly) c.setOnLongClickListener(v -> { rename(d); return true; });   // a found ADB device: once added
        c.setForeground(ui.rippleRound(0, 14));
        return c;
    }

    private TextView line(String s, int sp, int color, boolean bold, int top) {
        TextView t = ui.text(s, sp, color, bold);
        t.setSingleLine(true);
        t.setEllipsize(TextUtils.TruncateAt.END);
        t.setPadding(0, ui.dp(top), 0, 0);
        return t;
    }

    /** Long press on a card: the TV's name in Flingport (any TV, kept on this phone). */
    private void rename(Discovery.Device d) {
        EditText e = ui.field(d.name, false);
        e.setText(d.name);
        e.setSingleLine(true);
        e.setSelectAllOnFocus(true);
        e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        boolean back = host.renamed(d);
        List<String> labels = new ArrayList<>();
        List<Runnable> acts = new ArrayList<>();
        labels.add(L.t("Сохранить"));
        acts.add(() -> {
            String n = e.getText().toString().trim();
            if (!n.isEmpty()) { host.rename(d, n); read(); }
        });
        if (back) {
            labels.add(L.t("Вернуть название ТВ"));
            acts.add(() -> { host.rename(d, ""); read(); });
        }
        labels.add(L.t("Отмена"));
        acts.add(null);
        ui.ask(a, L.t("Название"), L.t("Только на этом телефоне."), e,
                labels.toArray(new String[0]), acts.toArray(new Runnable[0]));
    }

    // ------------------------------------------------------------ radar

    /** Three rings spreading from the middle while the search runs (motion off: they stand, lit in turn). */
    private final class Radar extends View {
        private final Paint pt = new Paint(Paint.ANTI_ALIAS_FLAG);
        private long t0;
        private boolean on;

        Radar(Context c) { super(c); pt.setStyle(Paint.Style.STROKE); }

        void start() { t0 = SystemClock.uptimeMillis(); on = true; invalidate(); }
        void stop() { on = false; invalidate(); }

        @Override protected void onDraw(Canvas cv) {
            float w = getWidth(), m = w / 2f;
            pt.setStyle(Paint.Style.FILL);
            pt.setColor(ui.accA(0.16f));
            cv.drawCircle(m, m, w * .2f, pt);
            Ui.Glyph g = new Ui.Glyph("tv_play", ui.accent, 1.6f);
            int s = Math.round(w * .26f);
            g.setBounds(Math.round(m - s / 2f), Math.round(m - s / 2f), Math.round(m + s / 2f), Math.round(m + s / 2f));
            g.draw(cv);
            if (!on) return;
            pt.setStyle(Paint.Style.STROKE);
            pt.setStrokeWidth(ui.dp(1.6f));
            long t = SystemClock.uptimeMillis() - t0;
            boolean moving = Motion.on(getContext());
            for (int k = 0; k < 3; k++) {
                float f = moving ? ((t + k * 600L) % 1800L) / 1800f : (k + 1) / 3.2f;   // 0..1, one ring every 0.6 s
                pt.setColor(Ui.alpha(ui.accent, moving ? (1 - f) * 0.7f : k == MotionRule.lit(t) ? 0.8f : 0.2f));
                cv.drawCircle(m, m, w * (.2f + .3f * f), pt);
            }
            Motion.next(this, moving);
        }
    }
}
