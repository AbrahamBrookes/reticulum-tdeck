# storage_manager.py
"""SD card lifecycle and cached storage status for the T-Deck."""

import errno
import os

_SD_MOUNT_POINT = "/sd"

# Public status values. Keep these compatible with the navbar icons.
SD_NONE = 0
SD_MOUNTED = 1
SD_ERROR = 2


class StorageManager:

    def __init__(self):
        self._sd = None
        self._initialised = False

        self.mount_state = SD_NONE
        self.free_mb = None
        self.total_mb = None

        self.last_error = None

    def initialise(self, force=False):
        """Initialise and mount the SD card.

        Safe to call more than once. Does not perform work if already
        successfully mounted, unless explicitly forced.
        """
        if self.mount_state == SD_MOUNTED and not force:
            return self.get_status()

        if self._initialised and not force:
            return self.get_status()

        self._initialised = True
        self.last_error = None
        self.free_mb = None
        self.total_mb = None

        try:
            import machine
            import vfs

            self._sd = machine.SDCard(
                slot=2,
                sck=machine.Pin(36),
                mosi=machine.Pin(33),
                miso=machine.Pin(47),
                cs=machine.Pin(48),
            )

            vfs.mount(self._sd, _SD_MOUNT_POINT)

            self.mount_state = SD_MOUNTED

            print("[STORAGE] SD card mounted")

        except OSError as err:
            ebusy = getattr(errno, "EBUSY", 16)

            if err.errno == ebusy:
                if self._has_mounted_fs():
                    self.mount_state = SD_MOUNTED
                    print("[STORAGE] Existing SD mount detected")
                else:
                    self.mount_state = SD_NONE
                    self._initialised = False
                    self.last_error = err
                    print("[STORAGE] SD mount busy, but /sd is inaccessible")
                    return self.get_status()
            else:
                self.mount_state = SD_ERROR
                self.last_error = err

        except Exception as err:
            self.mount_state = SD_ERROR
            self.last_error = err

        if self.last_error != None:
            print("[STORAGE] Mount failed:", repr(self.last_error))
            return self.get_status()

        self.refresh_status()
        return self.get_status()

    def _has_mounted_fs(self):
        """Check whether /sd is already mounted and accessible."""
        try:
            os.listdir(_SD_MOUNT_POINT)
            os.statvfs(_SD_MOUNT_POINT)
            return True

        except OSError:
            return False

        except Exception as err:
            print("[STORAGE] Existing mount check failed:", repr(err))
            return False

    def refresh_status(self):
        """Refresh cached capacity information.

        This is the only method, besides initialise(), that accesses
        the filesystem. Never call it from a UI rendering method.
        """
        if self.mount_state != SD_MOUNTED:
            return self.get_status()

        try:
            st = os.statvfs(_SD_MOUNT_POINT)

            # MicroPython statvfs:
            # (bsize, frsize, blocks, bfree, bavail, ...)
            bsize = st[0] if len(st) > 0 and st[0] else (
                st[1] if len(st) > 1 and st[1] else 0
            )

            total_blocks = st[2] if len(st) > 2 else 0

            free_blocks = (
                st[4] if len(st) > 4 else
                st[3] if len(st) > 3 else 0
            )

            self.total_mb = (total_blocks * bsize) // (1024 * 1024)
            self.free_mb = (free_blocks * bsize) // (1024 * 1024)

            self.last_error = None

        except Exception as err:
            print("[STORAGE] Capacity refresh failed:", repr(err))

            self.mount_state = SD_ERROR
            self.free_mb = None
            self.total_mb = None
            self.last_error = err

        return self.get_status()

    def get_status(self):
        """Return cached (mount_state, free_mb). No hardware or filesystem I/O."""
        return self.mount_state, self.free_mb

    def get_details(self):
        """Return cached storage details."""
        return {
            "state": self.mount_state,
            "mounted": self.mount_state == SD_MOUNTED,
            "free_mb": self.free_mb,
            "total_mb": self.total_mb,
            "last_error": self.last_error,
        }