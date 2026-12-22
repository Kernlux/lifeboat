#!/bin/bash
# Build the Lifeboat pacman package from a clean copy of the tagged source (never the working dir).
# The Google OAuth client file is injected from ~/.config/omarchy-store (not in git).
set -e
cd "$(dirname "$0")/.."
VER=$(grep -oP 'VERSION = "\K[^"]+' lifeboat/core.py)
CLIENT=~/.config/omarchy-store/lifeboat-google-client.json
[ -f "$CLIENT" ] || { echo "missing $CLIENT"; exit 1; }
B=$(mktemp -d /tmp/lifeboat-build.XXXX)
git archive --format=tar --prefix="lifeboat-$VER/" "v$VER" | tar -x -C "$B"
cp "$CLIENT" "$B/lifeboat-$VER/lifeboat/google-client.json"
sed -e "s|^source=.*|source=()|" -e "s|^sha256sums=.*|sha256sums=()|" -e "s|cd \"\$srcdir/\$pkgname-\$pkgver\"|cd \"$B/lifeboat-$VER\"|" PKGBUILD > "$B/PKGBUILD"
(cd "$B" && makepkg -cf --noconfirm >/dev/null)
PKG=$(ls "$B"/lifeboat-*.pkg.tar.zst)
mkdir -p dist && cp "$PKG" dist/
echo "== contents"; tar tf "$PKG" | grep -v '/$'
echo "== sha256"; sha256sum "dist/$(basename "$PKG")"
rm -rf "$B"
