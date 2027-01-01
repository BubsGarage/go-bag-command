#!/bin/bash
# Go Bag Command @VERSION@ for Mac - installer
# By Hamer Radio Labs / Bub's Garage - contact@bubs-garage.com
# SPDX-License-Identifier: GPL-3.0-or-later
# Free software under the GNU General Public License, version 3 or later, with NO WARRANTY. See the LICENSE file.
#
#   bash gobag-mac-setup.sh              install or update (asks for your password for the system parts)
#   bash gobag-mac-setup.sh --dry-run    show everything it WOULD do, change nothing
#   bash gobag-mac-setup.sh --minimal    only the core: no radio programs, no extras
#   bash gobag-mac-setup.sh --yes        don't ask questions, take the default answer to each
#   bash gobag-mac-setup.sh boot         also start Go Bag Command when you log in   (undo: noboot)
#   bash gobag-mac-setup.sh --uninstall  remove Go Bag Command (keeps your logbook and settings)
#   bash gobag-mac-setup.sh --purge      remove it AND your logbook, settings and backups
#
# For macOS 13 or newer, on Intel and Apple Silicon Macs. On Linux use gobag-public-setup.sh instead.
# (This file is made by mac/build_mac.py from the same gobag.py the Linux edition uses.)
VERSION="@VERSION@"
DIR="$HOME/gobag"
LOG="$HOME/gobag-install.log"
MP="${GOBAG_MACPORTS:-/opt/local}"
MP_VERSION="2.12.7"
APPDIR="$HOME/Applications"
APP="$APPDIR/Go Bag Command.app"
AGENTS="$HOME/Library/LaunchAgents"
DRY=0; YES=0; MINIMAL=0; MODE=install; PURGE=0; BOOT=""

usage() { sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'; }
for a in "$@"; do
  case "$a" in
    --dry-run|-n) DRY=1;;
    --yes|-y) YES=1;;
    --minimal) MINIMAL=1;;
    --uninstall) MODE=uninstall;;
    --purge) MODE=uninstall; PURGE=1;;
    boot) BOOT=boot;;
    noboot) BOOT=noboot;;
    --version) echo "Go Bag Command $VERSION for Mac"; exit 0;;
    --help|-h) usage; exit 0;;
    *) echo "Unknown option: $a"; echo; usage; exit 2;;
  esac
done

if [ "$(uname -s)" != "Darwin" ]; then
  echo "This is the Mac installer, and this computer isn't a Mac. On Linux use gobag-public-setup.sh."; exit 1
fi
if [ "$DRY" = 0 ]; then exec > >(tee -a "$LOG") 2>&1; echo "=== $(date '+%Y-%m-%d %H:%M') Go Bag Command $VERSION Mac installer ==="; fi

OK_LIST=(); FAIL_LIST=(); SKIP_LIST=()
ok()   { OK_LIST+=("$1"); }
fail() { FAIL_LIST+=("$1"); }
skip() { SKIP_LIST+=("$1"); }
say()  { printf '%s\n' "$*"; }
would(){ printf '  [dry run] would: %s\n' "$*"; }
ask_yn() {   # ask_yn "question" default(y/n)   -> 0 for yes
  local def="${2:-n}" ans
  if [ "$YES" = 1 ] || [ ! -t 0 ]; then [ "$def" = y ]; return; fi
  read -r -p "$1 [$( [ "$def" = y ] && echo Y/n || echo y/N )] " ans
  case "${ans:-$def}" in y|Y|yes|YES) return 0;; *) return 1;; esac
}
tmux_bin() { command -v tmux 2>/dev/null || { [ -x "$MP/bin/tmux" ] && echo "$MP/bin/tmux"; }; }

BACKUP_AGENT="$AGENTS/com.bubsgarage.gobag.backup.plist"
LOGIN_AGENT="$AGENTS/com.bubsgarage.gobag.login.plist"

# ---------------------------------------------------------------- uninstall
if [ "$MODE" = uninstall ]; then
  say "Removing Go Bag Command from this account."
  [ "$DRY" = 1 ] && say "(dry run: nothing will be changed)"
  rm_() { if [ "$DRY" = 1 ]; then would "remove $*"; else rm -rf "$@"; fi; }
  T_="$(tmux_bin)"; [ -n "$T_" ] && [ "$DRY" = 0 ] && "$T_" -L gobag kill-server 2>/dev/null
  if [ "$DRY" = 0 ]; then
    launchctl bootout "gui/$(id -u)/com.bubsgarage.gobag.backup" 2>/dev/null
    launchctl bootout "gui/$(id -u)/com.bubsgarage.gobag.login" 2>/dev/null
    pkill -f "$DIR/gobag.py" 2>/dev/null; pkill -f "$DIR/bin/readsb" 2>/dev/null
  fi
  rm_ "$BACKUP_AGENT" "$LOGIN_AGENT" "$APP"
  [ -L "$HOME/Desktop/Go Bag Command.app" ] && rm_ "$HOME/Desktop/Go Bag Command.app"
  for f in gobag gobag.py gobag_mac.py macaudio.py radio_ble.py radio_audio.py sentry_scanner.py sentry_rules.json gobag-start.command gfx-clear.sh tmux.conf oui.txt cwtool cwtool-venv chirp-venv venv macbin bin run __pycache__; do rm_ "$DIR/$f"; done
  if [ "$PURGE" = 1 ]; then
    say "Purge: also removing your Go Bag Command logbook, settings and backups."
    ask_yn "This cannot be undone. Remove $DIR, ~/.config/gobag, ~/.cache/gobag* and ~/Backups/gobag-backup-*?" n && {
      rm_ "$DIR" "$HOME/.config/gobag" "$HOME/.cache/gobag" "$HOME/.cache/gobag.log" "$HOME"/Backups/gobag-backup-*.tar.gz; } || say "Left your files alone."
  else
    say "Your logbook, settings and backups were kept (in $DIR and ~/.config/gobag). Use --purge to remove those too."
  fi
  say "kitty, WSJT-X, Pat, Fldigi, SatDump, FreeDV, JS8Call, Mesh Client, MeshCore and MacPorts were left alone, because other things may use them."
  say "Done."
  exit 0
fi

if [ "$BOOT" = noboot ]; then
  launchctl bootout "gui/$(id -u)/com.bubsgarage.gobag.login" 2>/dev/null
  rm -f "$LOGIN_AGENT"; say "Go Bag Command will no longer start at login."; exit 0
fi

