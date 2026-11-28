#!/usr/bin/env python3
"""Control an LG webOS TV over its official local-network API (SSAP, the
protocol LG's own ThinQ / Connect SDK apps use). No root, no firmware changes.

  pip install "aiowebostv>=0.7" yt-dlp
  python3 lgtv.py --ip 192.168.1.50 pair         # accept the prompt on the TV
  python3 lgtv.py backup                         # snapshot before anything else
  python3 lgtv.py apps | keys HOME RIGHT ENTER | launch <appId> | now
  python3 lgtv.py youtube "lofi hip hop radio"   # or a video ID / URL
  python3 lgtv.py toast "hello"

Every command is printed with a timestamp, and while it runs every API request
and reply is shown as well (the live monitor). webOS has no logcat over this
API, so that request/reply traffic is the log. It is also saved to lgtv.log.
"""
import argparse, asyncio, datetime, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(HERE, "lgtv.json")          # IP + pairing key (keep private)
LOG = os.path.join(HERE, "lgtv.log")
YOUTUBE = "youtube.leanback.v4"
KEYS = {"UP", "DOWN", "LEFT", "RIGHT", "ENTER", "BACK", "HOME", "EXIT", "MENU",
        "PLAY", "PAUSE", "STOP", "VOLUMEUP", "VOLUMEDOWN", "MUTE", "INFO",
        "CHANNELUP", "CHANNELDOWN", "RED", "GREEN", "YELLOW", "BLUE", "DASH"}


def log(kind, msg):
    line = f"{datetime.datetime.now():%H:%M:%S.%f}"[:-3] + f" [{kind}] {msg}"
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(datetime.date.today().isoformat() + " " + line + "\n")


def load_cfg():
    try:
        with open(CFG) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save_cfg(cfg):
    with open(CFG, "w") as f:
        json.dump(cfg, f, indent=2)
    os.chmod(CFG, 0o600)


class TV:
    def __init__(self, ip, key):
        from aiowebostv import WebOsClient
        self.client = WebOsClient(ip, key)
        orig = self.client.request

        async def traced(uri, payload=None, *a, **kw):   # live monitor
            log("api>", f"{uri} {json.dumps(payload) if payload else ''}")
            try:
                res = await orig(uri, payload, *a, **kw)
            except Exception as e:
                log("api!", f"{uri} -> {e}")
                raise
            log("api<", json.dumps(res)[:300])
            return res
        self.client.request = traced

    async def __aenter__(self):
        try:
            await self.client.connect()
        except Exception as e:
            sys.exit(f"cannot reach the TV: {e}\n  Is it on, on the same network, with "
                     "Settings > General > Devices > External Devices > TV On With "
                     "Mobile / LG Connect Apps turned on? On macOS, allow your terminal "
                     "under System Settings > Privacy & Security > Local Network.")
        return self

    async def __aexit__(self, *exc):
        await self.client.disconnect()

    async def key(self, name, pause=0.6):
        log("key", name)
        await self.client.button(name)
        await asyncio.sleep(pause)

    async def foreground(self):
        res = await self.client.request(
            "ssap://com.webos.applicationManager/getForegroundAppInfo")
        return (res or {}).get("appId", "")


def confirm(question):
    """The API cannot see the screen, so before any OK press we ask you."""
    return input(f"   >>> {question} [y/N] ").strip().lower() == "y"


def resolve_video(query):
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})", query)
    if m:
        return m.group(1)
    if re.fullmatch(r"[\w-]{11}", query):
        return query
    log("step", f"searching YouTube for {query!r} with yt-dlp (no sign-in)")
    out = subprocess.run(["yt-dlp", "--get-id", "--get-title", "--no-warnings",
                          f"ytsearch1:{query}"], capture_output=True, text=True)
    lines = out.stdout.strip().splitlines()
    if out.returncode or len(lines) < 2:
        sys.exit(f"search failed: {out.stderr.strip()}")
    log("step", f"found: {lines[0]}  ({lines[1]})")
    return lines[1]


