"""Basisklassen der Entities: die Waage hängt sich an das Gerät der Zellen, jedes Spielzeug hat sein eigenes Gerät."""

from __future__ import annotations

from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device import async_entity_id_to_device
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .manager import StationManager, numbered_title, toy_number


def station_device(manager: StationManager) -> dr.DeviceEntry:
    """Das Gerät der Waage: das ESPHome-Gerät der Zellen oder das eigene, bei Bedarf gleich angelegt.

    Direkt über die Registry statt über die Entity-Plattform: Die Plattformen von Sensor, Binärsensor, Taste und Bild
    laufen gleichzeitig, auf die Reihenfolge ist also kein Verlass. `async_get_or_create` ist dafür gemacht, zweimal
    mit denselben Kennungen zu kommen und immer dasselbe Gerät zurückzugeben.
    """
    if device := async_entity_id_to_device(manager.hass, manager.cells[0]):
        return device
    return dr.async_get(manager.hass).async_get_or_create(
        config_entry_id=manager.entry.entry_id,
        identifiers={(DOMAIN, manager.entry.entry_id)},
        name=manager.entry.title,
        manufacturer="RedDragonNode",
        model="Spielzeug Wiegestation",
    )


def toy_device_info(manager: StationManager, subentry: ConfigSubentry) -> DeviceInfo:
    """Das Gerät eines Spielzeugs: Seine Seite zeigt Bilder, Steckbrief und Verlauf, es hängt an der Waage."""
    return DeviceInfo(
        identifiers={(DOMAIN, subentry.subentry_id)},
        name=subentry.title,
        manufacturer="RedDragonNode",
        model=numbered_title(manager.hass, toy_number(subentry)),
        via_device_id=station_device(manager).id,
    )


class StationEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager: StationManager, key: str) -> None:
        self.manager = manager
        self._attr_unique_id = f"{manager.entry.entry_id}_{key}"
        self.device_entry = station_device(manager)  # alles liegt auf der Geräteseite der Waage, neben den Rohwerten

    @property
    def available(self) -> bool:
        return self.manager.available

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, self.manager.signal, self._update))

    @callback
    def _update(self) -> None:
        self.async_write_ha_state()


class ToyEntity(StationEntity):
    """Eine Entity auf dem Gerät eines Spielzeugs."""

    def __init__(self, manager: StationManager, subentry: ConfigSubentry, key: str) -> None:
        super().__init__(manager, key)
        self.toy_id = subentry.subentry_id
        self.device_entry = None
        self._attr_device_info = toy_device_info(manager, subentry)
