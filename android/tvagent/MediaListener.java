// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

import android.os.Build;
import android.service.notification.NotificationListenerService;

/** Only a key for MediaSessionManager.getActiveSessions (what plays now, Link); reads no notifications.
 *  FlingPort turns it on over ADB: cmd notification allow_listener app.fling.tv/app.fling.tv.MediaListener
 *  The key is the permission itself, so the agent leaves the listening at once: otherwise the TV would
 *  hand it every notification of every app, and wake it for each. */
public final class MediaListener extends NotificationListenerService {
    @Override public void onListenerConnected() {
        if (Build.VERSION.SDK_INT >= 24) try { requestUnbind(); } catch (Throwable ignored) {}
    }
}
