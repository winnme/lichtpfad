import json
from pathlib import Path

import httpx
import pytest


def test_rotation_reserves_secret_before_write_and_verifies_after_lost_reply(
    tmp_path, monkeypatch
):
    root = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root / "scripts"))
    import private_https
    import private_rotate

    monkeypatch.chdir(tmp_path)
    (tmp_path / "esphome").symlink_to(root / "esphome")
    profile = private_https.generate("192.168.10.2")
    assert (profile / "secrets.yaml").stat().st_mode & 0o777 == 0o600
    source = (profile / "lichtpfad-c3.yaml").read_text()
    assert "tls_key: !secret key" in source and "web_server:" not in source
    with pytest.raises(FileExistsError):
        private_https.generate("192.168.10.2")
    with pytest.raises(ValueError):
        private_https.generate("8.8.8.8")
    calls = []

    def create(item, timeout):
        assert (
            item["https"]
            and item["certificate"] == (profile / "gateway.pem").read_text()
        )

        def respond(request):
            calls.append(request.method)
            if request.method == "POST":
                assert not request.url.query
                secret = json.loads((profile / "rotation.json").read_text())["admin"]
                assert secret.encode() in request.content
                raise httpx.ReadTimeout("Lost reply")
            if len(calls) > 1:
                assert (
                    item["password"]
                    == json.loads((profile / "rotation.json").read_text())["admin"]
                )
            return httpx.Response(200, json={"locked": len(calls) == 1})

        return httpx.Client(
            transport=httpx.MockTransport(respond), base_url="https://test"
        )

    monkeypatch.setattr(private_rotate.gateway_config, "client_connection", create)
    monkeypatch.setattr(private_rotate.time, "sleep", lambda delay: None)
    private_rotate.rotate(profile, "first")
    assert (profile / "rotation.json").stat().st_mode & 0o777 == 0o600
    private_rotate.rotate(profile, None, verify_only=True)
    with pytest.raises(FileExistsError):
        private_rotate.reserve(profile, "ignored")
    assert calls == ["GET", "POST", "GET", "GET"]
    profile.chmod(0o755)
    with pytest.raises(ValueError):
        private_rotate.rotate(profile, "ignored")
