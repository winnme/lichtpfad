# OTA

## Verify the gateway after an upload read timeout

**Id:** 505c7018-646a-4a0c-8ac9-acc24af20e8d
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** Git commit 851920f, `scripts/release_guard.py`
**Revisit when:** the upload protocol or reboot sequence changes

The ESP can reboot before returning the final HTTP response. A read
timeout can therefore follow a successful flash. Resending risks a second
update. Continue with the normal reboot and state checks before declaring
success. This exception applies only to the upload read timeout.
