# Maintainer: a115
pkgname=keyboard-cleaner
pkgver=1.2.0
pkgrel=1
pkgdesc="Temporarily lock the keyboard (mouse/touchpad keep working) so you can clean it"
arch=('any')
license=('MIT')
depends=('python' 'python-pyqt5')
source=('keyboard_lock.py' 'keyboard-cleaner.desktop' 'test_keyboard_lock.py' 'LICENSE')
sha256sums=('8dee612002749aeda288f5c7df4aa5d2e414fbbf9f60e9631d3a54370d920a22' 'b025a92201367467d610d74afe59f7f8e31c6833b88265d149d7294e5f295824' '4fd8338aef93be653ac73a6b96e88b641d89c2b8d71938b38f77d33abb321219' 'e1d689c79c830cb7f46150583ec4eff1099fb1a7428916093e8aa0f84519909a')

check() {
    cd "$srcdir"
    python -m unittest -v test_keyboard_lock
}

package() {
    install -Dm755 "$srcdir/keyboard_lock.py" "$pkgdir/usr/bin/keyboard-cleaner"
    install -Dm644 "$srcdir/keyboard-cleaner.desktop" \
        "$pkgdir/usr/share/applications/keyboard-cleaner.desktop"
    install -Dm644 "$srcdir/LICENSE" "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