# ---------------------------------------------------------------- what this will do (and why it asks for your password)
cat <<'INTRO'

GO BAG COMMAND FOR MAC - installer
-----------------------------------------
This installs Go Bag Command and the radio programs it works with. It needs the internet, and the first
time it can take 30 minutes or more.
It uses your administrator password (sudo) ONLY to install these, from their own projects:
  1. MacPorts (macports.org), which supplies Python, tmux, Direwolf, gpsd, rtl-sdr and Fldigi.
     It is used instead of Homebrew because Homebrew has dropped support for Intel Macs.
  2. The WSJT-X and Pat installer packages. WSJT-X also raises a shared-memory limit, which it needs to run.
Everything else goes in your own home folder (~/gobag), and Mac apps such as kitty go in Applications.
Go Bag Command collects nothing about you. It only contacts public services
(maps, repeater lists, weather, satellites) when you use a feature that needs them.
Run it again any time to update. Remove it with:  bash gobag-mac-setup.sh --uninstall

INTRO
[ "$DRY" = 1 ] && say "DRY RUN: this only shows what would happen. Nothing is installed or changed."

# ---------------------------------------------------------------- can this Mac do it?
if [ "$(id -u)" = 0 ]; then say "Please run this as your normal user, not as root (it asks for sudo itself)."; exit 1; fi
OSV="$(sw_vers -productVersion)"; OSMAJ="${OSV%%.*}"; ARCH="$(uname -m)"
say "This Mac: macOS $OSV, $([ "$ARCH" = arm64 ] && echo 'Apple Silicon' || echo 'Intel')."
if [ "$OSMAJ" -lt 13 ] 2>/dev/null; then say "Go Bag Command needs macOS 13 or newer."; exit 1; fi
FREE_KB="$(df -Pk "$HOME" 2>/dev/null | awk 'NR==2{print $4}')"
if [ -n "$FREE_KB" ] && [ "$FREE_KB" -lt 6000000 ]; then
  say "Only $((FREE_KB/1024)) MB free. This needs about 6 GB. Free some space and run it again."; [ "$DRY" = 0 ] && exit 1
fi
if ! curl -fsS -m 20 -o /dev/null https://github.com 2>/dev/null; then
  say "Couldn't reach github.com. Check your internet connection."
  if [ "$DRY" = 0 ]; then ask_yn "Try the install anyway? Each download says so if it fails." y || exit 1; fi
fi

# ---------------------------------------------------------------- Apple's command line tools (a compiler and git)
have_clt() { xcode-select -p >/dev/null 2>&1 && xcrun --find clang >/dev/null 2>&1; }
if have_clt; then say "[ok] Apple's command line tools"
elif [ "$DRY" = 1 ]; then would "ask macOS to install Apple's command line tools (a window opens; about 1 GB)"
else
  say "macOS will now offer to install its command line tools (a compiler and git). Click Install in the window that opens."
  say "This waits until that finishes. It can take 10 to 20 minutes."
  xcode-select --install 2>/dev/null
  n=0; until have_clt; do
    sleep 10; n=$((n+1))
    if [ $n -ge 360 ]; then say "The command line tools still aren't there after an hour. Install them with  xcode-select --install  and run this again."; exit 1; fi
  done
  say "[ok] Apple's command line tools"
fi

if [ "$DRY" = 0 ]; then
  say "Asking for your password once, for the system parts..."
  sudo -v || { say "Couldn't get administrator rights, so nothing was installed."; exit 1; }
  ( while true; do sudo -n true 2>/dev/null; sleep 50; kill -0 "$$" 2>/dev/null || exit; done ) &
  SUDO_KEEP=$!; trap 'kill $SUDO_KEEP 2>/dev/null' EXIT
  mkdir -p "$DIR/bin" "$DIR/macbin" "$DIR/docs" "$HOME/.cache/gobag" "$APPDIR" "$AGENTS"
  chmod 700 "$HOME/.cache/gobag"
fi

# ---------------------------------------------------------------- MacPorts
signed_pkg() { pkgutil --check-signature "$1" 2>/dev/null | grep -q "certificate issued by Apple"; }
say "== 1. MacPorts and the core programs"
if [ -x "$MP/bin/port" ]; then say "[ok] MacPorts: already installed"; ok "MacPorts"
else
  case "$OSMAJ" in 13) MPN="13-Ventura";; 14) MPN="14-Sonoma";; 15) MPN="15-Sequoia";; 26) MPN="26-Tahoe";; 27) MPN="27-GoldenGate";; *) MPN="";; esac
  if [ -z "$MPN" ]; then say "This installer doesn't know the MacPorts download for macOS $OSV. Install MacPorts from https://www.macports.org/install.php and run this again."; [ "$DRY" = 0 ] && exit 1; fi
  U="https://github.com/macports/macports-base/releases/download/v$MP_VERSION/MacPorts-$MP_VERSION-$MPN.pkg"
  if [ "$DRY" = 1 ]; then would "download and install MacPorts from $U (after checking Apple's signature on it)"
  else
    T="$(mktemp -d)"; say "Downloading MacPorts $MP_VERSION..."
    if ! curl -fsSL -m 900 -o "$T/MacPorts.pkg" "$U"; then say "Couldn't download MacPorts. Install it from https://www.macports.org/install.php and run this again."; exit 1; fi
    if ! signed_pkg "$T/MacPorts.pkg"; then say "The MacPorts download isn't signed the way it should be, so it was not installed."; exit 1; fi
    sudo installer -pkg "$T/MacPorts.pkg" -target / || { say "The MacPorts install failed."; exit 1; }
    rm -rf "$T"; ok "MacPorts"
  fi
fi
export PATH="$DIR/macbin:$DIR/bin:$MP/bin:$MP/sbin:/usr/local/bin:$PATH"
PORT_SYNCED=0
port_group() {   # port_group "Name" port port ...    each port on its own, so one failure doesn't stop the rest
  local name="$1" p bad=""; shift
  for p in "$@"; do
    if [ "$DRY" = 0 ] && "$MP/bin/port" -q installed "$p" 2>/dev/null | grep -q '(active)'; then continue; fi
    if [ "$DRY" = 1 ]; then would "sudo port install $p      ($name)"; continue; fi
    if [ "$PORT_SYNCED" = 0 ]; then say "Refreshing the list of available programs..."; sudo "$MP/bin/port" -N selfupdate >/dev/null 2>&1 || say "(that had a problem - carrying on)"; PORT_SYNCED=1; fi
    say "Installing $p..."
    sudo "$MP/bin/port" -N install "$p" || bad="$bad $p"
  done
  [ "$DRY" = 1 ] && return 0
  if [ -n "$bad" ]; then fail "$name: couldn't install$bad"; return 1; fi
  say "[ok] $name"; ok "$name"
}
port_group "core (Python and tmux)" python313 tmux
PY="$MP/bin/python3.13"
if [ "$DRY" = 0 ] && ! "$PY" -c 'import curses, ssl, sqlite3' 2>/dev/null; then
  say "Python 3.13 from MacPorts isn't working, and Go Bag Command can't run without it. Stopping. The log is $LOG"; exit 1
