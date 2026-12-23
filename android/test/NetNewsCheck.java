// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** JVM self-check of what counts as news about the network (NetNews.java):
 *    cd android && javac -d build/check src/app/fling/NetNews.java test/NetNewsCheck.java \
 *      && java -ea -cp build/check app.fling.NetNewsCheck */
public final class NetNewsCheck {
    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAIL " + what); }
    }

    public static void main(String[] a) {
        NetNews n = new NetNews();
        check("the present network, told at the start, is no other route", n.available("wifi") == NetNews.NEWS);
        check("what it can do, the first time", n.kind(8) == NetNews.NEWS);
        for (int i = 0; i < 5; i++) check("the signal: nothing", n.kind(8) == NetNews.NOTHING);
        check("the internet is there now", n.kind(9) == NetNews.NEWS);
        check("the same network again", n.available(new String("wifi")) == NetNews.NEWS);
        check("Wi-Fi to mobile data", n.available("cell") == NetNews.ROUTE);
        check("and back", n.available("wifi") == NetNews.ROUTE);
        check("no network", n.lost() == NetNews.ROUTE);
        check("the same abilities after a loss are news", n.kind(9) == NetNews.NEWS);
        check("a watcher started anew knows nothing of the last one", new NetNews().available("cell") == NetNews.NEWS);
        System.out.println("CHECKS NetNewsCheck " + checks + " " + failures);
        System.exit(failures == 0 ? 0 : 1);
    }
}
