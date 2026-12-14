"""Spielzeug erkennen: Ereignisse, Entities, Nullpunkt-Nachführung und Anlernen."""

from __future__ import annotations

from datetime import timedelta
from types import MappingProxyType

import pytest
from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER, ConfigSubentry
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_capture_events, async_fire_time_changed

from custom_components.spielzeug_wiegestation.const import (
    CONF_DESCRIPTION,
    CONF_TAUGHT,
    CONF_THREAD,
    CONF_TOLERANCE,
    CONF_WEIGHT,
    DOMAIN,
    EVENT_TOY_CHANGED,
    EVENT_TOY_DELETED,
    EVENT_TOY_NAMED,
    EVENT_TOY_PLACED,
    EVENT_TOY_REMOVED,
    EVENT_TOY_TAUGHT,
    EVENT_UNKNOWN_PLACED,
    EVENT_UNKNOWN_REMOVED,
    SERVICE_SET_TOY_THREAD,
    SUBENTRY_TOY,
)
from custom_components.spielzeug_wiegestation.diagnostics import async_get_config_entry_diagnostics

from .conftest import Clock, entity_id_of, set_cells, setup_station, station_entry, toy_data
from .test_config_flow import register_esphome_cells

ZERO = [100000, 200000, 300000, 400000]
FACTOR = 0.002  # g je Zähler, bei allen Zellen gleich
ON_ONE_CELL = (1.0, 0.0, 0.0, 0.0)  # die ganze Last auf Zelle 1: eine Änderung ist ein einziges Ereignis
TOYS = (toy_data("teddy", "Teddy", 250.0, 12.5), toy_data("auto", "Auto", 80.0, 4.0))


def raws_for(weight: float) -> list[float]:
    return [z + share * weight / FACTOR for z, share in zip(ZERO, ON_ONE_CELL, strict=True)]


async def quiet(hass, clock: Clock, seconds: float = 3) -> None:
    """Lässt Zeit vergehen, bis die Waage ruhig ist und die Erkennung läuft."""
    clock.advance(seconds)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await hass.async_block_till_done()


async def put(hass, clock: Clock, weight: float, seconds: float = 3) -> None:
    """Legt so viel Gewicht auf die Platte (insgesamt) und wartet, bis die Waage ruhig ist."""
    set_cells(hass, raws_for(weight))
    await hass.async_block_till_done()
    await quiet(hass, clock, seconds)


async def station(hass, clock: Clock, toys=TOYS, **options):
    """Eine geeichte Waage mit leerer Platte, auf der die Erkennung schon läuft."""
    entry = station_entry(toys=toys, **options)
    manager = await setup_station(hass, entry, ZERO)
    await manager.async_set_zero()
    await manager.async_apply_factors([FACTOR] * 4)
    await quiet(hass, clock)  # die erste ruhige leere Platte ist der Anfang
    return entry, manager


def state_of(hass, entry, domain: str, key: str):
    return hass.states.get(entity_id_of(hass, entry, domain, key))


# --------------------------------------------------------------------------- Ereignisse
async def test_placing_a_known_toy_fires_an_event_and_switches_its_sensor(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock)
    placed = async_capture_events(hass, EVENT_TOY_PLACED)
    await put(hass, clock, 250.0)
    assert len(placed) == 1
    data = placed[0].data
    assert (data["toy"], data["toy_id"], data["entry_id"], data["station"]) == (
        "Teddy",
        "teddy",
        entry.entry_id,
        "Spielzeug Wiegestation",
    )
    assert data["weight"] == pytest.approx(250.0, abs=0.1)
    assert data["total"] == pytest.approx(250.0, abs=0.1)
    assert state_of(hass, entry, "binary_sensor", "toy_teddy").state == "on"
    assert state_of(hass, entry, "binary_sensor", "toy_auto").state == "off"
    plate = state_of(hass, entry, "sensor", "plate_items")
    assert plate.state == "1"
    assert plate.attributes["toys"] == ["Teddy"]
    assert plate.attributes["unknown_g"] == []


