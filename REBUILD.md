# Rebuilding the 7900XTX SPT setup

How the shared server is put together, so it can be set up again from scratch.

## What runs where

| Machine | What it runs |
|---|---|
| Linux server `jianq-7900xtx` (LAN `192.168.0.12`, Tailscale `100.64.91.97`) | SPT 4.1.6 server with Fika server 2.4.2 (`spt-server.service`, port 6969). The profile page and upload/download service (`spt-profile-import.service`, port 6970). The Fika headless raid host in Docker (`fika_headless`, raid UDP 25565). |
| Windows PC (Hamachi `25.32.24.81`) | `windows/start-hamachi-headless.ps1`, which forwards Hamachi TCP 6969, TCP 6970 and UDP 25565 to the server. |
| Friends | Connect over Hamachi (`25.32.24.81`) or Tailscale (`jianq-7900xtx.tail4219b.ts.net`). |

Versions: EFT 0.16.9.5.40743, SPT 4.1.6, Fika.Core 2.4.6, Fika.Headless 1.5.3, Fika server 2.4.2. The mod list and versions are in `server-updates.json`.

**Not in this repository:**
- The game and SPT installs.
- The mods and the mod pack zip.
- Profiles and certificates.
- `fika.jsonc`, which holds an API key.
- The headless profile id, which works like a password on the server.

The sections below say what those need to contain.

## 1. SPT server (Linux)

1. Install the SPT 4.1.6 server in `~/spt` with .NET in `~/.dotnet`.
2. Install the server mods in `~/spt/user/mods`:
   - `fika-server`
   - `Solarint-SAIN-ServerMod`
   - `QuestingBots`
   - `Skwizzy.LootingBots`
   - `mpstark-dynamicmaps`
   - `BorkelRNVGServer`
   - `DrakiaXYZ-LiveFleaPrices`
   - `acidphantasm-reffriendlyquests`
3. In `SPT_Data/configs/core.json`, set `serverName` to the same value as in `server-updates.json`, for example `7900XTX SPT 4.1.6 (Pack 2026-12-05.2)`.
4. In `user/mods/fika-server/assets/configs/fika.jsonc`, the settings that matter are:
   - `client.mods.required`, with exact-case GUIDs:
     - `com.SPT.core`, `com.SPT.custom`, `com.SPT.singleplayer`, `com.SPT.debugging`
     - `com.fika.core`
     - `xyz.drakia.bigbrain`, `xyz.drakia.waypoints`
     - `com.danw.questingbots`, `com.danw.questingbotsfikasync`
     - `me.skwizzy.lootingbots`, `me.sol.sain`
     - `com.borkel.nvgmasks`, `com.mpstark.dynamicmaps`
     - `Tyfon.AutoDeposit`, `xyz.drakia.Sense`
   - `client.mods.optional`: `com.bepis.bepinex.configurationmanager`.
   - `headless.profiles.amount`: `1`. Fika creates the headless profile. Its id is the key under `headless.profiles.aliases`, set to `"Headless"`.
   - `headless.scripts.forceIp`: `https://127.0.0.1:6969`.
   - `headless.restartAfterAmountOfRaids`: `1`. The headless quits after every raid and Docker starts it again. That is normal.
   - `headless.setLevelToAverageOfLobby`: `true`.
5. Install and start the service. It runs as a user service, and linger is on, so it starts at boot.

   ```sh
   mkdir -p ~/.config/systemd/user
   cp deploy/spt-server.service ~/.config/systemd/user/
   systemctl --user daemon-reload && systemctl --user enable --now spt-server.service
   ```

Never restart `spt-server.service` while someone is in a raid.

## 2. Profile page and upload service (Linux, port 6970)

1. Copy the scripts and the page:
   - `scripts/*.py` to `~/spt/scripts/`.
   - `index.html` and `server-updates.json` to `~/spt/www/`.
   - The mod pack to `~/spt/client-mods/spt-7900xtx-client-mods.zip`.
2. Create the self-signed certificate. Browsers ask to accept it once.

   ```sh
   mkdir -p ~/spt/certs && cd ~/spt/certs
   openssl req -x509 -newkey rsa:2048 -nodes -days 825 -keyout import.key -out import.crt \
     -subj "/CN=jianq-7900xtx.tail4219b.ts.net" \
     -addext "subjectAltName=DNS:jianq-7900xtx.tail4219b.ts.net,IP:100.64.91.97,IP:192.168.0.12"
   ```

