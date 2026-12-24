// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.graphics.drawable.ColorDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.DocumentsContract;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.function.Consumer;

/** Settings → TV keys: which TVs let this phone in and how, forget one, and all of them to a file and
 *  back (*.flingkeys, under a passphrase). The files go through Android's own file picker, only when
 *  the person asks. When the keys don't open (KeyVault.Unavailable) the repairs are here. */
public class KeysActivity extends Activity {
    private static final int REQ_SAVE = 1, REQ_OPEN = 2;
    /** The encrypted file while the person picks where it goes (the screen may be rebuilt meanwhile). */
    private static byte[] toSave;
    private static boolean warned;

    private Ui ui;
    private LinearLayout root;
    private TextView status;
    private boolean busy;

    /** The main screen, once per run: the keys don't open, here is where to repair it. */
    static void warn(Activity a, Ui ui) {
        if (warned || !KeyVault.broken(a)) return;
        warned = true;
        ui.ask(a, L.t("Ключи телевизоров не открываются"),
                L.t("Телефон не может расшифровать сохранённые ключи. Файл с ними цел, новые ключи без вас не создаются. Загрузите ключи из файла или начните с новых."),
                null, new String[]{L.t("Открыть «Ключи телевизоров»"), L.t("Позже")},
                new Runnable[]{() -> open(a), null});
    }

    static void open(Context c) { c.startActivity(new Intent(c, KeysActivity.class)); }

    @Override protected void attachBaseContext(Context base) { super.attachBaseContext(base); Ui.applyNight(this, base); }

    @Override protected void onCreate(Bundle b) {
        L.init(this);
        Ui.applyAccent(this);
        super.onCreate(b);
        ui = new Ui(this);
        window();
        build();
    }