fi
if [ "$DRY" = 1 ]; then would "make a private Python environment in $DIR/venv with bleak, sounddevice, pyserial and numpy"
else
  say "Setting up Go Bag Command's own Python parts (Bluetooth, sound, serial ports)..."
  [ -x "$DIR/venv/bin/python3" ] && ! "$DIR/venv/bin/python3" -c pass 2>/dev/null && rm -rf "$DIR/venv"
  [ -x "$DIR/venv/bin/python3" ] || "$PY" -m venv "$DIR/venv" || { say "Couldn't make the Python environment. Stopping."; exit 1; }
  if "$DIR/venv/bin/python3" -m pip install --quiet --disable-pip-version-check --upgrade bleak sounddevice pyserial numpy; then ok "Python parts"
  else say "Some Python parts didn't install (Bluetooth or sound may not work)."; fail "Python parts: pip had a problem (see $LOG)"; fi
fi
VPY="$DIR/venv/bin/python3"
if [ "$DRY" = 0 ]; then     # Sentry Scanner: Apple's Wi-Fi scanning, and the public list of who makes which Wi-Fi gear
  "$VPY" -m pip install --quiet --disable-pip-version-check --upgrade pyobjc-framework-CoreWLAN pyobjc-framework-CoreLocation >"$HOME/.cache/gobag/wifi-parts.log" 2>&1 \
    && ok "Sentry Scanner Wi-Fi parts" || fail "Sentry Scanner Wi-Fi parts (Bluetooth scanning still works)"
  if [ ! -s "$DIR/oui.txt" ]; then
    curl -fsSL -m 90 -A "Mozilla/5.0 (Macintosh)" -o "$DIR/oui.tmp" https://standards-oui.ieee.org/oui/oui.txt 2>/dev/null && grep -q '(hex)' "$DIR/oui.tmp" && mv -f "$DIR/oui.tmp" "$DIR/oui.txt" \
      || { rm -f "$DIR/oui.tmp"; skip "Wi-Fi maker names (the IEEE list didn't download)"; }
  fi
fi

if [ "$MINIMAL" = 0 ]; then
  say "== 2. SDR receiver, GPS, APRS and packet"
  port_group "SDR and GPS" rtl-sdr multimon-ng gpsd
  port_group "Direwolf (APRS and packet)" direwolf
  say "== 3. Fldigi"
  port_group "Fldigi" fldigi
else skip "radio programs and offline library (you chose --minimal)"; fi

# ---------------------------------------------------------------- downloads from GitHub
show_log() { [ -s "$1" ] && { say "  The last lines of $1:"; tail -12 "$1" | sed 's/^/    /'; }; }
gh_asset() {   # gh_asset owner/repo[@tag] 'name-regex'  -> prints "url<TAB>name<TAB>sha256-or-empty" (newest release, or that tag)
  local rel="latest"; case "$1" in *@*) rel="tags/${1#*@}";; esac
  curl -fsSL -m 30 -H "Accept: application/vnd.github+json" "https://api.github.com/repos/${1%@*}/releases/$rel" 2>/dev/null | "$PY" -c '
import json, re, sys
try:
    d = json.load(sys.stdin)
except ValueError:
    sys.exit(0)
for a in d.get("assets") or []:
    if re.search(sys.argv[1], a["name"]):
        print("\t".join((a["browser_download_url"], a["name"], (a.get("digest") or "").replace("sha256:", ""))))
        break' "$2"
}
sha_of() { shasum -a 256 "$1" | cut -d' ' -f1; }
gh_get() {   # gh_get "Label" owner/repo 'regex' folder  -> sets GOT to the file, after checking it. 1 = no
  local label="$1" info url name sum
  GOT=""; info="$(gh_asset "$2" "$3")"
  if [ -z "$info" ]; then say "$label: couldn't find a Mac download. See github.com/${2%@*}/releases"; fail "$label: no download found (github.com/${2%@*}/releases)"; return 1; fi
  url="$(printf '%s' "$info" | cut -f1)"; name="$(printf '%s' "$info" | cut -f2)"; sum="$(printf '%s' "$info" | cut -f3)"
  say "$label: downloading $name"
  if ! curl -fsSL -m 900 -o "$4/$name" "$url"; then say "$label: the download failed."; fail "$label: download failed"; return 1; fi
  if [ -z "$sum" ]; then
    say "$label: GitHub gave no checksum for this file. Its SHA-256 is $(sha_of "$4/$name")"
    ask_yn "Use it anyway?" n || { skip "$label (no checksum to check it against)"; return 1; }
  elif [ "$(sha_of "$4/$name")" != "$sum" ]; then
    say "$label: the downloaded file does NOT match its published checksum. Not using it."; fail "$label: checksum mismatch"; return 1
  else say "$label: checksum matches."; fi
  GOT="$4/$name"
}
wrapper() {   # wrapper NAME /path/to/program   - a small script in macbin that starts it
  printf '#!/bin/sh\nexec "%s" "$@"\n' "$2" > "$DIR/macbin/$1"; chmod 755 "$DIR/macbin/$1"
}

