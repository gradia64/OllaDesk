#!/bin/bash
# Installa dist/olladesk-<versione>-1.noarch.rpm in container Fedora e openSUSE
# (con le dipendenze dai loro repository) e controlla che l'app parta.
#
# Uso: scripts/test-rpm.sh [immagine...]
#      (predefinite: fedora:43 opensuse/tumbleweed opensuse/leap:16.0)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' olladesk/__init__.py)"
RPM="dist/olladesk-$VERSION-1.noarch.rpm"
[ -f "$RPM" ] || { echo "manca $RPM: esegui prima scripts/build-rpm.sh" >&2; exit 1; }
[ "$#" -gt 0 ] || set -- fedora:43 opensuse/tumbleweed opensuse/leap:16.0

for image in "$@"; do
    echo "=== $image"
    docker run --rm -v "$ROOT/dist":/dist:ro "$image" sh -euc '
        rpm=/dist/$(basename "$1")
        if command -v dnf >/dev/null; then
            dnf -q -y install "$rpm" >/dev/null 2>&1
        else
            zypper -q --gpg-auto-import-keys refresh >/dev/null
            # pacchetto locale non firmato (la firma è il .sig della release)
            zypper -q -n --no-gpg-checks install --allow-unsigned-rpm "$rpm" >/dev/null
        fi
        test "$(cat /usr/share/olladesk/olladesk/_packaging)" = rpm
        test -x /usr/bin/olladesk
        # l app deve arrivare all event loop: timeout (124) = avviata e viva
        set +e
        QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME="$(mktemp -d)" timeout 8 olladesk
        rc=$?
        set -e
        if [ "$rc" -ne 124 ]; then
            echo "olladesk è uscito subito (codice $rc)" >&2
            exit 1
        fi
        echo "avvio OK"
    ' _ "$RPM"
done