    private void window() {
        getWindow().setBackgroundDrawable(new ColorDrawable(ui.page));
        getWindow().setStatusBarColor(0);
        getWindow().setNavigationBarColor(0);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            getWindow().getDecorView();                  // creates the decor: no controller before it
            WindowInsetsController c = getWindow().getInsetsController();
            int light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            if (c != null) c.setSystemBarsAppearance(ui.dark ? 0 : light, light);
        } else {
            int f = View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION;
            if (!ui.dark) f |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            getWindow().getDecorView().setSystemUiVisibility(f);
        }
        ScrollView scroll = ui.new Page();
        scroll.setBackgroundColor(ui.page);
        scroll.setFillViewport(true);
        scroll.setClipToPadding(false);
        root = ui.col();
        root.setPadding(ui.dim(R.dimen.page_pad), ui.dim(R.dimen.page_pad_top), ui.dim(R.dimen.page_pad), ui.dp(24));
        FrameLayout center = new FrameLayout(this);
        center.addView(root, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER_HORIZONTAL));
        scroll.addView(center);
        ui.column(root, 480);
        setContentView(scroll);
        scroll.setOnApplyWindowInsetsListener((v, ins) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets i = ins.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                v.setPadding(i.left, i.top, i.right, i.bottom);
                return WindowInsets.CONSUMED;
            }
            v.setPadding(ins.getSystemWindowInsetLeft(), ins.getSystemWindowInsetTop(), ins.getSystemWindowInsetRight(), ins.getSystemWindowInsetBottom());
            return ins.consumeSystemWindowInsets();
        });
    }

    private void build() {
        root.removeAllViews();
        LinearLayout header = ui.row();
        header.setPaddingRelative(0, ui.dp(6), ui.dp(4), ui.dp(14));
        View back = ui.key("left", null, 36, false, v -> finish());
        back.setContentDescription(L.t("Назад"));
        header.addView(back);
        TextView title = ui.text(L.t("Ключи телевизоров"), 26, ui.fg, true);
        title.setPaddingRelative(ui.dp(10), 0, 0, 0);
        header.addView(title, Ui.lpW(1));
        root.addView(header);
        ui.reach(root, back);

        if (KeyVault.broken(this)) buildBroken();
        else buildKeys();
        status = hint("");
        status.setVisibility(View.GONE);
        root.addView(status);
    }

    private LinearLayout card() {
        LinearLayout c = ui.card();
        root.addView(c, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 18));
        return c;
    }

    private TextView hint(String s) {
        TextView t = ui.text(s, 13, ui.mute, false);
        t.setLineSpacing(0, 1.15f);
        t.setPadding(ui.dp(12), ui.dp(4), ui.dp(12), ui.dp(10));
        return t;
    }

    private void buildBroken() {
        LinearLayout c = card();
        TextView t = ui.text(L.t("Ключи телевизоров не открываются"), 16, ui.fg, true);
        t.setPadding(ui.dp(12), ui.dp(8), ui.dp(12), ui.dp(6));
        c.addView(t);
        c.addView(hint(L.t("Так бывает, если данные перенесли с другого телефона или Android удалил ключ шифрования. Файл с ключами цел и останется на телефоне.")));
        c.addView(ui.row(L.t("Повторить"), "refresh", null, false, v -> {
            if (KeyVault.broken(this)) toast(L.t("Ключи телевизоров не открываются.")); else changed();
        }));
        c.addView(ui.row(L.t("Загрузить из файла"), "download", null, false, v -> pick()));
        c.addView(ui.row(L.t("Начать с новых ключей"), "key", null, false, v -> ui.ask(this, L.t("Начать с новых ключей?"),
                L.t("Телевизоры, ключи которых не нашлись на телефоне, снова спросят разрешение или код. Старый файл останется на телефоне."),
                null, new String[]{L.t("Начать"), L.t("Отмена")}, new Runnable[]{() -> {
                    try { KeyVault.startOver(this); changed(); } catch (IOException e) { failed(e); }
                }, null})));
    }

    private void buildKeys() {
        List<KeyBook.Tv> tvs = KeyVault.read(this, Collections.emptyList(), b -> {
            List<KeyBook.Tv> l = new ArrayList<>();
            for (KeyBook.Tv t : b.tvs) if (!t.empty()) l.add(t);
            return l;
        });
        int adb = KeyVault.read(this, 0, b -> b.adb.size());
        LinearLayout c = card();
        if (tvs.isEmpty()) c.addView(hint(L.t("Здесь появятся телевизоры, которые разрешили этому телефону управлять ими.")));
        for (KeyBook.Tv t : tvs) c.addView(line("tv_play", nameOf(t), what(t), v -> forget(t)));
        c.addView(line("key", L.t("Ключ ADB"), adb == 0 ? L.t("Пока нет")
                : adb == 1 ? L.t("Один для всех ТВ.") : L.t("Свой и прежние: ТВ пустит с любым."), null));

        // to a file and back
        List<View> cells = new ArrayList<>();
        cells.add(ui.tile("upload", L.t("Сохранить в файл"), false, v -> {
            if (busy) return;
            if (tvs.isEmpty() && adb == 0) { toast(L.t("Пока нечего сохранять.")); return; }
            askNewPass(null);
        }));
        cells.add(ui.tile("download", L.t("Загрузить из файла"), false, v -> pick()));
        LinearLayout f = ui.col();
        ui.grid(f, cells, ui.across(), 0);
        root.addView(f, Ui.lp(-1, -2));
        TextView why = hint(L.t("Для нового телефона, компьютера или переустановки: телевизоры не попросят связать их заново. Файл зашифрован вашим паролем. Кто знает пароль и получит файл, сможет управлять вашими ТВ."));
        root.addView(why, ui.margins(Ui.lp(-1, -2), 0, 8, 0, 0));
    }

    private static String nameOf(KeyBook.Tv t) { return !t.name.isEmpty() ? t.name : !t.ip().isEmpty() ? t.ip() : L.t("Телевизор"); }

    private static String what(KeyBook.Tv t) {
        List<String> s = new ArrayList<>();
        if (t.atv != null) s.add("Android TV Remote");
        if (!t.samsung.isEmpty()) s.add("Samsung");
        if (!t.lg.isEmpty()) s.add("LG webOS");
        if (!t.ip().isEmpty() && !t.name.isEmpty()) s.add(t.ip());
        return String.join(" · ", s);
    }

    /** A name and what is kept under it, and the key that forgets it. */
    private View line(String glyph, String name, String what, View.OnClickListener forget) {
        LinearLayout r = ui.row();
        r.setPaddingRelative(ui.dp(8), ui.dp(9), ui.dp(6), ui.dp(9));
        r.addView(ui.disc(glyph, ui.onTonal, ui.tonal), ui.margins(Ui.lp(ui.dp(40), ui.dp(40)), 0, 0, 14, 0));
        LinearLayout t = ui.col();
        t.addView(ui.text(name, 16, ui.fg, false));
        t.addView(ui.text(what, 13, ui.mute, false), ui.margins(Ui.lp(-1, -2), 0, 3, 0, 0));
        r.addView(t, Ui.lpW(1));
        if (forget != null) {
            android.widget.ImageView x = ui.icon("trash", ui.redInk, 48);
            x.setPadding(ui.dp(14), ui.dp(14), ui.dp(14), ui.dp(14));
            x.setBackground(ui.rippleOval(0));
            x.setContentDescription(L.t("Забыть") + ": " + name);
            x.setFocusable(true);
            x.setOnClickListener(forget);
            r.addView(x);
        }
        return r;
    }

    private void forget(KeyBook.Tv t) {
        ui.askRisky(this, L.f("Забыть ключи «%s»?", nameOf(t)),
                L.t("Чтобы снова управлять этим телевизором, его нужно будет связать заново. Остальные ТВ не изменятся."),
                null, new String[]{L.t("Забыть"), L.t("Отмена")}, new Runnable[]{() -> {
                    try { KeyVault.forget(this, t); changed(); } catch (IOException e) { failed(e); }
                }, null});
    }

    /** The main screen sees a new epoch and rebuilds: its sessions reconnect with the keys as they are now. */
    private void changed() {
        android.content.SharedPreferences p = getSharedPreferences("fling", MODE_PRIVATE);
        p.edit().putInt("keys_epoch", p.getInt("keys_epoch", 0) + 1).apply();
        Adb.lastState = "?";
        build();
    }

    private void toast(String s) { Toast.makeText(this, s, Toast.LENGTH_LONG).show(); }

    private void failed(Exception e) {
        Diag.log("keys", "screen: " + e);
        toast(e instanceof KeyVault.Unavailable ? e.getMessage() : L.t("Не получилось: ") + e.getMessage());
        build();                                         // keys that stopped opening: their repairs
    }

    private void busy(String s) {
        busy = s != null;
        status.setText(s == null ? "" : s);
        status.setVisibility(busy ? View.VISIBLE : View.GONE);
    }

    private interface Job<T> { T run() throws Exception; }

    private <T> void work(String text, Job<T> job, Consumer<T> done, Consumer<Exception> fail) {
        busy(text);
        new Thread(() -> {
            T r = null;
            Exception x = null;
            try { r = job.run(); } catch (Exception e) { x = e; }
            final T res = r;
            final Exception err = x;
            runOnUiThread(() -> {
                if (isDestroyed()) return;
                busy(null);
                if (err == null) done.accept(res); else fail.accept(err);
            });
        }, "keys").start();
    }

    private EditText passField(String hint) {
        EditText e = ui.field(hint, false);
        e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        e.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        return e;
    }

    // ------------------------------------------------------------ to a file

    private void askNewPass(String wrong) {
        EditText a = passField(L.t("Пароль")), b = passField(L.t("Ещё раз"));
        LinearLayout box = ui.col();
        box.addView(a, Ui.lp(-1, -2));
        box.addView(b, ui.margins(Ui.lp(-1, -2), 0, 8, 0, 0));
        ui.ask(this, L.t("Пароль для файла"),
                (wrong == null ? "" : wrong + "\n\n") + L.t("Не короче 8 символов. Без него файл не открыть, восстановить пароль нельзя."),
                box, new String[]{L.t("Сохранить"), L.t("Отмена")}, new Runnable[]{() -> {
                    String p = a.getText().toString();
                    if (!KeyFile.longEnough(p)) { askNewPass(L.t("Пароль слишком короткий.")); return; }
                    if (!p.equals(b.getText().toString())) { askNewPass(L.t("Пароли не совпали.")); return; }
                    work(L.t("Шифрую…"), () -> KeyFile.seal(KeyVault.need(this, KeyBook::export), p, KeyFile.ITER), this::save, this::failed);
                }, null});
    }

    private void save(byte[] file) {
        toSave = file;
        String day = new java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.ROOT).format(new java.util.Date());
        Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("application/octet-stream")
                .putExtra(Intent.EXTRA_TITLE, "flingport-" + day + ".flingkeys")
                .putExtra(Intent.EXTRA_LOCAL_ONLY, true);      // this phone's storage, not a cloud
        try { startActivityForResult(i, REQ_SAVE); }
        catch (ActivityNotFoundException e) { toSave = null; toast(L.t("На телефоне нет приложения для выбора файлов.")); }
    }

    private void write(Uri u) {
        final byte[] file = toSave;
        toSave = null;
        work(L.t("Сохраняю…"), () -> {
            try {
                if (file == null) throw new IOException(L.t("сохраните ещё раз."));   // Android closed the app meanwhile
                try (OutputStream o = getContentResolver().openOutputStream(u, "w")) {
                    if (o == null) throw new IOException("no stream");
                    o.write(file);
                }
                return true;
            } catch (Exception e) {
                try { DocumentsContract.deleteDocument(getContentResolver(), u); } catch (Exception ignored) {}   // no empty file left
                throw e;
            }
        }, ok -> toast(L.t("Ключи сохранены в файл.")), this::failed);
    }

    // ------------------------------------------------------------ from a file

    private void pick() {
        if (busy) return;
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
        try { startActivityForResult(i, REQ_OPEN); }
        catch (ActivityNotFoundException e) { toast(L.t("На телефоне нет приложения для выбора файлов.")); }
    }

    @Override protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        Uri u = res == RESULT_OK && data != null ? data.getData() : null;
        if (u == null) { if (req == REQ_SAVE) toSave = null; return; }
        if (req == REQ_SAVE) write(u);
        else if (req == REQ_OPEN) work(L.t("Читаю файл…"), () -> {
            byte[] b;
            try (InputStream in = getContentResolver().openInputStream(u)) {
                if (in == null) throw new IOException("no stream");
                b = readFile(in);
            }
            KeyFile.head(b);
            return b;
        }, b -> askPass(b, null), this::notRead);
    }

    private static byte[] readFile(InputStream in) throws IOException {
        java.io.ByteArrayOutputStream o = new java.io.ByteArrayOutputStream();
        byte[] buf = new byte[16 * 1024];
        for (int n; (n = in.read(buf)) > 0; ) {
            o.write(buf, 0, n);
            if (o.size() > KeyFile.MAX_FILE) throw new KeyFile.Bad(KeyFile.Why.SIZE);
        }
        return o.toByteArray();
    }

    /** Not a key file, or one this version can't read: say which, and another one can be picked at once. */
    private void notRead(Exception e) {
        Diag.log("keys", "import: " + e);
        KeyFile.Why w = e instanceof KeyFile.Bad ? ((KeyFile.Bad) e).why : null;
        String m = w == KeyFile.Why.VERSION ? L.t("Этот файл сделан более новой версией FlingPort. Обновите приложение.")
                : w != null ? L.t("Это не файл ключей FlingPort (.flingkeys), или он повреждён.")
                : L.t("Файл не прочитался.");
        ui.ask(this, L.t("Ключи не загружены"), m, null,
                new String[]{L.t("Выбрать другой файл"), L.t("Отмена")}, new Runnable[]{this::pick, null});
    }

    private void askPass(byte[] file, String wrong) {
        EditText p = passField(L.t("Пароль"));
        ui.ask(this, L.t("Пароль от файла"), wrong == null ? L.t("Тот, с которым файл сохраняли.") : wrong, p,
                new String[]{L.t("Открыть"), L.t("Отмена")}, new Runnable[]{() -> {
                    String s = p.getText().toString();
                    work(L.t("Расшифровываю…"), () -> KeyBook.fromFile(KeyFile.open(file, s)), this::opened, e -> {
                        if (e instanceof KeyFile.Bad && ((KeyFile.Bad) e).why == KeyFile.Why.AUTH)
                            askPass(file, L.t("Пароль не подошёл, или файл изменён. Попробуйте ещё раз."));
                        else notRead(e);
                    });
                }, null});
    }

    private void opened(KeyBook in) {
        if (in.adb.isEmpty() && in.tvs.isEmpty()) { toast(L.t("В файле нет ключей.")); return; }
        if (!KeyVault.broken(this)) { ask(in); return; }
        // the kept keys don't open: the file's go into a new book, the old file stays aside
        ui.ask(this, L.t("Начать с ключей из файла?"),
                L.t("Старый файл с ключами, который не открывается, останется на телефоне."),
                null, new String[]{L.t("Начать"), L.t("Отмена")}, new Runnable[]{() -> {
                    try { KeyVault.startOver(this); ask(in); } catch (IOException e) { failed(e); }
                }, null});
    }

    private void ask(KeyBook in) {
        try {
            KeyBook.Merged m = KeyVault.need(this, b -> b.copy().merge(in, Collections.emptySet()));
            next(in, m, 0, new HashSet<>());
        } catch (IOException e) { failed(e); }
    }

    /** One question per secret that isn't the one kept here; nothing is written before the last answer. */
    private void next(KeyBook in, KeyBook.Merged m, int at, Set<String> replace) {
        if (at == m.conflicts.size()) { merge(in, replace); return; }
        KeyBook.Conflict x = m.conflicts.get(at);
        Runnable take = () -> { replace.add(x.id); next(in, m, at + 1, replace); };
        Runnable leave = () -> next(in, m, at + 1, replace);
        if (x.kind.equals("adb"))
            ui.ask(this, L.t("Взять ключ ADB из файла?"),
                    L.t("У телефона уже есть свой ключ ADB. С ключом из файла телефон войдёт в телевизоры, которые разрешили отладку тому устройству. Прежний ключ останется запасным."),
                    null, new String[]{L.t("Оставить свой"), L.t("Взять из файла")}, new Runnable[]{leave, take}).setCancelable(false);
        else
            ui.ask(this, L.f("Заменить ключ «%s»?", x.name),
                    L.f("Для этого ТВ на телефоне уже есть другой ключ (%s). Если телевизор сейчас слушается телефона, оставьте свой.",
                            x.kind.equals("atv") ? "Android TV Remote" : x.kind.equals("samsung") ? "Samsung" : "LG webOS"),
                    null, new String[]{L.t("Оставить свой"), L.t("Взять из файла")}, new Runnable[]{leave, take}).setCancelable(false);
    }

    private void merge(KeyBook in, Set<String> replace) {
        try {
            int[] n = new int[1];
            KeyVault.edit(this, b -> {
                KeyBook.Merged r = b.merge(in, replace);
                n[0] = r.added + r.replaced;
            });
            changed();
            toast(n[0] == 0 ? L.t("Новых ключей в файле нет.") : L.f("Загружено ключей: %d", n[0]));
        } catch (IOException e) { failed(e); }
    }
}
