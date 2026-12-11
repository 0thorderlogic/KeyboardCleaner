"""Tests for keyboard_lock.py. Run with:  python3 -m unittest -v
(or `pytest`). Always uses Qt's offscreen platform, so no display is needed,
no windows appear and the real keyboard is never grabbed."""
import os
import unittest
from unittest import mock

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt5 import sip  # noqa: E402
from PyQt5.QtCore import QEvent, Qt  # noqa: E402
from PyQt5.QtGui import QKeyEvent  # noqa: E402
from PyQt5.QtWidgets import QApplication, QPushButton  # noqa: E402

import keyboard_lock  # noqa: E402

app = QApplication.instance() or QApplication([])


class KeyboardLockTest(unittest.TestCase):
    def setUp(self):
        mock.patch.dict(os.environ, {"XDG_SESSION_TYPE": "x11"}).start()
        # Never touch the real keyboard grab or logind; just record calls.
        self.logind = mock.patch.object(keyboard_lock, "QDBusInterface").start()
        reply = self.logind.return_value.call.return_value
        reply.type.return_value = keyboard_lock.QDBusMessage.ReplyMessage
        self.fd = mock.sentinel.inhibit_fd
        reply.arguments.return_value = [self.fd]
        self.addCleanup(mock.patch.stopall)
        self.w = self.make_window()

    def make_window(self):
        w = keyboard_lock.KeyboardLock()
        self.grab = mock.patch.object(w, "_grab", return_value=True).start()
        self.release = mock.patch.object(w, "_release").start()
        # Cleanups run last-in first-out: close, then destroy the C++ object.
        self.addCleanup(sip.delete, w)
        self.addCleanup(w.close)
        return w

    def button(self, text):
        for b in self.w.findChildren(QPushButton):
            if b.text() == text:
                return b
        self.fail(f"no button {text!r}")

    # --- initial state ----------------------------------------------------
    def test_starts_unlocked(self):
        self.assertFalse(self.w.locked)
        self.assertEqual(self.w.status.text(), "Keyboard unlocked")
        self.grab.assert_not_called()

    # --- timed lock -------------------------------------------------------
    def test_timed_lock_grabs_and_counts_down(self):
        self.button("30 s").click()
        self.assertTrue(self.w.locked)
        self.grab.assert_called_once()
        self.assertTrue(self.w.timer.isActive())
        self.assertEqual(self.w.countdown.text(), "0:30")
        self.w._tick()
        self.assertEqual(self.w.countdown.text(), "0:29")

    def test_minute_formatting(self):
        self.button("2 min").click()
        self.assertEqual(self.w.countdown.text(), "2:00")
        self.w.remaining = 61
        self.w._tick()
        self.assertEqual(self.w.countdown.text(), "1:00")

    def test_timer_expiry_unlocks(self):
        self.button("1 min").click()
        for _ in range(60):
            self.w._tick()
        self.assertFalse(self.w.locked)
        self.assertFalse(self.w.timer.isActive())
        self.release.assert_called_once()
        self.assertEqual(self.w.status.text(), "Keyboard unlocked")

    def test_relock_while_locked_resets_timer_without_double_grab(self):
        self.button("30 s").click()
        self.button("2 min").click()
        self.grab.assert_called_once()
        self.assertEqual(self.w.remaining, 120)

    # --- manual (pause) lock ----------------------------------------------
    def test_manual_lock_has_no_timer(self):
        self.w.toggle_btn.click()
        self.assertTrue(self.w.locked)
        self.assertFalse(self.w.timer.isActive())
        self.assertEqual(self.w.countdown.text(), "paused")
        self.assertEqual(self.w.toggle_btn.text(), "Unlock now")

    def test_toggle_unlocks(self):
        self.w.toggle_btn.click()
        self.w.toggle_btn.click()
        self.assertFalse(self.w.locked)
        self.release.assert_called_once()

    def test_unlock_now_cancels_timed_lock(self):
        self.button("1 min").click()
        self.w.toggle_btn.click()
        self.assertFalse(self.w.locked)
        self.assertFalse(self.w.timer.isActive())

    def test_unlock_when_already_unlocked_is_harmless(self):
        self.w.unlock()
        self.release.assert_not_called()

    # --- key swallowing & safety ------------------------------------------
    def press(self, widget, key):
        for kind in (QEvent.KeyPress, QEvent.KeyRelease):
            QApplication.sendEvent(widget, QKeyEvent(kind, key, Qt.NoModifier))

    def test_space_and_enter_cannot_click_buttons_while_locked(self):
        self.w.lock(0)
        clicked = mock.Mock()
        for b in self.w.findChildren(QPushButton):
            b.clicked.connect(clicked)
            for key in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
                self.press(b, key)
        clicked.assert_not_called()
        self.assertTrue(self.w.locked)

    def test_keys_work_again_after_unlock(self):
        self.w.lock(0)
        self.w.unlock()
        clicked = mock.Mock()
        self.w.toggle_btn.clicked.connect(clicked)
        self.press(self.w.toggle_btn, Qt.Key_Space)
        clicked.assert_called_once()

    def test_closing_window_releases_keyboard(self):
        self.w.lock(30)
        self.w.close()
        self.assertFalse(self.w.locked)
        self.release.assert_called_once()

    # --- lock that can't be taken / gets lost -----------------------------
    def test_failed_grab_stays_unlocked_and_says_so(self):
        self.grab.return_value = False
        self.button("30 s").click()
        self.assertFalse(self.w.locked)
        self.assertEqual(self.w.status.text(), "Keyboard unlocked")
        self.assertIn("Couldn't lock", self.w.info.text())
        self.assertFalse(self.w.timer.isActive())
        self.logind.assert_not_called()

    def test_watchdog_keeps_lock_while_grab_holds(self):
        self.w.lock(30)
        self.assertTrue(self.w.watchdog.isActive())
        self.w._check_grab()
        self.assertTrue(self.w.locked)

    def test_watchdog_restores_window_once_then_relocks(self):
        self.w.lock(30)
        self.grab.return_value = False      # e.g. window got minimized
        with mock.patch.object(self.w, "_show_window") as show:
            self.w._check_grab()
            show.assert_called_once()
        self.assertTrue(self.w.locked)
        self.grab.return_value = True       # restore worked
        self.w._check_grab()
        self.assertTrue(self.w.locked)

    def test_watchdog_unlocks_when_lock_cannot_be_recovered(self):
        self.w.lock(30)
        self.grab.return_value = False
        self.w._check_grab()
        self.w._check_grab()
        self.assertFalse(self.w.locked)
        self.assertFalse(self.w.watchdog.isActive())
        self.assertEqual(self.w.status.text(), "Keyboard unlocked")
        self.assertIn("lock was lost", self.w.info.text())

    def test_successful_lock_clears_old_message(self):
        self.grab.return_value = False
        self.w.lock(0)
        self.grab.return_value = True
        self.w.lock(0)
        self.assertFalse(self.w.info.text())

    # --- power-key inhibitor ----------------------------------------------
    def test_inhibitor_held_only_while_locked(self):
        self.w.lock(30)
        args = self.logind.return_value.call.call_args.args
        self.assertEqual(args[0], "Inhibit")
        self.assertIn("handle-power-key", args[1])
        self.assertEqual(args[-1], "block")
        self.assertIs(self.w._inhibitor, self.fd)   # fd held = keys blocked
        self.w.unlock()
        self.assertIsNone(self.w._inhibitor)        # fd dropped = released

    def test_logind_refusal_does_not_break_lock(self):
        reply = self.logind.return_value.call.return_value
        reply.type.return_value = keyboard_lock.QDBusMessage.ErrorMessage
        reply.arguments.return_value = []
        self.w.lock(30)
        self.assertTrue(self.w.locked)
        self.assertIsNone(self.w._inhibitor)
        self.w.unlock()
        self.assertFalse(self.w.locked)

    # --- About ------------------------------------------------------------
    def test_about_shows_contact_and_no_donations(self):
        with mock.patch.object(keyboard_lock.QMessageBox, "about") as about:
            self.button("About").click()
        text = about.call_args.args[2]
        for part in ("Aryan Singh", "sanket@a115.xyz",
                     "github.com/0thorderlogic", "0thorderlogic.github.io",
                     "Donations are not welcome"):
            self.assertIn(part, text)

    def test_about_disabled_while_locked(self):
        self.w.lock(0)
        self.assertFalse(self.w.about_btn.isEnabled())
        self.w.unlock()
        self.assertTrue(self.w.about_btn.isEnabled())

    # --- Wayland ----------------------------------------------------------
    def test_wayland_disables_locking_with_explanation(self):
        with mock.patch.dict(os.environ, {"XDG_SESSION_TYPE": "wayland"}):
            w = self.make_window()
        for b in w.lock_buttons:
            self.assertFalse(b.isEnabled(), b.text())
        self.assertIn("Wayland", w.info.text())

if __name__ == "__main__":
    unittest.main()
