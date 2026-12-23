// SPDX-License-Identifier: MIT
package app.fling;

import java.io.File;
import java.util.HashSet;
import java.util.Set;
import javax.xml.parsers.DocumentBuilderFactory;
import org.w3c.dom.Element;

/** Branding can change. Android component names are case-sensitive and pinned by launchers. */
public final class LauncherCheck {
    public static void main(String[] args) throws Exception {
        var factory = DocumentBuilderFactory.newInstance();
        factory.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
        var doc = factory.newDocumentBuilder().parse(new File("AndroidManifest.xml"));
        var activities = doc.getElementsByTagName("activity");
        boolean declared = false;
        for (int i = 0; i < activities.getLength(); i++) {
            var activity = (Element) activities.item(i);
            if (".Flingport".equals(activity.getAttribute("android:name"))) declared = true;
        }
        assert declared : "Missing app.fling.Flingport activity";
        var aliases = doc.getElementsByTagName("activity-alias");
        Set<String> names = new HashSet<>();
        for (int i = 0; i < aliases.getLength(); i++) {
            var alias = (Element) aliases.item(i);
            String name = alias.getAttribute("android:name");
            assert ".Flingport".equals(alias.getAttribute("android:targetActivity")) : name;
            names.add(name);
        }
        assert names.containsAll(Set.of(".MainActivity", ".IconYou", ".IconNight", ".IconPaper",
                ".IconSea", ".IconSunset", ".IconForest", ".IconGraphite")) : names;
        var styles = factory.newDocumentBuilder().parse(new File("res/values/fling_splashes.xml"));
        int extra = 0;
        for (String id : new String[]{"Fling", "You", "Night", "Paper", "Sea", "Sunset", "Forest", "Graphite"}) {
            String suffix = id.equals("Fling") ? "" : "_" + id.toLowerCase(java.util.Locale.ROOT);
            for (boolean still : new boolean[]{false, true}) {
                String name = "FlingSplash" + id + (still ? "Still" : "");
                String expected = (still ? "@mipmap/ic_launcher" : "@drawable/ic_fling_splash") + suffix;
                var all = styles.getElementsByTagName("style");
                boolean found = false;
                for (int i = 0; i < all.getLength(); i++) {
                    var style = (Element) all.item(i);
                    if (!name.equals(style.getAttribute("name"))) continue;
                    var items = style.getElementsByTagName("item");
                    for (int j = 0; j < items.getLength(); j++) {
                        var item = (Element) items.item(j);
                        if ("android:windowSplashScreenAnimatedIcon".equals(item.getAttribute("name")))
                            found = expected.equals(item.getTextContent().trim());
                    }
                }
                assert found : name;
                extra++;
                for (String mode : new String[]{"Light", "Dark"}) {     // a theme chosen in FlingPort
                    boolean own = false;
                    for (int i = 0; i < all.getLength(); i++) {
                        var style = (Element) all.item(i);
                        if ((name + "." + mode).equals(style.getAttribute("name")))
                            own = ("@color/page_" + mode.toLowerCase(java.util.Locale.ROOT)).equals(style.getTextContent().trim());
                    }
                    assert own : name + "." + mode;
                    extra++;
                }
            }
        }
        System.out.println("CHECKS LauncherCheck " + (aliases.getLength() + 2 + extra) + " 0");
    }
}
