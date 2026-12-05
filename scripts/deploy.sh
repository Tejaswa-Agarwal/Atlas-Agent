#!/usr/bin/env bash
# Install or update a dedicated Atlas systemd deployment from a reviewed Git checkout.
set -Eeuo pipefail
umask 077

fail() { printf 'Atlas: %s\n' "$*" >&2; exit 1; }
checkout=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
root=/opt/atlas-managed
environment=/etc/atlas.env
unit=/etc/systemd/system/atlas.service
state=/var/lib/atlas
python=${ATLAS_PYTHON:-python3.12}
action=${1:-check}
if (( $# )); then shift; fi
discord=no
worker=no
mcp=no
while (( $# )); do
    case "$1" in
        --discord) discord=yes ;;
        --worker) worker=yes ;;
        --mcp) mcp=yes ;;
        *) fail "Unknown option $1. Use check, check-updates, install or update with optional --discord, --worker and --mcp." ;;
    esac
    shift
done
git_checkout() { git -c safe.directory="$checkout" -C "$checkout" "$@"; }

if [[ $action == check-updates ]]; then
    git_checkout fetch
    git_checkout log --oneline HEAD..'@{upstream}'
    exit
fi
[[ $action =~ ^(check|install|update)$ ]] || fail "Use check, check-updates, install or update."
[[ $(uname -s) == Linux ]] || fail "This installer supports Linux with systemd."
. /etc/os-release
printf 'OS: %s\n' "${PRETTY_NAME:-Linux}"
command -v "$python" >/dev/null || fail "Install Python 3.12+ or set ATLAS_PYTHON."
"$python" - <<'PY'
import sqlite3
import sys
if sys.version_info < (3, 12):
    sys.exit("Atlas needs Python 3.12+.")
print(f"Python {sys.version.split()[0]}, SQLite {sqlite3.sqlite_version}")
if sqlite3.sqlite_version_info < (3, 35):
    sys.exit("Atlas needs SQLite 3.35+.")
try:
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE VIRTUAL TABLE probe USING fts5(content)")
        db.execute("SELECT json_extract('{\"ok\":1}', '$.ok')")
except sqlite3.Error:
    sys.exit("Atlas needs SQLite with FTS5 and JSON enabled.")
PY
for cmd in node npm git curl tar flock; do
    command -v "$cmd" >/dev/null || fail "Install $cmd before continuing."
done
node -e 'const [major, minor] = process.versions.node.split(".").map(Number); if (!(major === 20 && minor >= 19 || major === 22 && minor >= 12 || major >= 23)) throw Error("Install Node 20.19+ or 22.12+"); console.log("Node " + process.versions.node)'
awk '/^(MemAvailable|SwapFree):/ {print}' /proc/meminfo
df -h /opt
if [[ $action == check ]]; then exit; fi

[[ $EUID == 0 ]] || fail "Run install or update with sudo, preserving the Python and Node paths if needed."
systemctl show-environment >/dev/null || fail "An active systemd system manager is required."
# Hold an exclusive lock from preflight through cutover.
install -d -m 0755 "$root"
exec 9>"$root/.deployment-lock"
flock -n 9 || fail "Another Atlas deployment is running."
revision=$(git_checkout rev-parse HEAD)
[[ -z $(git_checkout status --porcelain --untracked-files=no) ]] || fail "Commit tracked changes before deployment."
if [[ $action == install ]]; then
    [[ ! -e $root/current && ! -L $root/current && ! -e $unit && ! -e $environment && ! -e $state ]] ||
        fail "An installation already exists. Use update for installer-managed deployments or follow the upgrade runbook."
    if systemctl cat atlas.service >/dev/null 2>&1; then
        fail "An atlas.service unit already exists. Follow the upgrade runbook."
    fi
else
    [[ -L $root/current && -f $unit && -f $environment && -d $state ]] || fail "No installer-managed Atlas deployment found."
    [[ -z $(systemctl show atlas -p DropInPaths --value) ]] ||
        fail "This service has custom drop-ins. Follow the upgrade runbook."
    grep -Fxq "EnvironmentFile=$environment" "$unit" || fail "The installed unit uses a different environment file."
    grep -Fxq "WorkingDirectory=$root/current" "$unit" || fail "The installed unit uses a different layout."
    [[ $(grep -Ec '^[[:space:]]*ATLAS_DB_PATH[[:space:]]*=' "$environment") == 1 ]] &&
    grep -Fxq "ATLAS_DB_PATH=$state/atlas.sqlite3" "$environment" || fail "The environment uses a custom database path. Follow the upgrade runbook."
    [[ $revision != $(cat "$root/current/.atlas-revision") ]] || {
        printf 'Atlas already runs the selected revision.\n'
        exit
    }
    if [[ -f $root/current/.discord ]]; then discord=yes; fi
    if [[ -f $root/current/.worker ]]; then worker=yes; fi
    if [[ -f $root/current/.mcp ]]; then mcp=yes; fi
fi

install -d -m 0755 "$root" "$root/releases"
candidate=$(mktemp -d "$root/releases/${revision:0:12}-XXXXXX")
printf 'Preparing Atlas %s in %s\n' "$revision" "$candidate"
git_checkout archive "$revision" | tar --no-same-owner -xf - -C "$candidate"
"$python" -m venv "$candidate/.venv" || fail "Install Python’s venv package."
deps=(-r "$candidate/requirements.txt")
if [[ $discord == yes ]]; then deps+=(-r "$candidate/requirements-discord.txt"); touch "$candidate/.discord"; fi
if [[ $worker == yes ]]; then deps+=(-r "$candidate/requirements-worker.txt"); touch "$candidate/.worker"; fi
if [[ $mcp == yes ]]; then deps+=(-r "$candidate/requirements-mcp.txt"); touch "$candidate/.mcp"; fi
"$candidate/.venv/bin/python" -m pip install "${deps[@]}"
npm ci --ignore-scripts --prefix "$candidate/frontend"
npm run build --prefix "$candidate/frontend"
printf '%s\n' "$revision" > "$candidate/.atlas-revision"
chmod -R a+rX "$candidate"
chmod 0755 "$candidate"

if [[ $action == update ]]; then
    previous=$(readlink -f "$root/current")
    backup=$(mktemp -d "$root/backup-XXXXXXXX")
    cp -p "$unit" "$environment" "$backup/"
    printf '%s\n' "$previous" > "$backup/previous-release"
    systemctl stop atlas
    if ! tar -C "$(realpath "$state")" -czf "$backup/state.tar.gz" .; then
        systemctl start atlas
        fail "Backup failed. Restarted the previous release."
    fi
    printf 'Pre-update backup: %s\n' "$backup"
else
    (set -o noclobber; printf 'ATLAS_DB_PATH=%s/atlas.sqlite3\n' "$state" > "$environment")
fi

ln -s "$candidate" "$candidate/.activate"
mv -Tf "$candidate/.activate" "$root/current"
sed "s|/opt/atlas|$root/current|g" "$candidate/scripts/atlas.service" > "$unit"
chmod 0644 "$unit"
systemctl daemon-reload
systemctl enable --now atlas
for (( retry=0; retry<30; retry++ )); do
    if curl -fsS --max-time 2 http://127.0.0.1:8000/health >/dev/null 2>&1 &&
        curl -fsS --max-time 2 http://127.0.0.1:8000/dashboard/ >/dev/null 2>&1; then
        printf 'Atlas %s is serving on http://127.0.0.1:8000/dashboard/\n' "$revision"
        exit
    fi
    sleep 1
done
systemctl stop atlas
fail "Health verification failed. Check journalctl -u atlas and follow the rollback runbook."
