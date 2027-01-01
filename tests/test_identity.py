import pytest

from mcp_gateway.identity.keys import KeyStore, generate_key, hash_key, parse_bearer


def test_hash_format():
    h = hash_key("abc")
    assert h.startswith("sha256:") and len(h) == 71


def test_authenticate(keystore):
    ident = keystore.authenticate("test-support-key")
    assert ident.agent_id == "support-agent" and ident.roles == ("support",)


def test_wrong_or_missing_key(keystore):
    assert keystore.authenticate("nope") is None
    assert keystore.authenticate("") is None
    assert keystore.authenticate(None) is None


def test_parse_bearer():
    assert parse_bearer("Bearer abc") == "abc"
    assert parse_bearer("bearer  abc ") == "abc"
    assert parse_bearer("Basic abc") is None
    assert parse_bearer("Bearer") is None
    assert parse_bearer(None) is None


def test_keystore_validation():
    good = {"agent_id": "a", "key_hash": hash_key("k")}
    with pytest.raises(ValueError):
        KeyStore([{"agent_id": "a", "key_hash": "plaintext"}])
    with pytest.raises(ValueError):
        KeyStore([good, {**good, "agent_id": "b"}])
    with pytest.raises(ValueError):
        KeyStore([good, {"agent_id": "a", "key_hash": hash_key("other")}])
    with pytest.raises(ValueError):
        KeyStore([{**good, "rate_per_minute": 0}])


def test_generated_keys_are_unique():
    a, b = generate_key(), generate_key()
    assert a != b and a.startswith("mgw_") and len(a) > 40
