#!/usr/bin/env python3
"""Keyboard Cleaner - temporarily lock the keyboard (mouse/touchpad keeps working).

Works on KDE Plasma (X11). While locked, this window holds an X11 keyboard
grab, so key presses go to this app and are thrown away. The grab is released
when the timer ends, when you click Unlock, or if the app closes/crashes, so
you can never get stuck.

The lock is checked twice a second. If it is lost (for example the window was
minimized or moved to another desktop), the app tries to take it back and, if
it can't, shows the keyboard as unlocked instead of pretending.

While locked, the power/suspend/hibernate keys are also blocked through a
systemd-logind inhibitor (requested over D-Bus, so it works inside a Flatpak
too). Some keys can't be blocked by any app: Ctrl+Alt+F1..F12 (console
switching, handled by the X server) and hardware Fn keys (handled by the
laptop's firmware).
"""
import os
import sys

from PyQt5.QtCore import QEvent, Qt, QTimer
from PyQt5.QtDBus import QDBusConnection, QDBusInterface, QDBusMessage
from PyQt5.QtWidgets import (QApplication, QHBoxLayout, QLabel, QMessageBox,
                             QPushButton, QVBoxLayout, QWidget)

__version__ = "1.3.0"


_KEY_EVENTS = (QEvent.KeyPress, QEvent.KeyRelease, QEvent.ShortcutOverride)
_INHIBIT_WHAT = "handle-power-key:handle-suspend-key:handle-hibernate-key"

ABOUT_HTML = f"""
<h3>Keyboard Cleaner {__version__}</h3>
<p>Temporarily lock the keyboard so you can clean it.</p>
<p>Made by <b>Aryan Singh</b><br>
Email: <a href="mailto:sanket@a115.xyz">sanket@a115.xyz</a><br>
GitHub: <a href="https://github.com/0thorderlogic">github.com/0thorderlogic</a><br>
Website: <a href="https://0thorderlogic.github.io">0thorderlogic.github.io</a></p>
<p><b>Donations are not welcome.</b> Please don't send money &mdash; this app
is free and always will be, and I will never ask you to pay for it. If someone
asks you to donate in my name, it isn't me.</p>
<p>Released under the MIT License.</p>
"""


