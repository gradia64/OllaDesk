#!/bin/bash
# Costruisce il pacchetto rpm di OllaDesk: dist/olladesk-<versione>-1.noarch.rpm
#
# Un solo pacchetto per Fedora e openSUSE (Tumbleweed, Leap 16), dalla spec
# packaging/rpm/olladesk.spec.in e dal tarball dei sorgenti
# (scripts/build-source.sh, quindi dal commit e non dalla cartella di lavoro).
# La build gira in un container Fedora: sull'host servono git e docker.
#
# Dopo la build: rpmlint (gli errori bloccano). La prova d'installazione è in
# scripts/test-rpm.sh.
#
# Uso: scripts/build-rpm.sh            (sull'host)
#      scripts/build-rpm.sh --inside   (nel container, lo lancia lo script)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
IMAGE="${OLLADESK_RPM_IMAGE:-fedora:43}"

VERSION="$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' olladesk/__init__.py)"
[ -n "$VERSION" ] || { echo "versione non trovata in olladesk/__init__.py" >&2; exit 1; }

if [ "${1:-}" != "--inside" ]; then
    if [ -z "${SOURCE_DATE_EPOCH:-}" ]; then
        SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)"
    fi
    scripts/build-source.sh >/dev/null
    docker run --rm -v "$ROOT":/src -w /src \
        -e SOURCE_DATE_EPOCH="$SOURCE_DATE_EPOCH" -e HOST_IDS="$(id -u):$(id -g)" \
        "$IMAGE" scripts/build-rpm.sh --inside
    exit
fi

# --- nel container Fedora ----------------------------------------------------
: "${SOURCE_DATE_EPOCH:?serve SOURCE_DATE_EPOCH (data dell ultimo commit)}"
dnf -q -y install rpm-build rpmlint desktop-file-utils >/dev/null 2>&1 \
    || { echo "installazione degli strumenti di build fallita" >&2; exit 1; }

TOP="$(mktemp -d)"
mkdir -p "$TOP"/{SOURCES,SPECS,RPMS,BUILD,SRPMS}
cp "dist/olladesk-$VERSION.tar.gz" "$TOP/SOURCES/"
LC_ALL=C sed -e "s/@VERSION@/$VERSION/g" \
    -e "s/@DATE@/$(date -u -d "@$SOURCE_DATE_EPOCH" +%Y-%m-%d)/" \
    -e "s/@CHANGELOG_DATE@/$(LC_ALL=C date -u -d "@$SOURCE_DATE_EPOCH" '+%a %b %d %Y')/" \
    packaging/rpm/olladesk.spec.in > "$TOP/SPECS/olladesk.spec"

rpmbuild --quiet -bb --define "_topdir $TOP" "$TOP/SPECS/olladesk.spec"
RPM="$TOP/RPMS/noarch/olladesk-$VERSION-1.noarch.rpm"

# rpmlint: gli errori bloccano, gli avvisi si mostrano. Avvisi attesi:
# file duplicati (icona e licenza di Lucide, usate anche dal programma)
echo '--- rpmlint'
if ! rpmlint "$TOP/SPECS/olladesk.spec" "$RPM"; then
    echo "rpmlint ha trovato errori" >&2
    exit 1
fi

mkdir -p dist
cp "$RPM" dist/
chown "${HOST_IDS:-0:0}" "dist/$(basename "$RPM")"
echo "pacchetto rpm: dist/$(basename "$RPM")"