3. Install the unit, plus the override that lets the Hamachi address (`https://25.32.24.81:6970`) upload and download profiles:

   ```sh
   cp deploy/spt-profile-import.service ~/.config/systemd/user/
   mkdir -p ~/.config/systemd/user/spt-profile-import.service.d
   cp deploy/spt-profile-import.service.d/hamachi-origin.conf ~/.config/systemd/user/spt-profile-import.service.d/
   systemctl --user daemon-reload && systemctl --user enable --now spt-profile-import.service
   ```

## 3. Fika headless (Linux, Docker)

1. **Client files.** Copy a working Windows SPT 4.1.6 + Fika client install to `/mnt/fast_models/spt-headless`. It needs:
   - EFT and BepInEx.
   - Fika.Core and Fika.Headless.
   - Every required client mod.
2. **Logging.** Copy `NLog/NLog.config` from a Windows SPT install into the same folder. Without it EFT writes no `Logs/`, and `Logs/*errors.log` is where real failures show.
3. **Server mod bundles.** The headless never runs the SPT launcher, so it never downloads bundles. Copy each server mod's `bundles` folder by hand:

   ```sh
   mkdir -p /mnt/fast_models/spt-headless/SPT_Runtime/user/mods/BorkelRNVGServer
   cp -r ~/spt/user/mods/BorkelRNVGServer/bundles /mnt/fast_models/spt-headless/SPT_Runtime/user/mods/BorkelRNVGServer/
   ```

   If one is missing, EFT stops with "N mod bundle(s) could not be found" and the headless never shows as available. Repeat this whenever a server mod with bundles is added. `GET /singleplayer/bundles` lists what the server expects.
4. **Fika network settings.** In `BepInEx/config/com.fika.core.cfg`, under `[Network]`:
   - `Force IP = 25.32.24.81`: the Windows PC's Hamachi address, where friends send raid UDP.
   - `UDP Port = 25565`.
   - `Use NAT Punching = false`.

   `com.fika.headless.cfg` stays on its defaults.
5. **GPU.** `headless/start-gpu.sh` runs Xorg on the RX 7900 XTX with `BusID "PCI:3:0:0"`. `lspci` shows it as `03:00.0`; change the BusID if the card moves.
6. **Install.** Run this, with the id from step 1.4:

   ```sh
   HEADLESS_PROFILE_ID=<headless profile id> headless/install.sh
   ```

   It writes `/mnt/fast_models/spt-headless-setup/start-gpu.sh` and, if the container is missing, creates `fika_headless` from the pinned image.
7. **Check.** After about 1.5 minutes this should list `"Headless"`:

   ```sh
   curl -sk https://127.0.0.1:6969/fika/headless/available
   ```

Why `start-gpu.sh` looks the way it does:
- **Wine build.** It uses the image's `/wine-tkg-ntsync` (Wine 10). The image's default `/wine-ge` with fsync stalled raid loading on this machine.
- **Stale X lock.** `docker restart` keeps `/tmp`, so the script clears the stale X lock first.
- **Wine Mono and Gecko off.** `mscoree=d;mshtml=d` turns them off. Unity brings its own Mono.
- **Crash debugger off.** `winedbg.exe=d` matters because about 40% of raids end with a Mono GC crash about 11 s after the raid. With the debugger off, the crash exits and Docker restarts the headless. With it on, Wine hangs in the crash debugger and the headless silently disappears.

## 4. Windows PC (Hamachi forwarding)

1. Install Python on `PATH` and join the Hamachi network.
2. Copy `windows/hamachi-forward.py` and `windows/start-hamachi-headless.ps1` into the same folder, for example `C:\SPT`.
3. Right-click `start-hamachi-headless.ps1`, choose Run with PowerShell, and leave the window open.

The script asks for admin rights to add firewall rules. It refuses to start while a local SPT server runs. While it runs, this PC cannot host raids itself.

`windows/test-headless.py --server https://192.168.0.12:6969` checks whether the headless is available.

If the Hamachi address changes, update it in three places:
- `Force IP` in the headless's `com.fika.core.cfg`.
- `deploy/spt-profile-import.service.d/hamachi-origin.conf`.
- The address friends use.
