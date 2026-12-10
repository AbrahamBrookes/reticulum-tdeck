"""Handles mounting an SD card and reporting mount/capacity state."""

import errno
import os
import time

_SD_MOUNT_POINT = "/sd"
_CACHE_WINDOW_MS = 5000

_sd_mounted_once = False
_sd_cache_ms = -10000
_sd_cache_val = (False, None)

# 0 = none mounted, 1 = mounted, 2 = error
sd_mount_state = 0


def _has_mounted_fs(mount_point: str) -> bool:
	import vfs

	active = False
	for entry in vfs.mount():
		if len(entry) >= 2 and entry[1] == mount_point:
			active = True
			break

	if not active:
		return False

	try:
		os.listdir(mount_point)
		return True
	except OSError:
		return False


def _try_mount_sd() -> None:
	global _sd_mounted_once, sd_mount_state

	if _sd_mounted_once or sd_mount_state == 1:
		return

	try:
		import machine, vfs

		sd = machine.SDCard(
			slot=2,
			sck=machine.Pin(36),
			mosi=machine.Pin(33),
			miso=machine.Pin(47),
			cs=machine.Pin(48),
		)
		vfs.mount(sd, _SD_MOUNT_POINT)
		_sd_mounted_once = True
		sd_mount_state = 1
	except OSError as err:
		ebusy = getattr(errno, "EBUSY", 16)
		eperm = getattr(errno, "EPERM", 1)

		if err.errno == ebusy:
			# Transient busy condition: allow a future retry after the cache window
			_sd_mounted_once = False
			sd_mount_state = 0
		elif err.errno == eperm:
			_sd_mounted_once = True
			if _has_mounted_fs(_SD_MOUNT_POINT):
				sd_mount_state = 1
			else:
				sd_mount_state = 2
		else:
			_sd_mounted_once = True
			sd_mount_state = 2


def get_sd_status(force: bool = False):
	"""Return (is_available, free_mb) using a short time-based cache."""
	global _sd_cache_ms, _sd_cache_val

	now = time.ticks_ms()
	if not force and time.ticks_diff(now, _sd_cache_ms) < _CACHE_WINDOW_MS:
		return _sd_cache_val

	_sd_cache_ms = now
	_try_mount_sd()

	free_mb = 0

	try:
		st = os.statvfs(_SD_MOUNT_POINT)
		# MicroPython statvfs layout: (bsize, frsize, blocks, bfree, bavail, ...)
		bsize = st[0] if len(st) > 0 and st[0] else (st[2] if len(st) > 2 else 0)
		bavail = st[4] if len(st) > 4 else (st[3] if len(st) > 3 else 0)
		free_mb = max(0, bavail * bsize) // (1024 * 1024)
		_sd_cache_val = (sd_mount_state, free_mb)
	except OSError:
		_sd_cache_val = (sd_mount_state, None)

	return _sd_cache_val