async def test_removing_the_toy_fires_removed_and_switches_the_sensor_off(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock)
    await put(hass, clock, 250.0)
    removed = async_capture_events(hass, EVENT_TOY_REMOVED)
    await put(hass, clock, 0.0)
    assert [event.data["toy"] for event in removed] == ["Teddy"]
    assert removed[0].data["weight"] == pytest.approx(250.0, abs=0.1)
    assert state_of(hass, entry, "binary_sensor", "toy_teddy").state == "off"
    assert state_of(hass, entry, "sensor", "plate_items").state == "0"


async def test_an_unknown_thing_fires_the_unknown_events(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock)
    placed = async_capture_events(hass, EVENT_UNKNOWN_PLACED)
    removed = async_capture_events(hass, EVENT_UNKNOWN_REMOVED)
    toy_events = async_capture_events(hass, EVENT_TOY_PLACED)
    await put(hass, clock, 150.0)
    assert len(placed) == 1
    assert placed[0].data["weight"] == pytest.approx(150.0, abs=0.1)
    assert "toy" not in placed[0].data
    plate = state_of(hass, entry, "sensor", "plate_items")
    assert (plate.state, plate.attributes["toys"]) == ("1", [])
    assert plate.attributes["unknown_g"] == [pytest.approx(150.0, abs=0.1)]
    await put(hass, clock, 0.0)
    assert len(removed) == 1
    assert removed[0].data["weight"] == pytest.approx(150.0, abs=0.1)
    assert toy_events == []


async def test_two_toys_one_after_the_other(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock)
    placed = async_capture_events(hass, EVENT_TOY_PLACED)
    await put(hass, clock, 250.0)
    await put(hass, clock, 330.0)
    assert [event.data["toy"] for event in placed] == ["Teddy", "Auto"]
    assert state_of(hass, entry, "sensor", "plate_items").attributes["toys"] == ["Teddy", "Auto"]
    removed = async_capture_events(hass, EVENT_TOY_REMOVED)
    await put(hass, clock, 250.0)
    assert [event.data["toy"] for event in removed] == ["Auto"]
    assert state_of(hass, entry, "binary_sensor", "toy_teddy").state == "on"
    assert state_of(hass, entry, "binary_sensor", "toy_auto").state == "off"


async def test_noise_and_wobble_do_not_fire_events(hass, clock: Clock) -> None:
    _entry, _manager = await station(hass, clock)
    events = [
        async_capture_events(hass, event)
        for event in (EVENT_TOY_PLACED, EVENT_TOY_REMOVED, EVENT_UNKNOWN_PLACED, EVENT_UNKNOWN_REMOVED)
    ]
    for weight in (0.4, -0.8, 1.1, -1.5, 0.2):
        await put(hass, clock, weight)
    assert all(not captured for captured in events)


async def test_nothing_is_recognised_before_the_scale_is_calibrated(hass, clock: Clock) -> None:
    entry = station_entry(toys=TOYS)
    await setup_station(hass, entry, ZERO)
    events = async_capture_events(hass, EVENT_UNKNOWN_PLACED)
    await put(hass, clock, 250.0)
    assert events == []
    assert state_of(hass, entry, "binary_sensor", "toy_teddy").state == "unavailable"
    assert state_of(hass, entry, "sensor", "plate_items").state == "unavailable"


async def test_tare_with_a_toy_on_the_plate_starts_the_recognition_afresh(hass, clock: Clock) -> None:
    entry, manager = await station(hass, clock)
    await put(hass, clock, 250.0)  # eine Schale, die der Nutzer jetzt auf null setzt
    placed = async_capture_events(hass, EVENT_UNKNOWN_PLACED)
    await manager.async_tare()
    await quiet(hass, clock)
    assert placed == []
    assert state_of(hass, entry, "binary_sensor", "toy_teddy").state == "off"
    assert state_of(hass, entry, "sensor", "plate_items").state == "0"


