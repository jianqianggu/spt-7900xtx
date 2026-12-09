#!/bin/bash
set -eu
mkdir -p /tmp/xorg
# docker restart keeps /tmp: clear stale X state from the previous run
rm -f /tmp/.X1-lock /tmp/.X11-unix/X1
cat > /tmp/xorg/xorg.conf << "CFG"
Section "ServerLayout"
    Identifier "Layout"
    Screen 0 "Screen"
EndSection
Section "Device"
    Identifier "AMD"
    Driver "modesetting"
    BusID "PCI:3:0:0"
    Option "AccelMethod" "glamor"
EndSection
Section "Screen"
    Identifier "Screen"
    Device "AMD"
    DefaultDepth 24
    SubSection "Display"
        Depth 24
        Modes "1280x720"
    EndSubSection
EndSection
Section "ServerFlags"
    Option "AllowEmptyInput" "on"
    Option "AutoAddDevices" "off"
    Option "DontVTSwitch" "on"
EndSection
CFG
Xorg :1 -config /tmp/xorg/xorg.conf -noreset -nolisten tcp -logfile /tmp/xorg/Xorg.log >/tmp/xorg/xorg.out 2>&1 &
XPID=$!
for i in $(seq 1 20); do
  if [ -S /tmp/.X11-unix/X1 ]; then
    break
  fi
  sleep 0.5
done
if [ ! -S /tmp/.X11-unix/X1 ] || ! kill -0 $XPID 2>/dev/null; then
  echo "XORG_FAILED"
  cat /tmp/xorg/Xorg.log || true
  exit 1
fi
echo "XORG_OK"
export DISPLAY=:1
export WINEPREFIX=/.wine
export WINEDEBUG=-all
# Unity has its own Mono. Wine Mono installs forever here and crashes SPT reflection.
export WINEDLLOVERRIDES="mscoree=d;mshtml=d;winedbg.exe=d"  # a crash exits (Docker restarts it) instead of hanging in the crash debugger
export MESA_LOADER_DRIVER_OVERRIDE=radeonsi
cd /opt/tarkov
echo "WINEBOOT_START"
/wine-tkg-ntsync/bin/wineboot --init
/wine-tkg-ntsync/bin/wineserver -w
echo "WINEBOOT_OK"
exec /wine-tkg-ntsync/bin/wine EscapeFromTarkov.exe -batchmode -noDynamicAI -token=__HEADLESS_PROFILE_ID__ -config="{'BackendUrl':'https://127.0.0.1:6969', 'Version':'live'}"
