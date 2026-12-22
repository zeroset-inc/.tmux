"""Replay terminal mouse reports against the config on an isolated tmux server."""
import fcntl
import os
from pathlib import Path
import pty
import select
import struct
import subprocess
import tempfile
import termios
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
LINE = "alpha BRAVO!"


class MouseTest(unittest.TestCase):
    def tm(self, *args):
        return subprocess.run([*self.command, *args], env=self.env, cwd=self.home,
                              text=True, capture_output=True, timeout=5, check=True).stdout.strip()

    def wait_for(self, check):
        deadline = time.monotonic() + 3
        while not check():
            if time.monotonic() >= deadline:
                self.fail(f"Timed out in {self.tm('list-panes', '-F', '#{pane_id} #{pane_mode}')}")
            self.pump(.03)

    def pump(self, seconds):
        deadline = time.monotonic() + seconds
        while select.select([self.master], [], [], max(0, deadline - time.monotonic()))[0]:
            if not os.read(self.master, 65536):
                self.fail("tmux client disconnected")
            if time.monotonic() >= deadline:
                break

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        (self.home / ".config").mkdir()
        (self.home / ".config/tmux").symlink_to(ROOT / "scripts")
        self.clipboard = self.home / "clipboard"
        self.clipboard.write_text("previous")
        pbcopy = self.home / "pbcopy"
        pbcopy.write_text('#!/bin/sh\ncat > "$HOME/clipboard"\n')
        pbcopy.chmod(0o700)
        self.env = dict(HOME=str(self.home), TMPDIR=str(self.home), SHELL="/bin/sh", TERM="xterm-256color",
                        LANG="en_US.UTF-8", PATH=f"{self.home}:{os.environ['PATH']}")
        self.command = ["tmux", "-S", str(self.home / "socket")]
        self.master, slave = pty.openpty()
        self.addCleanup(os.close, self.master)
        self.addCleanup(os.close, slave)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 100, 0, 0))
        self.tm("-f", ROOT / ".tmux.conf", "new-session", "-d", "-x", "100", "-y", "24",
                f"stty raw -echo; printf 'first\\r\\n{LINE}\\r\\nlast\\r\\n'; exec cat")
        self.addCleanup(self.tm, "kill-server")
        self.assertEqual(self.tm("run-shell", "command -v pbcopy"), str(pbcopy))
        self.tm("split-window", "-hd", "exec sleep 60")
        client = subprocess.Popen([*self.command, "attach"], env=self.env, cwd=self.home,
                                  stdin=slave, stdout=slave, stderr=slave)
        self.addCleanup(client.wait, timeout=5)
        self.addCleanup(client.terminate)
        self.wait_for(lambda: self.tm("list-clients") and
                      self.tm("show", "-wv", "pane-border-status") == "top")
        self.row = int(self.tm("display", "-p", "#{pane_top}")) + 3
        self.border = int(self.tm("display", "-p", "#{pane_width}")) + 1

    def mouse(self, x, button=0, release=False):
        suffix = "m" if release else "M"
        os.write(self.master, f"\x1b[<{button};{x};{self.row}{suffix}".encode())
        self.pump(.02)

    def click(self, count, x=3):
        for _ in range(count):
            self.mouse(x)
            self.mouse(x, release=True)

    def drag(self, release_at):
        self.mouse(1)
        self.mouse(4, 32)
        self.mouse(len(LINE) + 1, 32)
        self.mouse(release_at, release=True)

    def in_mode(self):
        return self.tm("display", "-p", "-t", "%0", "#{pane_in_mode}") == "1"

    def test_release_on_border(self):
        self.drag(self.border)
        self.wait_for(lambda: self.clipboard.read_text() == LINE and not self.in_mode())

    def test_release_in_other_pane(self):
        self.drag(self.border + 3)
        self.wait_for(lambda: self.clipboard.read_text() == LINE and not self.in_mode())
        os.write(self.master, b"\x1b[200~" + self.clipboard.read_bytes() + b"\x1b[201~")
        self.wait_for(lambda: self.tm("capture-pane", "-p", "-t", "%0").count(LINE) == 2)

    def test_click_then_drag(self):
        self.mouse(1)
        self.mouse(1, release=True)
        self.drag(len(LINE) + 1)
        self.wait_for(lambda: self.clipboard.read_text() == LINE)
        # tmux delays DoubleClick for 300 ms and the old binding waited another 300 ms.
        self.pump(.75)
        self.assertEqual(self.tm("show-buffer"), LINE)
        self.assertEqual(self.clipboard.read_text(), LINE)
        self.assertFalse(self.in_mode())

    def test_empty_drag(self):
        self.mouse(20)
        self.mouse(25, 32)
        self.wait_for(self.in_mode)
        self.mouse(25, release=True)
        self.wait_for(lambda: not self.in_mode())
        self.pump(.1)
        self.assertEqual(self.clipboard.read_text(), "previous")

    def test_application_with_mouse_input(self):
        self.tm("respawn-pane", "-k",
                f"printf 'first\\n{LINE}\\nlast\\n\\033[?1002h\\033[?1006h'; exec sleep 60")
        self.wait_for(lambda: self.tm("display", "-p", "#{mouse_any_flag}") == "1")
        self.drag(len(LINE) + 1)
        self.wait_for(lambda: self.clipboard.read_text() == LINE and not self.in_mode())

    def test_double_click_word(self):
        self.click(2)
        self.wait_for(lambda: self.clipboard.read_text() == "alpha" and not self.in_mode())

    def test_triple_click_line(self):
        self.click(3)
        self.wait_for(lambda: self.clipboard.read_text() == LINE and not self.in_mode())

    def open_mode(self, keys, mode):
        os.write(self.master, keys)
        self.wait_for(lambda: self.tm("display", "-pt", "%0", "#{pane_mode}") == mode)

    def open_viewer(self):
        self.tm("bind", "?", "run-shell", "printf 'Header\\nVisible OUTPUT\\n'")
        self.open_mode(b"\x02?", "view-mode")
        self.assertIn("Visible OUTPUT", self.tm("capture-pane", "-pM", "-t", "%0"))

    def test_double_click_in_viewer(self):
        self.open_viewer()
        self.click(2)
        self.wait_for(lambda: self.clipboard.read_text() == "Visible" and not self.in_mode())

    def test_triple_click_in_viewer(self):
        self.tm("set", "-w", "mode-keys", "vi")
        self.open_viewer()
        self.click(3)
        self.wait_for(lambda: self.clipboard.read_text() == "Visible OUTPUT\n" and not self.in_mode())

    def test_session_chooser(self):
        self.tm("new-session", "-d", "-s", "zsession", "exec sleep 30")
        self.open_mode(b"\x02s", "tree-mode")
        self.click(2, x=7)
        self.wait_for(lambda: self.tm("list-clients", "-F", "#{session_name}") == "zsession")
        self.assertEqual(self.clipboard.read_text(), "previous")

    def test_buffer_chooser(self):
        self.tm("set-buffer", "-b", "second", "TARGET BUFFER")
        self.tm("set-buffer", "-b", "first", "UNWANTED BUFFER")
        self.open_mode(b"\x02=", "buffer-mode")
        self.click(2, x=7)
        self.wait_for(lambda: "TARGET BUFFER" in self.tm("capture-pane", "-p", "-t", "%0"))
        self.assertEqual(self.clipboard.read_text(), "previous")

    def test_click_after_keyboard_line_selection(self):
        self.tm("set", "-w", "mode-keys", "vi")
        self.tm("copy-mode")
        self.tm("send-keys", "-X", "-N", "2", "cursor-up")
        os.write(self.master, b"V")
        self.wait_for(lambda: self.tm("display", "-p", "#{selection_mode}") == "line")
        self.assertEqual(self.tm("display", "-p", "#{selection_present}"), "1")
        self.click(1)
        self.pump(.4)
        self.assertTrue(self.in_mode())
        self.assertEqual(self.clipboard.read_text(), "previous")

    def test_triple_click_then_drag(self):
        self.click(2)
        self.mouse(1)
        self.mouse(4, 32)
        self.mouse(6, 32)
        self.assertEqual(self.clipboard.read_text(), "previous")
        self.mouse(6, release=True)
        self.wait_for(lambda: self.clipboard.read_text() == "alpha" and not self.in_mode())

    def test_cancel_triple_click(self):
        self.click(2)
        self.mouse(3)
        self.wait_for(lambda: self.tm("display", "-p", "#{selection_mode}") == "line")
        os.write(self.master, b"\x1b")
        self.wait_for(lambda: not self.in_mode())
        self.mouse(3, release=True)
        self.assertEqual(self.clipboard.read_text(), "previous")

    def test_wheel_without_history(self):
        self.mouse(4, 64)
        self.assertFalse(self.in_mode())

    def test_wheel_scrolls_and_returns_to_live_pane(self):
        self.tm("respawn-pane", "-k", "seq 60; exec sleep 60")
        self.wait_for(lambda: int(self.tm("display", "-p", "#{history_size}")) >= 5)
        self.mouse(4, 64)
        self.wait_for(lambda: self.tm("display", "-p", "#{scroll_position}") == "5")
        self.mouse(4, 65)
        self.wait_for(lambda: not self.in_mode())

    def test_escape(self):
        for mode in ("emacs", "vi"):
            self.tm("set", "-w", "mode-keys", mode)
            for keys in (b"\x1b", b"\x1b\x1b"):
                self.tm("copy-mode")
                os.write(self.master, keys)
                self.wait_for(lambda: not self.in_mode())


if __name__ == "__main__":
    unittest.main()
