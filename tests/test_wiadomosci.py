"""Tresc wiadomosci na zadanie (usluga pobierz_wiadomosc) z atrapami HA."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

import _ha_stub
from _pure import load_full

pytestmark = pytest.mark.skipif(
    not _ha_stub.STUBBED, reason="testy z atrapami HA; prawdziwy HA ma wlasne testy"
)

sensor = load_full("sensor") if _ha_stub.STUBBED else None


def _koordynator(tresc="Treść"):
    k = sensor.LibrusDataUpdateCoordinator(MagicMock(), MagicMock(), "wpis")
    k.client = MagicMock()
    k.client.async_get_message = AsyncMock(return_value=tresc)
    k.async_update_listeners = MagicMock()
    k.data = {"wiadomosci": [{"href": "7", "author": "Anna", "title": "Bal",
                              "date": "2026-10-01", "unread": True}]}
    return k


def test_zwraca_tresc_i_oznacza_jako_przeczytana():
    k = _koordynator()
    wynik = asyncio.run(k.async_pobierz_wiadomosc("7"))
    assert wynik["tresc"] == "Treść" and wynik["temat"] == "Bal"
    assert k.data["wiadomosci"][0]["unread"] is False
    assert "tresc" not in k.data["wiadomosci"][0]
    k.async_update_listeners.assert_called_once()


def test_nie_pobiera_spoza_listy():
    k = _koordynator()
    with pytest.raises(sensor.ServiceValidationError):
        asyncio.run(k.async_pobierz_wiadomosc("../../inne"))
    k.client.async_get_message.assert_not_awaited()


def test_blad_pobrania_zostawia_nieprzeczytana():
    k = _koordynator(tresc=None)
    with pytest.raises(sensor.HomeAssistantError):
        asyncio.run(k.async_pobierz_wiadomosc("7"))
    assert k.data["wiadomosci"][0]["unread"] is True