runs_here() {   # does this app have a version for this Mac's processor? (yes if we can't tell)
  local x a; x="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleExecutable' "$1/Contents/Info.plist" 2>/dev/null)"
  a="$(lipo -archs "$1/Contents/MacOS/$x" 2>/dev/null)"
  [ -z "$a" ] && return 0
  case " $a " in *" $ARCH "*) return 0;; *" x86_64 "*) [ "$ARCH" = arm64 ] && arch -x86_64 /usr/bin/true 2>/dev/null;; *) return 1;; esac
}
signed_app() { codesign --verify --deep "$1" 2>/dev/null && codesign -dvv "$1" 2>&1 | grep -q 'Authority=Developer ID Application'; }
dmg_copy() {   # dmg_copy "Label" image.dmg folder [signed]   - copy the app in a disk image to Applications
  local A N
  mkdir -p "$3/mnt"
  # "Y" answers a licence page, if the image has one
  if ! { echo Y | PAGER="cat" hdiutil attach -nobrowse -readonly -mountpoint "$3/mnt" "$2" >/dev/null 2>&1 || diskutil image attach --readOnly --nobrowse --mountPoint "$3/mnt" "$2" >/dev/null 2>&1; }; then
    say "$1: macOS couldn't open the downloaded disk image."; fail "$1: couldn't open its disk image"; return 1
  fi
  A="$(find "$3/mnt" -maxdepth 2 -type d -name '*.app' 2>/dev/null | head -1)"; N="$(basename "$A")"
  if [ -z "$A" ]; then say "$1: there was no app in the download."; fail "$1: no app in the download"
  elif ! runs_here "$A"; then say "$1: this version doesn't run on this Mac's processor, so it wasn't installed."; skip "$1 (no version for this Mac's processor)"
  elif [ "${4:-}" = signed ] && ! signed_app "$A"; then say "$1: the app isn't signed by a registered Apple developer, so it wasn't installed."; fail "$1: signature check failed"
  elif ditto "$A" "/Applications/$N" 2>/dev/null || sudo ditto "$A" "/Applications/$N"; then say "[ok] $1"; ok "$1"
  else say "$1: couldn't copy it to Applications."; fail "$1: couldn't copy it to Applications"; fi
  hdiutil detach "$3/mnt" >/dev/null 2>&1 || diskutil eject "$3/mnt" >/dev/null 2>&1 || hdiutil detach -force "$3/mnt" >/dev/null 2>&1
}
dmg_app() {   # dmg_app "Label" owner/repo[@tag] 'regex'
  local T; T="$(mktemp -d)"
  if gh_get "$1" "$2" "$3" "$T"; then dmg_copy "$1" "$GOT" "$T"; fi
  rm -rf "$T"
}
# The official MeshCore app comes from its author's own site, which has no checksums: Apple's developer signature is checked instead.
MESHCORE_URL="https://files.liamcottle.net/MeshCore/"
meshcore_find() {   # prints the address of the newest Mac disk image
  "$PY" - "$MESHCORE_URL" <<'MCPY'
import re, subprocess, sys
from urllib.parse import urljoin
def get(u):
    return subprocess.run(["curl", "-fsSL", "-m", "40", u], capture_output=True, text=True).stdout
top = sys.argv[1]
vers = sorted({tuple(int(x) for x in v.split(".")) for v in re.findall(r'href="[^"]*?v(\d+\.\d+\.\d+)/"', get(top))}, reverse=True)
for v in vers[:4]:                                    # a brand-new version may not have its Mac file yet
    folder = "%sv%d.%d.%d/" % ((top,) + v)
    m = re.search(r'href="([^"]*macos[^"]*\.dmg)"', get(folder), re.I)
    if m:
        print(urljoin(folder, m.group(1)))
        break
MCPY
}
meshcore_install() {
  local T U
  if have_app 'MeshCore*.app'; then say "[ok] MeshCore: already installed"; ok "MeshCore"; return 0; fi
  if [ "$DRY" = 1 ]; then would "ask whether to install the official MeshCore app from files.liamcottle.net (default yes)"; return 0; fi
  ask_yn "Install the official MeshCore app (messaging for MeshCore radios)?" y || { skip "MeshCore - run this installer again to add it"; return 0; }
  U="$(meshcore_find)"
  if [ -z "$U" ]; then say "MeshCore: couldn't find its Mac download. See meshcore.io"; fail "MeshCore: no download found (meshcore.io)"; return 0; fi
  T="$(mktemp -d)"; say "MeshCore: downloading $(basename "$U")"
  if curl -fsSL -m 600 -o "$T/meshcore.dmg" "$U"; then dmg_copy "MeshCore" "$T/meshcore.dmg" "$T" signed
  else say "MeshCore: the download failed."; fail "MeshCore: download failed"; fi
  rm -rf "$T"
}
have_app() { find /Applications "$HOME/Applications" -maxdepth 2 -iname "$1" 2>/dev/null | grep -q .; }

say "== 4. kitty (the terminal Go Bag Command opens in)"
if [ -d /Applications/kitty.app ]; then say "[ok] kitty: already installed"; ok "kitty"
elif [ "$OSMAJ" -lt 14 ]; then say "kitty needs macOS 14 or newer, so Go Bag Command will open in Terminal (plainer logos)."; skip "kitty (needs macOS 14)"
elif [ "$DRY" = 1 ]; then would "download kitty from github.com/kovidgoyal/kitty, check its checksum, and put it in Applications"
else
  T="$(mktemp -d)"
  dmg_app "kitty" kovidgoyal/kitty '^kitty-[0-9.]+\.dmg$'
fi

pkg_from_github() {   # pkg_from_github "Label" owner/repo 'regex'   (checked against GitHub's checksum; WSJT-X and Pat don't sign their packages)
  local T; T="$(mktemp -d)"
  if gh_get "$1" "$2" "$3" "$T"; then
    if sudo installer -pkg "$GOT" -target /; then ok "$1"
    else fail "$1: its installer reported an error"; fi
  fi
  rm -rf "$T"
}
find_jt9() { find /Applications "$HOME/Applications" -maxdepth 6 -type f -name jt9 2>/dev/null | head -1; }
find_pat() { local p; for p in /usr/local/bin/pat /opt/homebrew/bin/pat; do [ -x "$p" ] && { echo "$p"; return; }; done; }
if [ "$MINIMAL" = 0 ]; then
  say "== 5. WSJT-X (its decoders run the FT8, FT4 and WSPR screens)"
  if [ -n "$(find_jt9)" ]; then say "[ok] WSJT-X: already installed"; ok "WSJT-X"
  elif [ "$DRY" = 1 ]; then would "download WSJT-X from github.com/WSJTX/wsjtx, check it, and install it"
  else pkg_from_github "WSJT-X" WSJTX/wsjtx "$([ "$ARCH" = arm64 ] && echo arm64 || echo x86_64)-macOS\\.pkg\$"; fi
  if [ "$DRY" = 0 ]; then
    J="$(find_jt9)"
    if [ -n "$J" ]; then wrapper jt9 "$J"; [ -f "$(dirname "$J")/wsprd" ] && wrapper wsprd "$(dirname "$J")/wsprd"; fi
  fi
  say "== 6. Pat (Winlink email over radio)"
  if [ -n "$(find_pat)" ]; then say "[ok] Pat: already installed"; ok "Pat"
  elif [ "$DRY" = 1 ]; then would "download Pat from github.com/la5nta/pat, check its checksum, and install it"
  elif [ "$ARCH" = arm64 ] && ! arch -x86_64 /usr/bin/true 2>/dev/null; then
    say "Pat is made for Intel Macs, so on this Mac it needs Apple's Rosetta. Run  softwareupdate --install-rosetta  and then this installer again."; skip "Pat (needs Rosetta)"
  else pkg_from_github "Pat" la5nta/pat 'darwin.*\.pkg$'; fi
  P="$(find_pat)"
  if [ "$DRY" = 0 ] && [ -n "$P" ]; then     # keep Pat's settings and mail where Go Bag Command looks for them
    printf '#!/bin/sh\nexport XDG_CONFIG_HOME="$HOME/.config" XDG_DATA_HOME="$HOME/.local/share" XDG_STATE_HOME="$HOME/.local/state"\nexec "%s" "$@"\n' "$P" > "$DIR/macbin/pat"; chmod 755 "$DIR/macbin/pat"
  fi