# --------------------------------------------------------------------------- Nullpunkt nachführen
async def test_a_drifting_empty_plate_is_zeroed_without_events(hass, clock: Clock) -> None:
    entry, manager = await station(hass, clock)
    events = async_capture_events(hass, EVENT_UNKNOWN_PLACED)
    weight = entity_id_of(hass, entry, "sensor", "weight")
    for gross in (2.0, 4.0, 6.0, 8.0):  # die leere Platte kriecht ruhig, jeder Schritt unter der Mindestgröße
        await put(hass, clock, gross, seconds=12)
        assert float(hass.states.get(weight).state) == pytest.approx(0.0, abs=0.05)
    assert events == []
    assert manager.calibration.tare_g == pytest.approx(8.0)
    assert state_of(hass, entry, "binary_sensor", "occupied").state == "off"


async def test_the_zero_is_not_moved_while_a_toy_lies_on_the_plate(hass, clock: Clock) -> None:
    entry, manager = await station(hass, clock)
    await put(hass, clock, 250.0)
    await put(hass, clock, 252.0)
    assert manager.calibration.tare_g == 0.0
    assert float(state_of(hass, entry, "sensor", "weight").state) == pytest.approx(252.0, abs=2.1)


async def test_a_small_unknown_thing_is_not_swallowed_by_the_zero(hass, clock: Clock) -> None:
    entry, manager = await station(hass, clock)
    events = async_capture_events(hass, EVENT_UNKNOWN_PLACED)
    await put(hass, clock, 8.0)
    assert len(events) == 1
    assert manager.calibration.tare_g == 0.0
    assert float(state_of(hass, entry, "sensor", "weight").state) == pytest.approx(8.0, abs=0.1)


async def test_a_zero_drift_with_nothing_on_the_plate_at_the_start_is_zeroed(hass, clock: Clock) -> None:
    entry = station_entry(toys=TOYS)
    manager = await setup_station(hass, entry, ZERO)
    await manager.async_set_zero()
    await manager.async_apply_factors([FACTOR] * 4)
    set_cells(hass, raws_for(6.0))  # beim Start steht die leere Platte schon 6 g daneben
    await hass.async_block_till_done()
    await quiet(hass, clock, 12)
    assert manager.calibration.tare_g == pytest.approx(6.0)
    assert manager.plate_items == []
    assert state_of(hass, entry, "binary_sensor", "occupied").state == "off"


# --------------------------------------------------------------------------- Spielzeuge ändern
async def test_adding_a_toy_reloads_the_station_and_adds_its_sensor(hass, clock: Clock) -> None:
    entry, manager = await station(hass, clock)
    hass.config_entries.async_add_subentry(
        entry,
        ConfigSubentry(
            data=MappingProxyType({CONF_WEIGHT: 30.0, CONF_TOLERANCE: 3.0}),
            subentry_type=SUBENTRY_TOY,
            title="Ball",
            unique_id=None,
        ),
    )
    await hass.async_block_till_done()
    assert entry.runtime_data is not manager
    assert [toy.name for toy in entry.runtime_data.toys] == ["Teddy", "Auto", "Ball"]
    ball = next(sub for sub in entry.subentries.values() if sub.title == "Ball")
    assert entity_id_of(hass, entry, "binary_sensor", f"toy_{ball.subentry_id}")


async def test_removing_a_toy_removes_its_sensor(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock)
    unique_id = f"{entry.entry_id}_toy_auto"
    assert er.async_get(hass).async_get_entity_id("binary_sensor", DOMAIN, unique_id)
    hass.config_entries.async_remove_subentry(entry, "auto")
    await hass.async_block_till_done()
    assert er.async_get(hass).async_get_entity_id("binary_sensor", DOMAIN, unique_id) is None
    assert [toy.name for toy in entry.runtime_data.toys] == ["Teddy"]


