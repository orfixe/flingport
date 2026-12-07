// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.Activity;
import android.app.Dialog;
import android.content.Context;
import android.content.Intent;
import android.graphics.drawable.ColorDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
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

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Climate: Home Assistant's address and token, a test, and what to show from it (as the PC's
 *  fling_climate_ui). Opened from Settings and by flingport.climate.setup():
 *  ClimateActivity.open(ctx). The saved token is never put into the
 *  field, and it is only ever tried at the address it was saved for. */
public class ClimateActivity extends Activity {
    private Ui ui;
    private ClimateHub hub;
    private EditText url, token;
    private TextView http, status, test, save, forget;
    private LinearLayout pick;
    private int run;                                              // the test that counts; older answers are dropped
    private String[] good;                                        // {address, token} of the last good test
    private final List<HomeAssistant.Choice> shown = new ArrayList<>();
    private final List<Ui.M3Switch> switches = new ArrayList<>();
    private String temperature = "", humidity = "";

    static void open(Context c) { c.startActivity(new Intent(c, ClimateActivity.class)); }

    @Override protected void attachBaseContext(Context base) { super.attachBaseContext(base); Ui.applyNight(this, base); }

    @Override protected void onCreate(Bundle b) {
        L.init(this);
        Ui.applyAccent(this);
        super.onCreate(b);
        ui = new Ui(this);
        hub = Climate.hub(this);
        build();
        load();
    }

    @Override protected void onDestroy() {
        run++;
        super.onDestroy();
    }

    // ------------------------------------------------------------ the screen

