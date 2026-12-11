# Maintainer: Aryan Singh <sanket at a115 dot xyz>
pkgname=keyboard-cleaner
pkgver=1.3.0
pkgrel=1
pkgdesc="Temporarily lock the keyboard (mouse/touchpad keep working) so you can clean it"
arch=('any')
url='https://github.com/0thorderlogic/keyboard-lock-linux'
license=('MIT')
depends=('python' 'python-pyqt5')
source=("$pkgname-$pkgver.tar.gz::$url/archive/refs/tags/v$pkgver.tar.gz")
sha256sums=('239025ef2b03a804b0a73781564655b040755a76aee91f80faf1f32ce31bceb5')

_appid=io.github._0thorderlogic.KeyboardCleaner

check() {
    cd "keyboard-lock-linux-$pkgver"
    QT_QPA_PLATFORM=offscreen python -m unittest -v test_keyboard_lock
}

package() {
    cd "keyboard-lock-linux-$pkgver"
    install -Dm755 keyboard_lock.py "$pkgdir/usr/bin/keyboard-cleaner"
    install -Dm644 keyboard-cleaner.desktop "$pkgdir/usr/share/applications/keyboard-cleaner.desktop"
    install -Dm644 "data/$_appid.svg" "$pkgdir/usr/share/icons/hicolor/scalable/apps/$_appid.svg"
    install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
