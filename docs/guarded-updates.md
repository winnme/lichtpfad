# Signed releases and encrypted editor backups

Use the ESPHome Python environment for these commands. The optional CLI uses [Ed25519](https://cryptography.io/en/latest/hazmat/primitives/asymmetric/ed25519/) to authenticate the exact bytes of `SHA256SUMS`. Distribute the trusted public key separately. Only the CLI enforces this signature. The existing ESPHome and browser update paths remain independent. This is a host check and does not enable secure boot. Use a trusted LAN since ordinary HTTP leaves the upload unencrypted.

## Publisher

Keep the encrypted Ed25519 PEM private key outside the repository. Review the build and manifest before signing. For example, the following commands prepare and sign a local release with an existing key.

```sh
make release
(cd output/v2.12.0 && sha256sum -c SHA256SUMS)
python3 scripts/release_guard.py sign output/v2.12.0 ~/.config/lichtpfad/signing.pem
```

The signer prompts for the passphrase and writes a detached `SHA256SUMS.sig` without overwriting an existing signature. Publish it together with the manifest and images. Never publish the private key.

## Operator

```sh
python3 scripts/release_guard.py verify output/v2.12.0 ~/.config/lichtpfad/trusted.pem wroom-32 2.12.0
```

With only these arguments verification is offline. Add `--gateway http://gateway.local --backup output/preflight.lpedit` to check the gateway and create an encrypted editor archive. Choose a new file each time. The CLI compares two complete reads, verifies record checksums and checks the encrypted file after writing. Save the separate archive passphrase in a password manager. To restore the editor, first decrypt into a private directory and import the JSON in the browser.

```sh
python3 scripts/release_guard.py decrypt output/preflight.lpedit output/editor.json
```

The archive covers the local editor. Keep the original Steinel export and a separate [offline snapshot](esp32-2.9.0.md) for network recovery.

On firmware 3.x the CLI also saves any existing encrypted configuration alongside the editor file as `preflight.lpedit.lpcfg`. Keep its original key separately. The editor passphrase only opens the editor file. The CLI checks the configuration header against the reported network, revision and size. It compares the encrypted bytes, device binding and pairing state before upload and again after boot into 3.x. An empty store must stay empty. A downgrade to 2.x lacks this readback. Verify decryption separately in the Manager before relying on the archive for recovery. Neither file contains a complete backup of the gateway sender identity.

Only add `--install` when you intend to reboot the gateway. The default accepts a newer stable target. `--channel rc` also allows release candidates. `--channel beta` additionally allows beta packages. Use the CLI to return from a beta to stable. `--hour 3` restricts the start of the upload to 03:00–03:59 on the operator computer. It does not schedule an unattended run. `--rollback` explicitly permits a lower signed version using the same profile. Check storage schema compatibility before downgrading.

The CLI records a JSON Lines history next to the backup and waits up to four minutes for the target version, completed boot validation, the same selected addresses, device availability and received Mesh traffic. An unconfirmed result needs inspection. The tool will not repeat a write automatically.
