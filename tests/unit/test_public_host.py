"""GARMIN_MCP_PUBLIC_HOST darf nie ohne Token greifen."""
import pytest

from garmin_mcp import _resolve_transport_security


def test_unset_keeps_sdk_default(monkeypatch):
    monkeypatch.delenv("GARMIN_MCP_PUBLIC_HOST", raising=False)
    assert _resolve_transport_security() is None


@pytest.mark.parametrize("token", ["", "zu-kurz"])
def test_public_host_requires_token(monkeypatch, token):
    monkeypatch.setenv("GARMIN_MCP_PUBLIC_HOST", "pi.example.ts.net")
    monkeypatch.setenv("GARMIN_MCP_HTTP_TOKEN", token)
    with pytest.raises(ValueError, match="GARMIN_MCP_HTTP_TOKEN"):
        _resolve_transport_security()


def test_public_host_with_token(monkeypatch):
    monkeypatch.setenv("GARMIN_MCP_PUBLIC_HOST", "pi.example.ts.net")
    monkeypatch.setenv("GARMIN_MCP_HTTP_TOKEN", "x" * 32)
    sec = _resolve_transport_security()
    assert "pi.example.ts.net" in sec.allowed_hosts
    assert "https://pi.example.ts.net" in sec.allowed_origins


def test_url_is_rejected(monkeypatch):
    monkeypatch.setenv("GARMIN_MCP_PUBLIC_HOST", "https://pi.example.ts.net/mcp")
    with pytest.raises(ValueError, match="bare host name"):
        _resolve_transport_security()
