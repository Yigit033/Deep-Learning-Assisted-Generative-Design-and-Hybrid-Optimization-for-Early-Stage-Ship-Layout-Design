"""Exclusive, crash-safe ownership of a Studio workspace.

Ownership is an operating-system file lock held for the life of the process.
If Studio stops for any reason (a closed console window, a crash, a killed
process), the operating system releases the lock, so the next start never
finds a stale one. The lock file stores the owner's PID only to make the
"already in use" message useful. Ownership is decided by the OS lock.

The lock file is never deleted. Deleting it would let a second process lock
a fresh file while a first one still holds the old one.
"""
import os
import sys

# Lock one byte well past the PID text, so other processes can still read the PID.
_LOCK_OFFSET = 4096


class WorkspaceLocked(RuntimeError):
    """Another running Studio process owns this workspace."""


if sys.platform == "win32":
    import msvcrt

    def _try_lock(fd):
        os.lseek(fd, _LOCK_OFFSET, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)

    def _unlock(fd):
        os.lseek(fd, _LOCK_OFFSET, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _try_lock(fd):
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(fd):
        fcntl.flock(fd, fcntl.LOCK_UN)


class WorkspaceLock:
    def __init__(self, path):
        self.path = path
        self._fd = None

    def acquire(self):
        if self._fd is not None:
            raise RuntimeError("workspace lock already held by this object")
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            _try_lock(fd)
        except OSError:
            os.lseek(fd, 0, os.SEEK_SET)
            owner = os.read(fd, 32).decode("ascii", "replace").strip() or "unknown"
            os.close(fd)
            raise WorkspaceLocked(
                f"Workspace {self.path.parent} is in use by Studio process {owner}. "
                "Close that Studio window, or start with a different --workspace."
            ) from None
        os.ftruncate(fd, 0)
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, str(os.getpid()).encode("ascii"))
        self._fd = fd

    def release(self):
        fd, self._fd = self._fd, None
        if fd is None:
            return
        try:
            _unlock(fd)
        except OSError:
            pass  # closing the descriptor releases the lock anyway
        finally:
            os.close(fd)
