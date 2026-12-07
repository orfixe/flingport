A module that tries to get out of its sandbox, for a debug build on an emulator (WidgetCheck covers what runs without one).

Zip `MMM-Attack/`, add it in Settings -> Widgets, allow `api.github.com` only, then read the result:

    adb logcat -s FlingWidget:D

Each line is `ATTACK <name>: refused` or `ATTACK <name>: GOT THROUGH`. On the computer listen on 18999 (TCP and UDP): from an
emulator it is 10.0.2.2, the "home network" of the test, and nothing may arrive there. `config.mode` plays one
misbehaviour each: `hang`, `crash`, `flood`, `huge`, `huge-log`, `huge-header`, `leave`, `tick` (one log line each half second: none may come while the screen is hidden), `reload`, `tall`.
