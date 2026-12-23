# SPDX-License-Identifier: MIT
"""Blocking client for the per-profile panel socket. No GUI or application event loop."""
import hashlib
import os
import stat
import sys
import tempfile

from PyQt6.QtCore import QLockFile
from PyQt6.QtNetwork import QLocalServer, QLocalSocket


_GONE = QLocalSocket.LocalSocketState.UnconnectedState
_SIMPLE = frozenset(("show", "toggle", "settings", "setup", "about", "help", "quit"))
_STALE_MS = 60000


def own_name(name):
    """`name` for this account only: the plain one is taken while another account of this computer,
    signed in too, runs its FlingPort."""
    who = str(os.getuid()) if hasattr(os, "getuid") else os.path.normcase(os.path.expanduser("~"))
    return f"{name}-u{hashlib.sha256(who.encode()).hexdigest()[:12]}"


def listen(server, name):
    """Take commands under the plain name, or under this account's own when that one is another's.
    Only this user may talk to it: "send\t<file>" / "play\t<file>" would otherwise let any local
    account make this FlingPort push or serve this user's files (Unix socket / named pipe)."""
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    for n in (name, own_name(name)):
        QLocalServer.removeServer(n)
        if server.listen(n):
            return True
    print("instance: no command socket:", server.errorString(), flush=True)
    return False


def serve(server, handle):
    """Every command `server` gets goes to `handle`; what that returns, when a text, is the answer."""
    def incoming():
        conn = server.nextPendingConnection()
        # Qt owns it, but only Python's own setParent tells Python so. Without it a garbage collection
        # between the connection and its command took read() apart, and FlingPort crashed on the command.
        conn.setParent(server)

        def read():
            data = bytes(conn.readAll())
            if data:
                reply = handle(data.decode(errors="ignore"))
                if isinstance(reply, str):         # a command with an answer (`fling gateway status`)
                    conn.write(reply.encode("utf-8") + b"\n")
                conn.write(b"ok\n")
                conn.flush()
        conn.readyRead.connect(read)
        conn.disconnected.connect(conn.deleteLater)
        if conn.bytesAvailable():
            read()
    server.newConnection.connect(incoming)


def _before(name):
    """Linux: where a FlingPort up to 0.13 listens (the shared temp folder), if this user's is there.
    An update must still reach it to close it."""
    if not os.path.isabs(name):
        return None
    old = os.path.join(tempfile.gettempdir(), os.path.basename(name))
    try:
        s = os.lstat(old)
    except OSError:
        return None
    return old if stat.S_ISSOCK(s.st_mode) and s.st_uid == os.getuid() else None


def _connected(name):
    for n in filter(None, (name, own_name(name), _before(name))):
        sock = QLocalSocket()
        sock.connectToServer(n)
        if sock.waitForConnected(400):
            return sock
    return None


def send(name, cmd):
    """True: handled. False: nobody there, or that FlingPort closed without an answer (it was on its
    way out). None: it is there and says nothing, so the command may still be carried out."""
    sock = _connected(name)
    if sock is None:
        return False
    try:
        payload = cmd.encode()
        if sock.write(payload) != len(payload):
            return False if sock.state() == _GONE else None
        sock.flush()
        if sock.bytesToWrite():
            sock.waitForBytesWritten(400)
        data = bytearray()
        timeout = 1500
        while sock.bytesAvailable() or sock.waitForReadyRead(timeout):
            part = bytes(sock.readAll())
            if not part:
                break
            data.extend(part)
            if data == b"ok\n" or data.endswith(b"\nok\n"):
                break
            timeout = 300
        if data == b"ok":
            return True
        if not (data == b"ok\n" or data.endswith(b"\nok\n")):
            return False if sock.state() == _GONE else None
        reply = data[:-3].decode("utf-8", "replace").strip()
        if reply and sys.stdout:
            print(reply, flush=True)
        return True
    finally:
        sock.disconnectFromServer()


def claim_start(folder, wait_ms=15000, ask=None):
    """One FlingPort starts at a time: two clicks on the shortcut opened two panels, and "quit" reached
    only one. The second waits here until the first takes commands, then main() hands it its own.
    The caller keeps the lock and unlocks it once its event loop runs. A lock left by a killed process
    is not honoured. No lock to be had (a folder that can't be written, a start that hangs): start anyway.
    `ask`: tried before waiting; true: the first, still at its welcome, took the command. Then None."""
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        pass
    lock = QLockFile(os.path.join(folder, "start.lock"))
    # A lock whose owner can't be looked up (emptied by a power cut, its number now another program's,
    # a home folder shared between computers) goes by age: it held every start up for 15 s, for good.
    lock.setStaleLockTime(_STALE_MS)
    if not lock.tryLock(0):
        if ask is not None and ask():
            return None
        lock.tryLock(wait_ms)
    return lock


class Door:
    """Takes commands while the first run's welcome is open and the panel isn't there yet. Another
    click on the shortcut waited 15 s with nothing to see, then opened a second FlingPort.
    `front` brings the welcome forward, `leave` closes it. `quit`: asked to; `held`: for later."""

    def __init__(self, name, front, leave):
        self.quit, self.held = False, []
        self._front, self._leave = front, leave
        self._server = QLocalServer()
        serve(self._server, self._handle)
        listen(self._server, name)

    def _handle(self, cmd):
        cmd = cmd.strip()
        if cmd == "quit":
            self.quit = True
            self._leave()
            return
        if cmd not in _SIMPLE and cmd not in ("tray", "background"):
            self.held.append(cmd)
        self._front()

    def close(self, lock):
        """The welcome is over. The lock is as old as the welcome was long: taken anew, so that
        nobody finds it stale while the panel is being built."""
        lock.unlock()
        lock.tryLock(0)
        self._server.close()


def forward_simple(name, args):
    """Return an exit code, or None to start normally and check for a concurrent start."""
    if len(args) > 1:
        return None
    cmd = args[0] if args else "show"
    if cmd not in _SIMPLE:
        return None
    result = send(name, cmd)
    if result is True:
        return 0
    if cmd == "quit":              # the setup and the uninstaller wait for it: not started just to quit
        return 0
    # A FlingPort that hangs must not keep the shortcut ("show") from opening a new one: main() asks
    # once more and starts. Only toggle is not repeated: a second one would undo the first click.
    if result is False or cmd != "toggle":
        return None
    if sys.stderr:
        print("FlingPort: no acknowledgement from the running panel", file=sys.stderr)
    return 1