async def test_a_toy_renamed_reloads_with_the_new_name(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock)
    hass.config_entries.async_update_subentry(entry, entry.subentries["teddy"], title="Bär")
    await hass.async_block_till_done()
    assert [toy.name for toy in entry.runtime_data.toys] == ["Bär", "Auto"]


async def test_diagnostics_list_the_toys_and_what_is_on_the_plate(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock)
    await put(hass, clock, 250.0)
    data = await async_get_config_entry_diagnostics(hass, entry)
    assert data["toys"] == [  # beide sind über die Migration durchgelaufen und haben darum schon eine Nummer
        {"name": "Teddy", "number": 1, "weight_g": 250.0, "tolerance_g": 12.5},
        {"name": "Auto", "number": 2, "weight_g": 80.0, "tolerance_g": 4.0},
    ]
    assert [item["name"] for item in data["on_plate"]] == ["Teddy"]
    assert data["on_plate"][0]["weight_g"] == pytest.approx(250.0, abs=0.1)


# --------------------------------------------------------------------------- Anlernen
async def open_flow(hass, entry, source=SOURCE_USER, subentry_id=None):
    context = {"source": source}
    if subentry_id:
        context["subentry_id"] = subentry_id
    return await hass.config_entries.subentries.async_init((entry.entry_id, SUBENTRY_TOY), context=context)


def suggested(result) -> dict:
    return {str(key): key.description["suggested_value"] for key in result["data_schema"].schema if key.description}


async def test_teaching_a_toy_fills_in_the_measured_weight(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock, toys=())
    await put(hass, clock, 120.4)
    result = await open_flow(hass, entry)
    assert result["type"] is FlowResultType.FORM
    assert suggested(result) == {"weight_g": pytest.approx(120.4, abs=0.1)}
    assert result["description_placeholders"]["current"] == "120.4"
    assert result["description_placeholders"]["number"] == "1"
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"weight_g": 120.4})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (subentry,) = entry.subentries.values()
    assert subentry.title == "Toy no. 1"  # noch ohne Namen
    assert dict(subentry.data) == {  # Toleranz 1 % des Gewichts, mindestens 3 g, Datum von heute
        "name": "",
        "number": 1,
        "weight_g": 120.4,
        "tolerance_g": 3.0,
        "description": "",
        "taught_at": dt_util.now().date().isoformat(),
    }
    await hass.async_block_till_done()
    assert [toy.name for toy in entry.runtime_data.toys] == ["Toy no. 1"]


async def test_teaching_keeps_an_explicit_tolerance(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock, toys=())
    result = await open_flow(hass, entry)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"weight_g": 30.0, "tolerance_g": 7.0}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    data = dict(next(iter(entry.subentries.values())).data)
    assert (data["weight_g"], data["tolerance_g"]) == (30.0, 7.0)


async def test_teaching_twice_gives_rising_numbers_that_do_not_repeat_after_deleting(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock, toys=())
    for weight in (30.0, 40.0):
        result = await open_flow(hass, entry)
        await hass.config_entries.subentries.async_configure(result["flow_id"], {"weight_g": weight})
    numbers = sorted(sub.data["number"] for sub in entry.subentries.values())
    assert numbers == [1, 2]
    first_id = next(sub.subentry_id for sub in entry.subentries.values() if sub.data["number"] == 1)
    hass.config_entries.async_remove_subentry(entry, first_id)
    await hass.async_block_till_done()
    result = await open_flow(hass, entry)
    await hass.config_entries.subentries.async_configure(result["flow_id"], {"weight_g": 50.0})
    numbers = sorted(sub.data["number"] for sub in entry.subentries.values())
    assert numbers == [2, 3]  # die 1 kommt nicht wieder


