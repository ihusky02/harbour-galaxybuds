#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="${1:-}"

if [[ -n "$TARGET" ]]; then
    echo "Installing harbour-galaxybuds remotely to ${TARGET}..."
    ssh "$TARGET" 'mkdir -p \
        /usr/share/harbour-galaxybuds/qml/pages \
        /usr/share/harbour-galaxybuds/qml/cover \
        /usr/share/harbour-galaxybuds/python \
        /usr/share/applications \
        /usr/share/icons/hicolor/86x86/apps \
        /usr/share/icons/hicolor/108x108/apps \
        /usr/share/icons/hicolor/128x128/apps \
        /usr/share/icons/hicolor/172x172/apps'

    scp -q "$SCRIPT_DIR/qml/harbour-galaxybuds.qml" "${TARGET}:/usr/share/harbour-galaxybuds/qml/"
    scp -q "$SCRIPT_DIR/qml/pages/MainPage.qml" "${TARGET}:/usr/share/harbour-galaxybuds/qml/pages/"
    scp -q "$SCRIPT_DIR/qml/cover/CoverPage.qml" "${TARGET}:/usr/share/harbour-galaxybuds/qml/cover/"
    scp -q "$SCRIPT_DIR/python/buds_backend.py" "${TARGET}:/usr/share/harbour-galaxybuds/python/"
    scp -q "$SCRIPT_DIR/harbour-galaxybuds.desktop" "${TARGET}:/usr/share/applications/"
    for sz in 86 108 128 172; do
        scp -q "$SCRIPT_DIR/icons/${sz}x${sz}/harbour-galaxybuds.png" \
            "${TARGET}:/usr/share/icons/hicolor/${sz}x${sz}/apps/"
    done
    ssh "$TARGET" 'chmod 755 \
        /usr/share/harbour-galaxybuds \
        /usr/share/harbour-galaxybuds/qml \
        /usr/share/harbour-galaxybuds/qml/pages \
        /usr/share/harbour-galaxybuds/qml/cover \
        /usr/share/harbour-galaxybuds/python && \
        chmod 644 \
        /usr/share/harbour-galaxybuds/qml/harbour-galaxybuds.qml \
        /usr/share/harbour-galaxybuds/qml/pages/MainPage.qml \
        /usr/share/harbour-galaxybuds/qml/cover/CoverPage.qml \
        /usr/share/harbour-galaxybuds/python/buds_backend.py \
        /usr/share/applications/harbour-galaxybuds.desktop && \
        update-desktop-database /usr/share/applications 2>/dev/null || true'
    echo "Done! Launch 'Galaxy Buds' from the Sailfish OS App Grid."
else
    echo "Installing harbour-galaxybuds locally..."
    install -dm755 /usr/share/harbour-galaxybuds/qml/pages \
        /usr/share/harbour-galaxybuds/qml/cover \
        /usr/share/harbour-galaxybuds/python
    install -Dm644 "$SCRIPT_DIR/qml/harbour-galaxybuds.qml" /usr/share/harbour-galaxybuds/qml/harbour-galaxybuds.qml
    install -Dm644 "$SCRIPT_DIR/qml/pages/MainPage.qml" /usr/share/harbour-galaxybuds/qml/pages/MainPage.qml
    install -Dm644 "$SCRIPT_DIR/qml/cover/CoverPage.qml" /usr/share/harbour-galaxybuds/qml/cover/CoverPage.qml
    install -Dm644 "$SCRIPT_DIR/python/buds_backend.py" /usr/share/harbour-galaxybuds/python/buds_backend.py
    install -Dm644 "$SCRIPT_DIR/harbour-galaxybuds.desktop" /usr/share/applications/harbour-galaxybuds.desktop
    for sz in 86 108 128 172; do
        install -Dm644 "$SCRIPT_DIR/icons/${sz}x${sz}/harbour-galaxybuds.png" \
            "/usr/share/icons/hicolor/${sz}x${sz}/apps/harbour-galaxybuds.png"
    done
    update-desktop-database /usr/share/applications 2>/dev/null || true
    if ! rpm -q pyotherside-qml-plugin-python3-qt5 >/dev/null 2>&1; then
        echo "Note: install pyotherside if not present: pkcon install pyotherside-qml-plugin-python3-qt5"
    fi
    echo "Done! Launch 'Galaxy Buds' from the Sailfish OS App Grid."
fi