fi

# CHIRP (programs radios): newest CHIRP-next, in its own Python environment
CHIRP_UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"
chirp_get() {   # chirp_get URL FILE [SECONDS]
  [ "$(curl -sSL -m "${3:-60}" -A "$CHIRP_UA" -e "https://archive.chirpmyradio.com/chirp_next/" -o "$2" -w '%{http_code}' "$1" 2>/dev/null)" = 200 ] && [ -s "$2" ]
}
chirp_install() {
  local T V="" SRC LOGF="$HOME/.cache/gobag/chirp-install.log"
  if [ -d /Applications/CHIRP.app ] || [ -d "$HOME/Applications/CHIRP.app" ]; then say "[ok] CHIRP: using the CHIRP app you already have"; ok "CHIRP"; return 0; fi
  if [ "$DRY" = 1 ]; then would "install CHIRP (from archive.chirpmyradio.com, or its source on GitHub) in $DIR/chirp-venv"; return 0; fi
  if [ -x "$DIR/chirp-venv/bin/chirp" ] && [ "${GBC_UPDATE_CHIRP:-0}" != 1 ]; then say "[ok] CHIRP: already installed (to update it: GBC_UPDATE_CHIRP=1 bash gobag-mac-setup.sh)"; ok "CHIRP"; return 0; fi
  T="$(mktemp -d)"; SRC="git+https://github.com/kk7ds/chirp.git"
  chirp_get https://archive.chirpmyradio.com/chirp_next/ "$T/list.html" 40 && V="$(grep -o 'next-[0-9]\{8\}' "$T/list.html" | sort -u | tail -1 | cut -d- -f2)"
  if [ -n "$V" ] && chirp_get "https://archive.chirpmyradio.com/chirp_next/next-$V/chirp-$V-py3-none-any.whl" "$T/chirp-$V-py3-none-any.whl" 300; then SRC="$T/chirp-$V-py3-none-any.whl"; fi
  say "CHIRP: installing (a few minutes)..."
  [ -x "$DIR/chirp-venv/bin/python3" ] || "$PY" -m venv "$DIR/chirp-venv" >"$LOGF" 2>&1
  if "$DIR/chirp-venv/bin/python3" -m pip install --quiet --disable-pip-version-check --upgrade wxPython yattag "$SRC" >>"$LOGF" 2>&1 && [ -x "$DIR/chirp-venv/bin/chirp" ]; then ok "CHIRP"
  else say "CHIRP: the install didn't finish. You can get the Mac app from chirpmyradio.com instead; put it in Applications and Go Bag Command finds it."; fail "CHIRP: install failed (see $LOGF)"; fi
  rm -rf "$T"
}
[ "$MINIMAL" = 0 ] && { say "== 7. CHIRP (programs your radios)"; chirp_install; }

# CW Station: the decoder and rig engine from "ZBM2 CW Tool" by Deric Knight (KO6EJV), MIT license.
CW_VERSION="@CW_VERSION@"
CW_SHA256="@CW_SHA256@"
cw_install() {
  local T HAVE LOGF="$HOME/.cache/gobag/cwtool-install.log"
  if [ "$DRY" = 1 ]; then would "download ZBM2 CW Tool $CW_VERSION (github.com/ko6ejv/zbm2-cw-tool, MIT licence) and set up its Python environment"; return 0; fi
  HAVE="$(sed -n "s/^__version__ *= *['\"]\([^'\"]*\)['\"].*/\1/p" "$DIR/cwtool/config.py" 2>/dev/null | head -1)"
  if [ ! -f "$DIR/cwtool/engine.py" ] || [ "$HAVE" != "$CW_VERSION" ]; then
    T="$(mktemp -d)"
    if ! curl -fsSL -m 180 -o "$T/cw.tgz" "https://github.com/ko6ejv/zbm2-cw-tool/archive/refs/tags/v$CW_VERSION.tar.gz"; then say "CW Station: couldn't download the CW engine."; fail "CW Station: download failed"; rm -rf "$T"; return 0; fi
    if [ "$(sha_of "$T/cw.tgz")" != "$CW_SHA256" ]; then say "CW Station: the download doesn't match the checksum this release expects, so it was not used."; fail "CW Station: checksum mismatch"; rm -rf "$T"; return 0; fi
    tar -xzf "$T/cw.tgz" -C "$T" && rm -rf "$DIR/cwtool" && mkdir -p "$DIR/cwtool" && cp -R "$T"/zbm2-cw-tool-*/. "$DIR/cwtool/"
    rm -rf "$T"
  fi
  if ! "$DIR/cwtool-venv/bin/python3" -c "import numpy, onnxruntime, sounddevice, serial" >/dev/null 2>&1; then
    say "CW Station: installing its Python parts (one time, a few minutes)..."
    if "$PY" -m venv "$DIR/cwtool-venv" >"$LOGF" 2>&1 && "$DIR/cwtool-venv/bin/python3" -m pip install --quiet --disable-pip-version-check numpy onnxruntime sounddevice pyserial >>"$LOGF" 2>&1; then ok "CW Station"
    else fail "CW Station: Python parts failed (see $LOGF)"; fi
  else ok "CW Station"; fi
}
[ "$MINIMAL" = 0 ] && { say "== 8. CW Station"; cw_install; }

# FT8 transmit encoder (ft8_lib, MIT licence), built here
FT8_COMMIT="@FT8_COMMIT@"
ft8_install() {
  local T LOGF="$HOME/.cache/gobag/ft8lib-build.log"
  local CF="-O3 -DHAVE_STPCPY -D_DARWIN_C_SOURCE -I."     # _DARWIN_C_SOURCE: without it a Mac hides snprintf from its decoder
  if [ "$DRY" = 1 ]; then would "build the FT8 transmit encoder from github.com/kgoba/ft8_lib"; return 0; fi
  if [ -x "$DIR/bin/gen_ft8" ]; then say "[ok] FT8 encoder"; ok "FT8 encoder"; return 0; fi
  T="$(mktemp -d)"
  if curl -fsSL -m 120 "https://github.com/kgoba/ft8_lib/archive/$FT8_COMMIT.tar.gz" | tar -xz -C "$T" && ( cd "$T"/ft8_lib-* && make gen_ft8 CFLAGS="$CF" ) >"$LOGF" 2>&1; then
    cp "$T"/ft8_lib-*/gen_ft8 "$DIR/bin/"; ok "FT8 encoder"
    # the spare decoder, used only when WSJT-X's isn't there. Sending works without it.
    ( cd "$T"/ft8_lib-* && make decode_ft8 CFLAGS="$CF" ) >>"$LOGF" 2>&1 && cp "$T"/ft8_lib-*/decode_ft8 "$DIR/bin/"
  else say "FT8: couldn't build the transmit encoder (you can still receive)."; show_log "$LOGF"; fail "FT8 encoder: build failed (see $LOGF)"; fi
  rm -rf "$T"
}
[ "$MINIMAL" = 0 ] && { say "== 9. FT8 encoder"; ft8_install; }

# ---------------------------------------------------------------- optional programs
READSB_COMMIT="@READSB_COMMIT@"
readsb_install() {
  local T LOGF="$HOME/.cache/gobag/readsb-build.log"
  if [ "$DRY" = 1 ]; then would "ask whether to build the aircraft tracker (readsb, from github.com/wiedehopf/readsb) - default yes"; return 0; fi
  if [ -x "$DIR/bin/readsb" ]; then say "[ok] Aircraft tracker (readsb): already installed"; ok "Aircraft tracker"; return 0; fi
  ask_yn "Install the aircraft tracker (readsb) for the Aircraft Radar screen? Needs an RTL-SDR and a 1090 MHz antenna." y || { skip "aircraft tracker - run this installer again to add it"; return 0; }
  port_group "aircraft tracker parts" pkgconfig zstd ncurses || return 0
  say "Building the aircraft tracker (a few minutes)..."
  T="$(mktemp -d)"
  if curl -fsSL -m 180 "https://github.com/wiedehopf/readsb/archive/$READSB_COMMIT.tar.gz" | tar -xz -C "$T" \
     && ( cd "$T"/readsb-* && sed -i.bak "s/ -Werror -/ -/" Makefile && CPATH="$MP/include" LIBRARY_PATH="$MP/lib" PKG_CONFIG_PATH="$MP/lib/pkgconfig" make -j2 RTLSDR=yes RTLSDR_PREFIX="$MP" readsb ) >"$LOGF" 2>&1; then
    cp "$T"/readsb-*/readsb "$DIR/bin/"; ok "Aircraft tracker"
  else say "The aircraft tracker didn't build."; show_log "$LOGF"; fail "Aircraft tracker: build failed (see $LOGF)"; fi
  rm -rf "$T"
}
# Weather balloon decoder: RS by rs1729 (GPL-3.0), built here from github.com/rs1729/RS
SONDE_COMMIT="a22dac05483e2375eb7713650472a7de0f7d0ab2"
sonde_install() {
  local LOGF="$HOME/.cache/gobag/sonde-build.log"
  if [ "$DRY" = 1 ]; then would "ask whether to build the weather balloon decoder (RS, from github.com/rs1729/RS) - default yes"; return 0; fi
  if [ "$(cat "$DIR/bin/sonde/version" 2>/dev/null)" = "$SONDE_COMMIT" ]; then say "[ok] Weather balloon decoder: already installed"; ok "Weather balloon decoder"; return 0; fi
  ask_yn "Install the weather balloon decoder, to hear weather balloons off the air with an RTL-SDR (no internet needed)?" y || { skip "weather balloon decoder - run this installer again to add it"; return 0; }
  say "Building the weather balloon decoder (about a minute)..."
  sonde_build >"$LOGF" 2>&1 && ok "Weather balloon decoder" || { say "The weather balloon decoder didn't build. Balloons from the internet still work."; show_log "$LOGF"; fail "Weather balloon decoder: build failed (see $LOGF)"; }
}
sonde_build() {
  local T P CF="-O3 -w"; T="$(mktemp -d)"; rm -rf "$DIR/bin/sonde.new"; mkdir -p "$DIR/bin/sonde.new"
  # fetched by its exact commit, which git itself checks; then compiled here
  if git -C "$T" init -q && git -C "$T" fetch -q --depth 1 https://github.com/rs1729/RS "$SONDE_COMMIT" && git -C "$T" checkout -q FETCH_HEAD && [ "$(git -C "$T" rev-parse HEAD)" = "$SONDE_COMMIT" ] && (
      for P in rs41mod dfm09mod m10m20mod lms6Xmod imet54mod meisei100mod mp3h1mod mts01mod cf06ht03mod; do
        cc $CF -I "$T/demod/mod" -o "$DIR/bin/sonde.new/$P" "$T/demod/mod/$P.c" "$T/demod/mod/demod_mod.c" "$T/demod/mod/bch_ecc_mod.c" -lm || exit 1; done
      cc $CF -o "$DIR/bin/sonde.new/dft_detect" "$T/scan/dft_detect.c" -lm && cc $CF -o "$DIR/bin/sonde.new/imet4iq" "$T/imet/imet4iq.c" -lm \
      && cp "$T/LICENSE" "$DIR/bin/sonde.new/" && echo "$SONDE_COMMIT" > "$DIR/bin/sonde.new/version" ) ; then
    rm -rf "$DIR/bin/sonde"; mv "$DIR/bin/sonde.new" "$DIR/bin/sonde"; rm -rf "$T"
  else rm -rf "$T" "$DIR/bin/sonde.new"; return 1; fi
}
kiwix_install() {
  local T A; A="$([ "$ARCH" = arm64 ] && echo arm64 || echo x86_64)"
  if [ "$DRY" = 1 ]; then would "download kiwix-tools (the offline library server) from download.kiwix.org"; return 0; fi
  if [ -x "$DIR/bin/kiwix-serve" ]; then say "[ok] Offline library (kiwix-tools)"; ok "Offline library"; return 0; fi
  T="$(mktemp -d)"
  if curl -fsSL -m 300 -o "$T/k.tgz" "https://download.kiwix.org/release/kiwix-tools/kiwix-tools_macos-$A.tar.gz" 2>/dev/null && tar -xzf "$T/k.tgz" -C "$T" 2>/dev/null && ls "$T"/*/kiwix-serve >/dev/null 2>&1; then
    say "kiwix-tools: downloaded over https (SHA-256 $(sha_of "$T/k.tgz"))."
    cp "$T"/*/kiwix-serve "$DIR/bin/"; ok "Offline library"
  else say "Offline library: couldn't get kiwix-tools for this Mac, so it was skipped."; skip "Offline library (no kiwix-tools download for this Mac)"; fi
  rm -rf "$T"
}
if [ "$MINIMAL" = 0 ]; then say "== 10. Aircraft tracker, weather balloons and offline library"; readsb_install; sonde_install; kiwix_install; fi

