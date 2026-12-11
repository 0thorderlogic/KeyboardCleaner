# Maintainer: Aryan Singh <sanket at a115 dot xyz>
pkgname=keyboard-cleaner
pkgver=1.3.1
pkgrel=1
pkgdesc="Temporarily lock the keyboard (mouse/touchpad keep working) so you can clean it"
arch=('any')
url='https://github.com/0thorderlogic/KeyboardCleaner'
license=('MIT')
depends=('python' 'python-pyqt5')
source=("$pkgname-$pkgver.tar.gz::$url/archive/refs/tags/v$pkgver.tar.gz")
sha256sums=('a1ad114c6af348dac0d71073e70c39d316957abb0bb01925ccf9da0a34ec1f26')

_appid=io.github._0thorderlogic.KeyboardCleaner

check() {
    cd "KeyboardCleaner-$pkgver"
    QT_QPA_PLATFORM=offscreen python -m unittest -v test_keyboard_lock
}

package() {
    cd "KeyboardCleaner-$pkgver"
    install -Dm755 keyboard_lock.py "$pkgdir/usr/bin/keyboard-cleaner"
    install -Dm644 keyboard-cleaner.desktop "$pkgdir/usr/share/applications/keyboard-cleaner.desktop"
    install -Dm644 "data/$_appid.svg" "$pkgdir/usr/share/icons/hicolor/scalable/apps/$_appid.svg"
    install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
