"""Tasten: Tara an der Waage, „Bilder aufnehmen“ an jedem Spielzeug."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WiegestationConfigEntry
from .const import SUBENTRY_TOY
from .entity import StationEntity, ToyEntity
from .images import async_wait_for_capture, camera_slots, start_capture
from .manager import StationManager


async def async_setup_entry(
    hass: HomeAssistant, entry: WiegestationConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    manager = entry.runtime_data
    async_add_entities([TareButton(manager)])
    if camera_slots(entry.options):
        for subentry in entry.subentries.values():
            if subentry.subentry_type == SUBENTRY_TOY:
                async_add_entities([CaptureButton(manager, subentry)], config_subentry_id=subentry.subentry_id)


class TareButton(StationEntity, ButtonEntity):
    """Setzt das Gewicht auf der Platte auf null, zum Beispiel mit einer Schale darauf."""

    _attr_translation_key = "tare"

    def __init__(self, manager: StationManager) -> None:
        super().__init__(manager, "tare")

    async def async_press(self) -> None:
        await self.manager.async_tare()


class CaptureButton(ToyEntity, ButtonEntity):
    """Nimmt die Bilder des Spielzeugs neu auf, zum Beispiel für ein Spielzeug, das vor den Kameras angelernt wurde."""

    _attr_translation_key = "capture_images"

    def __init__(self, manager: StationManager, subentry: ConfigSubentry) -> None:
        super().__init__(manager, subentry, f"toy_{subentry.subentry_id}_capture")

    @property
    def available(self) -> bool:
        return True  # die Kameras brauchen keine Waage

    async def async_press(self) -> None:
        start_capture(self.hass, self.manager.entry, self.toy_id)
        await async_wait_for_capture(self.hass, self.toy_id)
