// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.util.ArrayList;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.BiPredicate;

/** Which card each address gets from the Cast services the search sees (Discovery's bookkeeping,
 *  plain Java: checked on the JVM by DiscoveryCheck). A speaker group answers at one speaker's
 *  address on another port: while the speaker's own service (Cast port) is there its card wins;
 *  when it goes, the card becomes what is still there instead of keeping the speaker's name. */
final class CastBook<D> {
    private static final class Svc<D> {
        final String host; final boolean own; final D card;
        Svc(String host, boolean own, D card) { this.host = host; this.own = own; this.card = card; }
    }

    private final Map<String, Svc<D>> services = new LinkedHashMap<>();   // oldest answer first
    private final Map<String, D> byHost = new LinkedHashMap<>();
    private final BiPredicate<D, D> same;

    CastBook(BiPredicate<D, D> same) { this.same = same; }

    /** A service resolved: `own` = on the Cast port (a device itself, not a group). True when a card changed. */
    boolean found(String service, String host, boolean own, D card) {
        Svc<D> old = services.remove(service);                 // put again: the newest answer last
        services.put(service, new Svc<>(host, own, card));
        boolean changed = old != null && !old.host.equals(host) && refresh(old.host);   // the TV got a new address
        return refresh(host) | changed;
    }

    /** A service went away. True when a card changed or went. */
    boolean lost(String service) {
        Svc<D> old = services.remove(service);
        return old != null && refresh(old.host);
    }

    /** End of a search: services not seen again are gone. True when a card changed or went. */
    boolean sweep(Set<String> seen) {
        Set<String> hosts = new LinkedHashSet<>();
        for (Iterator<Map.Entry<String, Svc<D>>> it = services.entrySet().iterator(); it.hasNext(); ) {
            Map.Entry<String, Svc<D>> e = it.next();
            if (seen.contains(e.getKey())) continue;
            it.remove();
            hosts.add(e.getValue().host);
        }
        boolean changed = false;
        for (String h : hosts) changed |= refresh(h);
        return changed;
    }

    List<D> cards() { return new ArrayList<>(byHost.values()); }

    D at(String host) { return byHost.get(host); }

    /** The card for `host` from what still answers there: a device's own service first, else the
     *  newest group. */
    private boolean refresh(String host) {
        D best = null;
        boolean bestOwn = false;
        for (Svc<D> s : services.values()) {
            if (!s.host.equals(host) || (bestOwn && !s.own)) continue;
            best = s.card;
            bestOwn |= s.own;
        }
        D cur = byHost.get(host);
        if (best == null) return byHost.remove(host) != null;
        if (cur != null && same.test(cur, best)) return false;
        byHost.put(host, best);
        return true;
    }
}
