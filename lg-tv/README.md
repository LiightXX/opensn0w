# LG 75UP7670PUB (webOS 6.5.3): local control and cleanup

This TV runs **LG webOS**, not Android TV, so ADB, `pm disable`, the
animation scales and Android Private DNS are not available on it. LG's official
local-network control lets you do the following without rooting:

| Allowed | How |
|---|---|
| Pair, read TV info and the app list, launch apps, send remote key presses, show toasts, power off | **SSAP** (the API LG ThinQ / Connect SDK use), from `lgtv.py` |
| Install your own `.ipk` apps | LG **Developer Mode** app plus LG's `ares` CLI |
| Turn off ads, recommendations and tracking | the TV's own menus, done with the remote |
| Block ad domains on the network | a custom DNS server in the TV's network settings |

What this API can't do: disable system apps, take screenshots (it can report
which app is in front instead), or show a logcat. The live monitor shows every
API request and reply while a command runs.

## 1. Remote steps (you)

1. **IP address:** Settings ⚙ → **All Settings → General → Network →**
   *Wi-Fi Connection* (or *Wired*) → **Advanced Wi-Fi Settings**. Write down the IP.
2. **Allow control:** **General → Devices → External Devices → TV On With Mobile**
   → turn on *Turn on via Wi-Fi*. If your menu has **LG Connect Apps**, turn it on too.
3. On the computer (needs **Python 3.12 or newer**; on Windows use `py -3.15` (or whichever 3.12+ `py -0` lists) in place of `python3`):
   ```
   python3 -m pip install "aiowebostv>=0.7" yt-dlp
   python3 lgtv.py --ip <TV-IP> pair
   ```
   A prompt appears on the TV: press **OK** on *Yes/Accept*.
   On macOS, if you see "No route to host", allow your terminal under System Settings
   → Privacy & Security → **Local Network**, then retry.
4. `python3 lgtv.py backup` saves the app list, TV info and the settings it can read
   to `backup-<time>.json`, before anything changes.

## 2. Proposed cleanup (wait for your OK, everything reversible)

All of these are menu toggles (**All Settings → General → System → Additional Settings**
unless noted). Write down each current value first. Undo = set it back.

| Change | Path | Effect |
|---|---|---|
| Home Promotion → Off | Additional Settings → **Home Settings** | removes the big ad banner ("Black Friday deal") |
| Content Recommendation → Off | Home Settings | removes the "Sponsored" tiles |
| Home Auto Launch → Off | Home Settings | Home stops popping up at power-on |
| Live Plus → Off | Additional Settings → **Live Plus** | stops the on-screen content recognition (ACR); less background work |
| Limit Ad Tracking → On, Do Not Sell → On | Additional Settings → **Advertisement** | |
| Viewing Information, Interest-Based Advertising, Voice Info → uncheck | **Support → Privacy & Terms → User Agreements** | stops viewing-data and ad profiling. Unchecking the main *User Agreement* breaks the app store; leave that one alone |
| DNS → `94.140.14.14` / `94.140.15.15` (AdGuard) | Network → Wi-Fi → Advanced → **Edit** → uncheck *Set Automatically* | blocks ad and tracker domains for the whole TV. webOS makes you enter IP, mask and gateway by hand here: copy the values shown first. Undo: re-check *Set Automatically* |
| Preinstalled apps you don't want | Home → hold OK on the tile → **move to the end** | hides them from view. Not uninstalled (webOS has no "disable"); provider, live TV and system apps stay untouched |

Speed: these toggles plus a full restart (unplug for 30 s) make the biggest difference.
Keep **Quick Start+** on. Free storage (1.11 of 2.04 GB) is fine.

## 3. Open-source app (official GitHub releases only)

TV Bro is Android-only, so it won't run here. Open-source apps that publish webOS
`.ipk` files on their own GitHub releases page:

- **Moonlight TV**: `mariotaku/moonlight-tv` (game streaming from your PC)
- **Jellyfin**: `jellyfin/jellyfin-webos` (media server client)
- **YouTube AdFree**: `webosbrew/youtube-webos` (ad-blocking YouTube with SponsorBlock)

Steps:
1. On the TV, open **LG Content Store**, install **Developer Mode**, and **sign in
   yourself** with a free LG developer account (webostv.developer.lge.com). Turn
   **Dev Mode Status** on, then **Key Server** on. The TV restarts.
2. Computer:
   ```
   npm install -g @webos-tools/cli
   ares-setup-device -a tv -i "host=<TV-IP>" -i "port=9922" -i "username=prisoner"
   ares-novacom --device tv --getkey        # enter the passphrase shown in the Dev Mode app
   mkdir -p apps && cd apps
   curl -sL https://api.github.com/repos/<owner>/<repo>/releases/latest \
     | grep -o 'https://[^"]*\.ipk' | head -1 | xargs curl -LO
   ares-install --device tv ./*.ipk
   ares-install --device tv --list
   ```
3. A Developer Mode session lasts about 50 h. Press **Extend** in the Dev Mode app to
   keep it going. If it expires, the TV removes sideloaded apps (nothing else).

Undo: `ares-install --device tv --remove <appId>`, then turn Dev Mode Status off
(or delete the Developer Mode app).

## 4. Cheat sheet

```
lgtv.py --ip <IP> pair          pair once (key stored in lgtv.json, private)
lgtv.py backup                  snapshot apps/info/settings
lgtv.py apps                    list installed apps (id, title, flags)
lgtv.py now                     which app is on screen
lgtv.py keys HOME RIGHT ENTER   real remote presses (asks before every OK)
lgtv.py launch netflix          open any app by id
lgtv.py youtube "song name"     Home → YouTube → plays the first search hit
lgtv.py youtube dQw4w9WgXcQ     ...or a video ID / URL
lgtv.py toast "hi"              message on screen
lgtv.py off                     power off
tail -f lgtv.log                the timestamped log of every command and API call
```

`youtube` presses Home so you see it happen, launches YouTube with the video, waits
until YouTube is the app in front, then asks whether **"Who's watching?"** is
showing. It presses OK on the profile only after you confirm. Video frames are
DRM-protected, so you check playback on the TV itself.

## 5. Undo everything

| What | Undo |
|---|---|
| Pairing | delete `lgtv.json`; on the TV turn **TV On With Mobile** off |
| Menu toggles | set each back to the value you wrote down (`backup-*.json` has what the API could read) |
| DNS | Network → Wi-Fi → Advanced → Edit → check **Set Automatically** |
| Hidden app tiles | move them back on Home |
| Sideloaded app | `ares-install --device tv --remove <appId>` |
| Developer Mode | Dev Mode app → Dev Mode Status **Off**, or uninstall the app |
| Everything | **General → System → Reset to Initial Settings** (last resort: erases sign-ins) |

Nothing here roots, flashes or signs in to anything.
