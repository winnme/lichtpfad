"""Generate an isolated ESPHome configuration for one new gateway."""

import argparse
import base64
import os
import re
import secrets

from boards import BOARDS, ROOT


def generate(board, label, root=ROOT):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", label):
        raise ValueError("Choose a short lower-case device label")
    directory = root / "output" / f"private-gateway-{label}"
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    (directory / "components").symlink_to(
        "../../esphome/components", target_is_directory=True
    )
    key = base64.b64encode(secrets.token_bytes(32)).decode("ascii")
    credentials = directory / "secrets.yaml"
    with os.fdopen(
        os.open(credentials, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
    ) as stream:
        print(f'gateway_initial: "{secrets.token_urlsafe(24)}"', file=stream)
        print(f'gateway_api: "{key}"', file=stream)
    profile = directory / "gateway.yaml"
    profile.write_text(f"""packages:
  gateway: !include ../../esphome/lichtpfad-{board.name}.yaml
substitutions:
  factory_password: !secret gateway_initial
esphome:
  build_path: build/private-{label}
api:
  encryption:
    key: !secret gateway_api
""")
    return profile


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", choices=BOARDS)
    parser.add_argument("label")
    args = parser.parse_args()
    print(generate(BOARDS[args.board], args.label))