async def test_numbers_from_migration_survive_deleting_every_migrated_toy(hass, clock: Clock) -> None:
    """Teddy und Auto kommen über die Migration mit Nummer 1 und 2 herein (siehe die Diagnose-Tests), ohne dass
    dabei async_next_number lief. Löscht man beide, darf das nächste Spielzeug nicht wieder bei 1 anfangen."""
    entry, _manager = await station(hass, clock)  # TOYS: Teddy, Auto
    for subentry_id in list(entry.subentries):
        hass.config_entries.async_remove_subentry(entry, subentry_id)
    await hass.async_block_till_done()
    result = await open_flow(hass, entry)
    await hass.config_entries.subentries.async_configure(result["flow_id"], {"weight_g": 50.0})
    (toy,) = entry.subentries.values()
    assert toy.data["number"] == 3


async def test_naming_a_toy_keeps_its_number_and_fires_named(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock, toys=())
    result = await open_flow(hass, entry)
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"weight_g": 120.4})
    (subentry,) = entry.subentries.values()
    await hass.async_block_till_done()
    named = async_capture_events(hass, EVENT_TOY_NAMED)
    result = await open_flow(hass, entry, SOURCE_RECONFIGURE, subentry.subentry_id)
    assert result["description_placeholders"]["number"] == "1"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"name": "Bagger", "weight_g": 120.4}
    )
    assert result["type"] is FlowResultType.ABORT
    toy = entry.subentries[subentry.subentry_id]
    assert (toy.title, toy.data["name"], toy.data["number"]) == ("Bagger", "Bagger", 1)
    await hass.async_block_till_done()
    assert [event.data["name"] for event in named] == ["Bagger"]
    assert named[0].data["number"] == 1
    assert named[0].data["images"] == []  # keine Kameras eingetragen


async def test_teaching_without_a_steady_scale_leaves_the_weight_empty(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock, toys=())
    set_cells(hass, raws_for(120.0))  # eben aufgelegt, noch nicht ruhig
    await hass.async_block_till_done()
    result = await open_flow(hass, entry)
    assert suggested(result) == {}
    assert result["description_placeholders"]["current"] == "–"


@pytest.mark.parametrize(
    ("fields", "errors"),
    [
        ({"weight_g": 3.0}, {"weight_g": "too_light"}),
        ({"weight_g": 255.0}, {"base": "overlap"}),
        ({"weight_g": 100.0, "tolerance_g": 200.0}, {"base": "overlap"}),
    ],
)
async def test_teaching_checks_weight_and_overlap(hass, clock: Clock, fields, errors) -> None:
    entry, _manager = await station(hass, clock)
    result = await open_flow(hass, entry)
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], fields)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == errors
    if "base" in errors:
        assert result["description_placeholders"]["other"] in ("Teddy", "Auto")
    assert len(entry.subentries) == 2  # nichts wurde angelegt


@pytest.mark.parametrize(
    ("fields", "errors"),
    [
        ({"name": "teddy", "weight_g": 80.0}, {"name": "name_exists"}),
        ({"name": "Bär", "weight_g": 255.0}, {"base": "overlap"}),  # Auto selbst zählt nicht, Teddys Gewicht passt
    ],
)
async def test_reconfiguring_checks_name_and_overlap(hass, clock: Clock, fields, errors) -> None:
    entry, _manager = await station(hass, clock)
    result = await open_flow(hass, entry, SOURCE_RECONFIGURE, "auto")
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], fields)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == errors


async def test_reconfiguring_a_toy_changes_name_weight_and_tolerance(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock)
    result = await open_flow(hass, entry, SOURCE_RECONFIGURE, "teddy")
    assert result["type"] is FlowResultType.FORM
    assert suggested(result) == {"name": "Teddy", "weight_g": 250.0, "tolerance_g": 12.5}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {"name": "Teddy neu", "weight_g": 255.0, "tolerance_g": 10.0},  # der Teddy selbst zählt nicht
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    teddy = entry.subentries["teddy"]
    assert teddy.title == "Teddy neu"
    assert (teddy.data["weight_g"], teddy.data["tolerance_g"]) == (255.0, 10.0)


