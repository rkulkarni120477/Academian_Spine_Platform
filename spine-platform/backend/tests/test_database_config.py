import json
import secrets
from types import SimpleNamespace

import boto3
import pytest

from spine_platform.db import session


def test_database_secret_uses_verified_tls_and_never_embeds_a_password(monkeypatch):
    value = secrets.token_urlsafe(24)  # Memory-only synthetic credential, never persisted.
    arn = "arn:aws:secretsmanager:us-east-1:000000000000:secret:synthetic-test"
    monkeypatch.setattr(
        boto3,
        "client",
        lambda *_args, **_kwargs: SimpleNamespace(
            get_secret_value=lambda **_kw: {
                "SecretString": json.dumps(
                    {
                        "username": "runtime",
                        "password": value,
                        "host": "db.example.invalid",
                        "dbname": "spine",
                    }
                )
            }
        ),
    )
    captured = {}

    def fake_engine(url, **kwargs):
        captured.update(url=url, options=kwargs)
        return captured

    monkeypatch.setattr(session.sa, "create_engine", fake_engine)
    session.engine_from_secret(arn, "/run/secrets/rds-ca.pem")
    assert captured["url"].query["sslmode"] == "verify-full"
    assert captured["url"].query["sslrootcert"] == "/run/secrets/rds-ca.pem"
    assert value not in str(captured["url"])
    assert captured["options"]["hide_parameters"] is True


@pytest.mark.parametrize(
    "arn,ca", [("", ""), ("not-an-arn", "ca.pem"), ("arn:aws:secretsmanager:x", "")]
)
def test_database_config_fails_without_a_secret_reference_and_ca(arn, ca):
    with pytest.raises(ValueError):
        session.engine_from_secret(arn, ca)
