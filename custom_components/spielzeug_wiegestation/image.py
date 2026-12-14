"""Bilder: je Spielzeug und Kamera das Bild vom Anlernen, auf der Geräteseite des Spielzeugs."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from homeassistant.components.image import ImageEntity
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import WiegestationConfigEntry
from .const import SUBENTRY_TOY
from .entity import toy_device_info
from .images import CameraSlot, camera_slots, image_path, signal_images
from .manager import StationManager, toy_number


async def async_setup_entry(
    hass: HomeAssistant, entry: WiegestationConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    manager = entry.runtime_data
    slots = camera_slots(entry.options)
    for subentry in entry.subentries.values():
        if subentry.subentry_type == SUBENTRY_TOY and slots:
            async_add_entities(
                [ToyImage(hass, manager, subentry, slot) for slot in slots], config_subentry_id=subentry.subentry_id
            )


def _modified(path: Path) -> datetime | None:
    try:
        return dt_util.utc_from_timestamp(path.stat().st_mtime)
    except OSError:
        return None


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except OSError:
        return None


class ToyImage(ImageEntity):
    """Das Bild einer Kamera vom Anlernen. Leer, bis es eins gibt."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "toy_image"
    _attr_content_type = "image/jpeg"

    def __init__(
        self, hass: HomeAssistant, manager: StationManager, subentry: ConfigSubentry, slot: CameraSlot
    ) -> None:
        super().__init__(hass)
        self.toy_id = subentry.subentry_id
        self.path = image_path(hass, manager.entry.options, slot, toy_number(subentry))
        self._attr_unique_id = f"{manager.entry.entry_id}_toy_{subentry.subentry_id}_image_{slot.index}"
        self._attr_translation_placeholders = {"camera": slot.prefix}
        self._attr_device_info = toy_device_info(manager, subentry)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, signal_images(self.toy_id), self._async_refresh))
        self._attr_image_last_updated = await self.hass.async_add_executor_job(_modified, self.path)

    async def _async_refresh(self) -> None:
        """Neue Bilder sind abgelegt: Zeit der Datei übernehmen, damit das Frontend das neue Bild holt."""
        self._attr_image_last_updated = await self.hass.async_add_executor_job(_modified, self.path)
        self.async_write_ha_state()

    async def async_image(self) -> bytes | None:
        return await self.hass.async_add_executor_job(_read, self.path)
