# Maintainer: Kernlux Development Labs <info@omarchystore.com>
pkgname=lifeboat
pkgver=1.1.0
pkgrel=1
pkgdesc="Lifeboat for Omarchy: back up, restore and clone your whole Omarchy setup to Google Drive"
arch=('any')
url="https://codeberg.org/kernlux/lifeboat"
license=('MIT')
depends=('python' 'python-gobject' 'gtk4' 'libadwaita' 'tar' 'zstd' 'openssl' 'xdg-utils')
optdepends=('yay: reinstall AUR apps after a restore')
source=("$pkgname-$pkgver.tar.gz::https://codeberg.org/kernlux/lifeboat/archive/v$pkgver.tar.gz")
sha256sums=('SKIP')

package() {
  cd "$srcdir/$pkgname-$pkgver"
  install -dm755 "$pkgdir/usr/share/lifeboat/lifeboat" "$pkgdir/usr/share/lifeboat/data"
  install -m644 lifeboat/*.py lifeboat/google-client.json "$pkgdir/usr/share/lifeboat/lifeboat/"
  install -m644 data/icon.png data/hero-boat.jpg "$pkgdir/usr/share/lifeboat/data/"
  install -Dm755 data/lifeboat "$pkgdir/usr/bin/lifeboat"
  install -Dm644 data/lifeboat.desktop "$pkgdir/usr/share/applications/lifeboat.desktop"
  install -Dm644 data/icon.png "$pkgdir/usr/share/icons/hicolor/512x512/apps/lifeboat.png"
  install -Dm644 data/icon-256.png "$pkgdir/usr/share/icons/hicolor/256x256/apps/lifeboat.png"
  install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
