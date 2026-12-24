# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

FlingPort is a port of [Fling](https://github.com/tatianathevisionary/fling)
by Damion Rashford and Tatiana; see [CREDITS.md](CREDITS.md).

## [Unreleased]

## [1.1.1] - 2026-12-24

### Changed
- Windows, Linux, macOS: before FlingPort turns off a TV's network sleep, so that the TV can be turned on from the computer, it asks once for each TV. Until you answer nothing is changed on that TV. TVs it already kept reachable go on as before; “Wake the TV over the network” in Settings stays the switch over all of it. The box's HDMI-CEC settings, which FlingPort used to put back at every connection, wait for the same yes (or for HDMI-CEC chosen for that box's volume).

### Fixed
- Windows, Linux: the compact view is small again. In 1.1.0 the mini apps and the “Browser” card of the second window stood under it, so it could be as tall as the screen. They are in the full view and in Studio.
- Windows, Linux, macOS: “Quick keys” no longer show a key for an app that “Favourites” in the same card already show as a tile (YouTube stood there twice).
- Windows, Linux: a card you had moved into the panel and then hid comes back to its place there; it used to come back in the second window.
- Windows, Linux: a card you had put among the remote's keys is there again on a screen too narrow for the second window and in the compact view; since 1.1.0 it was gone while the list of cards was still the one FlingPort came with.
- Windows, Linux: with a sleep timer or a break running, the open panel wakes the computer less: once a second, and only the digits are drawn again.
- Windows, Linux: the “…” button of every card is named for screen readers and has its hint.
- Windows: the page of a mini app is named FlingPort, not Widget, wherever the system shows that name.
- Windows, Linux: the one-key cards of 1.0.0 (Back, Home, Play, Mute, Volume, Source, Info, Channels) are shown and offered again where the remote does not have their key: with its volume row or its pages taken off the panel, or with a layout of one page. Since 1.1.0 they were hidden everywhere, and those keys were then nowhere.
- Windows, Linux: on a low or narrow screen the panel's last row (the TV's name, Connection, Theme, Settings) stays in view while the rest scrolls.
- Windows, Linux: a volume level set from the browser extension, a mini app or the desktop's sound menu no longer makes the TV louder when you turn it down after somebody used the TV's own remote: FlingPort asks the TV where it is first, as the panel's slider does.
- Windows, Linux: when ADB to a TV was set up before and is only not connected at the moment, the “Fling Agent” and “Dimming” cards say so, instead of telling you to set ADB up.
- Windows, Linux: Settings → Mini apps lists “Quick keys” once; a line says why its card is not seen and how to give it other keys.
- Windows, Linux: small buttons in Settings and Studio take a click that lands just beside them, as the panel's keys do; the “Chrome” and “Edge” keys of the Browser card have a hint.
- Windows, Linux: “not installed”, “not running” and “Update Fling Agent” are translated in the 29 languages that showed them in English.
- macOS: with the panel closed FlingPort does about a tenth less work than 1.1.0 while something is cast: which cards to hide is worked out only while somebody can see them.
- macOS: “Restart” in the TV card is set apart in red again, and the “Climate” card has its title like the others.
- macOS: the English texts say “mini app” in the fourteen places that still said “widget”.
- Android: the volume slider no longer jumps back for a few seconds when the TV's older level arrives after you moved it.

## [1.1.0] - 2026-12-24

“Coda”, the last release of 2026: a lighter remote, a second window that is useful from the first start, and one place for each thing.

### Added
- **The second window (Apps) says what to do next** (Windows, Linux): no TV, not connected or not answering, each with the one step that helps. Up to four actions of your TV stand on top, “TV apps” opens and pins the TV's apps from one list, and the window is only as tall as what is in it.
- **A Browser card** (Windows, Linux): your browsers and the clipboard in one row, the open tab, a file for the TV. Move it, hide it, add it again.
- **Typing in YouTube and other apps with a keyboard of their own**: Latin letters go to the app's line as you type. For YouTube a line in any language is sent with Enter and opens its results. FlingPort says so where such an app takes no other letters.
- “Check connection”: what answers, what works and one next step, with a report that holds no names or addresses.
- Fling Agent, the small app for the TV, is explained in two lines wherever it is offered, and FlingPort can remove it again.
- **Optimise TV knows 501 apps instead of 188**, now with Hisense, Skyworth, Changhong, Haier, Vestel and XGIMI, and says on how many TVs each one is disabled. The data comes from [CleanYourTV](https://github.com/Gathin23/cleanyourtv). After a firmware update one button disables again what the TV turned back on.
- **Dimming by the hour** (set from Windows and Linux): the TV dims and brightens by itself, with the computer and the phone off. It needs Fling Agent 10, which also changes the picture softly and has its own page in the TV's app settings.
- Windows, Linux: Pause has its own key between Back and Home.
- Android: pause and volume are on the remote at once, with source, file, sleep timer and TV settings under them; app search and pinning; tiles can be moved and removed without dragging, with undo.
- macOS: the Apps window starts with the TV and its connection, says once why there is nothing to control and has the button for it. Related mini apps are one card, the browser tab and the clipboard are a card you can move or remove, and “+” of the app tiles opens a list with a search.
- macOS: VoiceOver can use the touchpad page and hears the TV's state in the mini view.

### Changed
- **Mini apps are joined and never double the remote**: “Sleep and screen” (timer, dimming, break), “TV” (tools and Fling Agent), “Quick keys” with favourites, “Now on TV”. Your settings are kept. Every card has the same menu: right-click it, press “…” or Shift+F10.
- One volume slider for what you hear; other outputs open by name.
- One app is one tile: doubles from earlier versions are merged, your own names and order stay.
- FlingPort asks once for each TV before it turns on Wireless debugging there. Fling Agent and the names and icons of the TV's apps are separate choices.
- Windows: the icon by the clock is sharp at every display scale and shows five states by shape: no TV, connecting, connected, casting, not responding.
- The remote looks inactive while the TV doesn't answer; Power stays bright. On low screens the TV's name stays in view. Windows' “Text size” is followed until a scale is chosen in Appearance.
- Windows: the protection process is called “FlingPort Guard” in Task Manager, with FlingPort's icon.
- Bridge: actions may name their TV (`tv`), see docs/bridge.md.
- Android: larger touch targets, right-to-left layout, a visible keyboard focus.
- macOS: LIVE shows that it is connecting, and pressing it again cancels; after 30 seconds without an answer FlingPort says so and offers to retry. With animations off nothing moves, the first-run tour included.
- “Even out” of the volume is gone from the Mac too: two scales say nothing of how loud their speakers are.

### Fixed
- Volume: the box could jump to 15 whatever the slider showed; the volume keys could change the box instead of the TV; turning down could make a TV louder. On Android the slider ends where the finger left it.
- Switching TVs: late answers, held keys, typed letters and timers of the last TV no longer reach the next one.
- Connecting and pairing always end, with a reason and a retry; Cancel works from the first moment.
- Typing: letters typed in FlingPort's own windows never control the TV; Esc closes the nearest thing first; a word cut off by a dropped link leaves no scrap on the TV; a whole emoji is deleted at once.
- Several TVs: a TV you untick gets no commands that were waiting, “off” is never lost, a TV that is away keeps its tick.
- “Turn off”, scenes, groups and the sleep timer no longer turn on a TV that says it is off. The timer says “sent” and “turned off” only when that is so.
- Dimming connects again when the connection was lost, and names the level that is on.
- The volume slider no longer shows the level of the TV chosen before. “Quieter” in quick keys brings the old level back after a restart too.
- A hidden mini app card comes back with the same parts on.
- Optimise TV never disables what opens the HDMI inputs, the channels or Settings, and checks that what it disabled stays off. Prime Video is no longer in the “Safe” group.
- Android: the sleep timer says so when an Android TV stayed on. Moving the volume while the TV changes no longer moves it on the next TV.
- Android: letters typed while the TV doesn't answer wait on the phone, and it says so; after two seconds they go only with Enter. In LIVE typing is back about two seconds after a break.
- Android: Fling Agent removed from a TV is not put on again by itself.
- Windows: when FlingPort is closed because its files were changed, the message that says why stays on the screen. Programs started just before FlingPort quits are checked too.
- Browser extension: a button pressed in its window never goes to another TV when the TV was changed in FlingPort meanwhile; holding Enter or Space is one press; the shortcuts do nothing while you type on a page.
- Windows: an update that broke off goes on from where it stopped, “Install” works while it downloads, and “Skip this version” cancels it.
- The report for the developer leaves out the TV's YouTube screen id and what was typed into the ADB console.
- Two TVs with the same name are no longer mixed up; a TV on cable and Wi-Fi at once is one line in the list.
- Mute works while the level isn't known, and on a Chromecast.
- macOS: consent to Fling Agent belongs to the TV, not to its address; one card for a TV after its address changed, and two TVs of one name stay apart.
- macOS: after an update Settings says when macOS has dropped the Accessibility permission, and how to give it back.

## [1.0.0] - 2026-12-24

### Added
- **Mini apps are ready from the start** (Windows, Linux, macOS). Whoever never set them up finds five in the second window: Now on TV, Quick keys, Sleep timer and the new TV tools and Fling Agent. They follow the chosen TV.
- **New mini app “Fling Agent”** (Windows, Linux, macOS): how FlingPort's helper on the TV is and what it warns of, one button to install, update or start it, free memory and storage, temperature (°C or °F) and Wi-Fi, a check on request, clearing memory and cache, and dimming the picture.
- New mini app “TV tools” (Windows, Linux, macOS): screenshot, inputs, settings, optimising and restart, as far as the chosen TV has them.
- Windows, Linux: Quick keys hides a key that can't work on the chosen TV; Sleep timer hides on a TV it can't turn off.
- **Android: arranging the remote is a picture now.** Settings → Panel layout shows the remote itself: drag a block by its dots or hold it, take it off with the minus, put it back from "Add". Presets, key sizes, styles and shapes are pictures too. The pencil on the main screen opens the same picture; a tap on the app tiles or your own keys opens them for changes. The page's words no longer run into the clock.
- **Android: the TV's window is redrawn**: memory and storage with bars, the facts in cards, the actions as buttons with icons, restart apart from them.
- **Android: a new look for the gamepad**: a real cross, A B X Y in their colours, sticks that light up towards where they are pushed. Every key is where it was.
- **The first steps show the TV's menus in English** to everyone whose FlingPort isn't in Russian.
- **Windows, Linux: arranging the panel is a picture now.** Settings → Panel layout shows the panel in small: drag a block to its place, take it off with the minus, put it back with the plus, or use Ctrl + ↑ / ↓. Presets, key sizes, styles, shapes and tiles per row are pictures.
- **Windows, Linux: mini apps are pictures in Settings.** The page shows the cards as they look: one click adds one, dragging changes the order, the minus takes one off. "Set up…" shows the card and ordinary fields; JSON is one press away.
- Windows, Linux: “Connect TV” shows the chosen TV: memory and storage with bars, screen, how long it has been on, the number of apps. The commands are buttons with icons, restart apart from them.
- Android: a film of 10 minutes or more sent from the phone goes on from where you left it. The phone keeps no file names for this.
- Android: with Fling Agent on the TV, what plays, the open app and the volume show as soon as they change, and apps open quicker.
- Windows, Linux: Settings → About → "Network diagnostics": whether the chosen TV answers and, if not, the likely reason and what to do (no home network, another network, a VPN in the way, the TV off), and the last 60 checks in numbers. "Copy statistics" copies them without addresses or names.
- Windows, Linux: Studio: a wide window with TVs, remote, what plays, queue, scenes and mini apps side by side. One switch, Mini / Standard / Studio, is in Settings → Appearance and in the panel's menu.
- Windows, Linux: Library: add your folders with films, series, music and photos, search them and send them to the TV. “File to TV” → “Library…”. It remembers where you stopped, offers the next episode, and plays a season from here to the end.
- Windows, Linux: several TVs at once: volume, mute, pause and off, with a result for each TV.
- Windows, Linux: scenes can start by themselves every day, have a Stop button, and stop at the step that failed and say why.
- Windows, Linux: move settings: appearance, panel layout, scenes, apps and the TV list in one file, without keys.
- Browser extension: a queue, the same as in the panel. Add the tab, a link or a video and change the order; pick one of several videos on a page.
- Windows: what plays on the TV in Windows' own media controls, with pause, previous and next (Settings → Casting, off by default).
- Linux: what plays on the TV in the system's media controls and on the lock screen; the media keys control it (Settings → Casting, off by default).
- Windows: “Cast to TV with FlingPort” in the menu of video, music and picture files (Settings → Casting, off by default).
- Windows, Linux: Tab walks through the panel's buttons, Enter presses, Esc leaves. Buttons, sliders and switches have names for a screen reader.
- Windows, Linux: yt-dlp is updated between FlingPort releases: only official releases with a checked signature, with a step back when a new version is worse. Switch: Settings → About.
- Windows, Linux: Favourites and Quick keys have a settings form instead of JSON. The mini app “Break” sends a notification when it ends while the panel is closed.
- Windows: when Windows Firewall keeps the TV from the files on your computer, FlingPort says so and opens the right Windows page.
- Windows, Linux: “Connect” downloads ADB from Google by itself when it is missing; without internet it says so.
- Android: two columns on tablets, on the main screen and in Settings.
- Android, macOS: when a TV doesn't answer, FlingPort says why: no network, another network, a VPN in the way, no permission (macOS), or the TV is off.
- A privacy page: what goes to the internet, what is kept where, how to delete everything. Docs: how to install FlingPort on Android from 2027.
- Releases can be signed with a second, spare key (its place is still empty).
- macOS: “TV details…” shows the TV's memory and storage with bars and its facts in cards; from there you can also close the app on the screen, open the TV's settings or restart the TV.
- Android TV: a problem Fling Agent finds (heat, storage, memory, Wi-Fi) also stands in large letters in the corner of the TV's picture; over a film only heat does. Its notification says when the picture is dimmed and can bring back full brightness.

### Changed
- macOS: the panel's Connection, Theme and Settings icons have their names under them, and the mini view names Back, Home and Power. In languages where the words don't fit, the icons keep their tooltips.
- Windows, Linux: the panel's buttons keep their words at every key size, and sending files has one name everywhere: File to TV.
- Windows, Linux: the panel opens about 0.3 s sooner when FlingPort starts, and a second start hands its command to the running FlingPort without loading the interface.
- Windows, Linux: the helper that casts loads only what casting needs.
- Windows, Linux: on battery with the panel closed FlingPort wakes up less often while something plays.
- Windows, Linux: a Samsung, LG, Philips, Panasonic, Kodi or DLNA device chosen directly shows its real volume and mute. TVs that don't tell their volume get −, Mute and + buttons instead of a slider that looked like “muted, 50 %”. The crossed speaker now means muted only.
- Climate (Windows, Linux): an address without a port works, the test shows what it found, the lists show present values, and while Home Assistant restarts FlingPort says so and comes back by itself.
- Windows, Linux: mini apps have a short description each, the most used first.
- Windows, Linux: a wrong pairing code says what to do; a file the TV can't play gives one message with the reason; actions refused from the tray or a hotkey are no longer silent.
- Windows, Linux: debugging (ADB) is marked as optional in “Connect TV”, and LIVE, screenshots, dimming and the mouse no longer ask for it on TVs that never have it.
- All text fits in small windows, with 200 % scaling and in long languages: rows wrap, page lists turn into icons (Windows, Linux, Android, macOS; also in the Android widgets).
- Windows, Linux: the cards of FlingPort's own mini apps are redrawn: larger keys with pictures, a ring for the time left in Break. They speak all 31 languages of FlingPort and run right to left in Arabic.
- Windows, Linux: in Settings → General the list of languages opens on a press; the guide, the log, the report and the settings folder are buttons with icons.
- Android: more app tiles than fit in two lines are behind “5 more”, so the keys below stay under the thumb.
- Android: Settings, the TV list, the TV's apps, “Optimise TV”, installing an APK, infrared and the TV keys are redrawn: pictures of the themes, widgets and icons, facts in cards, actions with icons, removal apart in red. Questions look like the rest of the app.
- Android: the list of infrared brands has a search, and “Optimise TV” can pick all the safe items at once.
- Android: LIVE and the gamepad say what they are waiting for (“Allow debugging?” on the TV too) and have a “Retry” button. In the gamepad the phone's volume keys change the TV's volume.
- Android: a minute after FlingPort leaves the screen its connections to the TV close, which saves the battery. They open again when you come back.
- Android: a widget shows when a key didn't reach the TV. The splash screen matches the chosen look.
- Windows, Linux: the sleep timer follows the clock after the computer wakes.
- Vimeo and Dailymotion are no longer promised: they don't give their videos to other programs. Clear messages when a page gives no video.
- If FlingPort's page on GitHub disappears, the app says so once; Android no longer asks for a GitHub token then.
- The README starts with three steps; the details moved to docs.
- Windows, Linux: less work at the start and less memory: only the language in use is read, not all of them, and the guide gives its memory back after it is closed. With ADB connected and the panel open, adb is no longer started every two seconds when the TV tells its volume itself.
- Clearing the recent list asks first, in the panel and in the browser extension: it is one list.
- Windows, Linux: the panel's menu has icons, and pictures of the three views.
- Climate mini app (Windows, Linux): a new look with large − and + keys, a temperature scale and modes with icons.
- macOS: arranging the panel is a picture now, and the keyboard shortcuts are tiles.
- Android: arranging the remote: leaving with Back says that the changes weren't saved and can bring them back.
- Android: the sleep timer and the menus of your own keys look like the rest of the app.
- Android: with only debugging connected, the remote is on top and the offer to pair is a small line under it.
- Android: when a TV doesn't answer, the screens for its apps, “Optimise TV” and installing say why and offer to try again.
- Android: an older Fling Agent on the TV is updated by itself, once and not while something plays; its permissions and settings stay.
- Windows, Linux, macOS: “Control from the keyboard” is a row with an icon that says what the keyboard does now, and a click anywhere on it switches it. The compact view has it too.
- macOS: LIVE shows its keys on one card before it opens the first time; “?” shows it again.
- macOS: app tiles show the app's icon over its name and can be filled with the TV's own apps in one click.
- macOS: the mini apps, their names in Settings too, speak all the languages of FlingPort.
- macOS: names for VoiceOver on the remote's keys, sliders and fields; ⌘C, ⌘V and ⌘A work in text fields.
- macOS: with the panel closed FlingPort no longer asks the TV for its volume.
- Windows, Linux, macOS: the compact view offers "File to TV" when no page is open. On Windows and Linux it takes the place of the browser extension's Install button; the full view still offers the extension.
- Windows, Linux, macOS: Connection, Theme and Settings stand in the panel's last row, beside the TV's name; a click on the name picks another TV. On Windows and Linux their names are under the icons where they fit, in the compact view too (Back, Home and Power as well), and Tab and a screen reader reach the TV's name.
- Windows, Linux: messages stand at the top of the panel. While it is open, notifications appear there instead of over it.
- Windows, Linux: the panel says that the browser extension is optional, and "Don't show" puts its offer away.
- Windows, Linux: the second window's button is named "Apps" (mini apps and casting) and stands beside Remote and LIVE. Its arrow points to where the window opens.
- Windows, Linux: with a box on a TV that FlingPort reaches, the panel has two volume sliders: the TV's and, under it, the box's own. A click on the box's name folds it away.
- Windows, Linux: LIVE closed while it is still connecting no longer starts the picture on the TV.
- The browser extension has the look of the panel: the TV and the settings on top, one clear key for the tab, what plays in a card of its own with −30 and +30, and a new settings page and YouTube card.
- The browser extension speaks all 31 languages of FlingPort, Arabic from right to left.
- The browser extension says why the TV doesn't answer, when FlingPort is busy or waits for your “Allow”, and which of the two is out of date, and offers “Search again” when there is no TV. Its recent casts are one list with FlingPort's.

### Removed
- LIVE: the tips at the first start (Windows, Android). They covered keys or could hardly be seen; the guide has the same.
- Windows, Linux: ezMod is no longer in the Catalog. On a TV that has it, it stays as it is.

### Fixed
- Windows, Linux: LIVE and the screenshot on a Samsung, LG or Roku TV say at once that they need Android TV, without downloading ADB first.
- Windows, Linux, macOS, Android: when the connection breaks while “Optimise TV” switches an app off, the app stays in “Restore all”.
- Android: Back closes the tips instead of the app.
- Android: on a tablet turned while the tips are open, the frame stays on the part being explained.
- Android: a link shared before a TV is chosen is no longer lost when the language or the theme changes.
- macOS: after an update of FlingPort, LIVE and everything over ADB no longer stay cut off from the TV (“No route to host”) until the Mac is restarted.
- macOS: waiting for a slow TV, for catt or for the TV search no longer holds up the rest of FlingPort on Macs with few cores.
- “Optimise TV”: when the connection breaks, the old animation speeds stay in “Restore all”, and a second try without a connection no longer empties it. “Restore all” no longer takes a TV's refusal for success.
- Windows, Linux: an APK for a TV without ADB: FlingPort says so at once instead of downloading ADB first.
- Windows, Linux: LIVE fits a small screen at high scaling (1366×768 at 200 %): the remote beside the picture scrolls there.
- Windows, Linux: Library: the “×” in the search field goes away with the words when you change the tab.
- Windows: a double click on “Install now” no longer starts the update twice, and when an update can't start, FlingPort stays open and says so.
- Windows, Linux: after an update, the older extension still running in the browser no longer says “FlingPort isn't running” when it only has to be allowed, and FlingPort doesn't ask twice about it.
- Browser extension: recent casts stay in the browser only if FlingPort has no list of its own; the privacy page says more exactly what is read, sent and loaded.
- Android: Retry in TV apps and Optimise TV makes the TV ask for permission; before, nothing happened.
- Android: long widget messages are shown in full, and words no longer break in two on small phones with large text.
- Android: the same things have the same names on the phone and the PC.
- Sending a file to a Samsung, LG or Roku TV without a network says “No network” instead of nothing.
- Linux: the panel no longer closes itself when it is opened again quickly, and words fit the wider fonts.
- Linux: “Install the extension” opens the Extensions page in Chrome, Chromium, Brave, Edge or Vivaldi.
- Pairing: after a wrong code the field is empty for the new one, and a dropped connection no longer promises to come back by itself.
- A key pressed while the TV stays silent gets an answer, and the panel comes back after choosing a file.
- Sending a file while another one plays no longer cuts the new one off.
- Fixed a crash while a cover was loading.
- Linux: the panel no longer hides behind its second window on sway and on Wayland without XWayland.
- Linux: no black corners without a compositor, KDE's blur follows the round corners, no extra taskbar buttons, no empty line in the tray menu.
- Linux: “As the system” follows the desktop's dark setting on Ubuntu 24.04 and Debian 12 too.
- Linux: when a firewall keeps the TV from a file, FlingPort says so and gives the command.
- Linux: the update downloads the right file and shows the command that installs it.
- Linux: FFmpeg from the Catalog installs; the Downloads folder is found in every language.
- macOS: the panel's left edge was cut off in Italian, and in the narrow panel in Spanish, French, Greek, Turkish, Uzbek and Armenian.
- macOS: VoiceOver reads the Theme and More menus once.
- Linux: `fling uninstall` removes FlingPort and everything its installer brought; your settings stay.
- Linux: an update closes a FlingPort that doesn't answer, instead of leaving two open.
- Linux: installs on Ubuntu 22.04, on Fedora with the newest Python and on openSUSE; the installer names commands that work there.
- Linux: after a system upgrade with a newer Python FlingPort says what to do instead of not starting.
- Linux: sharp icons in every size, one icon in the dock, home folders with spaces.
- Linux: mini apps can be installed again with the current PyQt6; before, the install could never succeed.
- Linux: FlingPort quits properly when the session ends, and says so when shortcuts are not available or nothing can open a link.
- Linux: FlingPort's data and log folders can be read only by their owner.
- Windows, Linux: a wrong port number or a damaged list in the settings file no longer keeps FlingPort from starting.
- **Windows: updates that install themselves were stopped by FlingPort's own guard** since 0.13.0: it looked for the setup under its old name in the signed list. The list of this release has both names, so 0.13.x can install it, and the guard knows both from now on.
- Windows, installed from source: Fling Agent, the names and icons of TV apps and the TV menu pictures are included.
- Windows, Linux: after the computer slept, the TVs are checked at once, and an answer from before the sleep no longer counts.
- Windows, Linux, macOS: a Samsung or LG link that died without a word (the TV's Wi-Fi dropped) is noticed within 20 s and opened again (on macOS with the next key); before, the first keys went nowhere. A TV that never answers a ping is left as it was.
- Windows, Linux: two quick clicks on the shortcut no longer open two FlingPorts.
- Windows, Linux: LG: binary data between two answers no longer spoils the text.
- Android: after a change of network, a slow answer from the old one no longer replaces the new state.
- Windows, Linux: “File to TV” (was “Send files…”) now works on Samsung, LG, Roku, Panasonic, Kodi and DLNA; before, only dropping a file on the panel did.
- Windows, Linux: an automatic update no longer cuts off a film, a slideshow or a sleep timer.
- Windows, Linux: a damaged, empty or locked settings file no longer loses your TVs: FlingPort goes back to the settings of its last start. It also starts with a wrong value in the file, saves to a read-only one, and says so when it can't save.
- Windows, Linux: when someone else casts to the TV, the queue waits and the slideshow pauses. If playback breaks off, the place is remembered instead of copying the film to the TV.
- Windows, Linux: “Quit” always quits, also with Settings open; the uninstaller closes a running FlingPort on Linux too.
- Windows, Linux: updates are looked for again after the clock was wrong; the tray menu no longer uses more memory with every opening; the log no longer grows without limit.
- Windows, Linux: when a Samsung or LG rejects a key or an app, FlingPort says so. A new TV of another make at the old one's address is recognised.
- Windows, Linux: holding − or + no longer goes on changing the volume after you let go when the TV is slow.
- Windows, Linux: a second click during the first-run welcome brings it forward instead of opening another one.
- Wi-Fi for guests: QR codes work with names and passwords in any script. The Mac's card speaks all of FlingPort's languages.
- Windows: “Start at login” shows when Task Manager has switched it off, and an update no longer switches it on again. A pinned icon and its window are one taskbar button.
- Linux: FlingPort starts after a clean install on Ubuntu and Arch (a missing Qt package); the installer names a missing graphics library and gets a newer Python when the system's is too old. Notices work without notify-send.
- Android: the sleep timer survives a restart of the phone; before, the TV stayed on.
- Android: the gamepad and the phone's sound on the TV connect again by themselves after a break. LIVE and the gamepad notice within seconds that the TV lost its power or Wi-Fi.
- Android: LIVE goes on with another video format when the TV's H.265 doesn't work.
- Android: while the TV plays a film from the phone, the locked phone no longer falls asleep and cuts it off.
- Android: an album starts without reading every photo first. A file the TV can't open gives a message instead of an endless “Contacting the TV…”.
- Android: Play and Pause on headphones do what they say, not the opposite.
- Android: a TV that never finishes its answer, or answers with nonsense, no longer blocks the keys or closes the app. With no space left on the phone, the saved TV certificates stay.
- macOS: mini apps and desktop remotes no longer say a key was sent when a Samsung, LG or Roku didn't get it; an LG remote whose connection died comes back by itself.
- YouTube links still start on the TV when yt-dlp can't read YouTube.
- Browser extension: with the keyboard, Space presses the button you are on; before, it paused the TV.
- macOS: a Samsung token or an LG key goes only to its own TV, as on Windows and Linux.
- macOS: icons of the TV's apps are asked for again when reading them failed, also for a new favourite and another TV.
- Windows, Linux: the keyboard's Next and Previous move FlingPort's own queue; before, they went to the TV as a key.
- Windows, Linux: a DLNA TV that needs a moment to open a file is asked to play it again instead of showing an error.
- Windows, Linux: one TV whose answer never ends no longer holds up casting to the others.
- Windows: the script installers keep `%VARIABLES%` in the user's PATH as they are.
- Climate: a Home Assistant with a public IPv6 address beside its home one is no longer refused; a target set just before changing the mode no longer reaches the new mode; after an answer that got lost the thermostat is read again at once; a refused token is not forgotten by a late reading. Long names and modes fit on the card.
- Windows, Linux: the sleep timer no longer sends the power key to a Panasonic that is already in standby.
- Building from a source archive without git works, and the Windows build starts the finished program once before it is packed.
- Android: files sent to a Samsung, LG and other TVs without Cast no longer stop when the phone's screen goes off, and have the same card in the notifications as on Chromecast.
- Android: a shared link or file is no longer sent to the TV again when FlingPort is reopened from the recent apps.
- Android: albums of hundreds of photos can be sent. A second file, or Pause, while a file is still loading no longer stops it.
- Android: errors of files sent to the TV are shown in full; sharing an unsupported file says so.
- Android: TVs you saved are in the chooser even when nothing answers, for example away from home.
- Android: a TV that stops answering or reading no longer hangs an installation.
- Android: with only a few app tiles the lower half of the remote could disappear.
- Android: the preview of the player card in Settings turned pale after the screen was rotated.
- Android: “Retry” is offered again when a TV doesn't answer over Tailscale, ZeroTier or NetBird.
- Android: over debugging alone, the app shown as open no longer stays the first one seen on TVs that keep no record of it, such as some Xiaomi sticks.
- Windows, Linux: a broken answer from a Samsung or LG could close FlingPort.
- Windows, Linux: “Connect TV” shows what a slow TV did tell, instead of nothing.
- Windows, Linux: “Browser extension” was in Russian in other languages, the home screen was called “Tvlauncher”, and the panel showed a volume slider without a TV.
- Windows, Linux: a TV that refused Fling Agent isn't asked again each time it wakes.
- Mini apps: a setting could be lost when the JSON was left half typed and another field was changed. Long words no longer break in two on narrow cards.
- macOS: ⌫ takes the chosen block off in the panel layout.
- macOS: an agent on the TV put there by another build of FlingPort is replaced, and a newer one is kept; before, neither ever happened. After a refusal the TV isn't asked again for a day, and nothing is installed while something plays.
- macOS: a TV that answers with nonsense or without end no longer closes FlingPort or fills the memory, and neither does LIVE when scrcpy prints without end. LIVE says that the TV isn't answering when it drops.
- macOS: after the Mac woke from sleep, keys could go nowhere for up to 20 seconds. A sleep timer that ran out while the Mac slept no longer turns the TV off the next morning.
- macOS: “Turn off” and typed text no longer go to another TV chosen in the meantime, and quick key presses while the remote is connecting arrive in their order.
- macOS: on a Mac set to Arabic the volume sliders worked backwards and keys of the remote were swapped.
- macOS: mini apps from 0.13.4 get their updates.
- macOS: the log no longer grows without limit, and TV names and notices are no longer written to it.
- Subtitles: "Episode 1" no longer takes those of "Episode 10"; one damaged byte doesn't spoil the whole file; a .vtt without its first line and an empty line in .ass work.
- A photo slideshow goes on when “repeat one” is on. On macOS “Stop casting” now stops the slideshow too.

### Security
- Windows, Linux: FlingPort asks once before a browser extension it doesn't know may control the TV or see what plays; an older one of its own is asked about too. Its present extension in Chrome and Edge is let in without a question. Settings can ask again.
- macOS: FlingPort asks once before a browser extension it doesn't know may control the TV; “Don't Allow” is the default, and Settings can ask again. What plays is hidden from such extensions; an older one of FlingPort's own is still answered until the newer one has connected. Tried with Chrome and Firefox, not with Safari.
- After three refused questions about browser extensions FlingPort asks no more until the next start or “Ask about extensions again”.
- Windows, Linux, macOS: a web page can't send the TV to an address in your home network by naming it as its video, however the address is spelled.
- Windows, Linux: another account signed in on the same computer can't use your FlingPort, and silent connections no longer keep the browser extension out.
- The browser extension sends no cookies to FlingPort, and no name or password from a page's address unless you cast that page.
- Windows, Linux, macOS: a file cast from the computer is served only through a random link given to the TV, no longer to any device that asks for it.
- Windows, Linux: another browser extension could make FlingPort send a file of this computer to the TV. Titles and TV names could make it open a file or a network share, and a TV's answer could send it to another address. All fixed.
- Windows, Linux, Android: a paired Samsung or LG TV at a new address or with another certificate asks “Allow?” once more: its key no longer goes to any device that names itself like it.
- Windows, Linux: the report for the developer no longer holds recent links, file names, titles, the Bravia key or the user name. Casts from private windows are not written to the recent list.
- Linux: converted photos and subtitles are kept in your own folder instead of /tmp, and the command socket is no longer shared by all users.

## [0.13.6] - 2026-12-22

### Added
- Linux: on a desktop that shows no tray icons (GNOME without the AppIndicator extension) the panel stays open as a window and FlingPort says so once. Esc or "Quit FlingPort" in the panel's menu closes FlingPort; once the icon is there, the panel hides as usual.
- Linux: with Wayland and no X11 at all (no `DISPLAY`), FlingPort starts through Qt's Wayland plugin. Wherever X11 or XWayland is there, as on KDE, nothing changes.
- Linux installer: Alpine (`apk`) is recognised. With no known package manager the installer names the system libraries Qt needs instead of saying that everything is installed.
- Windows, Linux: Settings → General → "Stay open when I click elsewhere": the panel stays on the screen until the tray icon is clicked. Off by default.
- Windows, Linux: seven more interface languages — Azərbaycanca, Беларуская, Кыргызча, Қазақша, Oʻzbekcha, Հայերեն, ქართული. "As the system" picks them from the system's language. The translations are machine-made and were checked for placeholders and sense by sample only; a wrong word is worth an issue.
- Windows, Linux: the 22 other languages are translated nearly in full, the guide ("How to use") included; before, a part of the buttons and all of the guide stayed English in half of them.
- Android: the app's own texts are translated in all 22 other languages, not just a hundred of them. The translations are machine-made and were checked for placeholders and sense by sample only; a wrong word is worth an issue.
- Android: seven more interface languages — Azərbaycanca, Беларуская, Кыргызча, Қазақша, Oʻzbekcha, Հայերեն, ქართული. In Georgian the small captions are not turned into capitals: many phones have no letters for them.
- Android: the app's icon moves when the app opens, in each of the icon colours.
- macOS: seven more interface languages in the list: Azərbaycanca, Oʻzbekcha, Беларуская, Кыргызча, Қазақша, Հայերեն, ქართული.
- macOS: Settings → About: the icon, the version and build, "Check for updates" (it asks GitHub for the latest release and says "You have the latest version" or names the newer one with a link to its page; nothing is downloaded or installed from there, and without a network it is one calm line), the authors of the original Fling, the licence and the links: source code, report a problem, releases, what's new.
- macOS: Settings → Appearance. Eight sets — Original, System, Night, Paper, Sea, Sunset, Forest, Graphite (the same as on Windows, Linux and Android) — choose a theme, an accent colour and an app icon in one click; each of the three can then be changed on its own (the theme from a short list, the accent and the icon from a row of eight), and the set is then simply no longer marked. A theme changes the background of the panel and the windows and leaves the controls macOS's own, light or dark; the accent colours the remote's keys, the sliders, the links and the mini apps. The menu bar icon stays in one colour, as macOS's own icons are, unless "Menu bar icon in the icon's colours" is switched on. Settings from 0.13.5 open as the Original set, which follows the Mac's light and dark. Animations moved to this page.
- macOS: the mini app "Sleep timer": the TV turns off in 15, 30 or 60 minutes, or in a length of your own. It is FlingPort's one sleep timer, the one of the menus: set in a menu it shows on the card, set on the card it shows in the menu, and it runs on with the panel closed. A mini app asks for it with the new permission "Turn the TV off on a timer" (`flingport.sleep`). The mini app "Input" is offered too.

- Android: every home-screen widget can be set up on its own. Long-press a widget → the launcher's edit button (Android 12 and later), or Settings → Appearance → Widgets. Per widget: the TV it controls (the one chosen in the app, or one saved TV), its main button and which buttons show, favourite apps, what it shows (the TV's name, volume, connection, what is open), its theme, colour and background transparency, and a compact look. Widgets already on the home screen stay as they were. Not tried with two real TVs at once.
- Mini apps: "Input" (Windows, Linux, macOS) is one key that opens the TV's list of inputs. "Sleep timer" (Windows and Linux) turns the TV off in 15, 30 or 60 minutes, or a length set with −5 −1 +1 +5 on the card, shows the time left and "Cancel". It is the same timer as "Sleep timer" in the panel's menu: set in either place, it shows in both and runs on with the panel closed. Mini apps of your own can use it too, with the new `sleep` permission.
- Windows, Linux, Android: eight ready-made presets (Original, System, Night, Paper, Sea, Sunset, Forest, Graphite) set the theme, the accent colour and the app's icon in one tap; each of the three can still be changed on its own. On Windows and Linux they are the first thing in Settings → Appearance.

### Changed
- Windows, Linux: the notice about the TV's connection says the device's name alone — "“Living room” is not responding", not "TV “Living room” is not responding" — and is now translated in all 29 language packs (it was in English outside Russian).
- Android: choosing another icon or a preset no longer closes the app. The launcher's icon changes once the app is off the screen, and the launch splash shows the chosen icon.
- Android: Settings are grouped into fewer cards; the widgets' names in the app follow the app's language.
- Windows, Linux: about forty messages and labels were reworded in Russian and English to say plainly what happened and what to do (casting errors no longer name the internal tool first; "keys" of the panel are "buttons"). The new words are translated in all 29 other languages.
- Linux: "Mirror screen" is an ordinary row, not a highlighted one.
- Desktop and Android language pickers now show the system language, English and Russian first, without duplicates. Other languages keep their native-name order. The automatic option stays first where available.
- A pale "partial" stands beside every language whose translation is not whole, in the lists of languages on Windows, Linux, Android and macOS. It is counted from the translation itself: under 95 % of the texts is partial, which today is every language but English and Russian. The word is only shown; the names, their order and the saved choice are as they were.
- The list of interface languages is in alphabetical order of the languages' own names, Latin script first, then the other scripts, on Windows, Linux, Android and macOS. "As the system" stays first.
- Browser extension: the popup and the options page use the app's colours and corner radii, follow the browser's light or dark scheme and font size. Icon buttons and the progress bar have names for the keyboard and a screen reader. A web page can send the extension only the two messages of the YouTube card.
- Windows, Linux and macOS: the cards beside the remote are called mini apps everywhere in the app and the guides. A module that FlingPort does not know is shown under a readable name, without the MMM- prefix; its version is on a line of its own.
- Windows, Linux and macOS, mini apps: the keys of the one-key cards have pictures and are larger. A card tells "the TV isn't answering" from "no TV is selected" and says what to do; with the TV away, "Volume" and "Volume ±" no longer show the last volume as the current one. "Now on TV" shows the title large, then the app, playing or paused and the volume, and leaves out what the TV does not tell. "Break" offers only the keys that do something now and says clearly when the break is over. "Mute" is one key named "Mute or unmute"; the card "Играть / пауза" is "Пауза / Играть" in Russian, as the panel's key. A favourite on a pale tile has dark letters. On Windows and Linux a mini app added in an earlier version takes the new look by itself at the next start, with its settings kept.
- macOS: a language that is translated only in part has a quiet "partial" beside its name in the language lists (Settings, the first run), in the language FlingPort is in. It is decided by the share of translated texts (under 95 %), not by a list: English and Russian are whole.
- macOS: "Mirror screen (AirPlay)…" for a Samsung TV is a line of the panel's "More" menu and of the mini view's menu, not a row under the remote: it opens macOS's own Displays settings, and a notification says where the TV is found there.
- macOS: a mini app of FlingPort's own that was added before is brought to the version the new FlingPort comes with when it starts: its settings, its place, the sites and the permissions it was given stay, and it gets no new permission by itself.
- Windows, Linux: the first-run window's language list starts with "Match system", as Settings → General does; it is the chosen row until you pick a language, and picking it puts the window into the system's language at once.
- Windows, Linux: the tray menu says "Settings" and "How to use" without "…", as the panel's menu does (an ellipsis only where a line goes on to ask for something); the panel menus' "›" stands at the row's right edge, where the tray menu's arrows are.
- Windows, Linux: Settings → Appearance: "AMOLED" is a plain switch row with a line that says what it does ("Pure black background for OLED screens"), and the eight presets stand in four equal columns.
- Windows, Linux: the volume's "20%" is in the interface's own font, not the bold code font.
- macOS: the notification about the connection names the device and nothing else: "“Living room” is not responding", "“Living room” is reachable", without the word "TV" before the name, in every language.

### Fixed
- Windows, Linux: with the graphite accent (the "Graphite" preset, a grey of your own, a grey system accent) a switch that is on, the main button, the chosen tab and a link looked like their neighbours. A colourless accent now works by lightness: near-white on a dark theme and near-black on a light one, with a dark knob on the light switch and links underlined.
- Windows, Linux: with a red or pink accent (the "Sunset" preset) the power key looked like every other key; it is now the one solid key, white on deep red.
- Windows, Linux: the preview in Settings → Appearance shows the keys in the colours the panel really gets (it showed a saturated OK key where the panel's is pale), and no longer cuts its words on both sides in longer languages ("nbedienu" for "Fernbedienung").
- Windows, Linux: names of themes (Midnight, Fjord, Frost…) and of panel templates (Classic, Compact…) are in the interface's language in every language pack, not in English.
- Windows, Linux: a question's button with a long name is whole (Kazakh: the autostart question's button was cut on both sides).
- Windows, Linux: the compact view no longer cuts the TV's name beside empty gaps ("Living r… ▾"), and "No TV selected" is whole in German and Kazakh too (with no TV chosen there is no LIVE key in that row).
- Windows, Linux: the LIVE window's header no longer starts with a stray "·" before the TV's name.
- Windows, Linux: opening the text field could leave a scroll bar's strip painted over the panel's right edge.
- Windows, Linux: Georgian: the hint in the TV address field is whole.
- Windows, Linux: the access-rules example in Settings → Remote access has its comment in the interface's language.
- Windows, Linux: the panel's "⋯" menu and the scene window no longer mix scripts in Kazakh and the other language packs ("Sceneрийлер" for "Сценарийлер"): a translated line was translated a second time. A scene's or a TV's own name is shown as typed there, and a scene's notification too. The "›" of a line that leads further stands at the right edge of the menu, as in the tray menu.
- Windows, Linux: the mini app "Wi-Fi for guests" no longer shows a QR code for a made-up network "Demo-WiFi". Until you enter your own network, the card asks for it, and "Set up…" opens a small form: the network's name, its password (with show / hide) or "The network has no password". The name of the network the computer is on is filled in; no saved password is read. A card added earlier with the demo values asks too; one you have set up stays as it is. The JSON settings are behind "More settings…".
- Windows, Linux: the first run shows the language of the system as selected and saves "As the system" unless another language is picked (it used to save the detected language itself, so a later change of the system's language was not followed). The list of languages there scrolls instead of opening as tall as the screen.
- macOS: a Samsung TV that does not report its power state (UE50NU7002 and its like) answers on the network for a minute or more after it was turned off. For two minutes after FlingPort itself turned it off it now counts as off: a second "Turn off", the sleep timer or a scene no longer sends the power key again, which turned the TV back on, and "Turn on" in that time turns it on.
- macOS: the three small controls of a mini app's card (drag, fold, menu) have room of their own in the card's top edge. They lay over its top right corner and covered the end of a first line: in "Now on TV", in "What is this film", on the third tile of "Favourites".
- macOS: VoiceOver reads the buttons of the panel's header and of a card by what they do ("Settings…", "Mini view", "Fold"), not by the names of their symbols.
- macOS: Settings → Appearance: a theme with a colour of its own tints the sidebar of Settings too, and the white "Paper" icon in the row of icons has an edge, so it no longer looks smaller than its neighbours.
- macOS: a "Weather" card added in 0.13.5 keeps its name now that Weather no longer comes with FlingPort.
- macOS: Climate. A shortcut that gives the temperature is read whichever way it writes the degrees ("22 ℃", "71℉", a thin space before the unit, a Cyrillic "С" after the degree sign), and a number without a unit is taken in the Mac's own temperature unit (Language & Region → Temperature), not in the region's measures. The setup window no longer warns that "people on your network could see the token" for a Home Assistant on this Mac itself, and is tall enough for the list of sensors.
- Windows, Linux: Settings → General scrolls the list of languages to the chosen one; a saved language that no longer exists is shown as "As the system" instead of the system's language being marked as chosen.
- Windows, Linux, in languages other than English and Russian: "Type text", "Link to TV", "Select TV" in the compact view, "Menu ▾" and buttons with a key in brackets stayed English; Ukrainian words were spoilt when a text was translated twice ("Вибрати TV").
- Windows, LIVE: with the LIVE window behind another window, or minimised, the mouse no longer goes on moving the cursor on the TV from the place where the picture had been.
- Android: pale captions, hints and times are easier to read in the light, dark and AMOLED themes; the keys keep their sizes.
- The English interface on Windows and Linux: the two notes under the list of languages were in Russian.
- Windows: "As the system" follows the Windows display language, not the regional format (English Windows with Russian dates and numbers got the Russian interface). When the first preferred language has no translation, the next one is taken. Linux reads `LANGUAGE` before `LANG`.
- Windows, Linux: on the pinned remote "Back" and "Home" no longer lie on the ring or run past the window.
- Windows, Linux: green, orange and red words are readable on the light themes.
- Windows, Linux: the program's question and input boxes are in the theme's colours, with its fields and buttons, and their buttons are in the interface's language (they were "OK" and "Cancel" in every language, white on a dark window).
- Windows, Linux: a mini app's settings window in a dark theme no longer has a white text box, a white height field and white check boxes.
- Windows, Linux: the TV chooser no longer cuts its last line; the Climate window opens as tall as its fields.
- macOS, language "As the system": FlingPort takes the first of the Mac's preferred languages that it has, in the Mac's order, and English when it has none of them. It reads the Mac's own list: after a language had been chosen in FlingPort and then "As the system" again, it could stay in the chosen one. A saved language that is no longer in the list counts as "As the system".
- macOS: the language is chosen in two places, Settings and the first run, from one list in one order: "As the system", the Mac's own language, English, Русский, then the rest by their own names (Latin script first); no language is there twice. The chosen one is marked, "As the system" when none was chosen. The first run: FlingPort shows itself in the Mac's language at once (English when it has none of the Mac's); left as it is, FlingPort goes on following the system, and another language picked there is kept. Languages without a translation of their own were left out of the lists.
- macOS: the windows macOS draws itself (choosing and saving a file, the system's own buttons in a question) are in the language chosen in FlingPort, not in the Mac's: with English or German chosen on a Russian Mac they said "Отменить" and "Сохранить". "Cancel" in FlingPort's own questions is translated in the 22 partial languages too. A Mac in Traditional Chinese or in Portugal's Portuguese gets those windows in its own kind of the language, not in Simplified or Brazil's. For the seven languages macOS has no words for (Azərbaycanca, Oʻzbekcha, Беларуская, Кыргызча, Қазақша, Հայերեն, ქართული) its windows stay in the Mac's language, whole, not English with that language's dates.
- macOS: the menu-bar icon's right-click menu opens whole. On a Mac with a notch it opened scrolled, its first line ("Cast this tab") hidden behind an arrow.
- macOS, the first run: a language picked on the welcome changes the side window too (the tab, the mini apps), not the welcome alone.
- Mini apps: a card whose content grew just as the panel closed stayed as high as before and cut it when the panel was opened again (the Wi-Fi card showed half of its QR code). A card now says its height again each time it is shown.

### Removed
- Windows, Linux, macOS: "Weather" no longer comes with FlingPort: the included mini apps are the ones that work with your devices. A Weather card added earlier stays and keeps working.
- Windows, Linux: the flag with the list of languages under the casting window. The language is chosen on the first run and in Settings → General.
- macOS: the "Language" submenu in the menu-bar icon's right-click menu. The language is in Settings → General.

## [0.13.5] - 2026-12-22

### Added
- Windows, Linux, macOS: three mini apps for the panel (Settings → Mini apps → Included): "Now on TV" (what plays, with pause), "Break" (pause the TV for 5, 10 or 15 minutes, or a length set with −5 −1 +1 +5 on the card) and "Volume" (your own levels as keys, edited on the card). They are offered first; Quick keys, Climate, What's on, Favourites and Weather are in the same list.
- Windows, Linux, macOS: seven more mini apps, ten in all: "Mute", "Channels", "TV Home", "Back", "Play / Pause", "Volume ±" and "Info". Each is one or two large keys on a card; a card says so when the TV doesn't answer.
- Windows, LIVE: a YouTube video that the TV shows as a black picture (protected video) can play in a pane beside it, muted, and follows what the TV plays.
- macOS: the Touch Bar, on MacBooks that have one, is laid out by Apple's rules and can be customised (View → Customise Touch Bar). Nothing is shown on Macs without it.
- Interface language: English and Russian stay as they were. 22 more languages are machine-translated in part: on Windows and Linux from an eighth to a quarter of the texts, on Android about a hundred common words, on the Mac the welcome and the language row. The rest stays in English, and the translation may be inaccurate. With “As the system” FlingPort now takes the system's language when it is one of these. Arabic text is shown; the layout stays left to right.
- Android, Settings → Appearance → Player card: the card in the notification shade is yours. Its colour (as the cover, one of the accents, the wallpaper's or any hue) and the four buttons around pause: the player's own, any TV key or a TV app, each with a name and an icon.
- Android, Settings → Appearance → App icon: the original mark in eight looks, one of them in the wallpaper's colours. The original stays the default.
- Remote access over ZeroTier or NetBird as well as Tailscale, all free at home (Windows, Linux, Android). On the computer: Settings → Remote access → Network. The gateway listens only on the chosen network's address and lets in only its devices. A TV added by its address there shows that network's name and the delay.
- Android: remotes for the home screen — nine widgets to choose from, each with a few large keys: the remote (the TV's name, power, volume, pause), one row (power, volume, pause), power with pause, the arrows as a cross with back and home, the volume alone, a square (power, pause, volume), the player (back, pause, forward), four apps from the tiles, and a single power key. Power is red. A dot shows whether the TV answered the last time it was looked for: green, red, or grey when that is older than 12 minutes. Nothing runs in the background for them: a key is one short connection that closes 8 seconds after the last key, and the dot is renewed by a key, by the app while it is open, and by an alarm that never wakes the phone and looks only with the screen on. Android TV, Samsung, LG and the others, and infrared TVs.
- Android: the home-screen remotes show what the TV itself says: the app on screen and the volume as a bar with a number. A press shows at once ("Turning off…"), "On" and "Off" appear for a moment when the TV has switched; a tap on the status looks again. New look: cards, larger keys, the wallpaper's colours on Android 12 and later.
- macOS: remotes for the desktop and Notification Center — three widgets: the remote (the TV's name, what is on, power, pause, volume), a small one (power, volume) and a large one with the arrows, back and home. A press shows at once ("Turning off…"), "On" and "Off" come from the TV itself; a key that didn't go says why. Round keys and a ring of arrows, as in Control Center. A click on the volume bar sets that level, the dot blinks while something plays, a name too long for its place glides to its end and back, the time of what plays goes on by itself with a thin bar, all of it also with the panel closed, and power stays red in the glass style (macOS 15 and later). The app has its icon now, in Finder and in the list of widgets. They work while Flingport runs; closed, a click on the widget opens it. After the update the panel says once how to add them (right-click the desktop → Edit Widgets… → Flingport).
- macOS, Settings → General: "Volume over HDMI-CEC", as on the PC. Switched on, a box passes − / + on to the TV or receiver behind it, in the panel and in the desktop widgets. Off until chosen; it shows what the box itself says, needs ADB, and is not offered behind a Samsung alone, which ignores it.
- Android, Settings → Remote: "Say when a key was sent" — a short message once a key has left for the TV. Off at first.
- LIVE: a few short tips the first time the TV's screen opens (Windows, Android) — how to control it on the picture, the keys, and what to do when it lags or the video is black. "Show the tips again" brings them back.

### Changed

- The release has seven files instead of nine: the browser extension is no longer a separate download. The Windows setup, the Mac app and now the Linux install each carry it (Settings → "Install the extension…").
- Windows: the setup says in plain words when the computer doesn't fit (Windows older than 10 version 1809, 32-bit Windows, Windows 10 on ARM) instead of installing an app that can't start.
- The name is spelled FlingPort everywhere it is shown. File names, the install folder, settings, keys and the app's identifiers are the same, so 0.13.4 updates in place. Windows: the Start menu and "Send to" shortcuts are renamed by the update.
- Windows and Linux: cards added before 0.13.5 move to the modules' new names by themselves and keep their settings, place in the panel, fold and stored data; a copy you changed is left as it is.
- Windows and Linux, the compact view ("Menu" → "Compact view"): a small player. The cover with the title, one row of keys with pause in the middle, the volume, and a line with the TV, LIVE, the menu and the way back to the full view. With no TV chosen or paired it says what to do.
- Windows, LIVE: the panel's own remote stands beside the picture — the arrows, back, home, pause, volume, each with its name. Clicking the picture presses there, the right button is Back, the wheel scrolls; one line under the picture says so. The mouse and keyboard modes are gone; sound, window size, the cursor on the TV, quality and power are on one page, "Screen and sound". A large window no longer runs off a small or zoomed screen.
- Windows and Linux: a switch under the arrows, "Control from the keyboard", as on the Mac, instead of a strip with modes at the top of the panel. On, the arrow keys and W A S D move the TV (Enter or E is OK, Backspace or Q is Back). LIVE on Windows has the same switch: off, the keyboard types on the TV; a text field open on the TV gets the letters by itself.
- Windows and Linux, the panel: fewer buttons. Settings, the app catalog, the compact view, the guide, pinning the remote and the Android TV keys are under "Menu"; scenes, the sleep timer and dimming are under "⋯" beside "Power". The connection icons at the foot show only when something needs a look. Rows, switches and the volume bar are larger, and the cards take the theme's own tint.
- macOS, the panel: under the arrows a switch for the Mac's keyboard beside the choice of arrow keys or WASD, and a "?" that shows in a short film which key does what on the TV, instead of a tiny "⌨ esc" in the header. Off, the keys stay with the Mac.
- macOS, the panel: keys the chosen TV doesn't have are left out, not shown and then refused — a key, a whole page ("Numbers", "Media") with no key for that TV, the microphone anywhere but on Android TV, typing on a Philips or a Panasonic. An Android TV keeps every key.
- macOS, "•••" → Scenes: one list — your scenes, then "Edit" and "Ready-made scenes" as headings in it — instead of menus inside menus. The same in the menu-bar icon's menu.
- macOS, Settings → Panel, "Compact" and "Big keys": the keyboard bar and the typing key follow the key size too.
- macOS, "•••" on the remote: no "Turn on", "Turn off" and "Cancel the timer" — the power key and the timer's own "Cancel" are right there on the remote.
- macOS, Wi-Fi for guests: macOS asks for the Mac's password only the first time for a network; Flingport then keeps that network's password in the Keychain ("Forget the password" removes it) and the code comes back by itself. A key "Another network" under the code, and "Has the network's password changed?" to read it again.
- macOS, the panel: a mini view, from the new key at the right of the panel's header — what plays (or the browser's tab with "Tab to the TV" and "Link to the TV"), one row of keys with play / pause in the middle, the volume in one line, and a foot with the TV, LIVE, the menu and the way back to the whole panel.
- macOS, the panel: typing on the TV is a wide key with its name, "Type on the TV", with the microphone beside it, instead of a small icon.
- macOS, the menu bar: the Flingport logo redrawn sharp for that size, its dot green or red for whether your TV answers, and no clock beside it. It moves only when something changes, and with the panel closed the TV is asked what plays every 10 seconds, not every 2.
- macOS, the TV list ("Devices": boxes, speakers and media players are found too): a small window over "Switch" at the panel's foot instead of a system menu; the panel stays open behind it. Each TV has a dot (answers or not), its kind or "Offline"; + adds one by its address or from Tailscale in the same window; a right click forgets a TV of any kind. It says why nothing is found: no network, no permission for the local network, a VPN in the way. With no TVs it shows what to check, with the animated picture of the TV's menus from the Android app.
- Android, the TV list: a small window under the TV's name instead of a whole screen; the remote stays in sight. "+" adds a TV by its address, by infrared or over Tailscale and looks for devices with network debugging; a long press on a TV shows its address and changes its name. The list keeps its order while it is searching.
- Android, the TV search: it is faster and works with a VPN on. The phone reaches the TVs at home past the VPN when the VPN allows it, and says when the VPN is what blocks them. A TV is added by address only when the TV itself answers, within 4 seconds.
- Windows and Linux, the TV search: each TV shows as soon as it answers, new ones go to the end, and a click is no longer lost to an update. Behind a VPN in TUN mode an LG, a Roku, a Philips or a DLNA player is found too, TVs at home are reached past the VPN where it allows that, and the window says when there is no network or a VPN blocks it. Adding by IP takes 4 seconds at most instead of 16.
- Windows and Linux: the TV list is a small window above "Select TV" and no longer takes the panel's place; the TV's name opens the same list. "+" adds a TV by its address or from Tailscale. When no TV is found it shows what to check, with the TV's menus on the way to debugging as an animation.
- Android, Settings → Appearance: the colour card no longer stretches over the whole screen and hides the colour's name and the animations.
- Android, Settings: a list of categories instead of one scroll of 46 items — Appearance (theme, accent colour, animations, the panel's layout), Remote, TV (the helper, sharp LIVE, YouTube), Keys and permissions, Updates, Help, About — and the language. No setting is lost or reset.
- Android, the TV list: the tag is "Remote" instead of "Android TV Remote", so a TV's tags fit one line.
- Linux: the software centres (AppStream) now list the releases.
- README: the feature table has a macOS column and rows for widgets, Wi-Fi for guests, the Android home-screen remotes and the Touch Bar; the first-run row describes the current first run.
- Windows and Linux: 26 texts in Settings and the first run are shorter ("Once a day" instead of a sentence about Flingport looking for a new version).
- Mac: 14 texts in Settings and the first run are shorter ("TV lost or back" instead of a sentence about the chosen TV no longer answering).
- Android: 48 texts are shorter — tags, hints under rows, errors, Settings labels ("Keep the screen on", "Auto-update", "Sensitivity", "The TV forgot this phone.").
- Android, the TV search: a device found by network debugging names itself — the name its owner gave it, its maker and model, a TV or a phone icon — when it already knows this phone (asked over ADB without a prompt on its screen). One that doesn't is "Android device" with an icon of its own (a screen with a phone), not a bare "ADB device" with a phone's icon. The list keeps a steady order, named ones first. A device added by its address is named the same way.

### Removed

- Android: the widgets under the remote, with the Climate settings and Settings → Widgets. They stay on the computer and the Mac. What they kept on the phone (their files, the Home Assistant address and token) is deleted at the next start.

### Fixed
- Windows and Linux: closing a remote or a network TV ends its background thread; they piled up over a long session.
- macOS, Wi-Fi for guests: the QR code fits the card with its keys; it was cut off and had to be scrolled.
- Linux: "Install the extension…" no longer answers that the folder is missing: the extension comes with the .run, a source install and the packages.
- Linux on ARM (Raspberry Pi): FlingPort no longer downloads Google's adb, which is built for x86-64 only and could not start; it asks to take adb from the system's packages.
- Android: the app is no longer hidden on Google Play from devices without a microphone or Wi-Fi (a tablet on a cable); the remote works without both.
- Windows and Linux with a VPN on: the Android TV remote and its pairing (ports 6466/6467), Cast (8009, also when casting from the installed build) and the gateway's own connection to the TV leave by the home network card, as the other links already did. ADB and the Samsung and LG sessions can't choose a card: when the TV answers at home and not to them, the line names the VPN instead of "the TV doesn't answer".
- Android with a VPN on: the cover of a video from a home server (Plex, Jellyfin, a file from the computer) loads over Wi-Fi like the TV itself.
- macOS: the latency of a remote link under one millisecond shows as "<1 ms", not "0 ms".
- Windows and Linux, LG: the sleep timer and "Turn off" work after the connection dropped, and never turn a sleeping TV on.
- Windows and Linux: after the computer wakes, Samsung and LG TVs connect again before the first press; LG, Roku, Philips, Panasonic, Kodi and DLNA reconnect by themselves.
- Windows and Linux: an app or link opened while the TV was reconnecting is no longer lost.
- Windows and Linux: turning a TV on and sending files use the home network with a VPN on; Cast status works with a system proxy.
- Windows and Linux: Roku and Panasonic: when the TV refuses commands, Flingport says why; Kodi and DLNA say that they can't be turned off over the network.
- Windows and Linux: the TV linked to YouTube is remembered after its address or name changes.
- Flingport now says so when it turns on "Wireless debugging" on the TV (once per TV, so that ADB survives a restart of the TV); on Android it no longer turns it on again at every start of the app.
- Windows and Linux: a TV that went to sleep or lost power no longer stays "connected" over ADB: keys went nowhere and "Turn on" didn't wake it.
- Windows and Linux: after the computer slept, ADB connects again before a command, a screenshot, an APK or LIVE, and TVs are no longer reported as "not responding" while the computer's own Wi-Fi comes up.
- Windows and Linux: after a TV restart its new Wireless debugging port is found by itself; with two TVs each keeps its own port, also after the router gives the TV a new address.
- Windows and Linux: "Disconnect ADB" stays disconnected until you connect again; a TV that refused debugging is not asked again every 5 minutes.
- Windows and Linux, "Connect TV": the ADB help no longer blinks while Wireless debugging waits for its code; "Check again" makes the TV ask again; a wrong code, a TV that is off and a VPN in TUN mode are named.
- Windows and Linux: a paired box without ADB that woke over the network is no longer reported as "didn't wake".
- Windows: LIVE with the TV cursor no longer freezes for seconds when ADB is lost.
- Android: a TV that was unplugged or lost Wi-Fi no longer looks connected over Cast, LG webOS or debugging: the app notices in 12 to 20 seconds and connects again when the TV is back.
- Android: the volume of a TV behind a box follows that TV's own scale, and every press moves it.
- Android: Roku and Philips TVs are recognised after the router gives them a new address, if the TV tells its MAC; the TV's wireless debugging code window is found while the search for TVs is running.
- Android: an LG TV that refuses to open an app, a link or a file now says so; a slow TV is no longer mistaken for one that asks for a pairing code.
- Windows and Linux, in English: a TV's own name is shown as it is, never partly translated.
- Windows and Linux: shorter, clearer texts across the panel, "Connect TV", Settings and the guide; an error says which button to press.
- Windows and Linux: the panel's keys and words line up along one edge, the volume slider runs up to its number, the Numbers and Media pages are evenly spaced at every key size, the menu opens inside the panel, and button icons no longer touch their words.
- Windows and Linux, the player's row: Pause is in the middle; Stop is at the right edge, away from fast-forward, and "send this tab" at the left one.
- Linux: LIVE says why the TV screen can't open, and the panel stays until it does; if the screen is already open, its window comes to the front where the system allows it.
- Linux: the shortcut for sending a tab is shown only where it is set; elsewhere Settings gives the command to assign. The keyboard switch on the panel follows the one in Settings.
- Linux: the installer and packages add what the pictures of the TV's menus and notifications need; the gateway page mentions firewalld and ufw.
- Taking the chosen TV off the list no longer chooses another one by itself, now, by the next search or after a restart; Flingport asks which TV to use.
- Android: Samsung, LG, Roku, Philips and Panasonic TVs can be taken off the list; a chosen Samsung or LG is found again after the router gives it a new address.
- Android: dialogs keep their buttons on the screen with a large font or many rows, an error with two buttons is readable on a narrow screen, and small keys are easier to hit.
- Android: the header says that the TV is off or doesn't answer instead of "Home screen"; with no TV chosen, sharing a link or a file opens the device list; "Turn on over the network" says so.
- Android: the first steps wait for a Samsung's permission instead of saying "All set" too early.
- Android, arranging the remote: Back also brings back removed tiles and your own keys, and a template or a reset asks before it replaces your own layout.
- Android, TalkBack: the microphone key works; switches, sliders and icons have names.
- Windows and Linux: with two TVs of one model at home, the one you chose stays chosen when it is off and the other answers.
- Windows and Linux: a Samsung, an LG, a Roku or a Philips that is off can be turned on from the panel, and a running sleep timer can be cancelled there.
- Windows and Linux, the TV list: a key to search again is always there, and it says when none of the TVs answered.
- Windows and Linux: the guide, the ADB console and "Optimise TV" keep their size each time they open, fit a zoomed screen and no longer come up in the screen's top left corner; a menu's longer page stays on the screen.
- Windows, LIVE: when the TV could not be reached, the window stayed on "Connecting…". It now says why and has a "Try again" button. "Large" fits a 1080p screen at 150 %, arrows and Enter work in LIVE's own menus, and on a TV connected by debugging alone the letters type on the TV.
- Android, Samsung and Panasonic TVs: the pause key only ever sent "play". It now pauses and plays in turn, from the app, the tile and the home-screen remotes.
- A network TV without the key pressed (an audio track key, colour keys on a Roku): the remote says so instead of staying silent.
- Samsung TVs: "Subtitles" and "Settings" on the remote did nothing on the computer and the Mac, nor did "Settings" on Android.
- Windows, Linux: with a receiver or soundbar between the box and a Samsung TV, volume over HDMI-CEC is no longer switched off each time ADB connects.
- Android, the player card: YouTube started on the TV shows the video's cover again; without one Android coloured the card after Flingport's icon. The buttons beside pause show ±30 s when that is what they do.
- Windows and Linux, the notice about another video on the TV: it comes only when the video has played for 8 seconds, at most once a minute, and not twice for the same video. Previews in YouTube's list and videos skipped at once stay silent. Windows: it is a small card with the whole cover instead of a square cut to an icon; a click opens the panel, a new card replaces the old one, and nothing shows over a full-screen program.
- Windows and Linux, remote access: NetBird could not be chosen for the gateway (its addresses were taken for Tailscale's), and a ZeroTier card on Linux was taken for the home network.
- macOS: a Samsung chosen by itself shows its volume in percent, in the panel and on the widget, and takes a level.
- macOS: a DLNA device that counts its volume to 30, 50 or 60 shows and takes it in percent (it was read as 0–100); ADB comes back by itself after the TV restarted with wireless debugging on a new port, and after the router gave the TV a new address; when a VPN keeps a Samsung's or an LG's remote from connecting, the panel names the VPN.
- macOS: with two TVs of one model and name, the chosen one off, a search no longer moves the choice to the other one; a device renamed in Google Home, or a Samsung or an LG chosen under its Cast name, stays chosen.
- macOS: Esc closes the panel also with the keyboard switch off and during the first run. The Mac's digit keys go to the TV only while the "Numbers" page can be seen.
- macOS, the first run: the step "Choose your TV" has the panel's foot it sends you to for adding a TV by its address; for a Samsung or an LG the pairing step says to choose "Allow" on the TV and shows what the TV answered; Return in the code field no longer presses "Next".
- macOS, the pinned remote: no keyboard switch there (the keys work while the panel is open); its window is wide enough for the touchpad page.
- macOS: with a Samsung or an LG chosen, a restart left the remote unconnected and the panel said only "Online": a TV that let this Mac in connects by itself again, any other shows "Pair".
- macOS: a click on the menu-bar icon closes the open panel; it closed and opened again.
- Windows: text is easier on the eyes: letters no longer have red and blue edges, the smallest ones are a size larger, grey lines are brighter (Linux too).
- Windows and Linux: a media player (DLNA) that is gone is said to be gone in about 4 s instead of 8.
- Windows and Linux, the keyboard as a remote: "Don't capture" sends no key to the TV, also when the panel has the focus. Windows: "Remote keys only" leaves letters, comma and dot to the app you type in.
- Android: waking a TV also works with a VPN that refuses the general broadcast.
- Android, the TV list: the TV you use stays in it when it is off, as "offline"; hold its row to take it off the list.
- Android: a Samsung TV behind a box no longer asks "Allow?" each time the app opens. Its volume and mute need no permission.
- Android, Windows, Linux and the browser extension: the search says "devices" rather than "TVs"; it finds boxes, speakers and players too.
- macOS, the TV search: it runs on its own, so the panel keeps refreshing while it looks, and a second search finds new TVs without a restart. TVs join the list as they answer, below the known ones; choosing one meanwhile no longer throws the rest away. A known TV that doesn't answer stays on the list as offline: before, Chromecasts disappeared when their search failed and an LG or a Samsung was remembered. Chromecast and Google TV are found over mDNS directly, no longer by a 10-second catt scan.
- macOS, "Add TV by IP…": all kinds of TV are asked at once, the answer comes within about 4 seconds, and Google TV and Chromecast can be added this way too. A TV is taken by its own answer, not by an open port.
- macOS with a VPN or a system proxy: TVs at home are searched for and asked through Wi-Fi or Ethernet and without the proxy; Tailscale addresses go the usual way. An open port in a VPN's tunnel no longer passes for a TV, its remote or ADB. When macOS or the VPN keeps Flingport off the home network, adding by IP says so.
- Volume (Windows, Linux, Android): on opening, the slider no longer shows the box's own 100 % (or the casting volume) for a moment before the TV has said its level. The last known level stays, or "…" until the answer.
- Volume: the same rule everywhere — the panel, the widgets, scenes, the API, the Android home-screen remotes: with a box plugged into a TV Flingport can reach, it is that TV's level that is shown and set, not the box's. All sliders show percent.
- Browser extension: the right-click menu casts the player that was clicked, from where it is, and pauses it; a small muted clip no longer wins over the film you paused; a slow TV gets two minutes instead of an early "sent"; the YouTube card never casts to a TV other than the one picked.
- Mac: one lost request no longer takes a Roku, Philips or Panasonic remote off the screen while the TV answers; a DLNA volume key does nothing when the level can't be read, instead of silencing the TV; a copy signed with the Mac's own "Fling Local" certificate starts again.
- Documentation: what goes to the internet, how the Catalog checks apps, and who can reach the browser bridge are described as they are.
- Windows, Linux: Flingport no longer makes a TV it has never been allowed on ask "Allow debugging?" by itself.
- Windows, Linux: volume. Keys are never repeated blind when the level can't be read, a number is never sent on another TV's scale, a held volume key lets go as soon as the goal changes, and "Even out" raises the box only once the TV is quieter.
- Windows, Linux: an update already downloaded waits when automatic updates are switched off or the version is skipped; a download cut off carries on from where it stopped.
- Android: a tap on a home-screen remote can't reach the TV twice, taps that waited too long are dropped, power also wakes a sleeping LG, Roku or Philips, pause and play take turns on LG and infrared TVs, and the remotes without a name say in a short message why a key didn't go.
- Android: Settings use the full width again after turning the phone back; "Show the tips again" shows them.
- Android: the update window opens only for a version the app found itself, not for what another app claims.
- Android: a TV that lost its power is noticed after 16 seconds; an app action cut off halfway is no longer reported as done.
- Windows, Linux: a TV that drops connections for a few seconds (restarting, waking up) no longer loses its pairing, and Flingport reconnects by itself. "The TV forgot this computer" now appears only after the TV has refused the key for over a minute.
- Browser extension: "Cast from the beginning" starts at the beginning on Windows and Linux, also for a link with a time in it or a video left off halfway.
- Browser extension: with the YouTube access on, a YouTube video inside an article goes to the TV as that video, from where it plays, not as the article.
- Browser extension: an error after a press stays readable for a few seconds instead of vanishing within one.
- Mac: an absurd number sent to the browser bridge is refused instead of closing the app.
- Windows, Linux: the guide's "Getting started" picture — the number of "Remote | LIVE" no longer hides under the number of the Side button, and its line no longer runs across that button; a number whose way to the margin is taken sits on the corner of its own frame.
- Windows, Linux: the panel drawn in Settings → Appearance shows the arrows ring and the Side button, as the panel itself does.
- Android: holding an arrow of the ring no longer turns into scrolling the page from the second press on (the ring's request not to be intercepted reached the page only once).
- Android: an arrow of the ring follows the finger that pressed it: lifting that finger ends the press though another is still on the screen (the arrow went on repeating on the TV), and a second finger no longer goes to the arrow.
- Android: with square or rounded-square keys, a press on OK's corner is OK, not an arrow.
- Android, the TV as the phone's speaker: the choice survives the screen being made anew while Android's dialog is up (the sound stayed on the phone after "Allow"); "Phone sound on the TV" on another TV moves the sound to it instead of only stopping it.
- Android: a TV that stopped answering is looked for only in the network it was saved in — on another Wi-Fi nothing is swept.
- Android: a name given to a TV stays whether the TV is listed from the network or from the saved ones, and goes when the TV is removed.
- The first run's window: Enter on "Skip" skips (it started the guide).
- A widget's card that is removed while it is being dragged ends the drag (its picture and the grabbing cursor stayed, Esc raised an error).
- Started into the tray with the guide unfinished, Flingport no longer opens the panel by itself: the guide goes on when the panel is opened.
- macOS, remote access: the gateway listens only on a tunnel's address. 100.64.0.0/10 on Wi-Fi or Ethernet (a carrier's NAT) was taken for Tailscale and would have let that network reach the TV's ports.
- macOS: during the first-run guide the Mac's keyboard no longer presses keys on the TV, and Return presses the guide's button.
- When GitHub's API refuses (its hourly limit), scrcpy's download falls back to the release page.
- README: the extension has no remote or wheel arrows since 0.13.2 (the Russian table still promised them); the Mac installer's description; the Homebrew command.
- The tests badge counts the Linux install job, and the PC count is written when tests fail; tests also run on dev/** branches.
- Android, the TV as the phone's speaker: stopped while it was still connecting, the phone's volume no longer stays at zero.
- Android: editing the remote no longer writes over a change made in Settings → Panel layout meanwhile.
- macOS, Wi-Fi for guests: after an update that changes the module's files the installed copy is replaced by the new one (every request was refused and the widget said the Mac has no saved networks); a network named like `constructor` is no longer always "hidden".
- macOS, remote access: a port whose listener failed is opened again at the next check, and one that is not listening is shown as an error.
- Notices: the FFmpeg build the Tools window downloads, the Rust crates in `fling-guard.exe`, and the Wi-Fi module.
- macOS: a widget put into the panel shows with the "Widgets" block hidden too (its card span for ever); a removed widget leaves the panel, so installed again it starts in the second window.
- macOS, Wi-Fi for guests: the list of saved networks is read however long it is.
- macOS: a TV's Cast id is kept by its IPv4 address also when the Mac reached it over IPv6.
- The release script refuses a commit whose tests have not passed on GitHub (`-SkipTests` releases anyway).
- Tests: two tests of the first run and of dragging widgets passed only on a Russian system and failed on GitHub's English one.
- macOS, Wi-Fi for guests: a network saved with a password that is not in the Mac's keychain is no longer shown as an open network with a code that joins nothing — the widget says the password isn't saved here. The kind of network (open, WEP, WPA) is the one macOS saved for it, not a guess from the password's length; an open network no longer asks for the Mac's password; a network that signs in with an account says a QR code can't do that.
- macOS, Wi-Fi for guests: a password with letters that are not Latin, a quote or a backslash is read as it is (it came back as hex digits); "Cancelled" is said on a Mac in any language (it was told by the English word in the answer).
- macOS, Wi-Fi for guests: the panel stays open while macOS asks for the Mac's password and takes the keys back after it, so the code shows where it was asked for (the panel closed, and a code not looked at within two minutes was lost).
- macOS, remote access: a TV ticked for the gateway keeps its tick when the router gives it another address (it is known by its network card and its Cast id); the gateway led nowhere until the TV was ticked again.
- macOS, LG: text, volume, Enter, an app and "off" sent while the TV's connection is down connect to it and arrive in order (they waited for a connection nobody made, and all but the last were lost); only with a key the TV gave this Mac, so nothing is asked on its screen. "Off" after a reconnect first asks the TV whether it is on: it can wake a sleeping one. An "off" that never reached the TV (LG, Roku, Philips, Panasonic, Fire TV) no longer holds the next one back for 15 s.
- macOS: the remote of an LG that already allowed this Mac, a Roku, a Philips or a Panasonic comes back by itself when the TV is on the network again (as Kodi's and DLNA's did).
- macOS, Google TV / Android TV: the pairing is given up only when the TV refuses this Mac's certificate itself, as on Android and the PC, not when it resets the connection. A TV once marked as not paired is asked again quietly, once, when it answers after a restart of Flingport; if it still trusts the Mac, the pairing is back.
- macOS: a key pressed on a Samsung, LG or Roku whose connection dropped brings it back instead of saying the remote isn't paired.
- macOS: one lost packet no longer hides the pairing offer of an Android TV until Flingport is restarted.
- macOS: no "TV is not responding" after the Mac slept or lost its own Wi-Fi, nor while the remote is connected; after waking the remote connects again.
- macOS, the Mac's media keys: with no file queue, next and previous go to the TV's remote; a key the TV can't do now (mute without the remote) stays the Mac's. A shortcut that needs the remote says so when it isn't paired.
- macOS: a big folder, or one on a network disk, is read without freezing Flingport.
- macOS, the browser extension: when another program has port 47613 Flingport takes the next free one up to 47622, as on the PC, and Settings says "Listening" only when it listens.
- macOS, Shortcuts: a key held while the shortcuts change no longer repeats for ever.
- macOS, the volume: a box on HDMI no longer shows its own 100 % until the TV behind it is found, and the Cast slider no longer starts at 50 %. The last known level is shown, or "…" for up to 6 seconds.
- macOS, a box on a TV that Flingport reaches over the network: the TV's volume is the one shown and changed everywhere, not only in the remote's slider: while casting, in widgets, scenes, the menu, the Touch Bar, Shortcuts, the media keys and for other programs. Volumes are in percent.
- macOS, Tailscale: a TV that doesn't answer in time keeps its pairing; a removed TV no longer comes back after a restart.

## [0.13.4] - 2026-12-21

### Added
- macOS: "Wi-Fi for guests" is Flingport's own widget: pick one of the Wi-Fi networks this Mac saved, press "Show the QR code", and after the Mac's password (macOS asks each time) the code appears — the kind of network (WPA / WPA2 / WPA3, WEP, open) worked out from the saved password, the name and password escaped as the format wants, an option for a hidden network. The password goes only to this bundled widget and is never kept. It replaces the third-party MMM-WiFiPassword on the Mac, which took the password typed into its settings and broke on `\ ; , : "`.

### Changed
- Windows / Linux and Android: the arrows are one ring, like a TV remote's (as on the Mac): chevrons on the disc instead of four round keys on it, OK still the circle in the middle. Each quarter of the ring is its arrow, edge to edge; a lit quarter is a sector of the ring that follows its rim and curves around OK; the quarter under the mouse lights up, the one pressed (mouse, touch, or on the PC the same key on the keyboard) takes the accent — in high contrast it fills solid. The ring keeps the key look (fill, outline, raised, glass, high contrast) and shape; with the "No fill" look it is a faint disc instead of nothing, so the quarters sit on something. Tooltips (PC), TalkBack names per arrow and focus by keyboard (Android), and the hold-to-repeat stay as they were. Settings → panel look on Android previews the same ring.
- macOS: the arrows are one ring, like a TV remote's: chevrons on the disc instead of four round keys on it; the quarter under the mouse lights up and the one pressed (by the mouse or the Mac keyboard) takes the accent. The arrows / WASD switch shows the keys themselves (↑ ←↓→ and W ASD as small keycaps) at a size that can be read.

## [0.13.3] - 2026-12-21

### Added
- macOS: widgets can be dragged from the second window into the panel, to any place between its blocks (under the header, after casting, after the TV row, apps, arrows, volume or keyboard, or at the bottom), and back; ⋯ → "Move to the panel" / "Back to the side window" does the same without dragging.
- PC: widgets can be dragged by their grip (≡) from the second window into the panel, between its blocks (under the header, after casting or any remote block, at the bottom), and back — or reordered in the second window. The card lifts as a translucent picture, drop targets open between the blocks and the one under the mouse widens; Esc or a drop elsewhere puts it back. Without a mouse: the widget's ⋯ → "Move to the panel" / "Back to the side window", "Up" / "Down". Kept in fling.json "panelWidgetPlaces", the same places as on macOS; a place whose block isn't on screen shows its widgets at the bottom and keeps the place.
- macOS: this Mac as a gateway to the TV over Tailscale (Remote access window): away from home a phone or laptop adds the TV by the Mac's Tailscale address and gets the remote, ADB and Cast without Tailscale on the TV. Listens on the tailnet address only, lets in tailnet devices only; off by default.
- macOS: power, pause and mute as a row of icons at the top of the menu bar icon's menu, as in the PC's tray menu.
- Linux: the panel's ⋯ menu has the system-wide TV keys of Windows — remote keys in any app (Ctrl+Alt+Shift with arrows, Enter, Backspace, Home, Page Up/Down, Space, End), the keyboard's media keys and its volume keys — through the desktop's GlobalShortcuts portal (KDE Plasma 6, GNOME 48+). All three are off out of the box; the desktop may ask first and lets you change the keys in its settings; held arrows and volume repeat. Without the portal (or PyGObject) the items are not shown. Tested against a mock portal only.
- Android, for developers: debug builds install beside the release app (package `app.fling.debug`, label "Flingport debug", their own share, install and tile labels) and never offer the release update; android/dev.sh and the hero screenshots use that package. Release builds keep `app.fling`.
- Android: Settings → About → "Open-source licences": the licence texts inside the APK (Flingport's MIT licence, NOTICE, credits, third-party notices, Apache 2.0, openscreen's BSD licence and the widget runtime's libraries), each readable and selectable.
- Android: any TV can be renamed in the TV chooser (hold its card), not only IR TVs; the name is kept on the phone, follows a Cast TV to a new address, takes the TV's tiles along and can be reset to the TV's own.
- Android: a TV added by address that has no Cast id (one that answers only ADB) follows a new address from the router, as Cast TVs already did: Flingport learns its serial number and MAC once over ADB and finds it again in the phone's neighbour table (Android up to 9) or among the devices with network debugging on the Wi‑Fi (when the chosen TV stops answering, and in the chooser's search). Devices are only asked with a key they already allowed, so no other device shows "Allow debugging?". IR TVs have no address and need nothing.
- Android: the TV as the phone's speaker (#4) — TV ⋯ → "Phone sound on the TV": music and game sound of the phone (Android 10+) plays on an Android TV with Wi‑Fi debugging; calls, notifications and alarms stay on the phone. Opus (else AAC, else PCM) over ADB to the TV helper, which plays it at the TV's own volume; "Music" keeps up to 250 ms of buffer, "Games" 90 ms. A notification with Stop; optionally the phone's media volume goes to zero meanwhile. Android asks for consent every time; apps that forbid capture stay silent. Not yet tried on a real phone and TV.
- Browser extension, PC and macOS: a YouTube tab with captions on is cast with the same captions language: after the cast the TV's YouTube app gets setSubtitlesTrack (videoId + languageCode), next to the dub's setAudioTrack. Checked in a real YouTube page (what the extension reads) and by tests; not tried on a real TV.
- Browser extension: "Cast this tab" on a page whose only player is an embedded YouTube, Vimeo, VK, Rutube, Twitch or Dailymotion video casts that video's own page.
- Browser extension: store texts (EN/RU), the privacy policy and the permissions' reasons in extension/store/; `build.py --source` writes the source package addons.mozilla.org asks for and proves it rebuilds the same bytes.

### Changed
- Docs: a step-by-step guide to making a widget (`docs/widgets-guide.md`, RU `widgets-guide.ru.md`) — the first module, trying it in a browser, installing it, settings, the TV, the internet, the look, storage, a complete example, limits, troubleshooting, sharing. Settings → Widgets links to it, on the PC and the Mac.
- macOS: Settings → Widgets is laid out as on the PC — what widgets are; "On the panel" with each widget's own name, ↑ ↓, Set up…, Delete and an on / off switch; Add a zip… / Add a folder… / Find modules…; "Included with Flingport". Climate moved to Settings → General, as on the PC.
- macOS: a fresh first run — welcome, find and choose the TV, pair the remote if it needs it, then a three-step tour of the panel (the remote, the second window's button, Settings); every step can be skipped, it shows once, and ⋯ → "Take the tour again" brings it back. Not shown to those updating with a TV already set up.
- macOS: the second window's button in the panel's header is a tonal pill with its name ("Side" / «Окно») instead of a plain icon: filled while the window is open, with a dot while it is hidden and something plays.
- macOS: with no page open in the browser, the tab block is one line — "No page open" and the browser as a small menu — instead of a card with a disabled Cast button and a full-width Chrome / Safari switch.
- macOS: while casting, back 30 s, play / pause and forward 30 s are keys in the remote's look instead of three menu lines.
- macOS: "Add apps to the panel" is drawn in the panel's small text, not the large system size.
- Android: the main screen has no big "Flingport" title and tagline any more (no other Flingport app has them; the name stays in the launcher). The top is one compact row, as on the PC panel and the Mac menu-bar panel: the TV's status dot and name on the left (tap: choose another TV, hold: say how it is connected and check again), LIVE, ? and Settings on the right, each a 48 dp touch target with a spoken name.
- Android: Settings → "Panel layout" ("Вид панели", as on the PC): a preset (Compact, Classic, Large keys), key size S/M/L, tiles per row (auto, 3, 4 or 5 — 5 is new), the keys' style and shape (moved here from "Remote keys"), and every block of the remote with ↑/↓ and a switch to show or hide it. A preview of the keys follows the size and look. Saved at once in the same layout the pencil on the main screen edits; the main screen takes it on return. A layout changed by hand that equals a preset is named after it again. Out of the box it is exactly the previous layout.
- Windows, Linux: one look for every switch (theme, language, remote modes, Remote | LIVE, Catalog | Tools, remote access) and every small × / ⋯ button; a focus ring shows only when you move with Tab.
- Windows, Linux: a new first run, as on the Mac. One welcome page (what Flingport does, the language as a Русский | English switch, «Начать» / «Пропустить») replaces the five-page tour; then a small card beside the panel walks through choosing the TV (the real TV list in the panel's place; a TV not found is added by IP; the step ends by itself once a TV is chosen), pairing the remote only if this TV needs it (the panel's own «Связать» and code field; it moves on by itself after pairing) and a 3-step tour that dims the panel and rings the remote, the second window's button and Settings («Шаг N из 3», «Пропустить», «Далее» / «Готово»). Every step can be skipped; once done or skipped it never comes back by itself (fling.json `first_run_done`), and people updating with a TV already remembered never see it. Help («Пройти знакомство снова», at the bottom of the guide) and Settings → About run it again. Its motion is 200 ms and none with animations off.
- Windows, Linux: the second window's button in the panel's corner is an accent pill with an icon and «Окно» / "Side" instead of a grey icon among ? and ⚙: tinted while the window is hidden, filled while it is open; while it is hidden and something plays it is tinted deeper, with a dot that pulses once. With the smallest keys (a 280 px panel) it keeps the pill and the icon, without the word. The guide's "Getting started" names it.

### Fixed
- Windows: Settings → Appearance → scale took effect only the first time: after 200 % and then 85 % Flingport restarted at 170 %, and every later restart (an update too) kept the wrong base. Windows drops an empty variable from a restarted program's environment, so the restarted Flingport lost the note that the 2 was its own and multiplied it. Now written in a way Windows keeps; an environment left by 0.13.2 is recognised and corrected.
- macOS: casting, the browser tab and what plays stay in the second window when it is hidden, as on the PC, instead of moving onto the panel; the panel keeps the remote. While hidden, its button in the panel's corner lights up when something plays ("Show what plays on the TV"). They are on the panel only before setup and while permissions are missing.
- macOS: "Even out" raises only the box it was pressed for; a box chosen in the 1.5 s between no longer jumps to full volume.
- macOS: a Cast TV that got a new address from the router is followed by its Cast id (read from its mDNS record), after its network card and before its name; a namesake with another id is not taken for it. macOS asks once for access to the local network.
- Browser extension: VK Video's position is read again (its player sits in a shadow root), so it resumes on the TV where it was.
- Browser extension: no resume point taken from a Twitch ad; Vimeo's one-time `turnstile` token and utm_*/fbclid-style tracking are dropped from cast links.
- Browser extension: the popup shows the app's state at once instead of a blank window while the page is read; no empty grey box when the video has no picture; the volume sits under the playback keys and shows only while something plays; a disabled Cast button says why (no TV chosen / none found).
- Browser extension: the Russian description fits the Chrome Web Store's 132 characters; the YouTube card builds its icon without innerHTML; the zips are reproducible (same source, same bytes on any OS).
- Linux: the system-wide volume keys keep one GlobalShortcuts session: a TV going on or off (or another TV picked) no longer opens a new one, which could make the desktop ask again; while no TV takes the keys they change the computer's volume (wpctl or pactl). Closing the session no longer freezes the panel for up to 2.5 s.
- PC, Android: behind a VPN in TUN mode a TV or box that answers only ADB (port 5555) no longer shows as offline: the check now greets adbd with an ADB hello (it ignored the HTTP request). The hello never makes the TV ask "Allow debugging?".
- PC: adding a TV by address no longer freezes the panel while the computer looks up its own addresses (a slow DNS made it hang for seconds).
- PC: a damaged `atv_seen` in fling.json no longer puts TVs in the wrong group or breaks the TV list; it is read only as a list of addresses.
- Android: when a speaker leaves the network while its speaker group still answers at its address, the TV chooser shows the group instead of keeping the speaker's old name and model.
- macOS: Del while typing live on a Fire TV no longer counts as failed and stops after the first one.
- macOS: the build stops on a key written twice in a translation table (it would crash the app at its first lookup).
- Windows, Linux: in English, the new switches and three buttons showed their Russian text.

## [0.13.2] - 2026-12-21

### Added
- Windows, Linux: three new key looks — Raised, Glass and High contrast (7:1 at rest in both themes) — picked from samples with a live preview; the volume, keyboard, number and media keys now follow the chosen look and shape.
- Windows, Linux: interface scale 85–200 % (Settings → Appearance).
- Windows, Linux: one smart volume slider instead of two: a click beside the knob moves it by 5 %, louder goes in steps, quieter at once; "Even out" lowers the TV once and raises the box to its top.
- Android: Settings → Remote keys: four styles (tonal, filled, outline, ghost) and three shapes, with a live preview, as on the PC.
- Packages prepared, not yet published: winget, a Homebrew tap, IzzyOnDroid and an F-Droid draft (docs/packages.md). Every bundled licence text now ships with the Windows setup, the APK and the Mac app.
- macOS: Settings → Shortcuts → "The Mac's media and volume keys control the TV", off out of the box. Play/pause, previous, next, volume and mute then go to the chosen TV instead of the Mac; held volume keys repeat. With no TV chosen, or with ⌘ ⌥ ⌃ or ⇧ held, the keys work on the Mac as before. Needs Privacy & Security › Accessibility (the same grant as ⌘⇧C); granted later, it works without a relaunch.
- macOS: three new key looks in Settings → Panel layout → Keys, as on the PC: Raised (keys a shade above the window on a soft shadow, the D-pad one raised piece), Glass (see-through, a hairline edge, light on the top half) and High contrast (a firm edge in the text colour, OK solid). The looks are picked from samples, four in a row; the D-pad's disc, the word keys and the volume keys follow the look.
- macOS: "Even out" beside a box below its top: the TV goes down by as much first, then the box to its top, so the room sounds the same and one slider rules; one press does it.

### Changed
- Windows, Linux: line icons are 1.2× bigger in the same buttons; the panel's and the setup window's animations run the same 200 ms both ways without jumps; texts proofread in Russian and English; outlined buttons share one look with every state.
- The browser extension no longer has a remote in its popup, so it never takes the keys or the mouse wheel.
- Comments are stripped from the shipped extension and the Linux installer.
- macOS: the volume slider gets louder in steps (at most 4 % every 90 ms, about a second from 20 % to 80 %), so a quick drag never blasts the room; quieter still goes at once.
- macOS: the remote's icons are 1.2× bigger in the same keys.
- macOS: Russian and English texts proofread as on the PC: «Повтор экрана (AirPlay)…», «щелчок», «значки», "Add the default set", "Optimise…".
- macOS: typing on the TV with your eyes on the TV, as on the PC. With the remote paired, the panel's typing field opens by itself when a text field opens on the TV, with the TV's text in it, and every letter goes to the TV as it is typed, into the TV's own keyboard (Gboard stays). Text typed on the TV shows in the field; the field goes when the TV's keyboard goes and comes back when it shows again; Esc closes it for that field; ↑ and ↓ are the TV's arrows. The remote connects when the panel opens, so the TV can say a field opened before any key is pressed. Held ⌫ deletes on the TV as it goes. A password the TV sends as text is shown; dots in its place are not taken.
- macOS: Settings show their sections in a list on the left, in a wider window: seven tabs no longer fitted in a row, in Russian above all.

### Removed
- macOS: Flingport's own keyboard on the TV (`app.fling.keyboard`), as on the PC and Android: over ADB alone Latin letters, digits and signs go with `input text` and Backspace with `input keyevent`, the same on a Fire TV; for other alphabets Flingport asks to pair the remote. When ADB connects an earlier copy is uninstalled, the TV's own keyboard first if it was left on.

- The keyboard's source (`android/tvkeyboard`) and its APK are gone from the repository: nothing installs it any more. Each app still takes it off a TV that has it.

### Fixed
- Samsung: the remote reconnects by itself with its saved token instead of saying "the TV doesn't answer" until "Try again".
- Windows, Linux, Android: a VPN in TUN mode no longer makes an off TV "online" (and Android no longer shows every TV offline behind it): only the TV's own answer counts.
- A Mi Box S no longer leaves the Wi-Fi in its sleep (`mitv_go_suspend`).
- The browser extension sends the audio track that is playing (any language), not YouTube's default.
- Windows: "Only the remote's keys" no longer takes the whole keyboard; the pairing code field is never covered by keyboard capture; a key held while a field appeared no longer swallows the next press.
- Samsung / LG: a press made while the link is coming up is sent once it is up (within 4 s); Android TV drops presses older than 6 s instead of sending them in a burst; ADB keys keep their order.
- Adding a TV by IP takes commas, spaces and leading zeros; an Android TV without Cast can be added; TVs follow a new DHCP address by MAC or Cast id; an Android TV stays one while it is off.
- Android: a held key no longer repeats forever when the fast channel changes, and the mouse pad works on a TV whose ADB came up later.
- Philips: the remote step says how to turn JointSpace on.
- macOS: a Mi Box S no longer leaves the Wi-Fi in its sleep: keep-awake switches off Xiaomi's suspend under both its names (`mitv_go_suspend` too).
- macOS: a VPN in TUN mode no longer makes an off TV "online" (or adds a phantom TV by IP): behind such a tunnel only the TV's own answer counts.
- macOS: a Samsung's remote comes back by itself with its saved token when the TV answers but the remote dropped (standby, a Wi-Fi blip), at most once in 30 s; a press made while its link was down goes once it is back.
- macOS: an LG, Roku, Philips, Panasonic or Kodi that refused, or answers while its remote is off, says where that brand allows a remote (Philips: the JointSpace code); a TV that answers is no longer "off or on another network".
- macOS: adding a TV by IP takes commas, spaces and leading zeros, and says why an address can't be a TV's (or is this Mac's own).
- macOS: no "⌨ esc" badge while the pairing code is asked for; the ADB dot is the accent while it connects, orange only when the TV needs something.
- macOS: letters typed in the panel no longer go missing on the TV: Google TV numbers its field anew after every letter, and the panel took that for a new field and dropped what was still on its way. The field no longer selects the TV's text when it opens, so the first letter can't wipe it.
- macOS: a folded widget keeps its page's size, so its lines and buttons don't wrap when it is unfolded.

Checked on a real Mi TV (Google TV) over ADB: the field opening by itself, text typed on the TV showing in the panel, the TV's Back closing it, the keyboard showing again bringing it back; letters typed in the panel all reaching the TV (by the person). Not tried: held ⌫ on the real TV after the fix, typing over ADB alone, a password field, the old keyboard coming off a TV, the Settings window and folding a widget on screen.

## [0.13.1] - 2026-12-18

### Added
- Linux: the terminal remote (`fling-tui` on top of catt, Chromecast / Google TV) as a container image for a computer without a desktop: `docker run -it --rm --network host ghcr.io/orfixe/flingport`, for amd64 and arm64. It is built from `linux/Dockerfile` on every release. Checked by the build: the image starts and catt answers; not tried with a real TV.

### Changed
- PC: typing on the TV with your eyes on the TV. With the remote paired, the TV says when a text field opens on it: the panel's typing field then opens by itself with the TV's text in it and has the keyboard, and every letter goes to the TV as it is typed, into the keyboard the TV already has (Gboard stays; nothing is switched). Backspace and edits in the middle arrive too; Enter is the TV's Enter (search, go on); ↑ and ↓ in the field are the TV's arrows, for its suggestions; text typed on the TV itself shows in the field; the field goes when the TV's field goes, and one closed with Esc stays closed for that field. A password is shown as the TV sends it; dots sent in its place are not taken. Before, the text went only on Enter, and with ADB on through Flingport's own keyboard on the TV, which switched the TV's keyboard away from Gboard for a moment.
- Android: the typing field shows what the TV's own text field holds. Text typed on the TV (with its remote, its keyboard, a computer or another phone) appears in the phone's field; text that was in the TV's field already can be deleted there and gone on from; the phone's field empties when the TV's field closes. A password the TV sends as text is shown like any other; dots sent in its place are not taken. The TV's text is taken only once nothing typed on the phone is still on its way (0.6 s), so a late answer never removes a letter.

Checked on a Google TV 14 emulator with the real panel: the field opening by itself, Cyrillic, Backspace, an edit at the start, 21 letters at once, text typed on the TV, Enter, Esc. Android: checked by the plain checks (reading the TV's messages, dots in place of a password, the quiet rule) and a debug build. Not tried: a real TV, a real phone, a PC and a phone on one TV at once. A TV that does not report its field is typed to by Flingport's own count, as before.

### Removed
- PC, Android: Flingport's own keyboard on the TV (`app.fling.keyboard`) is no longer installed or switched to: text goes into the keyboard the TV has. A TV that still has it from an earlier version gets it uninstalled when ADB connects, and the TV's own keyboard is chosen first if it was left on. Without a paired remote, over ADB alone, only Latin letters, digits and signs can be typed; for any other text Flingport asks to pair. On the phone's LIVE screen other alphabets go through the paired remote, and only the change is sent (the whole field sent each time could double the text). macOS still carries the keyboard until its own change; its source (`android/tvkeyboard`) and APK stay in the repository for that build only.

### Fixed
- PC: the green Android's keys stand three in a row. With four, "Disconnect ADB", "Optimise", "Restart" and "Apps" were cut at the small and medium key sizes. A new test draws the panel, its second window, the TV list and Optimise in Russian and English, at each key size and at 100 % and 150 %, and fails on any cut word, on a second window of another height than the panel, and on a window in the panel that is not the size it asked for.
- Windows: an update whose setup Windows refused to start (seen once: "[WinError 14001] … side-by-side configuration is incorrect", for a setup that started fine a minute later) is tried again a few times, and each refusal is written to the log. It takes effect for updates made from this version on.

## [0.13.0] - 2026-12-17

### Added
- PC: keys and a wheel of another program can drive Flingport. The keyboard's own software asks the local bridge for the list of actions (`GET /v1/actions`, names in Russian and English) and sends the chosen one; `volume_step` changes the volume by clicks and adds fast clicks up. Without a paired remote the Cast volume is changed from the level the TV has at that moment, read first, never from a remembered one. The same from a command: `fling do mute`, `fling volume +1`. Flingport itself does not listen to the wheel or to extra keys. A wrong request is answered with what is wrong instead of an error 500. See [docs/bridge.md](docs/bridge.md). Checked by tests; not tried with a real keyboard program or a real TV.
- macOS: Settings → Keyboard shortcuts: your own shortcut for any action of the remote, the app tiles and scenes; holding repeats. The same local bridge as on the PC (`/v1/actions`, `volume_step`). A Touch Bar strip for MacBooks that have one. Checked by tests and on a Mac without a Touch Bar; the shortcuts themselves were not pressed.
- Windows: a switch "Volume keys control the TV" in the remote's menu, off unless you turn it on. The keyboard's volume keys and wheel then change the TV's volume while a TV is chosen and answers; they do not change the computer's volume meanwhile, on every keyboard connected. Keys another program already holds are named. Checked by tests only.

PC: checked on pictures drawn off screen and by the tests. Android: checked on an emulator at 320 dp and 360 dp wide with the font at 1.3, and at the usual size. Not tried: a real Windows shutdown, a real TV, a real phone, the notices with a real video.

### Changed
- PC: keys and menu rows no longer repeat "TV" where the place already says it: "Pair" (was "Pair with TV"), "Connection…" (was "Connect TV…"), "Send files…" (was "Files from this computer to the TV…"), "Type text" in the typing field, "Install" / "Open" / "Remove" in the Catalog, "Add by IP…", "Find on the network…", "Check", and the same for the rest: "Settings", "Screen", "Volume…", "Take a screenshot", "Power", "Turn on" / "Turn off" (also as steps of a scene), "Reboot…", "Info", "Clean-up…", "Install an APK", "Add an app", "Cursor". The keyboard line says "Keyboard is the remote". The word stays in sentences that need it ("The TV doesn't answer") and in window titles. Messages, the guide and the README name them the new way. The browser extension's remote follows: "Pair", "Turn on", "Power", "Type text".
- PC: the notice about another video names the video on top, with its channel, the app and the TV under it, and shows the video's cover or the playing app's icon from the TV instead of Flingport's icon.
- Android: the same for its keys, rows and hints: "Pair", "Type text", "Cast", "Choose", "Add an app", "Screenshot", "Info", "Add by IR", "Remove from the list", "Pause" on the quick tile. The block over the remote reads "Now" with the app's name.
- Android: the "Now on TV" notification shows the video's title with its channel and app, and the video's cover or the playing app's icon from the TV instead of Flingport's. The status bar keeps Flingport's own small icon.
- macOS: the same for its keys, menus, scene steps and hints; the notice about another video shows its cover or the app's icon; the second window is as wide as the remote.
- macOS: one file to download, `Flingport-<version>-mac.zip`: the installer with the app inside, nothing is downloaded but the signed checksum list. `Flingport.app.zip` stays for the Terminal install and for installers of 0.11.1–0.12.x. Checked in a separate home folder (clean install, update over 0.12.0); not with a real download from a browser.
- A release has each file once: the copies under the old names (`Fling-Setup-….exe`, `Fling.apk`, `Fling.app.zip`) are gone. Flingport 0.9.0 and later update as before; a version up to 0.8.9 has to be updated by hand once.
- PC: Settings → Appearance previews the panel as it is now (the remote), not the one-window panel of before 0.12.0.

### Fixed
- PC: "adb.exe - Application Error 0xc0000142" at Windows shutdown. While Windows closes the session Flingport starts no adb, scrcpy or catt (it used to stop its adb server and remove a port forward right then), and a helper that cannot start reports it by its exit code, without a system error window.
- PC: the second window is as wide and as tall as the remote beside it, with both edges level (it was always 356 px wide and as tall as its cards). It is taller only when its cards need more; with the smallest keys it is 318 px, the least its theme and language row fits in.
- PC: the TV list opened from "Select" was cut on the right and at the bottom. Any change of state gave the panel the remote's size back while the list was open, and with animations off Qt did the same at once. The list keeps its size until it is closed.
- PC: a Samsung, LG or Roku TV that does not answer yet left the panel with only its last line when the second window was hidden. The panel says what the TV waits for and has "Connection…" and "Mirror screen".
- PC: the keyboard line of the panel was cut with the small and medium keys. It shows the longest wording that fits; the whole one is in the tooltip.
- PC: in the TV list a long line lost "via Tailscale" without a mark. The model and then the address go first; what does not fit ends in "…".
- PC: with a TV not paired yet, "Not needed" looked like the main key and "Pair" like a link. It is the other way round now.
- PC: the compact view had no volume for a paired TV, though Settings promise one.
- PC: the same space above and below the apps on the panel.
- Android: on a narrow screen or with a large font, words were broken in the middle or cut: the segmented switches, the remote's header beside its four keys, long rows in Settings, the buttons of Apps and Clean-up, the TV list's title, the presets and block names while arranging the remote. Each now moves under its neighbour, takes two lines or ends in "…".

## [0.12.0] - 2026-12-13

Tried on a Windows PC and an Android phone with an Android TV box, and on one MacBook's screen. Not tried: the Mac's power fixes on a real TV, clicks and hover in the Mac's second window, Linux, and Samsung, LG and Roku TVs. On that MacBook the weather widget stayed on “Loading…”; the cause is not known yet.

### Changed
- PC: the panel holds only the remote. The browser tab, what is cast, files, the widgets, “Connect TV”, “Quit”, theme and language are in a second window beside it, with or without widgets; it opens and closes with the panel and replaces the second column. A button in the panel's corner hides it (remembered) and is in the accent colour while something plays. The compact view and a screen too narrow for two windows keep everything in one.
- Android: arranging the remote has far fewer buttons. The blocks are a short list: drag one by its dots, tap it to open it, switch it off. The up / down arrows are gone (TalkBack has them as actions), key size and tiles per row are one row each, and “Reset”, the same as Classic, is gone.
- macOS: the panel is two windows, as on PC. The main one holds only the remote and is as wide as its keys (Settings → Panel layout → Key size: S 280, M 316, L 384 pt; it was always 340). The browser tab, what plays and the widgets are in a second window beside it, on its right or, with no room there, its left; the button in the panel's corner shows or hides it (remembered, on by default). With the second window hidden the panel is at least 316 pt wide. Corners 14 pt; no double line above the TV row.

### Fixed
- PC: over ADB, one press of the power key could turn the TV off and on again. The first key also starts the fast key session, and its scrcpy server pressed POWER itself when it found the screen off. It is started with `power_on=false` now (checked on an Android TV box), and the power key over ADB sends SLEEP or WAKEUP by the box's own state. The session starts when the panel opens, so the first key is fast too.
- PC: pressing the power key twice could turn the TV back on. POWER is a toggle: the second press woke the box that had just gone to sleep, and the box turned the TV on over HDMI-CEC. The key (panel, pinned remote, tray, keyboard) now turns an Android TV off or on by the state it reports, and presses within 3 s of the first are not sent. A TV that doesn't report its state still gets the toggle.
- PC: the key size (S / M / L) changed only the keys, and the panel stayed 340 px wide. The panel's width now follows it: 280, 316 or 384.
- Android: the same power fixes. The fast keys' server no longer presses POWER as it starts, a press within 3 s of the first is not sent, and the key turns an Android TV off or on by its own state (over the paired remote or ADB), in the app and in the notification.
- macOS: the power key no longer turns the TV off and straight back on. A second power press to the same TV within 3 s is not sent (the box is still switching the TV over HDMI), whichever way it comes: the red key, "⋯" → Turn on / off, a scene, a widget or the browser extension. A press is never sent again on a reconnect.
- macOS: "Mouse on the TV, no picture" no longer switches on a sleeping TV (scrcpy `--no-power-on`). LIVE with a picture still may.
- macOS: "Turn on / off the TV" asks the TV for its state first. When it doesn't say, the one-way Sleep / Wake key goes over ADB when ADB is connected (Google TV ignores those keys over the remote protocol), and an unpaired TV with ADB can be turned off too.

## [0.11.1] - 2026-12-10

The Mac parts were tried on a Mac with a Mi box: the installer as an update over 0.10.12, and tiles opening YouTube and Plex. A first install on a clean Mac, removal on a real profile, and Samsung, LG and Roku tiles on real TVs were not tried.

### Added
- macOS: "Flingport Installer.app" (`Flingport-Installer-mac.zip` in the release): installs, updates and removes Flingport without Terminal. It checks the release against the signed `SHA256SUMS.txt` like `install.sh` does. Without a Developer ID, macOS asks once: Privacy & Security → Open Anyway.
- macOS: `macos/uninstall.sh` removes the app and its data, logs, caches and Keychain items. Your screenshots, adb's key, catt and uv stay.

### Changed
- macOS: Samsung, LG and Roku TVs get tiles for the usual apps from their own app list; the rest of the list is in "+".
- macOS: when an app tile doesn't open, Flingport asks the TV once (over ADB) whether the app is there. Only when the TV says it isn't, it says "isn't installed on the TV" and hides the tile (it comes back when the app is there again); otherwise "The TV didn't open …" and the tile stays.

## [0.11.0] - 2026-12-10

Checked with tests, on Android TV and phone emulators, and on a Mac with a Mi box. Not tried on a real phone, on a Samsung or an LG, and the new PC windows were not seen on other Windows PCs.

### Added
- PC: with a widget on, the panel has a second column, “Casting and widgets”: the browser tab, what is cast and the widgets stand beside the remote, so the remote's page keeps its place and height whatever they show. The column folds into a strip (remembered); a widget folds to its title from its ⋯ menu. A screen too narrow for two columns keeps one. Without widgets nothing changes.
- PC: with no app tiles, the panel offers “Add apps to the panel” in words, and the menu adds the usual set (YouTube, Netflix…) in one go as the user's own tiles.
- PC: “How to use” is a window with topics on the left and, for each, a picture of the real panel or “Connect TV” with its parts numbered beside the lines that explain them; the first page draws the tray and what the icon's colours mean. The pictures follow the language and the light or dark theme (`docs/screenshots/make_help.py` makes them).
- PC: the tray icon shows whether the chosen TV answers: grey after the start until the first check, blue with a green dot when it answers (as in the menu bar on the Mac), grey with a red dot when it doesn't. The tooltip says so too.
- PC: the logo in the tray moves: a signal runs from the dots to the TV while the TV is being looked for after the start and while something is cast, and twice when the link changes. Still with animations off (Settings → Appearance) and on battery.
- PC: once, after the first start at login, Flingport asks whether to keep starting at login.
- PC: a notification when the chosen TV stops answering (two failed checks in a row) or answers again. Nothing is shown for the first check after the start. Switch: Settings → General → "Notify about the TV link", on by default.
- macOS: notifications when the chosen TV stops answering and when it answers again. They can be turned off in Settings → General.
- macOS: for a TV that doesn't answer, the panel offers Wake, Check again and Other TV. Wake needs the TV's network address (MAC); Flingport reads it from the TV over ADB.
- macOS: "Keep the link with a sleeping TV" (Settings → General, on), as on the PC: over ADB the box is told not to turn its network off in standby, so the remote and Wake keep working.

### Changed
- Android: the APK from GitHub is signed with the release key only. Until 0.10.12 it also carried the old key, whose certificate is named "Android Debug", for Android 8. On Android 9 and newer this version installs over the one you have. On Android 8 it does not: uninstall Flingport and install it again (the TVs have to be paired again).
- Widgets: the astronomy examples (NASA picture of the day, the Sun, the Moon) no longer come with Flingport; installed copies keep working. Bundled: Quick keys, Climate, What's on, Favourites for the TV, Weather, Wi-Fi for guests.
- PC: a connect that Flingport starts itself (at the start, when another TV is chosen, when the TV is back) no longer shows "the remote doesn't answer" / "the TV doesn't answer" for a TV that is off: the dot and the status line show that. A key press, a tile or typed text that gets no answer still says so. Opening an app over the Android TV remote connects once more when the TV didn't answer.
- PC: when the chosen TV answers on the network again, its remote connects by itself (Android TV remote, Samsung, LG, Roku and the others) instead of at the next key press. On a Samsung, LG or Roku the keys were hidden until then.
- PC: the app tiles show only apps Flingport knows the TV has. Before, with nothing chosen and no ADB, seven usual apps were shown whether the TV had them or not. Now: with ADB, the TV's own launcher apps as before; with the Android TV remote only, the usual apps the TV has named as the app in front and whose link the remote opens (YouTube, Netflix, Spotify, Plex); on a Samsung, LG or Roku, the usual apps from the TV's own list ("+" offers the rest of that list, on LG and Roku too); on a Philips, Panasonic, Kodi or DLNA device, which open no apps for Flingport, the tiles are hidden. Tiles you chose yourself stay.
- PC: one lost packet no longer shows the TV as not answering. The footer dot, the tray icon, its tooltip and the offer to switch to another TV change after two failed checks in a row, like the notification. Within a check a TV that said nothing is asked once more, and the second check comes 2 s after the first failed one: a TV that is really off shows within about 15 s with the panel open.
- PC: at login Flingport starts after the other startup programs: it waits until the processor is calm (under 25 % for 4 s), at least 15 s and at most 2 minutes. Started by hand, it opens at once.
- Linux: `fling <command>` passes all its arguments on, not only the first.
- PC: in Flingport's own dialogs (scene, widget, key file password, theme bar) the confirming button and Cancel stand in the system's order: confirming first on Windows and KDE, Cancel first on GNOME.
- PC: questions before a risky action (a risky ADB command, TV reboot, deleting a scene or a widget, forgetting keys) name the action on the button instead of Yes / No, and Cancel is the default.
- PC: the row under the app tiles is called "Fling Agent on the TV" with "Install" and "Not needed"; Settings and the help named it differently.
- PC: the panel's corner buttons, "Select", "Install the extension…" and the links under the tiles are larger targets (24–26 px).
- PC: wording: "Тише" / "Громче" on the volume keys, "Отмена" and "Далее" on every dialog, texts that named a window or a list by another name, a few English phrases.
- PC: the help lists the Settings pages by their real names and says "щелчок" as the rest of the interface does; the English help quotes buttons as they are labelled.
- Android: small keys (back, settings, the keys beside the TV's name, mute, previous / next, a segmented switch) take touches from a 48 dp area; they look the same. App tiles are 48 dp high at the medium size. The "✕" on a tile while arranging has a 40 dp area instead of 18 dp. Menu rows and the buttons of the message bar are 48 dp high.
- Android: "Default" under the tiles can be undone with "Restore".
- Android: the arrows of the remote and the back key of the TV list and of the IR screens have names for a screen reader.
- macOS: the panel is its own window under the menu-bar icon and never taller than the screen. Widgets sit beside the remote. Rare actions (connecting a TV, files, slideshow, tools) are in the "⋯" menu.
- macOS: the menu-bar icon is the Flingport logo, as in the Windows tray. A green dot means the chosen TV answers or a video is playing; a red dot means it doesn't answer. While the TV is checked or a video plays, the logo shows a "signal" animation (not on battery or with Reduce motion).
- macOS: "The TV doesn't answer" is shown only after two failed checks in a row, as on the PC and Android.
- macOS: app tiles are made only for apps the TV itself named, as on the PC and Android. A tile you added is hidden only when the TV's whole app list doesn't have it.
- macOS: the keyboard on the TV is updated when an older version is there. A copy from another Flingport signed with another key is replaced.

### Fixed
- PC: the TV screen (LIVE, "TV screen in its own window") asked for just before another TV was chosen opened the last TV's picture. It is not started; a LIVE window that follows the TV gets the new TV's picture.
- PC: one ADB check without an answer hid everything that needs ADB for 5 to 60 s (app tiles, the Mouse tab; with no paired remote the whole remote, replaced by "Pair with TV"). A link that worked stays counted on through two missed checks. A check asked for by hand that gets no answer from such a TV is no longer taken for "ADB switched off".
- PC, Roku, Philips, Panasonic, Kodi, DLNA: one request without an answer showed "The TV doesn't answer" and hid the remote. Flingport now asks the TV once whether it is there and keeps the remote if it is. Opening an app is sent once more; a key press is not repeated.
- PC: one Cast status read without an answer closed the "playing" card for a moment. It closes after two in a row.
- PC: a Chromecast or a speaker (no Android TV remote, no ADB port) was offered "Pair with TV". The offer is not shown for it; "Turn on the TV" stays.
- PC: an answer that came after another TV was chosen could change the new TV's panel: the error line of a screenshot, a file, an APK, typed text or "Turn on", and "ADB disconnected" cleared what plays. Such an answer is now dropped, or said as a notification when it is about a file, an APK or a screenshot.
- PC: while the TV's app list could not be read (TV asleep, weak Wi-Fi), the read was started again on every change of the panel. It is tried again 20 s later.
- PC: opening an app over ADB said "not installed on the TV" when the TV only failed to answer. It says so now only when the TV answered that it has no such app; then the tile is removed. No answer: one more try after reconnecting ADB, and the tile stays. On a Samsung, LG or Roku a tile whose app is missing from the TV's own list is removed the same way.
- PC, Android and macOS: a device that is not an LG TV (a phone or a server with a web page on port 3000 or 3001) was listed under LG webOS when it repeated the search's target in its answer. An LG TV is now recognised by the SERVER line of its answer, by LG as the maker in its description, or (PC) by answering in LG's protocol; on the PC a device with ADB or the Android TV remote port is never taken for an LG. Checked with tests, not with a real LG TV.
- Android: three dialogs drew "Cancel" as the main button, and the mouse dialog in LIVE drew "Reset" as the main one. Confirmations that delete, forget, reset, turn off or restart draw that button in red, not as the main one.
- Android: a long name in a menu row was cut with "…" at a large font; it takes a second line now. Two messages about debugging had no English text.
- Android: one lost answer on a weak Wi‑Fi no longer changes the screen. The TV is shown as not answering after two failed checks in a row, and the first check after the start or after choosing another TV is silent. This holds for Android TV, Samsung, LG, Roku, Philips and Panasonic. An answer that comes after another TV was chosen is dropped.
- Android: one timeout of ADB counted as "debugging is off" or "refused": the remote of a box driven over ADB went away for two minutes, and the TV was asked for the debugging permission it had already given. A timeout is now tried once more, and a slow answer is not a refusal.
- Android: a box driven only over ADB keeps its remote while it is off or asleep, and is not offered "Pair with TV". A device without the Android TV remote (a Chromecast) is not offered it either.
- Android: a Philips or Panasonic TV showed a "+" tile that could only fail; the question about app icons appeared when the TV's answer was only lost.
- Android: a Samsung TV got tiles for YouTube, Netflix, Prime Video, Disney+, Spotify, Plex, Tubi and Kinopoisk whether it had them or not. Its tiles are now only the well-known apps the TV itself lists; until it answers there are none. On a Samsung, LG or Roku a tile goes when the TV's own list no longer has its app.
- Android: a tile that did not open said "isn't installed" even when the answer was only lost. Now the TV is asked: a missing app's tile is removed, anything else says "The TV didn't open …" with "Retry".
- Android: the phone took Fling Agent 0.9.0 on the TV for the current one and did not update it to 0.10.0.
- PC: the TV keyboard on the TV is updated when it is older than the one Flingport carries. One signed with another key (a build of your own, a release before 0.8.10) is replaced instead of failing with adb's error.
- Android: a newer TV keyboard put on the TV by another Flingport stays, and typing works; the phone used to stop with "version downgrade".
- macOS: after the panel closed because you clicked elsewhere, the first click on the icon didn't open it.
- macOS: when the TV answers again, its remote connects at once instead of after up to 30 s. "Pair with TV" is no longer offered for a Chromecast or a speaker. An ADB link that worked survives two missed checks.

## [0.10.12] - 2026-12-09

Not tried on a real TV or a live Mac: it was checked with tests.

### Added
- Two more included widgets, on every platform:
  - What's on: a picture and a few sentences from Wikipedia about what plays on the TV. The title is sent to Wikipedia only when you press the button, unless you set `"auto": true` in the widget's settings.
  - Favourites for the TV: tiles that open your videos and apps on the TV. YouTube videos show their picture. The links are in the widget's settings.

### Fixed
- macOS: when the TV refused a connection for a moment after closing one, the remote hung for 15 seconds. It now tries again after a second.
- Android and macOS: YouTube on a TV box that had slept showed the end of the video as the time. The time is now counted by YouTube's own clock, as on the PC since 0.10.11; until it is known, no time is shown. Android: −30 s / +30 s work then too.
- Installers: an update that breaks in the middle no longer leaves you without Flingport.
  - Windows: the version you had is put back and started again, and Flingport says that the update was not installed instead of trying it every day. A Flingport that hangs no longer holds the setup up. The setup writes a log, and the report for the developer includes it.
  - macOS: the new app is put together and signed first and replaces the old one only then. Homebrew and minisign are no longer needed to check the signature. If catt can't be installed, Flingport still is.
  - Linux: the installer works without curl if there is wget, and says what is wrong when a download fails or the system lacks a library Flingport needs.

## [0.10.11] - 2026-12-08

### Fixed
- PC: while something played, a panel higher than the screen changed its size many times a second and kept a processor core busy. It happened most easily with a widget on the panel. Android and macOS are the same as 0.10.10 but for the version number.
- PC: YouTube on a TV box that had slept showed the end of the video as the time, and it stood still. The time is now counted by YouTube's own clock. Right after Flingport starts it may be missing until the video is paused, moved or changed.

## [0.10.10] - 2026-12-07

Nothing in it was tried on a real TV or a real thermostat: it was checked with tests, emulators, a simulated Home Assistant and, without a TV, on a Windows PC and a Mac.

### Added
- Widgets on the panel, on every platform: [MagicMirror²](https://github.com/MagicMirrorOrg/MagicMirror) modules in cards. Settings → Widgets adds one from a zip (PC and Mac: also from a folder), sets it up, orders, switches off and removes it. A widget reaches the TV and the internet only as far as you allow. Modules that need MagicMirror's server part (about three in four of the official list) may not work; the guide is in [widgets/](widgets/README.md). Flingport is not connected with the MagicMirror² project.
- Included widgets: Climate, Quick keys, weather, NASA's astronomy picture of the day, the Sun now, the Moon now, and Wi-Fi for guests. The weather starts with Berlin; enter your own coordinates in its settings.
- Climate: the room temperature and the thermostat from Home Assistant, on a Mac also from Shortcuts. The widget shows them and, if you allow it, changes the target.
- Settings → Keys: the pairings and keys of your TVs are kept in Flingport and found by the TV, not by its address, so a TV whose address changed or that you switch back to does not ask to confirm a new device. They can be moved to another device in a file protected by a password (`.flingkeys`).
- Settings → Animations: as in the system, always, or off. It works at once, also when the system has animations off. With them off, the marks of something working are lit in turn instead of moving.
- Android IR remote: 64 more TV code sets, 66 brands in all (Akai, Bush, Grundig, Hitachi, Insignia, JVC, Medion, Telefunken, Thomson, Vizio and others). Only codes recorded from at least two real remotes (Flipper-IRDB).
- macOS: Apple TV among the apps of the remote (upstream #20).
- PC: `FLING_PROFILE=<folder>` starts a second, separate Flingport beside the installed one, for trying a build.

### Changed
- PC: Flingport uses its own adb server when its adb allows it, so it no longer gets in the way of other programs that use adb.
- Windows: widgets use the system's Microsoft Edge WebView2; if it is missing, the card offers to install it. Linux: they use PyQt6-WebEngine, installed on request. Not tried on Linux.
- Android: widgets need Android System WebView 72 or newer. The Google Play version has only the included widgets.

### Fixed
- PC: the open panel no longer twitches every few seconds while it refreshes in the background (mostly seen with browser tabs hidden).
- Choosing another TV ends what belonged to the last one: its connection, pairing, pending volume, typed text and late answers no longer reach the new TV. A scene and the sleep timer stay with the TV they were started on. macOS: from upstream Fling #15 and #16.
- macOS: the Settings window opened as high as its tab bar, with no settings to see (seen on macOS 27).
- macOS: a panel higher than the screen scrolls; its top was cut off. Over the remote's keys the wheel still moves around the TV.
- macOS: a TV that doesn't answer no longer hangs the remote, and a dropped connection is not taken for a refused pairing (upstream #15, #16).
- macOS: ⌘⇧C and ⌘. work in Flingport's own windows, holding a key doesn't repeat seeking, and the permission ⌘⇧C needs is offered in place (upstream #15, #17).
- PC: one damaged scene no longer breaks the scenes menu. Android: one unreadable entry in the TV list, recent links or tiles no longer takes the others along.

## [0.10.9] - 2026-12-06

### Added
- macOS: Settings → Panel layout: presets «Крестик» (D-pad: the TV row with power, a bigger ring, Back, Home and volume) and «Медиа» (Media: now playing on top, the media keys and volume; no apps or keyboard), and "Remote": the tabs, or only the D-pad or the Media page without tabs. Checked only through tests/CI.
- macOS: Settings → Panel layout → "Keys" (Tonal, Filled, Outline, No fill) and "Shape" (Round, Rounded, Square) for the remote's keys; "Filled" keeps the ring's arrows tonal so that OK stands out; a pressed key shrinks a little unless "Reduce motion" is on. Checked only through tests/CI.
- macOS: "Not needed" beside "Pair with TV" hides the pairing offer for this TV; pairing stays in the TVs menu at the bottom ("Pair with TV…"), and a TV that forgot this Mac shows the offer again. Checked only through tests/CI.
- macOS: a YouTube video sent from the browser extension (or with ⌃⌥⌘C from a tab the extension reported) where another audio track (a dub) is picked now asks the TV's YouTube app for that track once the video plays (Chromecast / Google TV; the TV's YouTube screen is found over its DIAL service, then the YouTube Lounge API's setAudioTrack, as on the PC). "Cast this tab" from the panel reads Safari / Chrome over AppleScript and does not know the track. Checked only through tests/CI with a scripted TV; not tried on a real TV.
- macOS: Kodi as a TV of its own, as on the PC: found on the network (JSON-RPC over HTTP, port 8080, or through Kodi's own DLNA renderer), arrows, OK, Back, Home, typing, volume slider and mute, play / pause, seek, links and files in Kodi's player, YouTube through Kodi's YouTube add-on, and what Kodi plays now (title, show or artist, time) under the remote. When Kodi's web server asks for a login, the panel asks once and keeps it in the Keychain. Checked only through tests/CI; not tried with a real Kodi.
- macOS: any other DLNA / UPnP MediaRenderer (Hisense, TCL, Sharp, a receiver) as a TV of its own when nothing else answers at its address; players on a PC, phone or NAS (Windows Media Player, VLC, BubbleUPnP, Plex, Synology …) are not listed, as on the PC. Files and direct links over AVTransport, play / pause / stop and ±10 s seek, volume and mute over RenderingControl (no volume control when the renderer has none), what it plays now. Checked only through tests/CI; not tried with a real DLNA renderer.
- macOS: an Amazon Fire TV (its DIAL answer names Amazon, or by IP what the box says over ADB) is listed as "Fire TV" and driven over ADB: keys, typing, apps (YouTube and Prime Video under Amazon's packages), links, power. Until ADB is on, the panel names Fire TV's "ADB debugging" switch. Checked only through tests/CI; not tried with a real Fire TV.
- macOS: each network TV shows only the remote blocks it can use (a DLNA renderer has no arrows, apps or keyboard but play / pause / stop / seek keys; Philips and Panasonic no keyboard; Kodi no app tiles).
- macOS: an error offers its fix in place, as a button in the error line: "Retry", "Reconnect", "Pair again", or "Choose TV" (a menu of the known TVs), chosen from the kind of error. Checked only through tests and CI, not on a real TV from a Mac.
- macOS: "Cast this tab" in the panel (and ⌃⌥⌘C on Safari / Chrome) now carries the YouTube audio track (a dub) picked in the tab, as casts from the browser extension already do: when the extension reported the same video in the last 3 minutes, its track is asked of the TV's YouTube app. Without the extension nothing changes (the Mac reads the tab over AppleScript, which can't see the player's track; no "execute JavaScript" is used). A track changed in the page after the extension's last report (on tab change and once a minute) is not seen. Checked only through tests/CI.
- macOS: the volume block says where the sound really goes. With ADB on (Android TV, Google TV, Fire TV) the device's `dumpsys audio` is read along with its HDMI-CEC (read-only, filtered on the device): the output it plays to, a Bluetooth speaker's own name, the fixed-volume outputs. A Bluetooth speaker becomes the main control under its name ("<speaker> (Bluetooth)") with the device's own level for it, slider and keys (the TV behind a box no longer gets them); a USB DAC likewise ("<name> (USB)"); a soundbar over HDMI ARC / eARC is named with it ("<soundbar> (HDMI ARC)", its keys over HDMI-CEC); an output with fixed volume (optical / S/PDIF without HDMI-CEC, a fixed ARC) shows no slider but a plain line, "The volume is set on the speaker or soundbar itself", and keeps Mute. HDMI to the TV and anything without ADB stay as before. English and Russian. Checked only through tests / CI, with representative `dumpsys audio` answers for Android 9–14 written for the tests (not from a device); no Bluetooth speaker, soundbar or DAC was tried.
- macOS: the TV or receiver behind a box over its own network remote (as on Android). When the box doesn't pass its volume keys on over HDMI-CEC and the TV at CEC address 0 is one the Mac already knows on the network (by the maker its CEC names: Samsung over its UPnP RenderingControl, LG over webOS only with a key Flingport already has, Philips JointSpace, Panasonic, a Roku TV of that maker by its keys, else a UPnP renderer of that maker; by name when several), that TV becomes the main slider / keys and the box's level goes under it; the same for an AV receiver in System Audio found as a UPnP renderer of its maker. The box stays the chosen TV; the level is read every 8 s while the panel is open. No TV known of that maker, or several alike: the choice stays as before. Checked only through tests / CI, with the requests caught: no TV or receiver was tried.

### Changed
- macOS: volume − / mute / + and the play / seek keys show their icon only, without the same words beside it; the words are the tooltip and what VoiceOver reads.
- macOS: the language is chosen with "Language: English | Русский" in the panel and a Language submenu (As the system / English / Русский) in the right-click menu, instead of a flag row that switched to the other one.
- macOS: one main volume control for the devices the sound goes through, the one that really sets the loudness (as on Android and the PC): an Android TV itself; the TV behind a box, with its keys over HDMI-CEC when the box passes them on; an AV receiver or soundbar in CEC System Audio, with its keys. A box or TV that isn't the main one stays a tap away under it ("<box> volume: 15 of 15"), that line opening by itself only while a box is below its top. With ADB the box's HDMI-CEC is read for this (the TV and the receiver, their names and makers, whether the device is a TV itself, whether the box passes its volume keys on); a box whose sound goes through a receiver keeps its own slider unless it passes its keys on. (The TV's or receiver's own network remote behind a box: see Added.) Checked only through tests / CI: no receiver, soundbar or real box was tried.
- macOS: the volume slider behaves like the system's: a click away from the handle moves one step of 5 % toward it (no more jumps to the click), the handle is dragged as before with the level shown over it, a tick on the trackpad on every 5 %, and VoiceOver reads it and moves it by 5 %. Checked only through tests / CI.
- macOS: the card of what plays on the TV shows the whole 16:9 cover (a square or upright one whole, over a blurred copy); a new cover fades in over the previous one, a cover seen once shows at once, and a failed load is tried again. The progress bar and the times under it glide between the TV's reports instead of jumping every few seconds. A long title takes two lines and ends in "…". Checked only through tests/CI.
- macOS: after the TV drops the remote (it slept, its remote service restarted) Flingport connects again by itself (1, 2, 4 … 30 s, until the TV is up, another TV is chosen or the TV no longer accepts this Mac); keys pressed meanwhile wait up to 2 s instead of erroring, and an older one is not sent late; after 5 s of "Connecting…" a "Reconnect" button shows. The footer dot, the remote's title and the error line now say the same thing. Checked only through tests and CI, not on a real TV.
- macOS: the pairing code field takes only 0–9 and A–F (O becomes 0, lower case is upper-cased); a wrong code keeps the pairing open, so the same code on the TV stays valid to fix the typo. Checked only through tests and CI.

### Fixed
- macOS: live "Type on TV" on Kodi and on a Fire TV sends the whole field each time, as both set the field to the text they get (typing "a", then "b" left only "b"); emptying the field here empties it on the TV. Checked only through tests and CI, not on a real Kodi or Fire TV.
- macOS: keys and text for Kodi, a DLNA renderer, a Fire TV, Roku, Philips and Panasonic go to the TV one after the other, in the order given: Return after typed text no longer reaches a Fire TV before the text (its keyboard is switched first). Checked only through tests and CI.
- macOS: a Kodi or DLNA renderer reporting an absurdly long time no longer closes Flingport; the time shows as unknown. Checked only through tests and CI.
- macOS: a DLNA renderer that came back on another port (many take a new one at every start) is found again by asking it directly when its saved address no longer answers. Checked only through tests and CI.
- macOS: live "Type on TV" on a Fire TV now keeps the whole text (typing "ca" no longer left only "a"), and emptying the field empties the TV's. A letter or Del that didn't reach the TV (remote and ADB both down) is sent again with the next change instead of being lost for good. Checked only through tests and CI.
- macOS: a remote key pressed while the remote reconnects no longer turns back to the previous TV after another one was chosen, and no longer waits past its 2 s for a TV that answers slowly. Checked only through tests and CI.
- macOS: a German ß or the ﬀ ligature typed or pasted into the pairing code field no longer quits the app. Checked only through tests and CI.
- macOS: the test suite no longer writes its fake TVs into the user's ~/Library/Logs/Fling.log.
- macOS: fast typing on an Android TV no longer loses a letter: each letter or Del waits (at most 0.3 s) for the TV's answer to the one before, so it carries the field number the TV expects. Live typing checked on a real Android TV box in the app.
- macOS: during an Android TV reconnect at most 3 keys wait for it, as on Android; a fourth is dropped silently instead of piling up. Checked only through tests/CI.
- macOS: "Add TV by IP…" now also names Kodi, Fire TV and DLNA renderers when nothing answers (it already finds them at an address), in English and Russian. Checked only through tests/CI.
- macOS: the pairing with an Android TV is forgotten only after the TV has refused this Mac for over a minute (as on Android); a TV waking up or restarting refuses for a few seconds, and the remote now just keeps reconnecting instead of asking to pair again. Checked only through tests/CI.
- macOS: typing on an Android TV now reaches it letter by letter; before, only the first letter arrived. After each accepted edit the TV gives its text field a new number (RemoteImeShowRequest), and the Mac kept sending the old one, which the TV drops. Checked on a real Android TV box: c, a, t, Del, r, s gives "cars".
- PC: "Select" in the panel footer opens the TV chooser again; since 0.10.7 a click only flashed the button (#22).
- macOS: when an Android TV / Google TV no longer trusts this Mac, the remote now says so and offers "Pair with TV" instead of "Couldn't reach the TV (-9825: misc. bad security)". Under TLS 1.3 the TV's certificate rejection arrives only after the connection looks ready; it now gets the same 2/4/6 s retries before the pairing mark is dropped, and no longer switches voice off. Checked on a real Android TV box with a certificate it never paired: the connection comes up, the TV then sends -9825, and the panel now asks to pair instead of saying the TV is off. Same fix sent to upstream Fling (tatianathevisionary/fling#9).
- macOS: with no TV chosen the panel no longer offers "Pair with TV" and "Turn TV On". Checked only through tests/CI.
- macOS: live "Type on TV" sent the whole field at every letter, which a TV adds to what it has ("c", "ca", "cat" would become "ccacat" now that the text arrives); only the change goes now, letter by letter, and a deleted letter is deleted on the TV. Return is the TV's Enter. Flingport's keyboard on the TV over ADB still gets the whole field (it sets it). Checked only through tests and CI, not on a real TV.
- macOS: a Samsung behind a box that reads its level over UPnP but refuses to set it (many Tizen sets answer SetVolume with fault 501 outside a DLNA session) no longer gets a slider that does nothing. The refusal is remembered for the session; with a remote token from that TV its level is set by stepping KEY_VOLUP / KEY_VOLDOWN over its own remote (− 🔇 + send KEY_VOLDOWN / KEY_MUTE / KEY_VOLUP), the box staying the chosen TV; without one the box stays the main control and the TV's level is shown under it ("<TV>: 8") with "Allow control…", which starts the Samsung's own pairing (the TV asks Allow). Any other UPnP TV or receiver that refuses SetVolume is only read. English and Russian. Samsung: GetVolume read and SetVolume 501 seen on a real Samsung; key stepping checked only through tests.

## [0.10.8] - 2026-12-05

### Added
- Android: an error now offers its fix in place, as a button in the error line: "Ask on the TV" (asks the TV for debugging access again, with a countdown), "Retry", "Reconnect", "Pair again", "Choose TV", "Wi-Fi", "Allow" (microphone). Nothing sends you to Settings → "First steps" any more; only a TV whose debugging is switched off gets "How to switch it on", which opens the setup right at that step. When debugging worked before and the TV stops allowing it, Flingport asks the TV once by itself.
- Android: "First steps" open at the first unfinished step for the current TV, not at the TV list.
- Android: under the TV's volume slider, "<box> volume: 15 of 15" opens the box's own slider; it opens by itself only while the box is below its top, and stays as you open or close it.

### Changed
- Android remote: the arrows ring sits in the middle; the volume rocker beside it is gone. One volume control at a time: a slider with mute when the level is known, else − 🔇 + keys.
- Android: the volume slider looks like the system's: a thick bar in the theme's colour with a thin handle, the value above the finger while dragging, a tick on every 5 %. A tap far from the handle moves it one step, not to the finger (no more jumps to 100). TalkBack and the D-pad can change it.
- Android: typing in "Type on TV" goes to the TV letter by letter as you type, and a deleted letter is deleted on the TV; the keyboard's action key is the TV's Enter.
- Android: app tiles in the strip are as wide as their names ("YouT…" before) and the next one fades out at the edge; the volume line names its device above the slider instead of a running marquee; the TV info (⋯) buttons no longer repeat "TV".
- Android: after the TV drops the remote (it slept, its remote service restarted) Flingport connects again by itself (1, 2, 4 … 30 s); keys pressed meanwhile wait up to 2 s instead of erroring; after 5 s of "Connecting…" a "Reconnect" button shows. The dot, the title and the error line now say the same thing.
- Android: the pairing code field takes only 0–9 and A–F (O becomes 0); a wrong code keeps the same code valid on the TV to fix the typo.
- Android: one main volume control for any set of devices, the one that really sets the loudness: an Android TV itself; the TV behind a box (over its network remote, or its keys over HDMI-CEC when the box passes them on); an AV receiver or soundbar the sound goes through (CEC System Audio; a slider when it answers as a UPnP renderer, else its keys). The phone's volume keys go to the same device; the box and the TV stay a tap away under it, the box's line opening by itself only below its top. What the box's HDMI-CEC says is read from the box (the TV's and the receiver's names and makers, whether the box passes its volume keys on: then no box slider), as on the PC. Without ADB, an Android TV's own level comes from the remote session. Not tried with a real receiver yet.

### Fixed
- Android and macOS: text typed for an Android TV / Google TV over its network remote was dropped by the TV (it ignores edits without its current text-field number); it arrives now. Checked on a real Google TV box from Android; the macOS build only through CI.
- Android: the box's volume line could not be hidden while the box was below its top.
- Android: the background Chromecast check no longer shows "Couldn't reach the TV" every few seconds while the remote works, and no longer covers an error you caused.
- Android: a TV that answered the remote slowly (waking up, restarting its remote service) no longer makes Flingport forget the pairing; it is forgotten only after the TV keeps rejecting the certificate for over a minute. Cancelling a pairing keeps the old one.

## [0.10.7] - 2026-12-04

### Added
- PC: Settings → Panel layout: presets «Крестик» (D-pad) and «Медиа» (Media). «Крестик»: the TV row with power, a bigger ring, Back, Home and volume. «Медиа»: now playing, play / pause, previous / next, seek and volume; no apps or keyboard. "Remote" picks the tabs or one page (D-pad, Media) without tabs.
- PC: Settings → Panel layout → "Keys" (Tonal, Filled, Outline, No fill) and "Shape" (Round, Rounded, Square) for the remote's keys; a pressed key shrinks a little when Windows animations are on.
- PC: Kodi as a TV of its own: JSON-RPC over HTTP (port 8080). Keys, typing, volume, play / pause, links and files in Kodi's player, YouTube through Kodi's YouTube add-on. When Kodi's web server asks for a login, Flingport asks once and keeps it.
- PC: any other DLNA MediaRenderer (Hisense, TCL, Sharp, a receiver) as a TV of its own, when nothing else answers at its address (players on a PC, phone or NAS are not listed): files and links over AVTransport, volume and mute over RenderingControl, play / pause / stop.
- PC: an Amazon Fire TV over ADB is shown as "Fire TV"; YouTube and Prime Video open under Amazon's packages. The ADB step names Fire TV's "ADB debugging" switch.
- PC: "Not needed" beside "Pair with TV" hides the pairing offer for this TV when the remote already works. Pairing stays in "Connect TV…"; a TV that forgot this PC shows the offer again.

### Changed
- PC: the card of what plays on the TV shows the whole 16:9 cover instead of a narrow strip of it; a new cover fades in over the previous one, the progress bar glides, and "Link YouTube" stands under the keys and only while the video or its time is not known. On a low screen (1366×768, 1080p at 150 %) the cover is a strip, so the title, the bar and the keys stay in view, and the mouse wheel scrolls a panel taller than the screen instead of going to the TV.
- PC: a long title on that card takes two lines and ends in "…" (it was cut at the top and bottom); a square or upright cover (an album, a poster) is shown whole; the empty card follows the theme; the times under the bar are easier to read.
- PC panel: a height change glides instead of jumping (an error line, the F1 help, the typing field, the compact view): the edge away from the taskbar travels and the rows by the taskbar stay where they are. Windows only, with a see-through panel and with Windows' "Animation effects" on; it lands on whole pixels at 100–200 % scaling. Opening a view, LIVE, a scrolled or screen-high panel still change at once.
- PC panel: every key eases its hover and press in the same way (the corner buttons, the tabs, menu rows, app tiles, chips, the power key, the small text keys, the media keys); before, most of them switched colour at once and a few faded.
- PC panel: the volume knob glides to a level that came from the TV or from a key, and follows the finger at once while dragged.
- PC panel: switching Arrows / Mouse / Numbers / Media fades the new keys in.
- PC panel: menu rows start at the same gutter as the rest of the panel.

### Fixed
- Browser extension and PC: a YouTube video sent from a tab where another audio track (a dub) is picked now plays with that track on the TV; it always started with the video's original one. The extension reads the track from the page's player and Flingport asks the TV's YouTube app for it once the video starts (Chromecast / Google TV). Not tried on a real TV yet.
- PC: the cover of what plays on the TV sometimes never appeared (an empty card with a triangle) when the network dropped the first request; it is asked for again now, and a cover seen once shows at once the next time.
- PC, English: a video's or a page's title and a channel's name are shown as they are; Russian words in them were replaced by the interface's own phrases.
- PC: with no TV chosen the panel no longer offers "Pair with TV" and "Turn TV on".
- PC (Linux): the panel no longer takes keys typed in other programs. It stayed open over other windows and what was typed elsewhere went to the TV; it now gets keys only while it is the active window and hides once another program is active.
- PC: LG, Roku, Philips, Panasonic over the network, checked against protocol emulators (still no real set): LG registers with the signed app manifest real clients send; a Roku TV on Wi-Fi and a Philips with both adapters are woken by the MAC of the adapter in use; Play on 2011–2015 Philips (JointSpace API 1) is PlayPause, the key those sets know.
- PC panel, Russian: the "keyboard drives the TV" strip wrapped onto a second line; it is shorter and always one line (cut with "…" if a font is wider).
- Screenshots (docs/screenshots/shoot.py): the windows were filled with the system's window colour, not the theme's; the script no longer looks for TVs on the real network.

## [0.10.6] - 2026-12-02

### Fixed
- macOS: the app said it was version 0.3.2 (in its log, to the browser extension and in its requests) whatever the release; it carries the release's version now.

### Changed
- PC, a box plugged into a TV: volume over HDMI-CEC is a choice in Settings → Remote ("HDMI-CEC"), not something Flingport turns on by itself. Before, a box whose TV had no network volume got its HDMI-CEC volume forwarding switched on after half a minute, and its own slider disappeared.
- PC: what the box's HDMI-CEC says is read, not guessed: the TV's maker (any maker), an AV receiver or soundbar on the bus and whether the sound goes through it, and whether the box already passes its volume keys on. A box that forwards them shows the − / + keys and no slider; the guess from "the level didn't move" is gone.
- PC: "HDMI-CEC" is offered behind any TV but a lone Samsung (it ignores CEC volume), and always when a receiver or soundbar is on the bus; Settings names the receiver.

## [0.10.5] - 2026-12-02

### Fixed
- PC, volume: the panel's slider over ADB did nothing on Android 14 without Fling Agent — the TV accepts the "set volume" command and ignores it (seen on Google TV 14). The level is now read back and what is missing is walked with the volume keys. The slider shows the TV's own level, not the Cast app's, so it no longer jumps back after a refresh.
- PC, volume: the TV-volume slider (a paired Android TV) stayed for good on a level the TV did not reach (its own limit, a dropped session); it returns to the TV's level when the walk ends. Choosing another TV no longer shows the last TV's level.
- macOS: the volume slider no longer jumps back after a drag: a level just asked for is not replaced by an older answer of the TV (Cast, LG).
- macOS: Philips and Panasonic end on the level the slider stopped at (levels sent during a drag could arrive out of order and leave the TV on an older one).
- macOS: another TV chosen starts without the last TV's volume slider, and a volume change still on its way is not sent to it.
- macOS: no volume slider that does nothing for a Samsung that is not connected yet (its volume is the remote's keys).
- PC, Android TV and Google TV: "Turn off the TV", "Turn on the TV" and the sleep timer decide by what the TV says once the remote session is up. Before, with the session just reconnecting they sent SLEEP / WAKEUP, which Google TV ignores over the remote (seen on a Google TV 14 emulator): the timer fired and the TV stayed on.
- PC: an app tile the TV refuses to open over the remote (Google TV refuses "market://launch" links) now says so on the panel and points to ADB; it did nothing, silently.
- macOS: the sleep timer, a scene's "Turn off the TV" and "Turn off the TV" in the "⋯" menu no longer turn on a Samsung that already sleeps (its power key toggles; the TV is asked first).
- macOS: play / pause on a Samsung and a Panasonic sends pause and play in turn (it always sent "play").
- macOS: an LG TV added by IP does not ask "Allow?" again once its id is known or its address changes (the key is kept under its id and its address).
- macOS: "Turn on the TV" reaches a Roku that went off after its last answer.
- macOS: the search for Samsung, LG, Roku, Philips and Panasonic TVs goes out of every network the Mac is on, not only the one the system prefers.

## [0.10.4] - 2026-12-01

### Changed
- PC: fewer words and no doubled controls. The panel says once that the browser extension is missing (it said it twice); Connect TV opens without its introduction, and its ADB card keeps one "Install ADB" button instead of a button and a link; the tray menu has no "About Flingport…" (it is a page of Settings); the Catalog's introduction, the TV chooser's footnote and the "Stay connected while the TV sleeps" note are one sentence each.

### Fixed
- PC: the sleep timer, a scene's "Turn off the TV" / "Turn on the TV" and the "⋯" menu now work on a Samsung, LG, Roku, Philips and Panasonic TV (they answered "no connection to the remote or ADB" and the TV stayed on). A Samsung that already sleeps is not turned on by the timer.
- PC: "Turn on" for a Samsung no longer takes the remote back to that TV when another TV was chosen meanwhile.
- PC: play / pause on a Samsung and a Panasonic sends pause and play in turn (it always sent "play").
- PC: Roku, Philips, Panasonic: presses made while the TV did not answer are dropped after 6 s instead of all arriving when it is back.
- PC: an LG TV is known by its MAC as well as its address, so it does not ask "Allow?" again after its address changes; an LG with Chromecast built in is one line in the TV list, not two.
- PC: a Samsung app tile pressed after the connection dropped connects again (as a key does).
- PC: the search for Samsung, LG, Roku, Philips and Panasonic TVs goes out of every network the computer is on, not only the one the system prefers (a VPN or a virtual adapter could hide every TV).
- Linux: a gateway port that was switched off closes at once (it accepted one more connection) and can be opened again right away.

## [0.10.3] - 2026-12-01

### Fixed
- A Samsung TV's own apps: a renamed tile no longer hides another app in "+" (PC), and its own app is not offered again (macOS); another TV starts without the last one's list (PC); such a tile can be a custom button (Android).
- Android: a Samsung link that failed while sending was not opened again (the ping, the held keys and the app-list request closed it without saying so).

## [0.10.2] - 2026-12-01

### Changed
- PC, macOS: a Samsung TV's line under its name says "Samsung", without "network remote"; on the PC the words are gone everywhere (the Connect TV cards, Settings, Help): it is "the remote".

### Added
- PC, Android, macOS: a Samsung TV's own apps. The "+" tile lists the apps the TV says it has; a tile opens that very app by the id the TV gave.

### Fixed
- Android: the first-steps tour crashed the app when it was closed while it moved to the next step.

## [0.10.1] - 2026-12-01

### Added
- **Mac scenes for work.** New steps: cast the browser tab, the copied link or a given link, type text on the TV, take a TV screenshot (saved, not opened), open LIVE; a key can be pressed several times, and scenes can press arrows, stop, next / previous, volume, captions and info. Ready-made scenes in the Scenes menu open in the editor, nothing runs or is saved until asked. A link longer than 2000 characters is refused.

### Changed
- macOS: the remote's arrows are one ring around OK (a click anywhere in a quarter of the ring is that arrow); Back and Home are wide named keys under it; the power key is red and apart from its neighbours. An arrow held with the mouse repeats until released; VoiceOver names the arrows.

- PC scenes: the screenshot step only saves the picture (it used to open it, in front of everything); a link longer than 2000 characters is refused instead of cut.

### Fixed
- macOS: a TV that answers only on its ADB port (wireless debugging) was shown offline; text typed while the remote session is down goes over ADB instead of an error (not after a timeout: the TV may have got it).
- macOS: the TV volume slider of a box on HDMI‑CEC fixed volume (its level stays at the top, its keys move the TV) jumped back after every drag; such a box gets the volume keys. A new slider value waits for the walk in flight, and a key that doesn't go out ends the walk.
- macOS: opening an app waited 8 s when Android 14 had frozen Fling Agent in the background; a 1 s check first, then the remote opens it at once.
- macOS: one saved ADB port of the wrong type (written by hand as text) made Flingport forget every TV's ADB port.
- macOS: one saved scene with a step this version doesn't know hid every scene; the others load now, and that one stays in storage for a newer version.

## [0.10.0] - 2026-12-01

### Added
- **The remote's keys, on the phone and the computer.** The arrows are one ring around OK; Back and Home are wide named keys under it (they stood in the arrows' row); the power key is red and apart from its neighbours. Android: the volume is a rocker beside the ring with mute under it (a row of keys again when its block is moved, or in Touchpad / Mouse mode), and more app tiles than a row holds scroll sideways (a long press opens the grid to arrange them).
- **PC scenes for work.** New steps: cast the browser tab, the copied link or a given link, type text on the TV, take a TV screenshot, open LIVE; a key can be pressed several times, and scenes can press arrows, stop, next / previous, volume, captions and info. Ready-made scenes in the Scenes menu (they open in the editor, nothing runs until asked): browser tab to the TV, copied link to the TV, TV screenshot, app check, TV screen on the computer, end of work.
- Android: "Add by address" takes a device where only network debugging answers.
- Logs: what the TV search found, the remote link's real error, and why the app last stopped (a freeze with the main thread's stack, a low-memory kill).
- Tests that drive Flingport against a TV and check the result on the TV itself: `desktop/tests/e2e_virtual_tv.py` (an Android TV emulator or a real TV: keys, apps, volume, screenshot, scenes, power, Cast), `e2e_samsung.py`, `e2e_live.py`.
- Windows: the "Cast tab" shortcut (Win+Shift+C) can be changed in Settings → Casting: click it and press the new keys; Default brings Win+Shift+C back. If another app owns the chosen keys, the page says which one works.
- README GIFs: controls.gif names the TV behind a box (HDMI‑CEC, two volume sliders); extension.gif says where to change the shortcut.

### Fixed
- **Android: the TV chooser froze and the app died behind a VPN.** A VPN in TUN mode also counts as Wi‑Fi, so the search swept the proxy's 198.18.x range, where every address answers: hundreds of "ADB devices" and a redraw for each. VPN networks and non-home addresses are skipped, an address that answers on a closed port is not a device, the list is capped and redrawn at most four times a second.
- Android: a TV was lost when mDNS gave its IPv6 address first (Android 14+); TVs of another Wi‑Fi stayed in the list; the search could stall or spin.
- **"The TV is off or asleep" while it was being driven.** Android: the online check now tries ADB too, and a remote link that fails while ADB works is logged, not shown every few seconds. PC: the same guard compared with words the message no longer uses.
- **Volume sliders.** Android: moves of the slider started overlapping bursts of keys; one walk now, reading the TV's level before every few keys. PC: the same for the box's slider. A box on HDMI‑CEC fixed volume (its level stays at the top, its keys move the TV) has no slider.
- Android: the box's CEC TV was asked for again every 3 s while there was no answer; once in 10 minutes now.
- PC: opening an app waited 8 s when Android 14 had frozen Fling Agent in the background; a 1 s check first, then ADB opens it at once.
- PC: Connect TV is a window of its own (in the panel's place its lower cards were cut off).
- Android: pairing ADB by code crashed on Android 8–12 (it needs Android 12, and says so now); Back in the app list cleared nothing on Android 16.
- Windows: the Cast-tab shortcut page says when no key could be taken, and the labels follow the key Windows gave after Esc.

## [0.9.0] - 2026-11-30

### Added
- **macOS: features from the PC version.** Add TV by IP… and Forget a TV in the TV chooser; the sleep timer and "Turn off the TV" turn LG / Roku / Philips / Panasonic off without toggling. The TV helper (asked once): Fling Agent and the icon reader over ADB give the tiles the TV's own app names and icons, "Add an app from the TV", and Dimming (Off, 20–80 %) in ⋯. Optimise TV… in the ADB block (pm disable-user only, Safe / Caution / Expert, Restore all). Settings → Panel layout (presets, block order, hidden blocks, tiles per row, key size) and the pinned remote window. Built and unit-tested in CI; not yet tried on a real Mac.

## [0.8.10] - 2026-11-30

### Changed
- **README**: an animated cover (the Windows panel, the browser extension, KDE Plasma and Android going through the 11 themes) and below it the remote's modes on the PC and on the phone, each with the task it is for. Shots are made from the real apps on demo data: `docs/screenshots/make_hero_gif.py`.
- **Desktop**: the speaker by the volume sliders is a thin line icon like the others (it was a filled grey blot); the TV's and the box's sliders end at the same point.
- **Android**: sliders don't take the touch until the finger moves sideways, so the page scrolls over them. Version, updates and authorship are in Settings → About the project only.
- **TV keyboard** (versionCode 4) is signed with the release key.
- The name Flingport in three places the rename missed: a Tailscale hint in English, Linux notifications, the Linux uninstaller. English tooltip for the accent "From the theme".

### Removed
- Desktop: three functions nothing called (Samsung transport, Tailscale `set_net`, tools `scan_all`).

## [0.8.9] - 2026-11-30

### Added
- **Dimming** (desktop): More (⋯) → Dimming darkens the picture with a black layer, 20–80 % or off; `fling dim N` from the command line. Needs ADB and Fling Agent 0.10.0 on the TV. The TV's backlight stays as it is (a box behind HDMI can't reach it).
- **macOS: LG webOS, Roku, Philips and Panasonic TVs** over their own network remotes, ported from the Windows/Linux version: search, keys, typing, the TV's apps (LG, Roku), casting files and links, volume, power and Wake-on-LAN. Built and unit-tested in CI; not yet tried on a real Mac with these TVs.

### Changed
- **Fling Agent 0.10.0** (TV helper app): target SDK 35, so Google Play Protect no longer blocks it as "built for an older version of Android"; the lasting service is declared `specialUse`, receivers are not exported; the dimming layer is kept across reboots. The PC app installs the update on the TV over ADB.
- **New name: Flingport** (was Fling): one word that a search finds, instead of a name shared with dozens of apps. App names on Windows, Linux, macOS, Android and the browser extension, windows, tray, notifications, installer, Start menu shortcut, help and README. Credits to the original Fling stay as they are.
- What stays the same, so nothing breaks for people who have it installed: the Android package (app.fling), settings folders and fling.json, the `fling` command, file names in releases (Fling-Setup-….exe, Fling.apk), the name TVs know this remote by ("Fling (Windows)" and so on: no new "Allow?" on the TV), the repository address.
- Windows: the old "Fling" shortcuts in Start, on the desktop and in Send to are removed by the setup and made again as "Flingport".

## [0.8.8] - 2026-11-30

### Changed (desktop)
- Authorship wording everywhere (app footers on PC and Android, About, extension, installer, README, CREDITS, NOTICE, file headers): "port, made with the authors' permission" instead of "unofficial port" — the authors licensed Fling under BSL-1.0 and accept changes from this port.
- Windows: Fling's own windows (Settings, Help, Connect TV, Tools, ADB console, Optimise TV) open next to the panel instead of closing it; the panel hides on a click into another program.
- The paperclip (Pin the remote) moved next to ⋯ and power in "On the TV"; in the pinned remote Esc unpins, Esc again closes the panel.
- **Fling's windows open in place of the panel** (TV chooser, Connect TV, How to use, ADB console, Optimise TV): the panel grows to the window's size with its right and bottom edges in place, the window slides in; ← or Esc brings the remote back. Settings and Catalog stay separate windows; the Catalog tab comes first, then Tools.
- The menu under the TV's name in the footer lists only the other TVs; "Find TV…" and "Add TV by IP…" are gone from it (the "Select" button next to it opens the chooser with both). With no other TV, the click opens the chooser.
- Hiding "Now playing and casting" in Settings → Panel layout now hides the playing card too (YouTube and casts); the remote keeps working.

### Fixed (desktop)
- Catalog and Tools: after an install finished or was cancelled the card stayed on its last step ("Checking that the app is on the TV…") until the window was reopened.

## [0.8.7] - 2026-11-30

### Removed (desktop)
- The Mic key in the panel: TV voice search opened and closed at once (Android TV boxes take voice only from their own remote).

## [0.8.6] - 2026-11-30

### Changed (Android)
- YouTube card: the CC, "On the phone" and "Track" keys are removed: YouTube on the TV ignored them or handled them unreliably.

### Fixed (Android)
- **Each phone pairs under its own name** ("Fling (<the phone's name>)"): the TV keeps one pairing per
  name, so two phones paired as "Fling (Android)" unpaired each other.
- No "The phone isn't connected to Wi‑Fi" / "different Wi‑Fi networks" when the TV answers: the real
  error is shown.
- The animation of the TV's menus (First steps, the empty TV list) no longer shows the name and the
  network address of the box it was recorded on.
- **Pin puts the remote at the top of the screen and keeps it there.** Tapping the pin eases the page
  so the remote's top is at the top of the screen; the page gives a quarter of the finger's travel and returns as soon
  as the finger lifts, with no coasting; the same after Fling is closed and opened. A remote
  taller than the screen scrolls inside itself. The pin key shrinks and springs back as its icon
  changes. Before, a pinned remote lost its place after a cold start and the page scrolled freely.

### Changed (Android)
- **Optimise TV: a liability line.** In red under the warning and in the "Disable…?" window: the
  changes are at the person's own risk, Fling and its authors accept no liability. The same text as
  on the computer.

### Added (desktop)
- **Pinned remote**: the paperclip in the panel's header turns the panel into a small window with only the
  d-pad, Back / Home, volume, power and the app tiles. Moved by its header, resized by its edges (the keys
  scale), optional «Always on top». Position, size and on-top are kept in fling.json and restored on start.
  The paperclip in that window puts it back into the panel; the tray click brings it to the front.

### Changed (desktop)
- **Panel buttons, one place each.** Default block order: On the TV, Arrows and modes, Volume, Apps,
  Keyboard and mic, Tab and casting. The missing browser extension is one line with Install. Screenshot
  lives only in the ADB keys. Power and ⋯ are 32 px,
  power has a tooltip before pairing. Keyboard and Mic are labelled keys like the volume ones. Theme and
  Language tooltips; the catalog button in the footer has its own icon.
- **The green Android in the footer opens ADB keys right in the panel**: a grid of icon keys (screenshot,
  TV screen, TV settings, apps, developer options, close app, APK, console, optimise, disconnect,
  reboot) instead of a text menu. A second click folds it.
- Smoother motion: keys fade on hover and release, the panel fades in, the ADB keys fade in; no motion when Windows animations are off.
- Motion, the same 160 ms everywhere: the cast card, warnings, the PIN and YouTube rows fade in; the highlight slides between the mode tabs and in theme / language switches; switches slide their knob; app tiles fade on hover and release; the LIVE morph takes 200 ms instead of 300.
- The menu under the TV's name in the panel's footer no longer repeats that TV (with two ticks): it lists
  only the other TVs, then Find TV… and Add TV by IP…
- Desktop texts: shorter messages without filler in both languages (guide, welcome tour, Connect TV,
  Optimise TV), button names in quotes, broken English fixed; "How to use…", "About Fling…" and
  "Report for the developer…" end with an ellipsis everywhere.

### Added (desktop)
- **Fling Agent 0.9.0 (versionCode 6): a control link.** Socket `fling-agent` over `adb forward`, one JSON
  object per line, protocol 1 with a hello listing the agent's features: ping, now (app in front, screen,
  volume, media sessions), launch (package or link), volume (read, set, step, mute), health, and pushed
  events (app in front, media, volume, screen, apps installed / removed). Fling opens apps, reads now-playing
  and sets the volume through it, and reads now-playing when the TV says something changed instead of every
  4–6 s. Older agents keep working over the ADB shell.
- The agent's heat notification: "Let it cool down." / «Дайте ему остыть.»
- **Faster start and a lighter tray** (median of 3 runs, offscreen, two Android emulators running on the
  same PC; empty settings / one paired TV):
  - start to tray: 323 / 347 ms → 263 / 266 ms; `import fling_app` 167 / 162 ms → 132 / 134 ms;
    the panel built in 85 / 113 ms → 70 / 70 ms;
  - panel refresh with a TV: 13.0 ms → 0.5 ms; opening the panel with a TV: 31.5 / 17.3 ms → 14.2 / 3.7 ms
    (first / later);
  - idle with a TV: 5.7 → about 1 ms CPU per second; the tray timer wakes every 10 s instead of 2 s
    while the panel is closed and nothing plays.
  How: the adb / scrcpy path search (every PATH folder) is kept for 10 s and redone when the Tools
  window changes a tool; the download clients load the system certificates on first use, not at import;
  tar / zip / XML and the Optimise TV window load when needed; the panel's app-wide key filter is on only
  while the panel is shown; English texts are translated once per string.

### Fixed (desktop)
- A fling.json that holds valid JSON but not an object (`[]`, `null`) no longer stops Fling from starting.
- Two catalog install errors were shown in Russian in the English UI.
- An unreadable fling.json is kept as `fling.json.bad-<time>` (and logged) before the next save
  replaces it, so the TV pairing tokens in it can be recovered. A fling.json with a UTF‑8 BOM is read.
- Appearance: Cancel after picking a custom colour no longer saves that colour with the next Apply.
- Appearance: the custom colour field opens without a pause.
- Panel layout: the preview shrinks with a narrow Settings window instead of being cut off on the
  right, and a tall panel is shown whole.
- Optimise TV: no empty gap above the warning before the TV is read.
- LIVE follows the chosen TV: switching TVs restarted nothing, and the picture, mouse and keys
  stayed on the previous TV while the header named the new one.
- A fling.json whose `device` / `devices` are not TV entries no longer stops Fling from starting.
- A panel taller than the screen scrolls to the ADB keys opened from the footer Android; they
  opened below the visible part and pushed the footer out of view.
- An arrow or volume key held while the panel or LIVE hides no longer keeps repeating on the TV.

### Added (browser extension)
- **"Cast to the TV?" on YouTube.** On a YouTube video page a small card asks whether to cast the video
  and shows the device it goes to (with several TVs, a list to pick from); Cast switches to that TV and
  casts from the current moment. Once per video, never in private windows, gone after 20 s; "Don't ask
  again" turns it off. It needs access to youtube.com, which is optional: the popup's "Offer to cast
  YouTube videos — Turn on" (or the options page) asks the browser once, so updating the extension asks
  for nothing new.

## [0.8.5] - 2026-11-30

### Added (desktop)
- A **Catalog & tools** button in the panel's footer, next to the Android mark: opens the Catalog of TV
  apps (the Tools tab is next to it). Before, it was only in the icon menu.
- **ezMod in the Catalog** (a store of apps and mods for Android TV), from ezmod.ru's own link. The site
  publishes no checksum or version, so this source is checked by the developer's pinned signing key only
  (a file signed by anyone else is refused) — the card says so and shows the file's date on the site.
  Installed over the copy on a Mi TV Stick (same key, data kept).
- **Ten more TV apps in the Catalog**, all free: SmartTube, NewPipe, TV Bro, Just Player, mpv, Nova
  Video Player, Wholphin (GitHub releases, GitHub's checksum + the developer's pinned key) and RetroArch,
  Aurora Store, Fossify Gallery (F-Droid's signed index).
- Catalog cards show real icons: ezMod's ships with Fling (with a ♥ — its developer helps the project),
  other apps show the TV's own icon once they are on it.
- **Mouse mode in the remote** (Arrows · **Mouse** · Numbers · Media): a click on the pad hands
  the computer's mouse to the TV — a real mouse is plugged into the TV over the fast-keys scrcpy session
  (UHID, as the Android app), Android TV shows its pointer; left clicks, right is Back, the wheel scrolls.
  Alt or Esc (or closing the panel) gives the mouse back and unplugs the TV's mouse. Right-click the pad
  for the pointer speed (0.5×–2×). Needs ADB. Checked on a Mi TV Stick.
- **AMOLED** switch in Settings → Appearance: dark themes on a pure black background.
- **Custom accent colour**: the rainbow dot after the preset colours opens a hue/saturation field and a
  hex field; the colour is kept readable on dark and light themes.

### Changed (desktop)
- **The remote's Touchpad tab is gone** (dragging the computer's mouse to make arrows was awkward): Arrows,
  the keyboard's arrows, the wheel over the panel and the new Mouse tab do it better. Its speed setting
  in Settings → Remote went with it.
- **What plays takes one row:** ⏮ ⏪ ⏯ ⏩ ⏭ ■ and "cast this tab" as round keys like the remote's,
  instead of five text rows and two more under them (the words are in the tooltips). Previous / next
  show only for a YouTube queue.

### Changed (desktop)
- **Panel layout moved to Settings → Panel layout.** Presets, blocks (show / hide, up / down), tiles per row
  and key size are saved and shown on the panel at once, with a live preview of the panel. «Шаг назад» undoes
  the last change, «Вернуть как было» restores the layout the window opened with, «По умолчанию» the default.
  The pencil is gone from the panel. Tile order stays in the tile's right-click menu.
- All windows share one look: margins, heading size, button height and radius, fields, cards, menus,
  tooltips and scroll bars. Filled buttons take the accent's tonal pair, so text stays readable on
  light accents. The Help window background now matches the theme. ADB console has a heading.
- Settings → Appearance: Apply / Cancel stay at the bottom of the window and show only when something changed.

### Fixed (desktop)
- **The browser bridge never gets in another program's way.** Fling takes its port exclusively and skips a
  port another program already answers on, moving to the next free one (47613–47622; a `bridge_port` set by
  hand is used alone). The browser extension now sends a tab's address only after the program on the port
  says it is Fling (`/v1/ping` → `"app": "fling"`) and finds Fling on that range by itself — before, a tab's
  address could go to whatever listened on 47613. Checked with a web server holding 47613.
- The remote's tab (Arrows / Touchpad…) and Remote access (off / gateway / direct) shared one setting:
  switching the tab overwrote Remote access. The tab now lives in its own setting.
- **The panel no longer jumps when it opens from the tray.** It is laid out before it shows, the
  "keyboard drives the TV" line is there from the first frame, and the TV / box volume sliders keep
  their last level for 10 minutes instead of vanishing for a moment while a fresh one is read.
- A panel taller than the screen (a laptop at 150 %, every block shown) scrolls inside instead of
  being pushed up and cut off at the bottom by Windows. With a paired remote the wheel still moves
  the TV's menus; the scrollbar scrolls the panel.

### Removed (desktop)
- "Mouse on the TV, no video" — the separate scrcpy window in the ADB menu: the remote's Mouse tab does it
  without a window. `fling mouse` now opens the panel on that tab.
- Unused code on the computer: helpers nothing called (catalog "open on TV", Miracast support probe,
  queue state), write-only fields, translations of removed buttons and an unused import.

### Added (Android)
- **Analog remote** as an option (*Settings → Analog remote*, off by default): a stick in place of
  the arrow keys. A press near the edge is that arrow at once and repeats while held; a drag leans
  the stick, further for faster repeats (420 ms down to 100 ms at speed 1×); in the middle circle a
  tap is OK, a long press is Back. Back and Home stay as keys under it.
- **Held keys repeat.** A paired Android TV gets the key down and up, so it repeats the key itself
  as with its own remote (a held OK is a long press); other TVs get presses every 110 ms after
  0.4 s. The volume keys repeat too. Before, a held key repeated only over the ADB channel.
- **Vibration** on the remote's keys; *Settings → Vibration* now switches it for the remote and the
  gamepad together.
- **Fling Agent from the phone**: "⋯" → *Install Fling Agent* (or *Update*) puts the agent on the TV
  over ADB, grants what it needs and starts it. Before, only Fling on the computer could.

### Changed (Android)
- **The microphone key types by voice.** Hold it and speak (or tap, speak, pause): the phone's own
  speech recognition turns the speech into text, the words appear in the field as they are
  recognised, and the text goes to the TV when the key is released. It works with every TV that
  takes text, Samsung and LG included. The key used to open the TV's voice search over the remote
  protocol; a Mi TV Stick opens it only for its own remote, so nothing happened.
- **Arranging the remote: drag a block by its dots.** While a block is held, all blocks fold to
  their title bars, so the whole order fits on the screen; the others move aside under the finger.
  The arrows stay.
- **Pin keeps the remote in place instead of freezing the page.** Pinned, the remote stays at the
  spot on the screen where it was left: when cards above it appear or go and when Fling is opened
  again. The page still scrolls; where the person scrolls the remote to becomes its new place.
- **"Switch" (another TV) is at the top**, on the line with the TV's name and dot; the card at the
  bottom is gone.
- Network messages reworded: "The phone and the TV are on different Wi‑Fi networks.", "The phone
  isn't connected to Wi‑Fi."
- **No TVs found: what to check.** The TV list, when the search ends empty, lists four steps (same
  Wi‑Fi and no guest network, VPN off, where debugging is switched on in the TV's menus with the
  animated picture, search again or enter the address).
- **The helper question isn't repeated**: before asking, Fling looks on the TV for its helper file
  or Fling Agent; a TV that has one is treated as allowed.
- Settings: the AMOLED switch is greyed out in the light theme, with "Dark theme only."
- **Own keys: no "+" on the remote.** The "+" key and its hint show only while arranging the remote
  (the pencil); there a tap on an own key opens its menu. With no own keys the block isn't shown.
- **First tips** point at the newer parts one by one: app tiles, Buttons / Touchpad / Mouse, volume,
  typing and the microphone, own keys, arranging the remote.
- **scrcpy-server is inside the APK** (0.7 MB, the official 5.0.1 file, checked against its pinned
  SHA-256): LIVE, the mouse, the gamepad and fast keys start without a download from GitHub. The
  download stays as the fallback. The APK is 1.4 MB instead of 0.7 MB.
- **Calmer by default**: the stick, touchpad and mouse speed starts at 0.8× instead of 1× (a speed
  already chosen in Settings is kept); the same slider now sets the stick's repeat rate.

### Fixed (Android)
- The volume scale sits right under the volume keys in every preset (it was below the own keys); a
  remote arranged by hand keeps its order.
- **Samsung had no volume scale.** A Samsung TV chosen directly now shows its own level 0–100 (read
  over UPnP every 3 s) and the scale sets it at once.
- Samsung: the play / pause / stop keys under *Turn the TV on over the network* were flattened ovals.
- The token window of the updater no longer says the Fling repository is private: it says GitHub
  didn't give the update without a token, which happens with a private copy of the repository.
- English texts that said more or less than the Russian ones (update download, own keys, mouse
  hints, the helper question); "Enable" / "Turn on" and "Source" / "Input" no longer depend on
  which duplicate entry was read last.

### Removed (Android)
- Unused code: seven members nothing called (now-playing shortcut, Cast mute, a media-server check,
  the LIVE rotate key's handler, an old TV menu label, gamepad colours, a Samsung helper) and seven
  unused imports.
- The TV voice session of the remote protocol (it worked on no tested TV).
- Five strings nothing showed any more and 22 duplicate entries in the translation table.

### Docs
- README: the Android column of the feature table matches the app (LG webOS, YouTube TV code,
  the TV's volume behind a box for every maker, Optimise TV, APK install, the TV's apps, gamepad,
  infrared remote); the Android build is Gradle with AndroidX and Material, platform android-37.
- docs/development.md: the Android version lives in `build.gradle.kts`, the release APK is built
  by `windows\android-key.ps1 -Build`.

## [0.8.4] - 2026-11-29

### Changed (Android)
- **The update notification shows what's new.** Expanded, it lists the release's changes; a tap opens
  "Fling X" with the list and Update / Later / Skip at once (it used to just open Fling). The list comes
  from the release notes, in Russian when the notes have a Russian part.

### Changed
- Update and other notifications on the computer and Android are short and plain.

## [0.8.3] - 2026-11-29

### Fixed
- **LIVE: the quality menu closed a moment after opening.** LIVE hands the keyboard to the TV's video
  whenever its window is activated, which closed the menu just opened; it now waits while a menu is open
  and gives the keyboard back to the TV when the menu closes.

### Changed
- LIVE: the line under the keys says plainly what each mouse mode does ("A click taps the TV at that
  point…", "The mouse and keyboard don't control the TV."), and it is translated in English too.
- **UI texts on the computer and in the Android app say plainly what happens**: about 50 messages and
  hints lost asides, "by itself", "just" and reassurance ("menus feel faster", "Fling won't ask again by
  itself"), and the ADB-port hint names the fields and buttons in order.

## [0.8.2] - 2026-11-29

### Changed
- **LIVE quality is named by what it is**: "Auto: 1280 px · 60 fps · 6 Mbit/s", "1920 px · 30 fps · 8 Mbit/s",
  "960 px · 60 fps · 4 Mbit/s", "960 px · 30 fps · 2 Mbit/s" instead of Sharp / Fast / Saver; the line at the top and
  every message use the same numbers. LIVE texts say "video" / "TV screen" instead of "picture".

### Removed
- The "TV only / Extend / Duplicate" buttons under *Mirror screen* (Windows): that's Windows' own Win+P,
  Fling doesn't repeat it. A saved choice is no longer applied after mirroring.

## [0.8.1] - 2026-11-29

> Checked with the real TV box (Mi TV Stick behind a Samsung): the agent, standby, CEC, the
> volume and LIVE on the computer. The Android app was checked on an Android 15 emulator connected
> to that box, not yet on a phone.

### Added

- **Fling Agent on the TV** (`app.fling.tv`, signed with Fling's release key). Fling installs it over
  ADB once "Helper on the TV" is allowed (a Play Protect window on the TV may ask to confirm). It
  starts with the TV, puts back the standby settings that keep the TV reachable when an update
  resets them, and watches storage, memory, heat, Wi‑Fi and ADB: a notification on the TV when a
  person has to act, and Fling on the computer says it too. Java only — one APK for every
  processor (ARM 32 / 64, x86) — and Android 5.0 on. TVs that can't take the app get the same
  check over ADB, read-only.
- **The TV stays reachable while it sleeps** (*Settings → Remote → Stay connected while the TV
  sleeps*, on by default): Low Power Standby and Xiaomi's deep sleep are switched off over ADB.
  Checked on a Mi TV Stick (Android 14): ADB answered 24 times out of 24 over 12 minutes of standby.
  *Turn on* sends Wake-on-LAN to the box and to the TV it is plugged into when the box doesn't answer.
- **HDMI-CEC profile for boxes**, taken from a box where it works well: CEC on, the box wakes → the TV turns on (one touch play), the box sleeps → the TV goes off, routing on, the TV doesn't change the box's language, and no CEC volume to a Samsung (it ignores it). Fling puts it back over ADB when it differs; Android TV sets are left alone. With the TV reachable asleep, *Turn on* from the computer turns the TV on through the box.
- **Samsung behind a box: a big volume move in seconds.** When the TV refuses to set the level directly (it does on an HDMI input), Fling holds the volume key like the TV's own remote (~18 steps/s) for most of the way, then finishes with exact presses: 54 → 14 → 54 took 4.5 s each way instead of ~13 s key by key.
- **LIVE: the TV cursor no longer drifts.** In the TV-cursor mode Fling Agent draws the cursor on the TV exactly where the mouse points (checked to a pixel at four spots) and clicks go to the same place; Android's pointer acceleration and the smaller picture made the old cursor drift.
- **The computer stays awake while the gateway serves** (on mains power; a step in Remote access).
- **LIVE on the computer shows the real response time**, measured with Fling Agent (its cursor in
  a corner of the TV and the time until it shows in the LIVE window): "response ≈85 ms · ping 1 ms".
  Before, only the ping was shown ("1 ms"), while the video was ~85 ms behind. Without the agent
  the line says "ping". On the TV's own settings screens Android hides the agent's cursor, so the
  measurement waits and tries again.
- **LIVE diagnostics** (the quality menu, with Fling Agent on the TV): five readings, then one line —
  "Response 89 ms (79–95) · ping 1 ms · 60 fps · H.265 (hardware). All good." — with a tip when
  the network or the quality setting is what slows it. Also `fling live-diagnose`.

### Changed
- **"How to use" rewritten** on the computer and in the Android app: by task (connect, cast, remote,
  LIVE, Fling Agent, a box in a TV, away from home), with what each step gives and the real button
  names; the commands list has `tv-on`, `gateway` and `live-diagnose`.

- **Catalog on old and 32-bit TVs**: the build for the TV's own processor comes before the
  universal APK (many boxes run 32-bit Android on a 64-bit chip), F-Droid versions are picked for
  the TV's Android version, and a build the TV refuses is retried with the next one.
- **One User-Agent everywhere**: `FlingPort/<version> (<system>; desktop|app; +https://github.com/orfixe/fling-port)`
  on Windows, Linux, Android and macOS; no more pretending to be a browser.
- The TV helper (names and icons of the TV's apps) now runs on Android 5.0 and later.
- Settings → Remote on the computer shows how Fling Agent is ("Fling Agent ✓", "low storage (348 MB)").

### Added (Android)

- **Own remote keys** ("Свои кнопки", a block of the arranged remote): "+" opens a catalogue by
  group (navigation, playback, volume, channels and digits, colour keys, power), an app from the
  TV, own text or a volume level; tap runs it, a long press renames, moves or removes it.
- **Arranging the remote** (the pencil): presets Classic / Compact / Large keys, block order and
  visibility, tiles per row, key size.
- **LIVE mouse settings**: hold the mouse key for speed and acceleration.
- LIVE: the corner number is labelled "ping" — it is the network round trip, not the video's latency.
- "О телевизоре" shows Fling Agent's state.

### Changed (Android)

- **The LIVE mouse follows the finger.** It was sluggish: the finger's speed was used in place
  of the speed setting, and on a 4K box the pointer moves in physical pixels (now read from the
  TV once). Measured on the box: a slow swipe over a quarter of the picture moved the pointer
  320 px before, ~920 px now; a quick swipe goes further.
- LIVE keys no longer run into one strip; the page no longer scrolls under the status bar; the
  header and the remote card line up (16 dp).
- Messages at the bottom stand out: errors solid red with a "!" badge; one error at most once in
  15 s; socket words ("connection closed") said in plain language.
- App icons on the tiles: when the helper question was skipped in the first steps, the icons never
  came; the tiles now ask ("Show the apps' icons?").
- LIVE on the H.265 hardware encoder where H.264 is software; the TV behind a box for every maker.

## [0.8.0] - 2026-11-29

> **Not tested on real devices.** The gateway, the remote access modes and the tray menu were
> checked with unit tests and on the network with a stand-in for the TV, but not yet with a real
> TV and a phone away from home. Please report what doesn't work.

### Added (Windows, Linux)

- **This computer as a gateway to the TV over Tailscale.** Tailscale on the TV is no longer
  needed: Fling on the home computer forwards the TV's ports (ADB, remote, Cast, Samsung, LG,
  Roku, Philips, Panasonic) from the computer's Tailscale address, and a phone or laptop away from
  home adds the TV by that address. It listens only on the Tailscale address, lets in only
  tailnet addresses, and on Windows offers one firewall rule limited to the TV ports and
  `100.64.0.0/10`. Measured: under 0.05 ms added per key press, over 100 MB/s.
- **Remote access modes with a step-by-step check** in *Settings → Remote access*: Home only,
  Through this computer, Directly to the TV. Each step (Tailscale installed, signed in, TVs
  chosen, firewall, the TV answering through the gateway) ticks itself and says what's missing;
  the check through the gateway runs by itself.
- **Expert gateway settings** (folded by default): listen on another VPN's address (ZeroTier,
  NetBird, Headscale, WireGuard, OpenVPN) and let in only that network; own forwards
  (`15555 → 192.0.2.21:5555`, e.g. a second Android TV); a connection log (who, port, data,
  duration, why the TV didn't answer); the whole state as JSON for a report. The firewall rule
  follows the ports and the network.
- **`fling gateway on | off | status`** from the command line (status prints JSON).
- **Quick keys in the tray icon's menu**: TV power, pause and mute as a row of icons on top (a
  tooltip names each).

### Changed (Windows, Linux) — the tray icon's menu

- Shorter: choosing the TV, the TV's tools (scenes, sleep timer, screenshot, ADB), the playback /
  volume lines and the gateway switch left it for the panel and Settings; the menu now fits one column at any scaling. The cast-tab line shows
  *Win+Shift+C* instead of Qt's *Meta+Shift+C*.

### Fixed (Windows)

- **Miracast displays you no longer use are gone from the TV list.** Windows remembers every
  Wi‑Fi Direct display it ever connected to, and Fling listed them all as online (a hotel TV
  from weeks ago, say). Now only the displays in range are listed.

### Changed (Windows, Linux)

- **Windows fit the screen at any display scaling**: Settings, Tools, Optimise TV, Connect TV,
  the guide and the ADB console never open taller or wider than the free screen area (1366×768
  at 125 % included), and Settings opens smaller (860×640).
- Welcome tour: plainer wording; the tray page mentions the new menu.
- README, Tailscale guide and screenshots brought up to date (the TVs added in 0.7.9, the panel
  layout, the TV behind a box of any maker, Optimise TV, the gateway). Screenshots of the new
  windows come from `docs/screenshots/shoot.py` on demo data.

## [0.7.9] - 2026-11-29

### Added (Android)

- **More TVs over their own network remote**, found on the Wi‑Fi like the others and listed
  under their real names. None of them has been tried on a real set yet.
  - **Roku TVs** (TCL, Hisense, Sharp, Philips and others sold as "Roku TV") and Roku boxes:
    keys, typing, the TV's own apps as tiles with their icons, YouTube links, a file or a
    stream from the phone, power.
  - **Philips TVs without Android TV** (JointSpace): keys, the volume as a slider, standby,
    on over Wake-on-LAN.
  - **Panasonic Viera**: keys, the volume as a slider, a file or a stream from the phone.
    Sets that ask for a code on the screen first (2018 and later) are not supported yet.
  - A TV that also has Android TV keeps Fling's normal remote.

### Added (Windows, Linux)

- **LG, Roku, Philips and Panasonic TVs over their own network remotes**, as in the Android
  app: found on the network with the others, grouped by maker in the TV list, or added by
  address. None of them has been tried on a real set yet.
  - **LG webOS**: keys, typing, apps and YouTube links, a page in the TV's browser, a file or
    a stream from the computer, off, on over Wake-on-LAN. The TV asks on its screen once.
  - **Roku TVs** (TCL, Hisense, Sharp, Philips… "Roku TV") and Roku boxes: keys, typing, apps
    and YouTube links, a file or a stream from the computer, power.
  - **Philips without Android TV** (JointSpace): keys, standby, on over Wake-on-LAN.
  - **Panasonic Viera**: keys, a file or a stream from the computer. Sets that ask for a code
    first (2018 and later) are not supported yet.
  - A TV that also has Android TV keeps Fling's normal remote. "Add by address" now takes a
    Samsung too.

- **Arrange the panel yourself** (pencil in the corner): three presets (Classic, Compact, Big
  keys), move blocks up and down, hide them, tiles per row, key size S / M / L, Reset. The
  authorship lines, version, TV chooser, menus and warnings can't be moved or hidden.
- **Material You colours**: keys, tiles, tabs and sliders take tones of the accent (or the
  Windows accent), the accent while pressed; every theme keeps its background, Black stays
  black. The panel opens about twice as fast.
- **Touchpad speed** (0.5x-2x) in Settings.
- **The TV behind a box: any maker**, not only Samsung (LG, Philips, Panasonic, Roku, UPnP
  TVs); the Samsung's slider sets the level at once.
- **One window to find and choose the TV**, also from Connect TV.

### Changed (Windows, Linux)

- **LIVE uses the TV's hardware video codec**: on boxes whose H.264 is software (a Mi box:
  8-19 frames/s) it switches to hardware H.265 (40-57 frames/s, about half the delay), with a
  fall back to H.264 if the TV refuses; faster start and restart; LIVE windows a killed Fling
  left behind are closed.

### Fixed (Windows, Linux)

- The panel no longer stalls ~0.2 s when switching TVs (Samsung file server); notifications
  from background work are shown safely; Tailscale's link check no longer stops after a TV
  switch during a ping; chosen tools are no longer lost on Windows; the browser-extension
  bridge closes bad connections and limits requests; old installers are cleaned by exact name.

### Security (Windows, Linux)

- A TV's Miracast name can no longer inject a PowerShell command.
- The installer's signature is checked again right before it runs.
- The official build refuses an unsigned file list; a chosen tool is trusted alone, not its
  whole folder.

### Fixed (Android)

- **The Samsung behind a box: a big slider move sets the level at once** instead of walking it
  key by key (which could stop halfway and open apps from the TV's menu).

## [0.7.8] - 2026-11-29

### Added (Android)

- **A pin by the remote's header**: pinned, the page doesn't scroll, the remote stays put.

### Added (Windows, Linux)

- **App tiles above the remote, as on the phone**, with the TV's own app icons and names, read
  by the same small helper on the TV as the Android app (only after you allow it: "Helper on
  the TV — Install / Without helper"; it only reads). Long press to arrange: drag a tile, ✕ to
  remove, "+" to add, "Default" to start over.

### Changed

- **The Mac app in a release is the one built for it.** Releases used to re-ship the Mac app of
  an older release, so Mac changes never reached anyone; now the release takes the CI build of
  its own code (macOS typing through Fling's keyboard on the TV comes with it).
- Sending a folder to the TV no longer holds the panel while the files are listed (a slow or
  network disk); Settings opens faster when Fling runs from source.

### Added

- macOS: **remote access over Tailscale.** *TVs on Tailscale…* in the footer's TV menu (and
  *Remote access (Tailscale)…* in the right-click menu) opens a window with the TVs on your
  tailnet (online state, **Add**, all devices on request, home networks behind a subnet router),
  adding a TV by `100.x.y.z` or MagicDNS name (Fling checks Cast 8009, remote 6466, ADB 5555),
  what works away from home (the remote yes; casting through catt needs the home network) and
  an example ACL to copy. Added TVs stay on the TV list across launches and are picked when the
  home scan finds nothing; a TV paired at home is tried with the same key on its tailnet address.
  The footer shows *via Tailscale · 38 ms* with a direct / relayed tooltip. Plain-word hints when
  Tailscale isn't installed, is off or isn't signed in. Fling only reads `tailscale status --json`
  and `tailscale ping` (Tailscale.app or Homebrew CLI) and never changes Tailscale's settings.
- macOS: a tailnet TV whose Cast port doesn't answer says so instead of casting, and catt isn't
  polled against it.
- macOS: **remote modes** under the app grid — Arrows, Touchpad (drag = arrows, click = OK,
  right-click = Back, middle-click = Home), Numbers (digits, channel ±, Input, Guide, Info,
  Settings; the Mac's digit keys type digits while it is open) and Media (previous / rewind /
  play-pause / fast-forward / next, stop, subtitles, audio track, colour buttons). The choice is
  remembered.
- macOS: **favourite apps per TV** — right-click a chip to move, rename or remove it; "+" adds the
  app open on the TV, a catalog app or any package; "Restore the default set".
- macOS: **scenes** (turn on → open an app → volume …, with remote buttons, waits, the sleep
  timer, turn off and "switch to this TV first") with an editor window; run them from the "⋯" menu
  in the remote or the menu-bar icon's right-click menu.
- macOS: **sleep timer** (15 min – 2 h) with a "the TV turns off in N min" strip and Cancel, plus
  explicit Turn on / Turn off, in the same "⋯" menu and right-click menu.
- macOS: **LIVE — the TV's screen with the Mac's mouse and keyboard**, in its own window
  (scrcpy over ADB, like Linux). "TV screen in its own window" and "Mouse on the TV, no
  picture" are in the panel and in the right-click menu (TV screen (LIVE)); the same item
  again closes it. Same as on the PC: low delay (the TV's encoder asked for realtime
  priority and at most one frame held; a TV that refuses gets the plain start and is
  remembered), quality Auto / Sharp / **Fast** (960 px at 60 frames/s) / Saver, "Mouse" (the
  Mac's pointer, each click exactly there) by default or "TV cursor" (falls back to taps on
  TVs without it), "Just watch", keyboard to the TV (on by default; the window comes to the
  front so typing goes to the TV at once), TV sound on the Mac (Android 11+). Russian and
  accented letters scrcpy can't type go through the TV remote instead. Options are
  remembered; changing one reopens the picture.
- macOS: LIVE finds scrcpy and adb where Homebrew and Android Studio put them; when one is
  missing it says so in plain words and copies the install command (`brew install scrcpy`,
  `brew install --cask android-platform-tools`). It connects ADB to the chosen TV by itself
  (the wireless-debugging port the TV announces, or 5555) and says when the TV wants
  "Allow" pressed or network debugging turned on.
- macOS: quitting Fling closes the TV screen it opened (only Fling's own scrcpy).
- macOS: **ADB in one click**, as on the PC: Fling finds adb (Homebrew, Android SDK, PATH; if it's
  missing the panel says `brew install android-platform-tools` — nothing is installed silently),
  finds the TV's ADB ports by mDNS, keeps each TV's own port, waits for "Allow" on the TV, asks
  for the 6-digit code only when the TV shows "Pair with code", says how to turn debugging on
  and connects by itself once it is; IP and ports by hand under "By hand…".
- macOS: **what really plays on the TV** (title, artist, position, artwork from a YouTube search)
  from the TV's media session over ADB — every 3 s with the panel open, 10 s while something
  plays, once a minute when idle; only for a TV that already allowed this Mac (no prompts).
- macOS: **TV screenshot** over ADB, saved to ~/Pictures/Fling and opened; black DRM shots explained.
- macOS: **install an APK on the TV**: file picker (several files = one split app), drop on the
  ADB block, or Finder "Open With → Fling Port".
- macOS: Fling runs its own adb server on its own port and stops only that one on quit —
  Android Studio's adb is left alone.

### Fixed

- macOS (PC and Android since 0.7.0): **"what's playing" over ADB never showed anything on Android 14 TVs.**
  Android 14 writes the playback state by name (`state=PLAYING(3)`), and Fling only read the
  old form (`state=3`), so it always saw "nothing playing". Both forms are read now (found on a
  Xiaomi Mi TV casting through the built-in Cast receiver).
- macOS: **one refused handshake no longer ends the pairing.** A TV that has just woken up or
  restarted can drop the first TLS handshakes; for a paired TV Fling now tries again after
  2, 4 and 6 s before it believes the TV forgot this Mac. Not again for a TV that refused in
  the last minute; key presses during the wait are dropped instead of arriving late (the
  panel says "Reconnecting to the TV…" in grey); choosing another TV or starting a pairing
  stops the wait at once.
- macOS: **when the TV really has forgotten this Mac**, Fling drops its "paired" mark: the
  panel shows "Pair with TV" at once and says what happened and what to press. If the TV
  turns out to trust this Mac after all, the next successful connect puts the mark back.
- macOS: errors are **red**, "…in progress" notes grey; the remote's messages are in plain
  words (no raw network / certificate errors — those go to ~/Library/Logs/Fling.log).
- macOS: **the chosen TV survives a restart** and stays chosen when it doesn't answer a TV
  search (shown offline) instead of being swapped for another TV; a failed search keeps the
  known TVs. The footer dot is a real check (green / red / grey), and when the TV in use is
  offline while another known TV answers, the panel offers it: "“Living room” is offline —
  switch to “Bedroom”", one click.
- macOS: with the remote not paired, the Mac keyboard's remote keys aren't sent into the
  void: Fling says once to pair.
- macOS: **Samsung TVs (Smart View) in the TV list and on the panel's remote.** Found over SSDP
  (then the TV's `/api/v2/`), remembered when off, and listed next to Chromecast and Google TV.
  The d-pad, OK, back, home, volume, mute, power, typing, the Mac keyboard and the app grid
  drive the TV over its own network remote (WebSocket 8002, 8001 on older sets); the TV asks
  "Allow?" once and Fling keeps its token in UserDefaults. *Cast this tab* / *Cast clipboard
  URL* send media links over DLNA (UPnP AVTransport), YouTube to the TV's YouTube app, other
  pages to its browser; *Turn TV On* wakes it over the network. Tested against a local
  simulator only (see [docs/smart-view.md](docs/smart-view.md#on-a-mac)).
- macOS: **the TV chooser is sorted by kind** — Google TV / Android TV, Chromecast, Samsung —
  in the panel and the right-click menu, each TV labelled with its kind; the current TV first.
- macOS: **Mirror screen (AirPlay)…** for a Samsung TV opens System Settings ▸ Displays, with a
  hint for Control Center ▸ Screen Mirroring. macOS has no Miracast, and Fling doesn't pretend
  to: AirPlay (built into Samsung TVs from 2018 on) is macOS's own route.
- macOS: **the browser extension works with the Mac app.** The same local bridge as on Windows /
  Linux (`127.0.0.1:47613`, extensions and local tools only): cast the tab from where the page's
  video is, the popup's remote, right-click casts. The unpacked Chrome / Firefox extension ships
  inside the app (*Settings → Casting → Show extension folder*). Safari needs Xcode to build.
- macOS: **⌃⌥⌘C casts the current tab from anywhere** without Accessibility access (upstream's
  ⌘⇧C still works where granted); Firefox, Edge, Brave… through the extension.
- macOS: **files from the Mac to the TV** — videos, music, photos, folders and m3u / pls playlists
  as a queue (next / previous, repeat, shuffle), **photo slideshows**, subtitles next to a video
  (srt / ass / Windows-1251 converted), resume where a film was left off.
- macOS: **notification when the TV moves to the next video / track** (can be turned off).
- macOS: **Settings window** — language, open at login, casting browser tabs and the extension
  hint, notifications, the hotkey, the extension link, queue options. No themes: the Mac app
  follows the system's appearance.
- macOS: *Cast clipboard URL* also takes a copied file path and keeps `?t=` start times.
- macOS: **Tools window** (right-click menu ▸ Tools & Catalog…) finds catt, adb and scrcpy
  already on the Mac (Homebrew, uv, Android SDK, PATH) and shows each copy's path and version,
  which one is used, the newest version the publisher offers and copies too old for Fling.
  Install / Update runs `brew install` / `brew upgrade` (catt: `uv tool install`, getting uv
  the way `macos/install.sh` does) only when clicked, with the command and its output shown;
  without Homebrew it says in plain words what to install and links the official pages.
- macOS: **Catalog** tab — the same official TV apps as the PC build (VLC, Kodi, Jellyfin,
  Moonlight, LocalSend, Tailscale, Material Files, F-Droid) with the same checks before
  anything reaches the TV: the publisher's SHA-256 (GitHub digest and checksum file must agree;
  VideoLAN / Kodi checksum from the official host with redirects refused; Tailscale's own
  `.sha256`; F-Droid's index verified through its signed `entry.jar` against the pinned
  repository key, with no rollback to an older index), then the APK's package name and the
  developer's pinned signing certificate (APK Signature Scheme v2/v3/v3.1 or v1). Shows which
  apps are on the TV and their versions, installs, updates, opens and removes them over ADB.
- macOS: **a guard built into Fling Port**, the Mac counterpart of fling-guard
  ([SECURITY.md → macOS](SECURITY.md#what-protects-you-after-the-install-macos)).
  `install.sh` installs nothing unless the files match the release's signed `SHA256SUMS.txt`
  (minisign, or the installed Fling Port's own verifier), and refuses older releases.
  At every start Fling Port checks its own code signature and the hash recorded at install.
  Every program it starts (catt, osascript, adb, scrcpy…) is checked first: system folders,
  Apple / Developer ID / App Store signatures pass; unsigned tools such as uv's Python or
  Homebrew builds run after you allow them once, and are asked about again when they change.
  Unsigned code in temporary folders is refused. A child process using more than 30% of the
  machine for 90 s is stopped. Log: `~/Library/Logs/Fling Port/guard.log`. Builds from
  source only report.
- macOS: the app is signed with the **hardened runtime** (microphone and Apple Events allowed).
- macOS: `Fling --verify-release`, `--guard-check`, `--guard-selfcheck` command-line checks.


## [0.7.7] - 2026-11-29

### Added

- Android: **fast keys** — once debugging is allowed, every remote key, the touchpad and the
  box's volume go over one open channel to the TV (no connection per press; held keys repeat
  like a real remote). The mouse and the gamepad share it; app tiles open over it.
- Android: **Wireless debugging as a second way in**: over port 5555 Fling switches it on once;
  the TV takes the same key on its own port without a code, so Fling gets in after a reboot.
- Android: **the gamepad** has a new layout: shoulders on top, two sticks, ABXY,
  SELECT / HOME / START, stick clicks, Material You colours.
- Android: one **touchpad and mouse speed** setting (0.5x-2x).
- Windows / Linux: **remote keys over ADB land at once.** When a key goes over ADB (no paired
  remote, or while the remote reconnects), Fling keeps one control-only scrcpy session open on
  the TV (no picture, no sound — scrcpy-server of the scrcpy Fling uses for LIVE) and sends each
  press as a key down + up on it: about half a millisecond on this computer instead of a new
  `adb shell input keyevent` (~120 ms on a box, much more on a slow TV) per press, and held keys
  no longer queue up. It starts on the first ADB key (that press goes the old way), ends after
  10 minutes without keys, on another TV and on quit; if it can't start, keys go the old way.
- Windows / Linux: **Wireless debugging as a second way in.** Once per TV, over a working
  port 5555, Fling switches the TV's own Wireless debugging on if it is off (Android 11+ only,
  `adb_wifi_enabled` from 0 to 1, never again for that TV). The TV accepts the same key on that
  port without a pairing code, so after a reboot closes 5555 Fling still gets in on the port the
  TV announces over mDNS; the log says which port won (wireless debugging, 5555 or the saved one).

### Changed

- Android: **LIVE is always landscape**, Close in the top corner, panels in the theme's colours.

### Fixed

- Android: **the Samsung behind a box keeps working**: a link the TV closed or that ran out no
  longer stays "open"; presses wait in order while it reconnects; a TV with a token is never
  asked "Allow?" again; volume lands in ~0.1 s, also while YouTube plays.
- Android: **typing in LIVE**: "abc" no longer arrives as "aababc".
- Windows / Linux: **Samsung stops asking "Allow?" again and again.** On a slow answer (a video playing) the
  remote fell back to the plain port 8001, which carries no token; a TLS TV now stays on TLS.
  With a token Fling waits for a slow TV instead of saying "press Allow", keeps the presses,
  retries a dropped channel and keeps it ready while the panel is open.
- Windows / Linux: **The TV behind a box: volume works while YouTube plays** on the box, and the box's own
  volume is read every 8 s instead of every 2.5 s (fewer adb runs).
- Windows / Linux: **Faster:** the TV search finds Cast TVs in-process (~2 s instead of ~5.7 s), Cast loads on
  first use (quicker start), the Firefox tab check no longer runs tasklist.exe (275 → 4 ms),
  LIVE finds the scrcpy window sooner, "what's playing" is read every 4 s while a video plays.
- Browser extension: **the popup's app buttons are the TV's own**, the same favourites as the
  panel's remote (renamed and added apps included), and the app open on the TV is lit by its
  package, not by name; they open the app the way the panel does (ADB first). With the remote
  paired (or on a Samsung) the popup shows one volume control, the TV's keys, instead of a Cast
  slider next to them, and its remote appears whenever the panel's does (Bluetooth, ADB, Samsung),
  not only with the network remote paired.

## [0.7.6] - 2026-11-28

### Security

- **The installed Fling no longer runs without its guard.** A release build refused to start
  only when fling-guard.exe was changed; deleting it, or setting FLING_NO_GUARD, simply turned
  the protection off. Now a release build (signed file list or the official build flag) won't
  start without a working guard, ignores FLING_NO_GUARD, and if the guard is stopped while
  Fling runs, starts it again once — then stops its helpers and closes with a plain message.
  Updates and theme / language restarts are not affected.

### Added

- Android: **LG webOS TVs** over the network: found on Wi‑Fi, allowed once on the TV's screen,
  then the remote, volume, power, the TV's own apps as tiles, typing and links. First steps for
  LG: choose the TV → allow on the TV → done. Not tested on a real LG TV yet.
- Android: **infrared remote** on phones with an IR emitter: *TVs → Add TV by IR*, pick the brand
  (Samsung, LG, Sony, Philips, Panasonic, Xiaomi, TCL, Hisense, Sharp, Toshiba, Haier), press
  Power to find the working code set. Buttons, hold-to-repeat, digits, channels and input. Phones
  without an IR emitter don't show it. Not tested on IR hardware yet.

### Changed

- Android: one *Forget TV permissions* in Settings for every TV that asked "Allow?".

## [0.7.5] - 2026-11-28

### Added

- Android: **TV optimisation**, as on the PC (*TV apps → Optimise TV*): the same lists, risk
  levels and rules — only switching off, nothing pre-ticked, a warning first, **Restore all**
  turns back on exactly what Fling switched off; faster animations (×0.5) with the old values kept.

## [0.7.4] - 2026-11-28

### Added

- **TV optimisation** (Windows, Linux; *Connect TV → ADB commands → TV optimisation…*): Fling
  detects the TV's maker and model and offers to switch off ad / promo / telemetry preinstalls
  that are actually installed — 188 entries for Android TV / Google TV, Xiaomi, TCL, Sony, Philips,
  Sharp, Nvidia Shield and Fire OS, each with a description, a risk level (safe / caution /
  expert) and its sources (UAD-ng, CleanYourTV). Only `pm disable-user`, nothing is uninstalled;
  launchers, settings, keyboards, Play services, network and anything Fling needs are never
  offered; nothing is pre-ticked; a red warning and a confirmation come first; **Restore all**
  turns back on exactly what Fling switched off. See [docs/tv-cleanup.md](docs/tv-cleanup.md).
- **The Connect TV window, redone** (Windows, Linux): three steps (TV on the network → network
  remote → ADB) with icons, states and one obvious action each, a progress bar, large code
  fields that send themselves, and an **ADB commands** card (TV info, screenshot, install APK,
  home, wake, sleep, settings, apps, developer options, close app, console, reconnect,
  disconnect, reboot with confirmation). The top button says what it does: *Connect “Living room”*.
- **Typing in any alphabet over ADB** (Windows, Linux; the Mac app gets it with its next build): without the paired network
  remote, Cyrillic and other text goes through Fling's own invisible keyboard on the TV (the
  phone app's `tv-keyboard.apk`), and the TV's keyboard is put back afterwards.
- Android: **first steps** on full screens with an animation of the TV's menus; **the phone as a
  gamepad** for TV games; **mouse** in LIVE and as a remote mode; an **app manager** for the
  TV's apps; **install apps on the TV** from the phone (APK / APKS / XAPK); **volume sliders**
  named after the devices, including the TV behind a box; LIVE at ~45 fps with Fling's keyboard
  on the TV; app tiles only for apps the TV has, with their icons; full Material 3 accents.

### Fixed

- **ADB heals itself without nagging**: a dropped link is reconnected once, then checked again
  after 5, 10, 20 … 120 s instead of a flat 30 s; the TV's "Allow debugging?" is still never
  re-asked within 5 minutes, and the shared adb server is never restarted.
- The box's own volume on Android 14 steps with the volume keys (the shell's `--set` is ignored).
- A Samsung TV's name shows without the "[TV]" prefix in the TV chooser, the panel and Settings.
- The Connect TV window's search no longer wipes Samsung / Miracast TVs and TVs added by IP.
- **The TV behind a box (PC) finds its Samsung again** when Fling had lost the TV's address
  (only its permission was left): it looks for Samsung TVs that already allowed Fling — SSDP,
  the computer's ARP table, then the Samsung port nearby — at most every 5 minutes.
- Android: app tiles are never removed because the TV didn't send icons (they're checked
  against the TV's full app list); the first run asks before putting the helper on the TV and
  doesn't pick a TV by itself; "Allow debugging?" appears only when you ask for it; a Samsung
  isn't asked "Allow?" again and again; Settings without brand names, a clean globe icon.
- Releases are 8 files instead of 12 (the Mac app only as Fling.app.zip).

## [0.7.3] - 2026-11-28

### Added

- **The TV behind an Android TV box** (Windows, Linux): a box such as a Mi TV Stick plugged into
  a Samsung TV gets two volume sliders on the panel, each under the device's own name — the
  TV's own volume (0–100, read over UPnP and stepped with the TV's network remote; Samsung TVs
  ignore volume from a box over HDMI‑CEC) and the box's own steps. The Samsung is found by the
  box's CEC vendor; *Settings → Remote → Volume of the TV behind the box* picks it by hand or
  turns it off.
- **Settings → Remote → Keys and permissions…** (PC and Android): forget the remote pairing with
  this TV or with all of them, forget Samsung permissions, or make a new ADB key — each with a
  confirmation, without resetting the app.
- Typing from the PC works over ADB while the network remote isn't paired (Latin letters,
  digits and signs; other alphabets ask to pair).

### Fixed

- **The theme and language switches on the PC panel did nothing**: the choice was overwritten
  while Fling closed, and the restart could hang on a TV that didn't answer. Light / Dark now
  pick the light / dark theme chosen in Settings.
- **One volume control**: with the remote on screen the casting card (PC, Android) and the idle
  card show no second slider.
- **An app could start by itself** (Netflix over YouTube): a paused background media session
  was taken for "what's playing", so Space / Play went to it. Only active sessions count now;
  on Android the app on screen is read from the TV over ADB, so the right tile is lit.
- "The TV forgot this PC" no longer repeats while ADB drives the TV, "Pair with TV" stays on
  the panel, keys go over ADB while the remote reconnects, and the "connection lost" line goes
  away once the remote is back.
- ADB is polled much less (every 6 s with the panel open and nothing playing, almost never
  with it closed); Fling no longer hangs on quit waiting for a Cast link.
- Settings no longer lose the ADB port, Samsung tokens or the YouTube link to a stale copy.
- Security: file names sent to the TV are quoted for its shell; page and device names are
  shown as plain text; Samsung device descriptions are fetched only from the TV itself; the
  update's signature check matches the exact version; the single-instance socket and
  `fling.json` are private to the user; Android's Share accepts only other apps' content.
- Many Russian and English texts on the PC and Android, the browser extension's app buttons
  (the TV's own, lit by package), README and screenshots.

## [0.7.2] - 2026-11-28

### Changed

- **Theme and language right on the PC panel** (Windows, Linux): a moon with Auto | Light |
  Dark and a globe with RU | EN at the bottom of the main panel, instead of the small flag.
  Light / Dark keep a chosen named theme (Graphite, OLED…).
- Android Settings: theme and language as icon rows (moon, globe) with compact switches,
  each in its own section.

## [0.7.1] - 2026-11-28

### Added

- Linux: **a normal installer** — `Fling-Setup-<version>-linux.run` on the Releases page. Download,
  open (double-click opens it in a terminal window), done: no `git clone`, no root. It works on
  any distribution: what the system lacks comes from the official sources — PyQt6 and lz4 from
  PyPI, adb and scrcpy as the publishers' builds with their checksums checked. On Debian/Ubuntu,
  Arch, Fedora and openSUSE it offers the missing system packages first (`--no-system` skips
  them). Running a newer `.run` updates Fling and restarts it; `--uninstall` removes it.
  Built by `linux/make-run.sh` (reproducible), signed with the release in `SHA256SUMS.txt`.

### Changed

- `linux/install.sh` no longer needs Debian/Ubuntu: it knows apt, pacman, dnf and zypper, asks
  for the password only for packages that are really missing, installs every `desktop/*.py`
  and gives Fling its own menu icon.

## [0.7.0] - 2026-11-28

### Added

- Android: **pairing with the TV's code** (Wireless debugging, Android 11+ TVs). On the TV:
  Developer options → Wireless debugging → "Pair device with pairing code"; Fling sees that
  window by itself and asks for the 6 digits. ADB, LIVE, the helper and the TV's volume then
  work with the phone alone — no computer, no port 5555. (Port 5555 still works where it's on.)
- Android: **First steps** on the first start: the TV list first, then one step at a time —
  Wireless debugging, the helper, pairing the remote, YouTube by code — each moving on by
  itself when done. Again any time from Settings → First steps.
- Android: **YouTube to the second** — Settings → YouTube → "Exact, with the TV's code" links
  Fling to YouTube on the TV: seeking with the bar, speed, next / previous. Without it,
  YouTube keeps the ±30 s keys (the bar no longer pretends to seek it).
- Android: **"⋯" → About the TV**: model, Android, screen, memory, storage, uptime; close the
  app on screen, clear the apps' cache (and how much it freed), TV settings, restart.
- Android: the **helper on the TV** reads every launcher app with its name and a sharp
  192 px icon in one go (the "+" list), and the TV's details. Still read-only.
- Android: **On the phone, link, speed, audio track, from the start** in the now-playing card.
- Android: **Material 3** (Monet): every key, chip, field and switch takes the wallpaper's
  tones; AMOLED stays pure black.
- **The icon animates**: the white ball — a command — flies the arc of bubbles into the TV
  and the screen lights up (Android launch and welcome screen). A short flight GIF in the README.
- Android: **seek by dragging the progress bar**; the time shows where it will go, letting go
  seeks. For an app started on the TV (YouTube from its remote) it goes in 10 s steps.
- Android: in the now-playing card, **subtitles (CC), previous and next** for the TV's own
  apps; the title is one running line instead of two cut ones.

### Changed

- Android: the remote sits right under the header; tiles three to a row with the TV's icon
  beside the name; lighter keys (the d-pad, Back and OK stay bold); "Home screen" instead of
  "Launcherx"; in the TV list the remotes by their names (Android TV Remote, Samsung Remote).
- Android: LIVE upright shows the remote under the picture, sideways the keys stay put; it
  follows the rotation lock.
- The icon is a vector everywhere: an adaptive Android icon with a themed (monochrome) layer,
  a Windows .ico with every size drawn at its size (sharp tray and taskbar), the extension's
  icons redrawn.

### Fixed

- Android: the **sleep timer** turned off only a paired TV; now ADB or Samsung's own remote too.
- Android: tiles you added kept refusing after the TV had allowed ADB; they try again.
- Android: "Allow debugging?" was asked before anyone looked and then not again for 5 minutes;
  "Check" asks again at once.
- PC and Android: **volume did nothing for YouTube started on the TV** — the slider sent a
  Cast volume, and such an app has no Cast session. With ADB it now sets the TV's own volume
  (and the phone's volume keys do too); pause and seek also go over ADB without pairing.
- Android: the remote no longer disappears when the TV has forgotten the phone but ADB works.
- Android: "Now:" uses the TV's name for the app ("HDrezka App", not "Hdrezkaapp").

## [0.6.2] - 2026-11-28

### Fixed

- PC and Android: **app tiles did nothing** for most apps. Many TVs (Google TV on Xiaomi, for
  one) refuse to open an app by its package or an https:// link over the remote protocol —
  only an app's own link (YouTube, Netflix) works there. Tiles now open apps over ADB, which
  opens any installed app; an app that isn't on the TV says so ("Prime Video isn't installed
  on the TV"), and without ADB Fling says to turn on network debugging.

## [0.6.1] - 2026-11-28

### Added

- Android: **any accent colour** — drag along the rainbow under the colour circles; the dot
  next to it shows the colour at once, letting go applies it. The wallpaper colours are
  called **Monet** and their circle shows the wallpaper's three tones.

### Changed

- Android: volume down, mute and volume up are **round keys with just their symbol**, like
  on a remote; app tiles with icons are oblong again (smaller icon, less padding); a tile
  named from its package takes the TV's own name ("HDrezka App", not "Hdrezkaapp").
- Android: clearer texts — "Keep the screen on while Fling is open", the AMOLED switch, the
  notification remote, volume keys, updates; "away from home" instead of "not from home".

### Fixed

- Android: **the remote's keys did nothing while the phone wasn't paired** (arrows, home,
  back, volume…). They now go over ADB then, as the notification's keys do.

## [0.6.0] - 2026-11-28

### Added

- Android: **the TV in the notification.** What's on the TV now — by the name the TV itself
  gives it ("Sleep mode", not "Dreamx") — and keys for power, volume −/+, play/pause and home,
  from the shade and the lock screen. Keys go over ADB (no pairing needed) or the paired remote.
  Settings → "Remote in the notification"; a swipe hides it until Fling opens again.
- Android: **your own app tiles, per TV, with real icons.** Hold a tile to rearrange: drag it
  to another place, ✕ removes it, **+** adds an app installed on the TV, "Done" finishes. The
  names and icons come from the TV itself (a 3 KB helper Fling runs over ADB, like
  scrcpy-server) and are kept on the phone, so they show without ADB too.

### Fixed

- Android: **a TV that has forgotten this phone looked connected**: the remote was shown and
  keys went nowhere. The TV takes the TLS handshake and hangs up ("unknown device"); Fling now
  reads that as "doesn't trust this phone", tries again (2, 4, 6 s) and then shows "Pair with
  TV". App tiles still open apps over ADB meanwhile.
- Android: the TV screenshot is saved only when you tap "Save", into the phone's own
  Screenshots folder (DCIM/Screenshots on Samsung), not Pictures/Fling.

### Changed

- Android: **dialogs in Fling's own look** — the update offer, "Allow installing", the GitHub
  token, the TV address, remote access, the TV screenshot and the guide are rounded cards in
  the app's colours with the main answer as a tonal accent button. They were the system
  dialogs of Android 5: square, ALL-CAPS buttons, system colours.
- Android: **the top of the main screen** says what Fling is ("Remote and casting for your
  TV") and shows the TV with a dot: green — connected, red — not. The "At home" chip is gone
  (it read like the Wi‑Fi's name); a tap on the TV's name says whether it goes through
  Tailscale and with what delay.
- Android: the AMOLED switch says what it does and where it helps: "Black instead of dark grey.
  Saves battery on OLED and AMOLED screens." (it promised battery savings on every screen).
  The guide describes the theme as Auto / Light / Dark plus the AMOLED switch.

## [0.5.8] - 2026-11-28

### Fixed

- Android: **"An update is available" kept coming back after updating.** Releases 0.5.6 and
  0.5.7 carried the 0.5.5 APK, so the app compared its 0.5.5 with the release's 0.5.7, offered
  the update, installed the same 0.5.5 again — and offered it again. This APK is 0.5.8.
- Android: **one failed handshake no longer says "the TV doesn't trust this phone any more".**
  A TV that has just woken up or restarted can drop the first TLS handshakes; for a paired TV
  Fling now tries again after 2, 4 and 6 s before asking to pair. Not again for a TV that
  refused the phone in the last minute, key presses during the wait are dropped instead of
  arriving late, and switching TVs or closing the app stops the wait at once.

## [0.5.7] - 2026-11-28

### Fixed

- PC: **automatic updates were stopped by Fling's own guard.** In the signed builds the guard
  blocked the downloaded setup (it is neither in the install's file list nor
  Authenticode-signed) and showed "Fling stopped a program…". The guard now lets through
  exactly the setup whose SHA-256 is in the release's SHA256SUMS.txt signed with the release
  key — the list the updater already checked — and stops watching while it installs.
  **From 0.5.5 or 0.5.6, install 0.5.7 by hand once** (download the setup from the release
  page); later updates install by themselves.

- PC: **`fling quit` with no Fling running started the whole app** for a moment (it connected
  to the TV and left a TV search behind). Now it does nothing.
- PC: **the setup could hang for ~30 s** when it was run while Fling was searching for TVs:
  Fling's adb server kept its files busy. The setup now asks Fling to quit and stops Fling's
  own adb first (an Android SDK adb used by Android Studio is left alone).
- PC: with the panel closed and nothing playing, Fling asks the TV what's on once a minute
  instead of every 10 s (six adb starts a minute for nothing, and a fast-growing guard log).

## [0.5.6] - 2026-11-28

### Fixed

- PC: **after an automatic update the remote looked unpaired and Fling had switched to
  another TV.** A TV search cut short (by the update, a crash or a time-out) counted as
  "no Android TV on the network", so Fling picked another TV it saw in parallel (a Samsung)
  and saved it. A failed search now keeps the TVs Fling knew, and a chosen TV that doesn't
  answer once (asleep, off) stays chosen, shown offline, instead of being swapped out.
- PC: **one failed connect no longer drops the pairing.** The remote library calls any TLS
  hiccup "pair again"; for a TV that was paired, Fling now retries three times (2, 4, 6 s)
  before it shows "Pair with TV".
- PC: **"OSError: [Errno 22] Invalid argument" window during an update.** Before running the
  setup, Fling stops what it started (TV searches, adb, scrcpy), starts nothing new and
  closes the remote session properly; a TV search left without its Fling exits quietly.
- PC: with the remote not paired and no ADB / Bluetooth, keys aren't sent into the void any
  more: Fling says once to pair the remote.

## [0.5.5] - 2026-11-27

### Fixed

- PC: **"The TV no longer trusts this computer" kept coming back, in grey, with no way out.**
  When the TV has forgotten this computer (after a TV reset or update), Fling now drops its
  "paired" mark, so the panel shows "Pair with TV" at once, and says what happened and what
  to press.
- PC: errors on the panel are **red** (they were grey like hints); "…in progress" notes stay grey.
- PC: messages in plain words instead of raw errors: "No TV chosen — click Choose at the
  bottom of the panel", "The remote isn't answering: the TV is off or on another network…",
  "The TV screen didn't open: …" (no "scrcpy"), "There's no link on the clipboard", and
  clearer menu items ("Cast this tab instead of the current video", "TV screen in its own
  window", "Mouse on the TV, no picture", "Turn the TV on").

## [0.5.4] - 2026-11-27

### Changed

- PC: **ADB in one click.** Fling finds the TV's ADB ports itself (adb's mDNS) — no typing
  ports; after a reboot, when wireless debugging moves to a new port, it follows. Each TV keeps
  its own port (one global port mixed up two TVs). Then it does what the TV needs: waits for
  "Allow" on the TV and connects as soon as it's pressed; when the TV shows "Pair with code",
  asks for the 6 digits only; when debugging is off, says how to turn it on and connects by
  itself once it's on. IP and ports by hand are under "By hand…".
- PC: **the TV list is sorted by kind** — Android TV / Google TV, Chromecast, Samsung, screen
  mirroring (Miracast) — in the chooser and the menus; in each, the current TV, then those
  online, then by name. The kind comes from what the TV answers to (remote, ADB, Cast).
- PC: when the TV in use stops answering and another known TV answers, the panel offers it:
  "“Living room” is offline — switch to “Bedroom”", one click.

- PC, LIVE: **less delay.** The TV's encoder is asked for low latency (realtime priority, at
  most one frame held; a TV that refuses gets the plain start and is remembered), and "auto"
  runs at 60 frames/s — the encoder holds frames, so twice the frames is about half the wait.
  "Smooth" is now **"Fast"**: 960 px at 60 frames/s, the least delay.
- PC, LIVE: **the mouse lands where it points.** The default is now "Mouse": the computer's
  own pointer over the picture, each click exactly there. The TV's own cursor (the old
  default) moves from relative steps with Android's acceleration and can't stay in step with
  the picture — it's still there as "TV cursor" for apps that need it.
- PC, LIVE: **the keyboard goes to the TV** as soon as the picture opens and after a click on
  the toolbar (before, only after a click on the picture). Letters scrcpy can't type —
  Russian, accented — go through the TV remote instead.
- PC, LIVE: the number next to the quality said "1 ms" while the picture lagged: it is the
  network only. It now reads "network 1 ms", and its tooltip explains the rest of the delay
  (the TV compressing each frame, which the TV doesn't report).

### Fixed

- PC: **Fling 0.5.3 closed right after starting on computers that had Fling since 0.3.1–0.3.2.**
  The extension folder kept the Firefox zip of every past version; the oldest ones weren't in
  the signed file list, so fling-guard took them for tampering and closed Fling. The setup now
  makes that folder afresh, and the build ships this version's zip only.

## [0.5.3] - 2026-11-27

### Added

- PC: **updates by themselves.** Fling checks GitHub once a day. On Windows a new version is
  downloaded in the background, checked against the release signature (fling-guard) and the
  signed checksum list, and installed while the panel is closed and no TV screen is shown;
  Fling restarts by itself. Settings → About: Install / Skip this version, and switches for
  checking and installing automatically. Linux and source runs get a notification.
- PC: **a report for the developer** — Settings, the tray menu or `fling report` make
  `fling-report-<date>.zip` in Downloads: version, system, screens, settings and the log, with
  passwords, tokens, keys, e-mails, MACs, public IPs and the user name removed. The log now has
  the time on every line, Qt warnings, and the stacks of crashes.
- Android: **a report for the developer** (Settings → About), shared through the share sheet:
  the app's own log (errors, the TV's connection, pairing, updates, crashes) and its logcat,
  cleaned the same way.
- Android: **Skip this version** in the update window and notification, and **Install updates
  automatically**: the daily check downloads and installs the update while Fling is closed
  (Android 12+ without asking once Fling has updated itself before).
- Android: **updates download in the background**, with the progress in a notification
  (and Cancel); Fling can be closed meanwhile. When the file is in, Android's install screen
  opens at once if Fling is on screen, otherwise a "Tap to install" notification waits.
- Android: **a notification when a new version is out**: once a day Fling checks GitHub, also
  while closed and after a reboot; "Update" in the notification starts the download. Each
  version is announced once; Settings → "Tell me about new versions" turns it off. (Not a push
  service: nothing is sent to the phone, it asks GitHub.)

### Fixed

- Browser extension: on some YouTube videos it **didn't offer to cast the tab** — the popup's
  "Cast" stayed disabled with "not a web page", and the app's panel never heard of the tab.
  Finding the page's player waits for every frame, and some ad / embed frames never answer;
  that wait now gives up after 1.5 s (then asks the top frame alone), and the tab is
  reported either way.
- PC: **WASD drove the TV only every other time** on Windows: the keyboard hook that catches
  keys for the tray panel knew the arrows but not W A S D (nor H, M, P, < >), so they worked
  only when the panel happened to have the focus. The same keys on the Russian layout too,
  and the panel's d-pad now lights up for them as for the arrows.

### Changed

- PC and Android: **the first screen (language)** no longer mixes Russian and English on one
  line: "Fling", then two cards, each entirely in its own language (Русский · Продолжить на
  русском / English · Continue in English); a tap goes on.
- PC: **one keyboard capture with three modes** (the "Capture ▾" button on the strip): the
  whole keyboard to the TV (new default — nothing typed leaks into the app behind the panel),
  only the remote's keys, or none. A key that does nothing on the TV says so; F1, "?" or a few
  such keys in a row open a guide: which key does what, and the ways out (Esc, the other
  modes, typing on the TV). Ctrl / Alt / Win shortcuts and the laptop's media keys always stay
  with Windows. The numpad (8 2 4 6 5 0 3) drives the TV too.
- Android: an update ended at once with "connection closed" when the connection to GitHub's
  file storage dropped. The APK now comes from two sources, each tried up to 5 times, a dropped
  download resumes where it stopped, the check falls back to github.com when api.github.com
  can't be reached, and a failure says which server and what to try, with Try again and
  Download in the browser.
- Android: after allowing "Install unknown apps" for the first update, the "Update" window now
  comes back by itself instead of asking to tap "Check for updates" again.
- Android (English): the update button read "Refresh".

## [0.5.2] - 2026-11-27

### Changed

- Android: **messages appear in one line at the bottom of the screen**, over the content, so
  they are seen wherever the page is scrolled: neutral for progress and confirmations, red for
  a failed action; tap to dismiss. This replaces the orange banner at the top of the page and
  the toasts.
- Android: the **language is chosen in Settings** (and at the first launch) only, no longer
  with a third switch at the bottom of the main screen.
- Android: hints are grey, not orange; a failed pairing is shown in red.

### Fixed

- Android: a TV that is off or away no longer shows an error each time the app opens: the
  status line under the title turns red and the TV is checked again at once (tap it to check
  again).
- Android: the TV dot was green whenever a TV was chosen; it is now green when the TV answers,
  red when it doesn't and grey before the first check, as on the PC.
- Android: "Sent to TV" was shown before the TV answered; it now says "Sending to the TV…" and
  a failure follows as an error.

## [0.5.1] - 2026-11-26

### Added

- Android: **Cast checks that the device is a real Chromecast.** A Chromecast replaces its TLS
  certificate by itself, so it can't be pinned; Fling now does what Chrome and the Google Cast
  SDK do — a challenge on the `deviceauth` channel, answered with the device's certificate
  (issued by Google's Cast root) and a signature over this connection's certificate. A man in
  the middle can't answer it, and Fling doesn't connect.
- Android: **a TV chooser like the PC's.** "Switch" opens a screen that searches at once and
  shows every TV as a card: at home (Chromecast, Google TV, Samsung), ADB devices on the same
  Wi‑Fi (network debugging, e.g. a Fire TV) and Tailscale TVs with their delay; what answers on
  each (Cast, remote, ADB, Samsung) and whether it's online. Add by address right there.
- Android: a **Google Play** build (App Bundle, no self-update) next to the GitHub APK.
- Android: TV certificates of the remote (6466/6467) and Samsung (8002) are **pinned on first
  use**; pairing again or forgetting a TV learns them again.

### Changed

- Android: built with Gradle, AndroidX and Material; release APKs are signed with a new release
  key **with key rotation**, so installed apps keep updating (Android 9+ moves to the new key,
  Android 8 keeps the old one).
- Android: Settings → theme is one **Auto | Light | Dark** control, with **AMOLED** (pure black)
  as its own switch; a saved "Black" theme becomes Dark + AMOLED.
- Android: a proper settings gear icon.
- Windows, Linux, browser extension: no changes besides the version number.
- macOS: installs without GitHub CLI once the repository is public; licensing notes updated now
  that the original Fling is under the Boost Software License 1.0.

### Fixed

- Android 17: Settings closed itself when opened.
- Android 8–10: a crash on `WindowInsets.CONSUMED` (API 30).

## [0.5.0] - 2026-11-26

### Added

- Desktop: **Smart View for Samsung TVs and Miracast displays, inside the main panel** (no
  separate window; see [docs/smart-view.md](docs/smart-view.md)). Samsung TVs and Miracast
  displays in range over **Wi‑Fi Direct** appear in the normal TV chooser, so mirroring works
  without a shared network too (hotel rooms, guest Wi‑Fi). *Mirror screen* in the panel and the
  tray (`fling mirror`): Fling opens Windows' Cast panel and picks the TV itself (Linux: GNOME
  Network Displays over D-Bus), then moves the TV's display to its largest 16:9 mode — a 4:3
  mode like 1152×864 used to stretch the picture. *TV only / Extend / Duplicate* in the panel,
  remembered. With a Samsung on the same network, the panel's remote, typing, volume and apps
  drive it over the TV's own network remote (the TV asks "Allow?" once), it turns on over the
  network, and videos, music, photos and media links go to it over DLNA (YouTube links open in
  its YouTube app, other pages in its browser). The file server serves only the picked file and
  answers only the TV's address.
- Desktop: a **first-run welcome** — the language first, then a short animated tour (Skip,
  arrow keys); Settings → About replays it.
- Desktop: **Hide** under the extension hint removes *Cast this tab* and the hint from the panel
  and the tray; Settings → General → *Casting browser tabs* brings them back.
- Desktop: Settings → About shows the **build** (commit and date; "from source" for a run from
  the repository), and the copied system info includes it.
- Android: **Samsung TVs** (Smart View) in the same TV list — found over SSDP or added by IP. The
  app's remote (d-pad, back, home, power, volume, typing, app chips) drives them over the TV's
  own WebSocket; the TV asks "Allow?" once and Fling keeps its token. Links and phone files go to
  the TV over DLNA (YouTube opens in its app, other pages in the TV's browser), plus *Mirror
  screen* (opens Samsung's Smart View or the system Cast screen) and *Turn the TV on over the
  network* (Wake-on-LAN).
- Android: on first launch, the **language first** (Русский / English), then the tips in it;
  Settings → About can show the tips again and shows the **build** (version, commit, date).

### Changed

- Desktop: the tray menu is grouped in a steadier order (casting, playback, TV and tools,
  switches, windows, Quit); *Fling log* left the ADB submenu (it stays in Settings → About and
  as `fling log`); wording fixes in the ADB console and the extension.
- Desktop: the TV's dot is **really green or red** now: Fling checks every known TV in the
  background (all its ports at once, about a second) instead of turning green whenever a TV is
  selected. Click the TV's name in the panel to **switch TVs** in one click — each with its
  status; the TV chooser cards show the same dots.
- Desktop: *Open on TV…* is now *Files from this computer to the TV…* (videos, music or photos, a
  whole folder, a photo slideshow, recent), in the panel and the tray.
- Desktop: a real cog for Settings.
- Desktop: after a theme or language change, Fling opens the panel in its new look instead of
  Settings again.

### Fixed

- Desktop: up to 10 small windows flashed for a moment at every start, worst at boot with
  autostart (widgets were shown before they were put into the panel).
- Desktop: switching the theme or the language could leave no Fling running: the new copy
  talked to the old one while it was still quitting and exited. It now waits for the old copy
  to end, and only a running Fling that answers counts.
- Desktop: the switch between the panel (full or compact) and LIVE no longer shakes at
  125/150 % scaling: the morph window stays still and draws on whole pixels.

## [0.4.1] - 2026-11-26

Remote access over Tailscale, the TV screen on the phone, and a Catalog of official apps for the
TV.

### Added

- Android: **LIVE on the phone** — the TV's screen in Fling for Android with low latency
  (scrcpy: the official scrcpy-server, checked against its published SHA-256, hardware decoding
  straight to the screen), a mini remote over the picture, swipes as arrows, typing to the TV and a
  latency chip. Works at home and over Tailscale; quality adapts to the network.
- **Remote access over Tailscale** — desktop: TVs on your tailnet in the TV chooser, a *Remote
  access* page in Settings with what works away from home and an example ACL, a keep-alive with
  the link quality in the footer ("via Tailscale · 38 ms"), LIVE starting at Saver quality.
  Android: add a TV by its Tailscale address. See [docs/tailscale.md](docs/tailscale.md).
- Desktop: a **Catalog** tab in the Tools window (`fling catalog`) — install free apps on the TV
  over ADB (VLC, Kodi, Jellyfin, Moonlight, LocalSend, Tailscale, Material Files, F-Droid) and
  FFmpeg on the computer, from official sources only. Every download is checked against the
  publisher's checksum or F-Droid's signed index, and every APK against the developer's signing
  key; the tab shows what is already on the TV and opens or removes it.

## [0.4.0] - 2026-11-25

Settings and themes, a much bigger remote, playlists and slideshows, a Tools window for adb and
scrcpy, and signed releases with a guard on Windows. Android casts files from the phone.

### Added

- Windows: **signed releases** and **fling-guard**. Every release carries `SHA256SUMS.txt` with a
  minisign signature made with the Fling release key — see
  [SECURITY.md → Is my copy the real Fling?](SECURITY.md#is-my-copy-the-real-flingport). The guard
  starts with Fling, checks the installed files against a signed list, lets only listed or
  trusted programs run as Fling's children, and stops a child that keeps 30% of the CPU for 90 s.
- Desktop: **Settings** window (gear in the panel's corner, the tray menu, `fling settings`):
  Appearance, General, Remote, Casting and **About** (`fling about`) with version, credits,
  licenses, an optional update check and "Copy details" for bug reports.
- Desktop: **11 themes** (6 dark, 5 light) and 11 accent colours, with a live preview on hover;
  "As the system" picks a day and a night theme and follows the system accent colour too.
- Desktop: **TV chooser window** — "Choose" (and *Find TVs…* in the tray) searches at once with
  an animation, lists TVs as cards (model, address, paired, recently seen) and adds a TV by IP;
  TVs added by hand can be removed.
- Desktop remote: **modes** under the app grid — Arrows, Touchpad, Numbers (digits, channels,
  input, guide) and Media (prev / next, stop, subtitles, audio track, colour keys).
- Desktop remote: **favourite apps** per TV — pin the app that is open, any app installed on the
  TV or a package by name; reorder, rename, restore the default set.
- Desktop remote: **scenes** — steps such as turn on, open an app, set the volume, press a key,
  wait, turn off; run from the panel, the tray or `fling scene "Name"`.
- Desktop remote: **sleep timer** with a one-minute warning, explicit Turn on / Turn off, and
  `fling sleep-timer N`, `fling tv-on`, `fling tv-off`.
- Desktop remote: optional **keys in any app** (Ctrl+Alt+Shift + arrows, Enter…) and the
  keyboard's media keys for the TV; both off by default.
- Desktop media: mov, opus and image links cast directly; webp / tiff / heic and very large photos
  are converted; avi, wmv, ts and similar play in the TV's own player over ADB.
- Desktop media: **queue** — several files, folders and m3u / m3u8 / pls playlists, with shuffle
  and repeat; `fling play`, `fling next`, `fling prev`.
- Desktop media: **photo slideshow** from a folder with an interval (`fling slideshow`).
- Desktop media: **subtitles** next to a video (or in `Subs\`) are found automatically, chosen in
  the menu or dropped on a playing film; SRT in Windows-1251 and ASS work.
- Desktop media: links with `?t=` / `#t=` start at that point; long videos **resume** where you
  stopped; **recent casts** in "Open on TV…"; playback speed 0.5×–2×.
- Desktop: **Tools** window (tray menu, the ADB badge, `fling tools`) finds adb and scrcpy already
  on the computer (PATH, Android SDK, WinGet, Scoop, Chocolatey, Homebrew…), lets you choose a copy
  and installs or updates them with progress and cancel; downloads are checked against the
  publisher's checksums.
- Browser extension: right-click to cast a page, link, video or audio, **"Cast from this
  moment"**, and type the selected text on the TV.
- Browser extension: **timestamps** in YouTube, Twitch, Vimeo and `#t=` links start the TV there.
- Browser extension: new **shortcuts** (cast from this moment, play / pause, ±30 s, TV volume)
  that you can assign in the browser.
- Browser extension: previous / next for YouTube, click the progress bar to seek, "Cast from the
  beginning" next to Resume, **recent casts**; the options page is split into sections.
- Android: cast **photos, videos and music from the phone** — Share → "Cast to TV" from Gallery or a
  file manager (several files play as a queue), "Open with", or "File from this phone" in the Link
  card. Fling serves them over Wi-Fi with seeking; photos are sent upright and sized for the TV
  (HEIC included); music shows its tags and cover.
- Android: a **playback notification** with lock-screen controls while something plays on the TV
  (pause, ±30 s, previous/next for a queue, stop); the **phone's volume keys** can drive the TV
  through it.
- Android: **sleep timer** in the remote (15 min to 2 h) — turns the TV off even with Fling closed,
  and never turns on a TV that is already off.
- Android: **Settings** (gear in the header): theme (system, light, dark, black AMOLED), accent
  colour incl. **Material You** wallpaper colours on Android 12+, with a live preview; switches for
  the notification, the volume keys and "Keep the screen on"; language, updates.

### Changed

- Desktop: "Appearance" moved from the tray menu into Settings.
- Desktop: Turn on / Turn off never toggles a slow TV back: POWER is sent only when the TV has just
  reported the opposite state.
- Desktop: redrawn keyboard and Home icons — a thin outline instead of a solid block.
- Android: no app logo inside the app; the header title lines up with the cards.

### Fixed

- Android: update check no longer crashes on a long numeric version; backups and device transfer
  exclude the pairing key; YouTube links are recognised only on youtube.com; the mic no longer
  races its own release; artwork cache is bounded.

### Security

- Network paths (`\server\share`, `file://host`) are refused for casting, also inside playlists
  and dropped folders.
- The local bridge can be limited to given extension IDs (`"bridge_extension_ids"` in
  `fling.json`).

## [0.3.3] - 2026-11-24

The desktop app (Windows above all) grows a LIVE section; Android and macOS are rebuilt
from the same code as 0.3.2.

### Added

- Desktop (Windows): **LIVE** — "Remote | ● LIVE" at the top of the panel. LIVE grows the panel
  into the TV's screen, live: the video edge to edge, one row of icon buttons under it (back,
  home, play, volume, power, a d-pad flyout), sizes S / M / L and full screen. Click the picture
  and the mouse becomes a real pointer on the TV; move it past the picture's edge (or press Alt)
  and it comes back. The mouse can also tap or just watch, the keyboard can go to the TV or stay
  on the PC, and "Sound on PC" brings the TV's sound to the computer (Android 11+).
- Desktop: LIVE watches how the picture is doing — the network delay to the TV, lost packets and
  skipped frames, as a coloured dot in the header — and says so when the picture may lag. Quality:
  auto / sharp / smooth / saver; auto steps down by itself. No extra buffering (lowest latency).
- Desktop: "Cursor on the TV (no picture)" — only the pointer, in a small window.
- Desktop: ADB console — commands on the selected TV with live output, quick commands, history and
  Stop; commands that may delete data or restart the TV ask first; pulled files land in Downloads.
- Desktop: ADB works as a fallback remote — keys go as key events when the TV isn't paired.
- Desktop: send files to the TV — drop them on LIVE or the ADB console, `fling send`, or Explorer's
  Send to → "Fling — to the TV": APKs install, a video / song / picture plays (copied over ADB when
  the TV can't fetch it), anything else lands in the TV's Download folder.
- Desktop: "Appearance" in the tray menu — dark, light or as the system, and the accent colour.
- Desktop: the "keyboard captured" strip has a Release / Capture button (remembered) and a tooltip
  that lists the keys that go to the TV.
- Desktop: `fling screen`, `fling mouse`, `fling adb`, `fling log`, `fling send`,
  `fling install-extension`.
- Windows: the setup ships scrcpy (LIVE), so nothing is downloaded on first use. "Install the
  extension…" adds the browser extension to Chrome or Edge by itself, with the manual steps as a
  fallback.
- NOTICE and THIRD-PARTY-NOTICES.md; the setup puts them, LICENSE and CREDITS.md next to Fling.

### Changed

- Desktop: what's playing comes from one lasting Cast connection the TV pushes its status to,
  instead of starting catt every 2 seconds (in the setup build, a second Fling.exe each time).
- Desktop: clearer keyboard and Home icons; hints and errors are grey instead of orange; the credit
  line wraps instead of hiding behind the language flag.
- LICENSE names the copyright holder of the port; source files carry SPDX headers.

## [0.3.2] - 2026-11-23

Includes the macOS update below (Russian / English, WASD, TV volume slider, no keychain prompts).

### Fixed

- Android: the app crashed on Android 8–12 when adding a TV by IP, sharing a YouTube link or
  looking up what's playing over ADB.
- Android: no crash when Back or a dark-mode switch lands during a TV status update.
- Desktop: key presses right after the TV wakes no longer fail with "TV closed the connection" —
  one TV-remote connection at a time.
- Desktop: a locked `fling.json` or an error in a button handler no longer closes Fling; Add TV
  by IP rejects digits such as "²" instead of crashing.
- Desktop (Windows): Cyrillic titles and TV names from catt are no longer garbled.
- Windows: the `fling` command works for user folders with spaces and when run with no arguments.

### Security

- Desktop: the browser bridge only casts web (http/https) links, not local or network files;
  artwork is fetched over http/https only; seek requests are bounded.
- Android: TV keys and the paired-remote certificate are kept out of backups; oversized
  remote-protocol frames are rejected.

### Changed

- Credit line names orfixe as the porter in the apps, the extension, the installer and macOS.

## macOS update - 2026-11-23

The macOS files in the [0.3.1] release were replaced; Windows, Android and the extensions are
unchanged.

### Added

- macOS: Russian / English like the Windows build — follows the system language; *Language* row in
  the panel and the right-click menu switches it and relaunches Fling.
- macOS: the keyboard button types on the TV live (letters appear as you type, Return runs the
  search) or sends on Return (right-click to choose); paste the clipboard on the TV with the
  clipboard button or ⌘V.
- macOS: W A S D as an alternative to the arrow keys (E = OK, Q = Back), picked with a small
  arrows / WASD switch under the d-pad; a compact key guide below it follows the switch.
- macOS: TV volume slider from the level the TV reports (from the Windows build) — percent of the
  TV's own scale, a bubble while dragging, the speaker mutes; TVs that don't report volume keep the
  − / mute / + keys.
- macOS: the small ⌨ badge beside the TV power key turns keyboard capture on / off (on by default).

### Changed

- macOS: built on the author's current Fling with the author's d-pad layout (the round pad is gone);
  the bright "keyboard captured" strip is now a quiet badge.

### Fixed

- macOS: Fling kept asking for access to a key in the keychain ("Always Allow" didn't stick). The
  TV remote's identity now stays in memory, loaded from Fling's own file — no keychain, no prompts.
  Pairing is kept.
- macOS: the pairing code field only took the English layout; the Russian one works now
  (ф и с в у а → A–F), as on Windows.
- macOS: the build failed with Command Line Tools on macOS 27 (SwiftUI macro plugin missing); it
  now falls back to the macOS 26 SDK and finds the binary in either build folder.
- macOS: signed with a local "Fling Port Local" identity when the Mac has one, so the signature no
  longer changes with every build.

## [0.3.1] - 2026-11-22

### Added

- Desktop: install an APK on the TV over ADB — Android badge → *Install APK…*, the same button in
  Connect TV, `fling install-apk app.apk`, or right-click an `.apk` in Explorer → *Install on TV (Fling)*
  (Windows). Several files at once install one split app. Clear messages for the usual failures
  (other signature, newer version installed, wrong processor, no space).
- Android: Fling checks for a newer release (quietly once a day, or *Version … · Check for updates*
  at the bottom), downloads `Fling.apk` and opens Android's own install screen; it goes over the
  old app, pairing and settings stay. While the repository is private, GitHub needs your own
  read-only token, which Fling asks for once and keeps only on the phone.
- Windows: a real setup, `Fling-Setup-<version>.exe` (Inno Setup): per-user install without admin
  rights, Start menu, optional desktop icon and autostart, the `.apk` menu and the `fling` command,
  uninstall from Settings → Apps.

### Changed

- Desktop: the d-pad is a round pad like on a TV remote — the four arrows sit at the same
  distance from OK, the whole quarter of the ring presses that arrow (hold to repeat), and
  Back / Home sit below its sides.
- Desktop: a strip at the top of the panel says when the keyboard is captured for the TV
  (Esc releases it); it hides while a text field is open.
- Windows (installed from source): Fling runs as `Fling.exe` with its own name and icon, so Task
  Manager lists "Fling" as one process instead of two "Python" ones.
- macOS: the same round d-pad and "keyboard captured" strip; Esc closes the panel.
- Desktop: TV volume as a slider with the TV's own level (the TV reports it over the remote
  session, no polling); the speaker icon mutes. TVs that don't report a volume keep the
  − / mute / + keys. The laptop's own volume keys no longer drive the TV.
- Desktop: the volume shows in percent; while you drag, a bubble above the slider shows the
  level. Works on TVs whose scale isn't 0–100.
- Desktop: shorter button labels ("Settings", "Reboot", "Turn on" instead of "… TV"), and the
  keyboard hint under the d-pad is gone — each button's tooltip names its key.

### Fixed

- Windows installer: Fling is stopped before catt is updated. Updating catt while Fling was
  running could fail and leave casting without catt; a rerun now repairs that.

## [0.3.0] - 2026-11-22

### Added

- Desktop: the laptop keyboard works as a TV remote — arrow keys (hold to scroll through menus),
  WASD, Enter, Backspace, numpad and media keys; WASD also works on a Russian layout.
  On Windows this works while the panel is open, even though Windows keeps the keyboard on
  the browser: arrows, Enter = OK, Backspace = Back, Home, +/− volume, Space, Esc closes the
  panel, Shift+←/→ seeks. The matching button in the panel lights up. Ctrl / Alt / Win
  shortcuts are left alone, and a text field gets the keyboard while it is open.
- Desktop: the keyboard icon opens a field for typing on the TV.
- Desktop: an Android badge shows whether ADB is connected. Once the TV allows debugging,
  Connect TV offers everyday tools: wake, sleep, home, screenshot, settings, apps,
  force-stop, reboot, disconnect. The Android button in the panel opens the same menu.
- macOS: a private build of Fling with the keyboard icon, installed from Terminal
  (`macos/install.sh`) so macOS doesn't quarantine it.
- macOS: the Mac keyboard drives the TV while the panel is open — arrows, Return = OK,
  Delete = Back, Home, +/− volume, Space, Shift+←/→ seeks; the matching key lights up.

### Fixed

- The TV no longer gets a flood of "Allow debugging?" prompts: Fling waits before retrying,
  doesn't connect by itself when Connect TV opens, and uses IPv4 only.
- Connect TV accepts a typed IP and a wireless-debugging port other than 5555 (or `IP:port`).
- If `adb` is missing, Connect TV shows where to download platform-tools.
- Fewer windows on top of each other: help doesn't open by itself, and Connect TV and the guide
  don't both stay open.

### Changed

- Connect TV and the extension options no longer show the YouTube-code and Bluetooth rows or the
  unused notification / port settings. Notifications and start-at-login stay in the tray menu.

## [0.2.0] - 2026-11-21

### Added

- **Windows port** (Windows 10 1809+ / 11, x64; ARM64 through emulation): the same tray panel,
  Connect TV window, remote, voice search and guide as on Linux. A standalone `Fling.exe`
  (catt and yt-dlp bundled) or an install from source with `windows\install.cmd`, both without
  admin rights. Start menu entry, `fling` command, start at login, Windows notifications.
- Windows: system-wide **Win+Shift+C**; if another app owns it, Ctrl+Alt+Shift+C, and the panel
  shows which one works.
- **Browser extension** for Chrome, Edge, Brave, Opera, Vivaldi, Yandex, Firefox and Safari,
  built from one source (`extension/build.py`): a popup remote, *Cast this tab* that resumes at
  the page's position, the page's own stream for sites yt-dlp can't open, *Cast link / video /
  page* in the right-click menu, Alt+Shift+C, pausing the page after casting, English and Russian.
- A local bridge on `127.0.0.1:47613` between the extension and the app
  (`desktop/fling_bridge.py`). It accepts browser extensions and local tools only (Host and
  Origin checks, a required `X-Fling` header). With it the panel's *Cast this tab* works with
  any browser, not just Firefox.
- A notification when the TV moves to another video or track. The bell in the panel, the tray
  menu and the extension settings turn it on (green) or off (red).
- Panel: a compact view (artwork and playback keys, labels in tooltips), a **?** button for the
  guide, a small language flag at the bottom, icons for every row, clearer labels
  (*Pair with TV* with a green TV-plus icon, *Cast copied link*, *Take screenshot*, *Select* next to the TV's name). The Connect TV window, the TV menu and screenshot messages are now translated into English too.
- Android: short tips on first launch, one at a time over the real screen (a spotlight and a
  small card with the system's Material motion) instead of a long help page; the full guide is
  one tap away. Choose between several TVs, add or remove TVs by IP.
- Android: `Fling.apk` 0.2.0 (version code 2). It is signed with a new key, so a phone with
  0.1.0 has to uninstall the old app first and pair the TV remote again.
- `android/build.sh` also works on Windows (Git Bash) and creates the debug key when missing.
- Linux: choose between several TVs from the panel footer, the tray menu and the Connect TV
  window; find TVs again; add a TV by IP address; identical names are told apart by address;
  paired TVs are marked. Built-in "How to use" guide (`fling help`, panel, tray menu).
- Step-by-step Windows guide in English and Russian (`docs/install-windows*.md`) and a Russian
  README.

### Fixed

- A TV added by IP now has to be a real address (each number 0–255). Asking the TV for its name closes the connection afterwards. On Android, removing the only TV also disconnects from it.

### Changed

- The desktop app moved to `desktop/` and is shared by Linux and Windows; every OS-specific
  call goes through `desktop/fling_platform.py`. Linux behaviour, paths and pairing are unchanged.
- Voice search on Windows records through `sounddevice` and resamples any device format
  (44.1/48 kHz, stereo or 4-channel array mics) to the TV's 8 kHz mono.
- The panel drops its transparent rounded corners in Remote Desktop sessions and without
  desktop composition (`"solid_panel"` in `fling.json` overrides).
- Missing English texts in the panel (TV screenshot, How to use, Connect TV, the footer).
- Linux: on battery, no background polling while the panel is closed; the
  Bluetooth remote service starts only when you ask for it.
- Linux: switching TVs resets now-playing and remote state for the new TV.
- Linux: background polling every 10 s instead of 2 s, using the cheap ADB read;
  `catt` is only polled for a live Cast session ADB can't see (≈10% of a CPU
  core saved while the panel is closed).

## [0.1.0] - 2026-11-21

### Added

#### Linux (KDE Plasma)

- Tray icon with a popover-style panel modelled on the macOS Fling panel:
  artwork, title, progress, play/pause, ±30 s, a debounced volume slider,
  stop, and a device footer with a switcher.
- Casting of the current Firefox tab (read from the session store) and of
  clipboard links through [catt](https://github.com/skorokithakis/catt);
  global **Meta+Shift+C** shortcut casts the current tab.
- Real now-playing: title, artist, position and play state read from the TV
  over ADB (`dumpsys media_session`), with artwork and duration looked up
  on YouTube.
- Optional YouTube "Link with TV code" for the exact video and position in
  the YouTube TV app, plus next / previous video.
- Detection of the frozen Cast session that native YouTube on Google TV
  reports: stale artwork is hidden and pause / seek are sent as remote keys.
- TV remote over the Android TV Remote v2 protocol: one-time code pairing
  (on-screen 0–9 / A–F keys, Cyrillic layout auto-mapped), power, app
  launcher, d-pad with Back / Home, volume, mute, typing and voice search;
  scrolling over the panel moves the d-pad.
- The laptop as a **Bluetooth LE remote** (HID over GATT, "Fling Remote")
  for when the network remote isn't paired.
- **Connect TV** window: one button finds the TV on the local network,
  pairs the remote, connects ADB and shows what still needs a tap on the TV.
- TV screenshots over ADB, saved to `~/Pictures/Fling`; black DRM-protected
  frames are detected and explained.
- English / Russian interface, switchable from the panel.
- Terminal remote `fling-tui`, installer / uninstaller `install.sh`.

#### Android

- Plain-Java app (Android 8.0+, no Google Play Services, no Gradle) with the
  same panel: now playing, link card, TV remote, device footer.
- Share a link to Fling and it plays on the TV; the last five links can be
  re-sent with one tap.
- Built-in Cast v2, Android TV Remote v2 and ADB clients: real now-playing
  and artwork straight from the TV, screenshots to `Pictures/Fling`.
- Phone volume keys control the TV while the app is open; touchpad mode
  (swipe = d-pad, tap = OK, long press = Back); Quick Settings tile
  "Pause on TV".
- English / Russian interface (RU | EN switch, follows the system by default).

#### Both

- Authorship line "Fling by Damion Rashford & Tatiana · unofficial port by orfixe",
  linking to the original repository.

### Security

- Release clean-up: the APK's manual-IP hint now shows an example address
  instead of a real one, and the TV's name is hidden in the screenshots.