class KeyboardLock(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Keyboard Cleaner")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.remaining = 0      # seconds left; 0 = no timer (manual lock)
        self.locked = False
        self.message = ""       # shown under the status while unlocked
        self._inhibitor = None
        self._restoring = False  # watchdog already tried to restore the window

        self.status = QLabel(alignment=Qt.AlignCenter)
        self.countdown = QLabel(alignment=Qt.AlignCenter)
        self.countdown.setStyleSheet("font-size: 28pt;")
        self.info = QLabel(alignment=Qt.AlignCenter, wordWrap=True)

        row = QHBoxLayout()
        self.lock_buttons = []
        for label, secs in (("30 s", 30), ("1 min", 60), ("2 min", 120)):
            b = QPushButton(label)
            b.clicked.connect(lambda _, s=secs: self.lock(s))
            row.addWidget(b)
            self.lock_buttons.append(b)

        self.toggle_btn = QPushButton()
        self.toggle_btn.setMinimumHeight(48)
        self.toggle_btn.clicked.connect(self.toggle)
        self.lock_buttons.append(self.toggle_btn)

        layout = QVBoxLayout(self)
        layout.addWidget(self.status)
        layout.addWidget(self.countdown)
        layout.addWidget(self.info)
        layout.addLayout(row)
        layout.addWidget(self.toggle_btn)
        layout.addWidget(QLabel("Use the mouse/touchpad to unlock early.",
                                alignment=Qt.AlignCenter))
        # Not usable while locked: a dialog would take focus from the grab.
        self.about_btn = QPushButton("About")
        self.about_btn.clicked.connect(self.show_about)
        layout.addWidget(self.about_btn, alignment=Qt.AlignRight)

        self.timer = QTimer(self, interval=1000, timeout=self._tick)
        self.watchdog = QTimer(self, interval=500, timeout=self._check_grab)

        QApplication.instance().installEventFilter(self)
        self.resize(340, 260)

        if os.environ.get("XDG_SESSION_TYPE") == "wayland":
            # Under Wayland an app can only grab keys sent to its own window.
            self.message = ("Wayland session detected: locking isn't possible "
                            "here. Log in with a Plasma (X11) session.")
            for b in self.lock_buttons:
                b.setEnabled(False)
        self._refresh()

    # --- keyboard grab ----------------------------------------------------
    def _grab(self):
        """Grab the keyboard; return True only if the X server granted it."""
        handle = self.windowHandle()
        return bool(handle and handle.setKeyboardGrabEnabled(True))

    def _release(self):
        handle = self.windowHandle()
        if handle:
            handle.setKeyboardGrabEnabled(False)

    def _show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # --- power-key inhibitor ----------------------------------------------
    def _start_inhibit(self):
        # logind returns a file descriptor; the keys stay blocked while we hold
        # it. If this app dies for any reason the fd closes and the block ends.
        logind = QDBusInterface(
            "org.freedesktop.login1", "/org/freedesktop/login1",
            "org.freedesktop.login1.Manager", QDBusConnection.systemBus())
        reply = logind.call("Inhibit", _INHIBIT_WHAT, "Keyboard Cleaner",
                            "Keyboard locked for cleaning", "block")
        ok = reply.type() == QDBusMessage.ReplyMessage and reply.arguments()
        # No logind (or not allowed): the power keys just aren't blocked.
        self._inhibitor = reply.arguments()[0] if ok else None

    def _stop_inhibit(self):
        self._inhibitor = None   # dropping the fd releases the block

    # --- lock control -----------------------------------------------------
    def lock(self, seconds=0):
        if not self.locked:
            self._show_window()
            if not self._grab():
                self.message = ("Couldn't lock the keyboard: another app is "
                                "holding it (an open menu?). Try again.")
                self._refresh()
                return
            self.locked = True
            self.message = ""
            self._restoring = False
            self._start_inhibit()
            self.watchdog.start()
        self.remaining = seconds
        if seconds:
            self.timer.start()
        else:
            self.timer.stop()
        self._refresh()

    def unlock(self, message=""):
        self.timer.stop()
        self.watchdog.stop()
        if self.locked:
            self._release()
            self._stop_inhibit()
            self.locked = False
        self.message = message
        self._refresh()

    def toggle(self):
        if self.locked:
            self.unlock()
        else:
            self.lock()

    def _tick(self):
        self.remaining -= 1
        if self.remaining <= 0:
            self.unlock()
        else:
            self._refresh_countdown()

    def _check_grab(self):
        # Re-grabbing a grab we already hold is a no-op that succeeds; it fails
        # if the X server dropped it (window minimized/hidden).
        if self._grab():
            self._restoring = False
        elif not self._restoring:
            self._restoring = True   # bring the window back, retry next check
            self._show_window()
        else:
            self.unlock("The lock was lost because the window was hidden. "
                        "Keep this window visible while cleaning.")

    # --- display ----------------------------------------------------------
    def show_about(self):
        QMessageBox.about(self, "About Keyboard Cleaner", ABOUT_HTML)

    def _refresh(self):
        text, color, button = (
            ("Keyboard LOCKED", "#d9534f", "Unlock now") if self.locked
            else ("Keyboard unlocked", "#5cb85c", "Lock (until unlocked)"))
        self.status.setText(text)
        self.status.setStyleSheet(f"font: bold 16pt; color: {color};")
        self.toggle_btn.setText(button)
        self.about_btn.setEnabled(not self.locked)
        self.info.setText(self.message)
        self.info.setVisible(bool(self.message))
        self._refresh_countdown()

    def _refresh_countdown(self):
        if not self.locked:
            self.countdown.setText("")
        elif self.remaining:
            m, s = divmod(self.remaining, 60)
            self.countdown.setText(f"{m}:{s:02d}")
        else:
            self.countdown.setText("paused")

    # --- swallow all keys while locked ------------------------------------
    # The X11 grab routes every key to this app; this filter then drops them
    # before any widget (or shortcut) can act on them.
    def eventFilter(self, obj, event):
        return self.locked and event.type() in _KEY_EVENTS

    def closeEvent(self, event):
        self.unlock()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = KeyboardLock()
    w.show()
    sys.exit(app.exec_())