# --------------------------------------------------------------------------- Geräte
async def test_toy_devices_hang_off_the_device_of_the_cells(hass, clock: Clock) -> None:
    device_id = register_esphome_cells(hass)
    entry, _manager = await station(hass, clock)
    registry = er.async_get(hass)
    devices = dr.async_get(hass)
    assert registry.async_get(entity_id_of(hass, entry, "sensor", "weight")).device_id == device_id
    teddy = devices.async_get(registry.async_get(entity_id_of(hass, entry, "binary_sensor", "toy_teddy")).device_id)
    assert teddy.id != device_id
    assert teddy.via_device_id == device_id
    assert len(devices.devices) == 3  # die Zellen, Teddy, Auto


async def test_without_a_device_every_toy_still_gets_its_own_linked_to_the_station(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock)
    registry = er.async_get(hass)
    devices = dr.async_get(hass)
    station_device_id = registry.async_get(entity_id_of(hass, entry, "sensor", "weight")).device_id
    teddy = devices.async_get(registry.async_get(entity_id_of(hass, entry, "binary_sensor", "toy_teddy")).device_id)
    assert teddy.id != station_device_id
    assert teddy.via_device_id == station_device_id
    assert (teddy.name, teddy.identifiers) == ("Teddy", {(DOMAIN, "teddy")})
    assert entity_id_of(hass, entry, "binary_sensor", "toy_teddy") == "binary_sensor.teddy"


# --------------------------------------------------------------------------- Steckbrief und Thread
def new_toy(title: str, weight: float, tolerance: float, **extra) -> ConfigSubentry:
    return ConfigSubentry(
        data=MappingProxyType({CONF_WEIGHT: weight, CONF_TOLERANCE: tolerance, **extra}),
        subentry_type=SUBENTRY_TOY,
        title=title,
        unique_id=None,
    )


async def test_teaching_a_toy_fires_the_event_with_its_card(hass, clock: Clock) -> None:
    entry, manager = await station(hass, clock, toys=())
    taught = async_capture_events(hass, EVENT_TOY_TAUGHT)
    result = await open_flow(hass, entry)
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"weight_g": 120.0})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    (subentry,) = entry.subentries.values()
    assert [event.data for event in taught] == [
        {
            "entry_id": entry.entry_id,
            "station": "Spielzeug Wiegestation",
            "toy": "Toy no. 1",  # noch ohne Namen
            "toy_id": subentry.subentry_id,
            "number": 1,
            "name": "",
            "weight": 120.0,
            "tolerance": 3.0,  # 1 % von 120 g, mindestens 3 g
            "description": "",
            "taught_at": dt_util.now().date().isoformat(),
            "thread_id": "",
        }
    ]
    assert entry.runtime_data is not manager  # ein neues Spielzeug lädt die Waage neu
    # das neue Laden meldet es nicht noch einmal
    assert len(taught) == 1


async def test_changing_a_toy_fires_changed_and_deleting_it_fires_deleted(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock)
    changed = async_capture_events(hass, EVENT_TOY_CHANGED)
    deleted = async_capture_events(hass, EVENT_TOY_DELETED)
    hass.config_entries.async_update_subentry(entry, entry.subentries["teddy"], title="Bär")
    await hass.async_block_till_done()
    assert [(event.data["toy"], event.data["toy_id"]) for event in changed] == [("Bär", "teddy")]
    hass.config_entries.async_remove_subentry(entry, "auto")
    await hass.async_block_till_done()
    assert [(event.data["toy"], event.data["toy_id"], event.data["weight"]) for event in deleted] == [
        ("Auto", "auto", 80.0)
    ]
    assert len(changed) == 1