    private void build() {
        getWindow().setBackgroundDrawable(new ColorDrawable(ui.page));
        getWindow().setStatusBarColor(0);
        getWindow().setNavigationBarColor(0);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            getWindow().getDecorView();
            WindowInsetsController c = getWindow().getInsetsController();
            int light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            if (c != null) c.setSystemBarsAppearance(ui.dark ? 0 : light, light);
        } else {
            int f = View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION;
            if (!ui.dark) f |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            getWindow().getDecorView().setSystemUiVisibility(f);
        }
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(ui.page);
        scroll.setFillViewport(true);
        scroll.setClipToPadding(false);
        LinearLayout root = ui.col();
        root.setPadding(ui.dp(14), ui.dp(10), ui.dp(14), ui.dp(24));
        FrameLayout center = new FrameLayout(this);
        center.addView(root, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER_HORIZONTAL));
        scroll.addView(center);
        root.addOnLayoutChangeListener((v, l, t, r, bt, ol, ot, or, ob) -> {   // tablets: a centred column
            int max = ui.dp(480);
            if (r - l > max && v.getLayoutParams().width != max) { v.getLayoutParams().width = max; v.requestLayout(); }
        });
        setContentView(scroll);
        scroll.setOnApplyWindowInsetsListener((v, ins) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets i = ins.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(i.left, i.top, i.right, i.bottom);
                return WindowInsets.CONSUMED;
            }
            v.setPadding(ins.getSystemWindowInsetLeft(), ins.getSystemWindowInsetTop(), ins.getSystemWindowInsetRight(), ins.getSystemWindowInsetBottom());
            return ins.consumeSystemWindowInsets();
        });

        LinearLayout header = ui.row();
        header.setPadding(0, ui.dp(6), ui.dp(4), ui.dp(14));
        View back = ui.key("left", null, 36, false, v -> finish());
        back.setContentDescription(L.t("Назад"));
        header.addView(back);
        TextView title = ui.text(L.t("Климат"), 26, ui.fg, true);
        title.setPadding(ui.dp(10), 0, 0, 0);
        header.addView(title, Ui.lpW(1));
        root.addView(header);

        LinearLayout c = ui.card();
        c.setPadding(ui.dp(16), ui.dp(14), ui.dp(16), ui.dp(14));
        root.addView(c, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 18));
        c.addView(note(L.t("Температура в комнате и термостат из Home Assistant. Их показывает виджет «Климат».")));
        url = field(c, L.t("Адрес Home Assistant"), "http://homeassistant.local:8123", InputType.TYPE_TEXT_VARIATION_URI);
        http = note(L.t("Адрес без шифрования (http): токен могут увидеть те, кто подключён к вашей сети."));
        c.addView(http, ui.margins(Ui.lp(-1, -2), 0, 6, 0, 0));
        token = field(c, L.t("Долгосрочный токен доступа"), "", InputType.TYPE_TEXT_VARIATION_PASSWORD);
        token.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        c.addView(note(L.t("Создаётся в Home Assistant: ваш профиль → Безопасность → Долгосрочные токены доступа.")), ui.margins(Ui.lp(-1, -2), 0, 6, 0, 0));
        test = button(c, L.t("Проверить связь"), true, v -> test());
        button(c, L.t("Открыть профиль Home Assistant"), false, v -> profile());
        status = ui.text("", 14, ui.fgA(0.7f), false);
        status.setLineSpacing(0, 1.15f);
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        c.addView(status, ui.margins(Ui.lp(-1, -2), 0, 12, 0, 0));

        pick = ui.card();
        root.addView(pick, ui.margins(Ui.lp(-1, -2), 0, 0, 0, 18));
        save = button(root, L.t("Сохранить"), true, v -> save());
        forget = button(root, L.t("Забыть Home Assistant"), false, v -> forget());

        TextWatcher w = new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int n, int m) {}
            @Override public void onTextChanged(CharSequence s, int a, int n, int m) {}
            @Override public void afterTextChanged(Editable e) {  // a test of the old text no longer counts
                run++;
                good = null;
                test.setEnabled(true);
                say("", false);
                sync();
            }
        };
        url.addTextChangedListener(w);
        token.addTextChangedListener(w);
    }

    private TextView note(String s) {
        TextView t = ui.text(s, 13, ui.fgA(0.55f), false);
        t.setLineSpacing(0, 1.15f);
        return t;
    }

    private EditText field(LinearLayout box, String title, String hint, int variation) {
        TextView t = ui.text(title, 14, ui.fg, true);
        EditText e = ui.field(hint, false);
        e.setInputType(InputType.TYPE_CLASS_TEXT | variation);
        e.setId(View.generateViewId());
        t.setLabelFor(e.getId());
        box.addView(t, ui.margins(Ui.lp(-1, -2), 0, 16, 0, 6));
        box.addView(e, Ui.lp(-1, -2));
        return e;
    }

    private TextView button(LinearLayout box, String text, boolean main, View.OnClickListener on) {
        TextView b = ui.text(text, 15, main ? ui.accent : ui.fg, main);
        b.setGravity(Gravity.CENTER);
        b.setMinHeight(ui.dp(48));
        b.setPadding(ui.dp(16), ui.dp(12), ui.dp(16), ui.dp(12));
        b.setBackground(ui.rippleRound(main ? ui.accA(ui.dark ? 0.22f : 0.14f) : ui.tonal, 14));
        b.setOnClickListener(on);
        b.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View v, android.view.accessibility.AccessibilityNodeInfo i) {
                super.onInitializeAccessibilityNodeInfo(v, i);
                i.setClassName("android.widget.Button");
            }
        });
        box.addView(b, ui.margins(Ui.lp(-1, -2), 0, 10, 0, 0));
        return b;
    }

    private void say(String s, boolean bad) {
        status.setText(s);
        status.setTextColor(bad ? ui.red : ui.fgA(0.7f));
        status.setVisibility(s.isEmpty() ? View.GONE : View.VISIBLE);
    }

    private void sync() {
        boolean plain = false;
        try { plain = ClimateProto.cleanUrl(url.getText().toString()).startsWith("http:"); } catch (ClimateProto.Failure ignored) {}
        http.setVisibility(plain ? View.VISIBLE : View.GONE);
        pick.setVisibility(good != null ? View.VISIBLE : View.GONE);
        save.setVisibility(good != null ? View.VISIBLE : View.GONE);
    }

    static String error(String code) {
        switch (code) {
            case "address": return L.t("Это не похоже на адрес. Пример: http://homeassistant.local:8123");
            case "insecure": return L.t("Этот адрес не в домашней сети: для него нужен https://, иначе токен уйдёт без шифрования.");
            case "unreachable": return L.t("Home Assistant не отвечает. Проверьте адрес и порт (обычно :8123) и что телефон в той же сети. Если имя с .local не находится, введите IP-адрес.");
            case "tls": return L.t("Защищённое соединение не установлено: сертификату не доверяет система или по этому адресу нужен http://.");
            case "redirect": return L.t("Этот адрес перенаправляет на другой. Введите тот, который остаётся в строке браузера.");
            case "auth": return L.t("Home Assistant не принял токен. Создайте новый в профиле и вставьте его целиком.");
            case "blocked": return L.t("Home Assistant заблокировал этот телефон после неудачных входов. Уберите его адрес из ip_bans.yaml и перезапустите Home Assistant.");
            case "busy": return L.t("Home Assistant просит подождать. Повторите через минуту.");
            case "locked": return L.t("Сохранённый токен не открывается, например после переноса данных на другой телефон. Вставьте токен ещё раз.");
            case "unsaved": return L.t("Токен не удалось сохранить или удалить: не хватает места или не отвечает хранилище ключей Android. Повторите ещё раз.");
            default: return L.t("По этому адресу отвечает не Home Assistant.");
        }
    }

    // ------------------------------------------------------------ actions

    /** What is saved, as the screen opens. */
    private void load() {
        String[] login = null;
        String trouble = "";
        try { login = hub.settings.login(); } catch (ClimateProto.Failure e) { trouble = error(e.code); }
        url.setText(login == null ? "" : login[0]);
        token.setText("");
        token.setHint(login == null ? "" : L.t("Токен сохранён. Вставьте новый, чтобы заменить."));
        forget.setVisibility(login != null || !trouble.isEmpty() ? View.VISIBLE : View.GONE);
        say(trouble, true);
        sync();
        if (login != null) test();
    }

    private void profile() {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(ClimateProto.cleanUrl(url.getText().toString()) + "/profile")));
        } catch (ClimateProto.Failure e) {
            say(error(e.code), true);
        } catch (android.content.ActivityNotFoundException e) {
            say(L.t("На телефоне нет браузера."), true);
        }
    }

    private void test() {
        int me = ++run;
        good = null;
        sync();
        String[] login;
        HomeAssistant ha;
        try {
            String at = ClimateProto.cleanUrl(url.getText().toString()), typed = token.getText().toString().trim();
            String[] saved = typed.isEmpty() ? hub.settings.login() : null;
            if (typed.isEmpty() && (saved == null || !saved[0].equals(at))) {       // a saved token stays with its address
                say(L.t("Вставьте токен для этого адреса."), true);
                token.requestFocus();
                return;
            }
            login = typed.isEmpty() ? saved : new String[]{at, typed};
            ha = new HomeAssistant(login[0], login[1], new ArrayList<>(), "", "");
        } catch (ClimateProto.Failure e) {
            say(error(e.code), true);
            return;
        }
        test.setEnabled(false);
        say(L.t("Проверяю Home Assistant…"), false);
        new Thread(() -> {
            HomeAssistant.Choices got = null;
            String code = null;
            try { got = ha.choices(); } catch (ClimateProto.Failure e) { code = e.code; } catch (RuntimeException e) { code = "not_ha"; }
            HomeAssistant.Choices choices = got;
            String failed = code;
            runOnUiThread(() -> {
                if (me != run) return;
                test.setEnabled(true);
                if (failed != null) { say(error(failed), true); return; }
                if (choices.isEmpty()) {
                    say(L.t("Связь есть, но в Home Assistant нет ни термостатов, ни датчиков температуры и влажности."), true);
                    return;
                }
                good = login;
                fill(choices);
                say(L.t("Связь есть. Выберите, что показывать."), false);
                sync();
            });
        }, "climate-test").start();
    }

    private void fill(HomeAssistant.Choices got) {
        pick.removeAllViews();
        shown.clear();
        switches.clear();
        Set<String> ticked = new HashSet<>();
        for (HomeAssistant.Choice c : hub.settings.thermostats()) ticked.add(c.entity);
        temperature = has(got.temperature, hub.settings.sensor("temperature"));
        humidity = has(got.humidity, hub.settings.sensor("humidity"));
        boolean only = got.thermostats.size() == 1 && ticked.isEmpty() && temperature.isEmpty() && humidity.isEmpty();
        if (!got.thermostats.isEmpty()) pick.addView(ui.label(L.t("Какие термостаты показывать")), ui.margins(Ui.lp(-1, -2), 12, 6, 12, 4));
        for (HomeAssistant.Choice c : got.thermostats) {
            LinearLayout r = ui.row();
            r.setPadding(ui.dp(12), ui.dp(10), ui.dp(8), ui.dp(10));
            r.addView(ui.text(c.title(), 16, ui.fg, false), Ui.lpW(1));
            Ui.M3Switch sw = ui.new M3Switch(only || ticked.contains(c.entity));
            sw.setContentDescription(c.title());
            r.addView(sw, ui.margins(Ui.lp(-2, -2), 12, 0, 0, 0));
            r.setOnClickListener(v -> sw.toggle());
            r.setBackground(ui.rippleRound(0, 12));
            pick.addView(r);
            shown.add(c);
            switches.add(sw);
        }
        if (!got.thermostats.isEmpty()) pick.addView(ui.separator());
        sensor(L.t("Отдельный датчик температуры"), got.temperature, true);
        sensor(L.t("Отдельный датчик влажности"), got.humidity, false);
        pick.addView(note(L.t("С одним термостатом значения датчика показываются на нём, иначе отдельно.")), ui.margins(Ui.lp(-1, -2), 12, 4, 12, 8));
    }

    private static String has(List<HomeAssistant.Choice> l, String entity) {
        for (HomeAssistant.Choice c : l) if (c.entity.equals(entity)) return entity;
        return "";
    }

    private void sensor(String title, List<HomeAssistant.Choice> all, boolean temp) {
        LinearLayout r = ui.col();
        r.setPadding(ui.dp(12), ui.dp(10), ui.dp(12), ui.dp(10));
        r.setBackground(ui.rippleRound(0, 12));
        r.addView(ui.text(title, 16, ui.fg, false));
        TextView value = ui.text("", 14, ui.accent, false);
        r.addView(value, ui.margins(Ui.lp(-1, -2), 0, 4, 0, 0));
        Runnable show = () -> {
            String now = temp ? temperature : humidity, name = L.t("Без отдельного датчика");
            for (HomeAssistant.Choice c : all) if (c.entity.equals(now)) name = c.title();
            value.setText(name);
        };
        show.run();
        r.setOnClickListener(v -> {
            LinearLayout list = ui.col();
            ScrollView sv = new ScrollView(this);
            sv.addView(list);
            Dialog[] d = new Dialog[1];
            List<HomeAssistant.Choice> offer = new ArrayList<>(Arrays.asList(new HomeAssistant.Choice("", L.t("Без отдельного датчика"))));
            offer.addAll(all);
            for (HomeAssistant.Choice c : offer) {
                TextView t = ui.text(c.title(), 16, c.entity.equals(temp ? temperature : humidity) ? ui.accent : ui.fg, false);
                t.setPadding(ui.dp(8), ui.dp(14), ui.dp(8), ui.dp(14));
                t.setBackground(ui.rippleRound(0, 12));
                t.setOnClickListener(x -> {
                    if (temp) temperature = c.entity; else humidity = c.entity;
                    show.run();
                    d[0].dismiss();
                });
                list.addView(t, Ui.lp(-1, -2));
            }
            FrameLayout box = new FrameLayout(this);                 // a long list scrolls inside the question
            box.addView(sv, new FrameLayout.LayoutParams(-1, Math.min(offer.size() * ui.dp(50), getResources().getDisplayMetrics().heightPixels / 2)));
            d[0] = ui.ask(this, title, null, box, new String[]{L.t("Отмена")}, new Runnable[]{null});
        });
        pick.addView(r, Ui.lp(-1, -2));
    }

    private void save() {
        if (good == null) return;
        List<HomeAssistant.Choice> on = new ArrayList<>();
        for (int i = 0; i < shown.size(); i++) if (switches.get(i).on) on.add(shown.get(i));
        if (on.isEmpty() && temperature.isEmpty() && humidity.isEmpty()) {
            say(L.t("Отметьте термостат или выберите датчик."), true);
            return;
        }
        String[] login = good;
        try { hub.settings.save(login[0], login[1], on, temperature, humidity); } catch (ClimateProto.Failure e) { say(error(e.code), true); return; }
        hub.reload();
        token.setText("");                                          // its watcher clears `good`
        token.setHint(L.t("Токен сохранён. Вставьте новый, чтобы заменить."));
        good = login;
        sync();
        forget.setVisibility(View.VISIBLE);
        say(L.t("Сохранено. Температура появится в виджете."), false);
    }

    private void forget() {
        try { hub.settings.forget(); } catch (ClimateProto.Failure e) { say(error(e.code), true); return; }
        hub.reload();
        load();
        say(L.t("Home Assistant забыт. Токен удалён с этого телефона; в Home Assistant его можно отозвать в профиле."), false);
    }
}
