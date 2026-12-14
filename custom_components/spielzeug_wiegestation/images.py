"""Bilder der Spielzeuge: beim Anlernen von den Kameras geholt und als Datei abgelegt, eine je Kamera.

Die Dateien heißen nach dem Kürzel der Kamera und der Nummer des Spielzeugs, zum Beispiel `VL_007.jpg`. Ein neues Bild
überschreibt das alte. Liegt der Ordner in einem Medienordner von HA, sind die Bilder auch im Medienbrowser zu sehen,
und Discord Hub kann sie als Medienquelle anhängen.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from homeassistant.components import camera
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send

from . import const
from .const import CAMERA_SLOTS, CONF_NUMBER, DOMAIN, OPT_CAMERA, OPT_IMAGE_DIR, OPT_PREFIX, OPT_SNAPSHOT_BUTTONS

_LOGGER = logging.getLogger(__name__)
_NOT_ALLOWED = re.compile(r"[^\w-]")


@dataclass(frozen=True, slots=True)
class CameraSlot:
    index: int  # 1 bis CAMERA_SLOTS, so steht die Kamera in den Optionen
    camera: str  # Entity der Kamera
    prefix: str  # Kürzel am Anfang des Dateinamens


def clean_prefix(text: object) -> str:
    """Nur Buchstaben, Ziffern, `-` und `_`: das Kürzel wird Teil eines Dateinamens."""
    return _NOT_ALLOWED.sub("", str(text or "")).strip("-_")


def camera_slots(options: Mapping[str, Any]) -> list[CameraSlot]:
    """Die eingetragenen Kameras. Ohne Kürzel steht die Nummer des Felds am Anfang des Dateinamens."""
    slots: list[CameraSlot] = []
    for index in range(1, CAMERA_SLOTS + 1):
        entity_id = str(options.get(f"{OPT_CAMERA}{index}") or "").strip()
        if entity_id:
            slots.append(CameraSlot(index, entity_id, clean_prefix(options.get(f"{OPT_PREFIX}{index}")) or str(index)))
    return slots


def default_image_dir(hass: HomeAssistant) -> Path:
    dirs = hass.config.media_dirs
    root = dirs.get("local") or next(iter(dirs.values()), None) or hass.config.path("media")
    return Path(root) / DOMAIN


def image_dir(hass: HomeAssistant, options: Mapping[str, Any]) -> Path:
    folder = str(options.get(OPT_IMAGE_DIR) or "").strip()
    return Path(folder) if folder else default_image_dir(hass)


def file_name(prefix: str, number: int) -> str:
    return f"{prefix}_{number:03d}.jpg"


def image_path(hass: HomeAssistant, options: Mapping[str, Any], slot: CameraSlot, number: int) -> Path:
    return image_dir(hass, options) / file_name(slot.prefix, number)


def media_reference(hass: HomeAssistant, path: Path) -> str:
    """So findet Discord Hub die Datei: als Medienquelle, wenn sie in einem Medienordner liegt, sonst als Pfad."""
    for source, root in hass.config.media_dirs.items():
        try:
            relative = path.relative_to(root)
        except ValueError:
            continue
        return f"media-source://media_source/{source}/{relative.as_posix()}"
    return str(path)


def signal_images(toy_id: str) -> str:
    """Wird gesendet, wenn neue Bilder eines Spielzeugs abgelegt sind."""
    return f"{DOMAIN}_images_{toy_id}"


def _write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _existing(paths: list[Path]) -> list[Path]:
    return [path for path in paths if path.is_file()]


def _captures(hass: HomeAssistant) -> dict[str, asyncio.Task[list[Path]]]:
    return hass.data.setdefault(DOMAIN, {}).setdefault("captures", {})


async def async_capture(hass: HomeAssistant, entry: ConfigEntry, toy_id: str) -> list[Path]:
    """Drückt die Knöpfe für ein frisches Standbild, wartet kurz und legt das Bild jeder Kamera ab.

    Eine Kamera, die kein Bild liefert, fehlt danach einfach. Gibt die abgelegten Dateien zurück.
    """
    subentry = entry.subentries.get(toy_id)
    slots = camera_slots(entry.options)
    if subentry is None or not slots:
        return []
    number = int(subentry.data.get(CONF_NUMBER, 0))
    if buttons := list(entry.options.get(OPT_SNAPSHOT_BUTTONS) or []):
        try:
            await hass.services.async_call("button", "press", {"entity_id": buttons}, blocking=True)
        except (HomeAssistantError, ValueError) as err:
            _LOGGER.warning("Knöpfe für frische Bilder gingen nicht: %s", err)
        await asyncio.sleep(const.SNAPSHOT_WAIT)
    saved: list[Path] = []
    for slot in slots:
        try:
            image = await camera.async_get_image(hass, slot.camera)
        except HomeAssistantError as err:
            _LOGGER.warning("Kein Bild von %s für %s: %s", slot.camera, subentry.title, err)
            continue
        path = image_path(hass, entry.options, slot, number)
        try:
            await hass.async_add_executor_job(_write, path, image.content)
        except OSError as err:
            _LOGGER.warning("Bild %s ließ sich nicht speichern: %s", path, err)
            continue
        saved.append(path)
    async_dispatcher_send(hass, signal_images(toy_id))
    return saved


def start_capture(hass: HomeAssistant, entry: ConfigEntry, toy_id: str) -> asyncio.Task[list[Path]]:
    """Startet die Aufnahme, nicht an den Eintrag gebunden: Nach dem Anlernen lädt die Waage neu."""
    captures = _captures(hass)
    task = hass.async_create_task(async_capture(hass, entry, toy_id), f"{DOMAIN} Bilder {toy_id}")
    captures[toy_id] = task

    def _done(finished: asyncio.Task[list[Path]]) -> None:
        if captures.get(toy_id) is finished:
            del captures[toy_id]

    task.add_done_callback(_done)
    return task


async def async_wait_for_capture(hass: HomeAssistant, toy_id: str) -> None:
    """Läuft gerade eine Aufnahme für dieses Spielzeug, wartet bis sie fertig ist."""
    if (task := _captures(hass).get(toy_id)) is not None:
        await asyncio.wait([task])


async def async_image_references(hass: HomeAssistant, entry: ConfigEntry, number: int) -> list[str]:
    """Die vorhandenen Bilder eines Spielzeugs, so angegeben, wie Discord Hub sie als Datei annimmt."""
    paths = [image_path(hass, entry.options, slot, number) for slot in camera_slots(entry.options)]
    return [media_reference(hass, path) for path in await hass.async_add_executor_job(_existing, paths)]
