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
        System.out.println("CHECKS LauncherCheck " + (aliases.getLength() + 2) + " 0");
    }
}