extra_app() {   # extra_app "Label" 'App*.app' owner/repo[@tag] 'regex' "Question?"
  if have_app "$2"; then say "[ok] $1: already installed"; ok "$1"
  elif [ "$DRY" = 1 ]; then would "ask whether to install $1 from github.com/${3%@*} (default yes)"
  elif ask_yn "$5" y; then dmg_app "$1" "$3" "$4"
  else skip "$1 - run this installer again to add it"; fi
}
if [ "$MINIMAL" = 0 ]; then
  say "== 11. More radio apps"
  extra_app "SatDump" 'SatDump*.app' SatDump/SatDump "^SatDump-macOS-$([ "$ARCH" = arm64 ] && echo Silicon || echo Intel)\\.dmg\$" "Install SatDump (weather-satellite decoding)?"
  extra_app "FreeDV" 'FreeDV*.app' drowe67/freedv-gui '^FreeDV-[0-9.]+\.dmg$' "Install FreeDV (digital voice on HF)?"
  if [ "$ARCH" = arm64 ]; then
    extra_app "JS8Call" 'JS8Call*.app' JS8Call-improved/JS8Call-improved '(?i)^js8call.*\.dmg$' "Install JS8Call (keyboard messaging)?"
  elif [ "$OSMAJ" -ge 14 ]; then     # JS8Call's own project points Intel Macs to this build; 3.0.3 is the last one for Intel
    extra_app "JS8Call" 'JS8Call*.app' Chris-AC9KH/JS8Call-improved@v3.0.3 '(?i)\.dmg$' "Install JS8Call 3.0.3 (keyboard messaging; the last version for Intel Macs)?"
  else say "JS8Call needs macOS 14 or newer."; skip "JS8Call (needs macOS 14)"; fi
  extra_app "Mesh Client" 'Mesh-client*.app' Colorado-Mesh/mesh-client "^Mesh-client-[0-9.]+$([ "$ARCH" = arm64 ] && echo '-arm64')\\.dmg\$" "Install Mesh Client (Meshtastic, MeshCore and Reticulum radios in one app)?"
  meshcore_install
