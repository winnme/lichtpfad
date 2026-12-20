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

## Resume virtual lamp transfers at verified object boundaries

**Id:** ed761a6f-55f8-40f5-8bd2-94bac91a35b0
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** docs/decisions/ADR-20261220-lamp-firmware.md and lichtpfad_manager/tests/test_dfu.py
**Revisit when:** hardware evidence establishes bootloader identity and partial-object behavior

The simulator can compare the entire committed prefix with the package
after losing a packet. Keep its resume path explicit so a nonempty target
cannot accidentally resume an ordinary transfer. A real bootloader may
retain different state and still needs independent hardware acceptance.