async def test_a_new_description_changes_the_card_without_a_reload(hass, clock: Clock) -> None:
    entry, manager = await station(hass, clock)
    changed = async_capture_events(hass, EVENT_TOY_CHANGED)
    teddy = entry.subentries["teddy"]
    hass.config_entries.async_update_subentry(entry, teddy, data={**teddy.data, CONF_DESCRIPTION: "Braun, 30 cm"})
    await hass.async_block_till_done()
    assert entry.runtime_data is manager  # die Erkennung läuft weiter
    assert [event.data["description"] for event in changed] == ["Braun, 30 cm"]
    assert state_of(hass, entry, "binary_sensor", "toy_teddy").attributes["description"] == "Braun, 30 cm"


async def test_the_toy_sensor_shows_the_card(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock)
    attributes = state_of(hass, entry, "binary_sensor", "toy_teddy").attributes
    assert (attributes["weight_g"], attributes["tolerance_g"], attributes["thread_id"]) == (250.0, 12.5, "")


async def test_the_thread_service_links_a_toy_without_reloading(hass, clock: Clock) -> None:
    entry, manager = await station(hass, clock)
    events = [async_capture_events(hass, name) for name in (EVENT_TOY_CHANGED, EVENT_TOY_TAUGHT, EVENT_TOY_DELETED)]
    await hass.services.async_call(
        DOMAIN, SERVICE_SET_TOY_THREAD, {"toy_id": "teddy", "thread_id": " 1234567890123456789 "}, blocking=True
    )
    await hass.async_block_till_done()
    assert entry.subentries["teddy"].data[CONF_THREAD] == "1234567890123456789"
    assert entry.runtime_data is manager
    assert all(not captured for captured in events)  # nur der Faden, kein Ändern des Spielzeugs
    assert state_of(hass, entry, "binary_sensor", "toy_teddy").attributes["thread_id"] == "1234567890123456789"
    # beim Auflegen und Wegnehmen steht der Thread im Ereignis, bei einem Spielzeug ohne Thread ist er leer
    placed = async_capture_events(hass, EVENT_TOY_PLACED)
    await put(hass, clock, 250.0)
    await put(hass, clock, 330.0)
    assert [(event.data["toy"], event.data["thread_id"]) for event in placed] == [
        ("Teddy", "1234567890123456789"),
        ("Auto", ""),
    ]


async def test_an_empty_thread_removes_the_link(hass, clock: Clock) -> None:
    entry, _manager = await station(hass, clock)
    await hass.services.async_call(
        DOMAIN, SERVICE_SET_TOY_THREAD, {"toy_id": "teddy", "thread_id": "42"}, blocking=True
    )
    await hass.services.async_call(DOMAIN, SERVICE_SET_TOY_THREAD, {"toy_id": "teddy", "thread_id": ""}, blocking=True)
    assert entry.subentries["teddy"].data[CONF_THREAD] == ""


async def test_the_thread_service_needs_a_known_toy(hass, clock: Clock) -> None:
    await station(hass, clock)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, SERVICE_SET_TOY_THREAD, {"toy_id": "gibt-es-nicht", "thread_id": "1"}, blocking=True
        )


async def test_reconfiguring_keeps_the_thread_and_the_taught_date(hass, clock: Clock) -> None:
    toy = toy_data("teddy", "Teddy", 250.0, 12.5)
    toy["data"] = {**toy["data"], CONF_THREAD: "777", CONF_TAUGHT: "2026-10-01", CONF_DESCRIPTION: "alt"}
    entry, _manager = await station(hass, clock, toys=(toy,))
    result = await open_flow(hass, entry, SOURCE_RECONFIGURE, "teddy")
    assert suggested(result)["description"] == "alt"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"name": "Teddy", "weight_g": 250.0, "tolerance_g": 12.5, "description": "neu"}
    )
    assert result["type"] is FlowResultType.ABORT
    data = entry.subentries["teddy"].data
    assert (data[CONF_THREAD], data[CONF_TAUGHT], data[CONF_DESCRIPTION]) == ("777", "2026-10-01", "neu")