fi

if [ "$DRY" = 1 ]; then
  say "== 12. Go Bag Command itself"
  would "put the program in $DIR and \"Go Bag Command\" in $APPDIR, with a shortcut on the Desktop"
  would "download the US map data (about 30 MB) and the satellite list"
  exit 0
fi

# ---------------------------------------------------------------- Go Bag Command itself
say "== 12. Go Bag Command"
T_="$(tmux_bin)"; [ -n "$T_" ] && "$T_" -L gobag kill-server 2>/dev/null
pkill -f "$DIR/gobag.py --bt-hub" 2>/dev/null
@FILES@
chmod 755 "$DIR/gobag.py"

wrapper_py() { printf '#!/bin/sh\nexec "%s" "%s/macaudio.py" %s "$@"\n' "$VPY" "$DIR" "$1" > "$DIR/macbin/$1"; chmod 755 "$DIR/macbin/$1"; }
wrapper_py paplay; wrapper_py parec
[ -x "/Applications/SatDump.app/Contents/MacOS/satdump" ] && wrapper satdump "/Applications/SatDump.app/Contents/MacOS/satdump"

cat > "$DIR/macbin/espeak-ng" <<'SPEAKEOF'
#!/bin/sh
# The joke alarm asks espeak-ng for a voice and wants a WAV file back. A Mac has its own voice.
for t in "$@"; do :; done
W="$(mktemp -d)" || exit 1
/usr/bin/say -o "$W/v.wav" --file-format=WAVE --data-format=LEI16@22050 -- "$t" && cat "$W/v.wav"
R=$?; rm -rf "$W"; exit $R
SPEAKEOF
# If Go Bag Command goes away, a band scan must stop too, so the SDR is free again (Linux does this by itself).
cat > "$DIR/macbin/rtl_power" <<PWREOF
#!/bin/sh
PP=\$PPID; ME=\$\$
( while kill -0 "\$PP" 2>/dev/null && kill -0 "\$ME" 2>/dev/null; do sleep 2; done; kill "\$ME" 2>/dev/null ) >/dev/null 2>&1 </dev/null &
exec "$MP/bin/rtl_power" "\$@"
PWREOF
[ -x "$MP/bin/rtl_power" ] || rm -f "$DIR/macbin/rtl_power"
chmod 755 "$DIR"/macbin/* 2>/dev/null

# "~/gobag/gobag" from a Terminal window:  gobag doctor | gobag gps | gobag --reset-password
cat > "$DIR/gobag" <<'CLIEOF'
#!/bin/bash
D="$HOME/gobag"
case "$1" in
  doctor|gps|gps-start) exec "$D/venv/bin/python3" "$D/gobag_mac.py" "$@";;
  "") exec "$D/gobag-start.command";;
  *) exec "$D/venv/bin/python3" "$D/gobag.py" "$@";;
esac
CLIEOF
chmod 755 "$DIR/gobag"

cat > "$DIR/gobag-start.command" <<'STARTEOF'
#!/bin/bash
# Starts Go Bag Command with tabs along the bottom. Opening it again reconnects to the tabs that are already running.
D="$HOME/gobag"; PY="$D/venv/bin/python3"
export PATH="$D/macbin:$D/bin:@MP@/bin:@MP@/sbin:/usr/local/bin:$PATH" LANG="${LANG:-en_US.UTF-8}" BASH_SILENCE_DEPRECATION_WARNING=1
mkdir -p "$HOME/.cache/gobag"; printf '%s' "$KITTY_LISTEN_ON" > "$HOME/.cache/gobag/kitty-socket"
"$PY" "$D/gobag_mac.py" gps-start >> "$HOME/.cache/gobag.log" 2>&1 &
MENU="cd ~; while true; do '$PY' '$D/gobag.py'; [ \$? -eq 0 ] && break; echo; read -t 10 -p 'The menu stopped with an error (see above). Restarting in 10 seconds, or press Enter now. ' x; done"
# log in first (old-terminal style) - every time Go Bag Command is opened
"$PY" "$D/gobag.py" --lock --boot
if command -v tmux >/dev/null 2>&1; then
  exec tmux -u -L gobag -f "$D/tmux.conf" new-session -A -s gobag -n MENU "$MENU"
else
  exec "$PY" "$D/gobag.py"
fi
STARTEOF
sed -i.bak "s|@MP@|$MP|g" "$DIR/gobag-start.command" && rm -f "$DIR/gobag-start.command.bak"
chmod 755 "$DIR/gobag-start.command" "$DIR/gfx-clear.sh"

# the app you double-click
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cat > "$APP/Contents/Info.plist" <<PLEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Go Bag Command</string>
<key>CFBundleDisplayName</key><string>Go Bag Command</string>
<key>CFBundleIdentifier</key><string>com.bubsgarage.gobag</string>
<key>CFBundleVersion</key><string>$VERSION</string>
<key>CFBundleShortVersionString</key><string>$VERSION</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleExecutable</key><string>go-bag-command</string>
<key>CFBundleIconFile</key><string>gobag</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>LSUIElement</key><true/>
</dict></plist>
PLEOF
cat > "$APP/Contents/MacOS/go-bag-command" <<'APPEOF'
#!/bin/bash
# Opens Go Bag Command in kitty, full screen (or in Terminal if kitty isn't there).
D="$HOME/gobag"; K=/Applications/kitty.app; S="$HOME/.cache/gobag/kitty.sock"
if [ ! -d "$K" ]; then exec /usr/bin/open -a Terminal "$D/gobag-start.command"; fi
if /usr/bin/pgrep -u "$(id -u)" -f 'MacOS/kitty .*Go Bag Command' >/dev/null; then exec /usr/bin/open -a "$K"; fi
mkdir -p "$HOME/.cache/gobag"; rm -f "$S"
exec /usr/bin/open -n -a "$K" --args --start-as=fullscreen "--title=Go Bag Command" "--listen-on=unix:$S" \
  -o allow_remote_control=socket-only -o font_family=Menlo -o font_size=14 -o hide_window_decorations=yes -o confirm_os_window_close=0 \
  -o "background=#000000" -o window_padding_width=0 -o enable_audio_bell=no -o remember_window_size=no -o shell_integration=disabled \
  -o macos_option_as_alt=yes -o macos_traditional_fullscreen=yes -o macos_quit_when_last_window_closed=yes "$D/gobag-start.command"
APPEOF
chmod 755 "$APP/Contents/MacOS/go-bag-command"
/usr/bin/base64 --decode > "$APP/Contents/Resources/gobag.icns" <<'ICNSEOF'
@ICNS@
ICNSEOF
touch "$APP"
[ -e "$HOME/Desktop/Go Bag Command.app" ] || ln -s "$APP" "$HOME/Desktop/Go Bag Command.app" 2>/dev/null

if [ "$BOOT" = boot ]; then
  cat > "$LOGIN_AGENT" <<LAEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.bubsgarage.gobag.login</string>
<key>ProgramArguments</key><array><string>/usr/bin/open</string><string>-a</string><string>$APP</string></array>
<key>RunAtLoad</key><true/>
</dict></plist>
LAEOF
  say "Go Bag Command will start at login."
fi

say "Maps: checking US map data (about 30 MB, downloaded the first time only)..."
for n in 1 2 3; do     # the map servers are sometimes busy: what arrived is kept, and only a complete set stops the retries
  M="$("$VPY" "$DIR/gobag.py" --build-mapdata --if-missing 2>&1 | tail -1)"; say "$M"
  case "$M" in *"not available"*|*"couldn't download"*) [ $n -lt 3 ] && { say "Trying the missing map parts again in 20 seconds..."; sleep 20; };; *) break;; esac
done
case "$M" in *"not available"*|*"couldn't download"*) fail "Map data: some parts didn't download (run this installer again later to get them)";; esac
PYTHONPATH="$DIR" "$VPY" - <<'PYEND'
import os, sys
sys.argv = ["x"]
src = open(os.path.expanduser("~/gobag/gobag.py"), encoding="utf-8").read().replace('if __name__ == "__main__":', "if False:")
exec(src)
try:
    r = fetch_tle()
    print("Satellite data: %d satellites ready." % r["n"] if r["n"] else "Satellite data: not downloaded now. Press U inside the screen later.")
except Exception as ex:
    print("Satellite data: could not download now (%s). Press U inside the screen later." % ex)
PYEND

say ""
say "=============== WHAT HAPPENED ==============="
[ ${#OK_LIST[@]} -gt 0 ] && { say "Ready:"; for x in "${OK_LIST[@]}"; do say "  [ok] $x"; done; }
[ ${#SKIP_LIST[@]} -gt 0 ] && { say "Skipped:"; for x in "${SKIP_LIST[@]}"; do say "  [--] $x"; done; }
[ ${#FAIL_LIST[@]} -gt 0 ] && { say "Didn't work (everything else still does):"; for x in "${FAIL_LIST[@]}"; do say "  [!!] $x"; done; }
say ""
say "Done. Open \"Go Bag Command\" from the Desktop, or press Cmd+Space and type Go Bag."
say "The first time, macOS asks whether kitty may use the microphone (that is the radio's sound) and Bluetooth. Say yes to both."
say "Sentry Scanner also asks for your location: macOS wants that before it shows Wi-Fi names. Go Bag Command doesn't use the location itself."
say "To check what works on this Mac:  ~/gobag/gobag doctor"
say "This log: $LOG"
