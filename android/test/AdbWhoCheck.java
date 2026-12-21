// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** JVM self-check of what an ADB device says about itself (AdbWho.java):
 *    cd android && javac -d build/check src/app/fling/AdbWho.java test/AdbWhoCheck.java \
 *      && java -ea -cp build/check app.fling.AdbWhoCheck */
public final class AdbWhoCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS AdbWhoCheck " + AdbWhoCheck.checks + " " + AdbWhoCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    public static void main(String[] a) {
        AdbWho w = AdbWho.parse("name=Living room\nmaker=Xiaomi\nbrand=Xiaomi\nmodel=MIBOX4\nkind=tv,nosdcard\n");
        check("the given name is the name", w != null && w.name.equals("Living room"));
        check("the model under it", w != null && "Xiaomi MIBOX4".equals(w.model));
        check("a TV", w != null && w.kind == AdbWho.TV);

        w = AdbWho.parse("name=null\nmaker=samsung\nbrand=samsung\nmodel=SM-S936B\nkind=phone\n");
        check("no given name: maker and model", w != null && w.name.equals("Samsung SM-S936B"));
        check("the model doesn't repeat the name", w != null && w.model == null);
        check("a phone", w != null && w.kind == AdbWho.PHONE);

        w = AdbWho.parse("name=\nmaker=\nbrand=google\nmodel=Chromecast\nkind=nosdcard,tv\r\n");
        check("the brand stands in for the maker", w != null && w.name.equals("Google Chromecast"));
        check("tv anywhere in the list, with \\r", w != null && w.kind == AdbWho.TV);

        w = AdbWho.parse("name=Pixel Tablet\nmaker=Google\nmodel=Pixel Tablet\nkind=tablet,nosdcard\n");
        check("the maker isn't put before a model that is the name", w != null && w.name.equals("Pixel Tablet") && "Google Pixel Tablet".equals(w.model));
        check("a tablet", w != null && w.kind == AdbWho.TABLET);

        w = AdbWho.parse("name=X\nmaker=TCL\nmodel=TCL Smart TV\nkind=tv\n");
        check("a model that starts with the maker stays as it is", w != null && "TCL Smart TV".equals(w.model));

        w = AdbWho.parse("name=My\u0007 TV\t  box\nmaker=a\nmodel=b\nkind=tv\n");
        check("control characters go", w != null && w.name.equals("My TV box"));

        StringBuilder longName = new StringBuilder("name=");
        for (int i = 0; i < 200; i++) longName.append('n');
        w = AdbWho.parse(longName + "\nkind=tv\n");
        check("a long name is cut", w != null && w.name.length() == 48);

        check("nothing said: null", AdbWho.parse("name=null\nmaker=\nbrand=\nmodel=\nkind=\n") == null);
        check("an empty answer: null", AdbWho.parse("") == null);
        check("null: null", AdbWho.parse(null) == null);
        check("lines without '=' are skipped", AdbWho.parse("error: closed\n") == null);
        w = AdbWho.parse("model=Box\n");
        check("unknown kind counts as a phone-like device", w != null && w.kind == AdbWho.PHONE && w.name.equals("Box"));
    }
}