async def cmd_youtube(tv, a):
    vid = resolve_video(" ".join(a.args))
    await tv.key("HOME", 1.5)                                  # you see Home
    log("step", "launching YouTube with the video")
    await tv.client.launch_app_with_params(
        YOUTUBE, {"contentTarget": f"https://www.youtube.com/tv?v={vid}"})
    for _ in range(20):                                         # wait for app
        if await tv.foreground() == YOUTUBE:
            break
        await asyncio.sleep(1)
    else:
        sys.exit("YouTube did not come to the front")
    log("step", "YouTube is in front; giving it 8 s to load")
    await asyncio.sleep(8)
    if confirm("Is the TV showing YouTube's \"Who's watching?\" screen?"):
        if confirm("Is the profile you want highlighted? (press OK on it)"):
            await tv.key("ENTER", 4)
        else:
            sys.exit("Move the highlight with:  lgtv.py keys RIGHT  then re-run")
        log("step", "re-sending the video after the profile was chosen")
        await tv.client.launch_app_with_params(
            YOUTUBE, {"contentTarget": f"https://www.youtube.com/tv?v={vid}"})
    log("done", f"playing https://youtu.be/{vid}  (video frames are DRM-protected; "
        "check the TV itself)")


async def cmd_backup(tv, a):
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    path = os.path.join(HERE, f"backup-{stamp}.json")
    snap = {"apps": {}, "settings": {}}
    for uri in ("ssap://com.webos.service.update/getCurrentSWInformation",
                "ssap://system/getSystemInfo",
                "ssap://com.webos.applicationManager/listApps",
                "ssap://com.webos.applicationManager/listLaunchPoints",
                "ssap://com.webos.service.connectionmanager/getinfo"):
        try:
            snap[uri] = await tv.client.request(uri)
        except Exception as e:
            snap[uri] = {"error": str(e)}
    # Settings this toolkit could touch: the ones behind the menu steps in
    # README.md. Some categories are refused by this API; that's recorded too.
    for cat, keys in {"picture": ["pictureMode", "energySaving"],
                      "option": ["audioGuidance", "country"],
                      "other": ["homePromotion", "contentRecommendation",
                                "liveplus", "quickStartMode", "homeAutoLaunch"]}.items():
        try:
            snap["settings"][cat] = await tv.client.request(
                "ssap://settings/getSystemSettings", {"category": cat, "keys": keys})
        except Exception as e:
            snap["settings"][cat] = {"error": str(e)}
    with open(path, "w") as f:
        json.dump(snap, f, indent=2)
    log("done", f"saved {path}")


async def cmd_apps(tv, a):
    res = await tv.client.request("ssap://com.webos.applicationManager/listApps")
    for app in sorted(res.get("apps", []), key=lambda x: x.get("id", "")):
        flags = ",".join(k for k in ("systemApp", "removable", "visible")
                         if app.get(k))
        print(f"  {app.get('id', ''):45} {app.get('title', ''):30} {flags}")


async def run(a):
    cfg = load_cfg()
    ip = a.ip or cfg.get("ip") or sys.exit("first run:  lgtv.py --ip <TV-IP> pair")
    log("cmd", " ".join([a.cmd] + a.args))
    if a.cmd == "pair":
        log("step", "connecting; accept the request on the TV with OK")
    async with TV(ip, cfg.get("key")) as tv:
        if tv.client.client_key and tv.client.client_key != cfg.get("key"):
            save_cfg({"ip": ip, "key": tv.client.client_key})
            log("step", "paired; key saved to lgtv.json")
        if a.cmd == "pair":
            sw = await tv.client.get_software_info()
            log("done", f"connected: {sw.get('product_name', '')} "
                f"{sw.get('major_ver', '')}.{sw.get('minor_ver', '')}")
        elif a.cmd == "keys":
            for k in a.args:
                k = k.upper()
                if k not in KEYS:
                    sys.exit(f"unknown key {k}; known: {' '.join(sorted(KEYS))}")
                if k == "ENTER" and not confirm("Is the right item highlighted?"):
                    sys.exit("stopped before OK")
                await tv.key(k)
        elif a.cmd == "launch":
            await tv.client.launch_app(a.args[0])
        elif a.cmd == "now":
            log("done", f"foreground app: {await tv.foreground()}")
        elif a.cmd == "toast":
            await tv.client.send_message(" ".join(a.args))
        elif a.cmd == "off":
            await tv.client.power_off()
        else:
            await {"youtube": cmd_youtube, "backup": cmd_backup,
                   "apps": cmd_apps}[a.cmd](tv, a)
    log("end", a.cmd)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ip")
    p.add_argument("cmd", choices=["pair", "backup", "apps", "keys", "launch",
                                   "now", "youtube", "toast", "off"])
    p.add_argument("args", nargs="*")
    try:
        asyncio.run(run(p.parse_args()))
    except KeyboardInterrupt:
        log("end", "interrupted")
