"""Konstanten der Spielzeug Wiegestation."""

from __future__ import annotations

DOMAIN = "spielzeug_wiegestation"

CELL_COUNT = 4  # eine Platte auf vier Wägezellen

# Eintrag (data)
CONF_CELLS = "cells"  # die Rohwert-Sensoren der vier Zellen, in der Reihenfolge Zelle 1 bis 4
CONF_NAME = "name"
FIELD_CELL = "cell_"  # Feldname im Formular: cell_1 bis cell_4

# Optionen
OPT_STABLE_SECONDS = "stable_seconds"
OPT_STABLE_TOLERANCE = "stable_tolerance_g"
OPT_OCCUPIED = "occupied_g"

# Optionen: Bilder der Spielzeuge
OPT_IMAGE_DIR = "image_dir"  # Ordner für die Bilder, leer: der Medienordner von HA plus DOMAIN
OPT_CAMERA = "camera_"  # camera_1 bis camera_4: die Kameras, von denen beim Anlernen ein Bild kommt
OPT_PREFIX = "prefix_"  # prefix_1 bis prefix_4: Kürzel am Anfang des Dateinamens, zum Beispiel VL für vorne links
OPT_SNAPSHOT_BUTTONS = "snapshot_buttons"  # Knöpfe, die vor dem Bild gedrückt werden (frisches Standbild)
CAMERA_SLOTS = 4
SNAPSHOT_WAIT = 3.0  # Sekunden zwischen dem Druck auf die Knöpfe und dem Abholen der Bilder

DEFAULT_STABLE_SECONDS = 2.0
DEFAULT_STABLE_TOLERANCE = 2.0
DEFAULT_OCCUPIED = 5.0
OCCUPIED_RELEASE = 0.6  # „belegt“ geht unter diesem Anteil der Schwelle wieder aus (verhindert Flackern)

# Spielzeuge (Untereinträge) und Erkennung
SUBENTRY_TOY = "toy"
CONF_WEIGHT = "weight_g"  # Gewicht des Spielzeugs in Gramm (Untereintrag) und Feld der Eichung
CONF_TOLERANCE = "tolerance_g"
CONF_DESCRIPTION = "description"  # freie Beschreibung des Spielzeugs für den Steckbrief
CONF_TAUGHT = "taught_at"  # Datum, an dem das Spielzeug angelernt wurde
CONF_THREAD = "thread_id"  # Thread des Spielzeugs (zum Beispiel in einem Discord-Forum), vom Nutzer verknüpft
CONF_NUMBER = "number"  # fortlaufende Nummer des Spielzeugs, vergeben beim Anlernen, bleibt auch mit Namen bestehen
# Der Name steht unter CONF_NAME in den Daten, leer heißt: noch ohne Namen. Der Titel ist dann „Spielzeug Nr. 7“.
MIN_TOLERANCE_G = 3.0  # Standardtoleranz eines Spielzeugs: 1 % des Gewichts, mindestens so viel
TOLERANCE_PERCENT = 1.0  # die Waage misst auf 1 bis 2 g genau, mit 5 % galten Spielzeuge mit 70 g Abstand als gleich
ZERO_TRACK_MIN_G = 1.5  # die leere Platte zeigt mehr als das: der Nullpunkt wird nachgeführt ...
ZERO_TRACK_MAX_G = 10.0  # ... aber nur bis hierher, alles darüber ist Last
ZERO_TRACK_SAVE_DELAY = 60  # Sekunden, bis der nachgeführte Nullpunkt gespeichert wird
SETTLE_INTERVAL = 10.0  # Sekunden: so oft schaut die Erkennung nach, solange die Waage ruhig bleibt (Drift)

EVENT_TOY_PLACED = f"{DOMAIN}_toy_placed"
EVENT_TOY_REMOVED = f"{DOMAIN}_toy_removed"
EVENT_UNKNOWN_PLACED = f"{DOMAIN}_unknown_placed"
EVENT_UNKNOWN_REMOVED = f"{DOMAIN}_unknown_removed"
EVENT_TOY_TAUGHT = f"{DOMAIN}_toy_taught"
EVENT_TOY_NAMED = f"{DOMAIN}_toy_named"  # das Spielzeug hat zum ersten Mal einen Namen bekommen, mit Bildern
EVENT_TOY_CHANGED = f"{DOMAIN}_toy_changed"
EVENT_TOY_DELETED = f"{DOMAIN}_toy_deleted"
SERVICE_SET_TOY_THREAD = "set_toy_thread"

# Eichen
MIN_LOAD_COUNTS = 2000  # weniger Änderung der Rohwerte (Summe über alle Zellen) gilt als „nichts aufgelegt“
MAX_FIT_ERROR_PERCENT = 3.0  # größere Abweichung der Eichung gegenüber den aufgelegten Gewichten wird gemeldet
# Mitte-Ausgleich: größter Wert, den die Eichung übernimmt. 0,06 heißt, die Mitte wich 3 % ab, so viel, wie eine Eichung
# ohne Ausgleich gerade noch durchgehen ließe. Gemessen an einem Aufbau mit OSB-Platte: 0,016 (Mitte 0,8 % zu leicht).
MAX_CENTRE_CORRECTION = 0.06

STORAGE_VERSION = 1
STORAGE_KEY = f"{DOMAIN}.calibration"
NUMBERS_KEY = f"{DOMAIN}.toy_numbers"  # die zuletzt vergebene Nummer, damit keine doppelt vorkommt

# Zustände des Sensors „Kalibrierung“
CAL_NONE = "not_calibrated"
CAL_DONE = "calibrated"

MINOR_VERSION = 2  # 2: Spielzeuge haben Nummer und Namen in den Daten
