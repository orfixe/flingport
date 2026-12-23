# Permissions — why each one is needed

For the Chrome Web Store "Privacy practices" tab and the AMO review notes. `extension/build.py`
refuses to build with a permission that is not listed here (`ALLOWED_PERMISSIONS`).

**Single purpose:** send the web page or video in the current tab to a TV through the FlingPort
desktop app running on the same computer, and control that playback.

| Permission | Why |
| --- | --- |
| `tabs` | Read the address and title of the active tab when the user switches tabs, so that the FlingPort app's own "Cast this tab" button and its system-wide shortcut know which page is in front. Can be turned off in the options ("Let FlingPort see which tab is open"). Private windows are never read. |
| `activeTab` | When the user clicks the toolbar button, a menu item or the shortcut, read the page's video player (where it is, how long) so the TV resumes at the same moment. |
| `scripting` | The way `activeTab` reads the player: a small function runs once in the page and returns the position; nothing stays in the page. While the popup is open it also lists the page's videos, when there are several to choose from. On YouTube (only with the optional permission below) it also shows the "Cast to the TV?" card. |
| `storage` | The options, kept in this browser only. With a FlingPort that has no shared list of recent casts, also up to 8 recent casts. |
| `contextMenus` | The right-click items "Cast this page / link / video to the TV" and "Add … to the queue". |
| `alarms` | A once-a-minute heartbeat to the local app while the browser is in front, so the app knows the reported tab is still current. |
| host `http://127.0.0.1/*` | The FlingPort desktop app on this computer — the only server the extension ever contacts. |
| optional `https://www.youtube.com/*`, `m.`, `music.` | Asked only when the user turns on "Offer to cast YouTube videos": shows a small card on YouTube video pages and reads the player's audio track and captions language. |

**Remote code:** none. All code is in the package; no `eval`, no `new Function`, no scripts from
the network (checked by `build.py` on every build). The default Manifest V3 content security
policy is kept.

**Data use (Chrome form):** the extension handles "Web history" (the active tab's address) and
"Website content" (the player's position) only to send them to the user's own desktop app on
`127.0.0.1`. Not sold, not transferred to third parties, not used for anything unrelated to the
single purpose, not used for credit or lending.

**Firefox:** `browser_specific_settings.gecko.data_collection_permissions.required = ["none"]`:
nothing is collected by or transmitted to the developer or any third party; the only receiver
is a program on the user's own computer.
