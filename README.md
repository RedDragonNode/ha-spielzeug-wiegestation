<p align="center">
  <img src="docs/banner.png" alt="Spielzeug Wiegestation" width="520">
</p>

# Spielzeug Wiegestation für Home Assistant

[![Tests](https://github.com/RedDragonNode/ha-spielzeug-wiegestation/actions/workflows/tests.yaml/badge.svg)](https://github.com/RedDragonNode/ha-spielzeug-wiegestation/actions/workflows/tests.yaml)
[![Hassfest](https://github.com/RedDragonNode/ha-spielzeug-wiegestation/actions/workflows/hassfest.yaml/badge.svg)](https://github.com/RedDragonNode/ha-spielzeug-wiegestation/actions/workflows/hassfest.yaml)
[![HACS](https://github.com/RedDragonNode/ha-spielzeug-wiegestation/actions/workflows/hacs.yaml/badge.svg)](https://github.com/RedDragonNode/ha-spielzeug-wiegestation/actions/workflows/hacs.yaml)

*[English version](README.en.md)*

**Eine Waage für Spielzeug.** Ein ESP32-P4 mit Ethernet und PoE liest vier Wägezellen unter einer Platte (je ein HX711-Modul). Home Assistant rechnet daraus das Gewicht, zeigt, ob die Waage ruhig ist und ob etwas darauf liegt, und eicht sich über einen Assistenten in der Oberfläche, ohne dass du die Firmware neu aufspielen musst.

Das Projekt hat zwei Teile in einem Repo:

| Teil | Wo | Was |
|---|---|---|
| **Firmware** (ESPHome) | [`esphome/`](esphome/README.md) | läuft auf dem Board und meldet vier Rohwerte |
| **Integration** | `custom_components/spielzeug_wiegestation` | rechnet Tara, Eichung, Gewicht, „ruhig“ und „belegt“ |

> **Stand 0.6.0:** Die Waage misst, eicht, meldet Gewicht, Ruhe und Belegung und erkennt angelernte Spielzeuge am Gewicht. Seit 0.5.0 gleicht sie aus, dass eine Platte auf vier Zellen in der Mitte etwas weniger zeigt als über den Zellen. Seit 0.5.1 ist die Standardtoleranz eines Spielzeugs 1 % statt 5 %, damit ähnlich schwere Spielzeuge auseinandergehalten werden. Seit 0.6.0 bekommt jedes Spielzeug beim Anlernen eine fortlaufende Nummer und erst später, wenn du ihm einen Namen gibst, einen eigenen Gerätebereich mit Bildern der Kameras und seinem Verlauf.

| Du willst … | Dafür |
|---|---|
| das Gewicht auf der Platte sehen | `Gewicht` (in Gramm) |
| wissen, ob die Waage ruhig ist | `Waage ruhig` |
| wissen, ob etwas auf der Platte liegt | `Belegt` |
| ein Spielzeug anlernen | *Einstellungen → Geräte & Dienste → Spielzeug Wiegestation → Spielzeug anlernen* |
| wissen, welches Spielzeug aufliegt | `Spielzeuge auf der Waage` und je Spielzeug ein Sensor |
| bei einem Spielzeug etwas auslösen | die Ereignisse `spielzeug_wiegestation_toy_placed` und `…_toy_removed` |
| eine Schale oder Unterlage abziehen | Taste `Tara` |
| die Waage eichen | *Konfigurieren → Waage eichen* |
| prüfen, ob eine Zelle spinnt | die deaktivierten Sensoren `Gewicht Zelle 1` bis `4` |

## Hardware

- **Board:** Waveshare ESP32-P4-ETH (mit PoE-Modul). Das Board hat nur Ethernet, kein WLAN.
- **Wägezellen:** vier Balkenzellen (je 5 kg), jede an einem eigenen **HX711**-Modul. Zusammen tragen sie bis etwa 20 kg.
- **Strom:** PoE (IEEE 802.3af-fähiger Switch oder Injektor) oder USB-C.

> **PoE und USB nie gleichzeitig anschließen.** Waveshare sagt nicht, ob das Board beides verträgt. Zum Flashen das Netzwerkkabel vom PoE-Anschluss abziehen oder das Board an einen normalen Netzwerk-Port stecken.

### Verdrahtung

Jedes HX711-Modul bekommt **3,3 V** (nicht 5 V). Daten (`DT`) und Takt (`SCK`) gehen an je einen Pin des Boards:

| Zelle | `DT` am Modul an | `SCK` am Modul an |
|---|---|---|
| 1 | `GPIO20` | `GPIO21` |
| 2 | `GPIO22` | `GPIO23` |
| 3 | `GPIO26` | `GPIO27` |
| 4 | `GPIO47` | `GPIO48` |

`VCC` aller Module geht an `3V3`, `GND` an `GND` des Boards. Die Pins liegen an der rechten Stiftleiste des Boards, von der USB-C-Seite gezählt: `VBUS`, `VSYS`, `GND`, `EN`, **`3V3`**, **`GPIO20`**, **`GPIO21`**, **`GND`**, `GPIO22`, `GPIO23`, `RUN`, `GPIO26`, `GND`, `GPIO27`, `GPIO32`, `GPIO33`, `GPIO46`, `GND`, `GPIO47`, `GPIO48`.

> **Reihenfolge beachten:** Auf dem HX711-Modul steht die Reihe meist `GND, DT, SCK, VCC`, am Board liegen `3V3, GPIO20, GPIO21, GND` untereinander. Ein Flachbandkabel, das beide Reihen einfach verbindet, vertauscht 3V3 und GND und zerstört das Modul. Jeden Draht einzeln nach dem Namen stecken.

Die Zelle kommt mit vier Kabeln an das Modul:

| Kabel der Zelle | Pin am Modul |
|---|---|
| rot | `E+` |
| schwarz | `E−` |
| weiß | `A−` |
| grün | `A+` |

Das ist die übliche Farbbelegung. Zeigt eine Zelle beim Auflegen in die andere Richtung, sind `A+` und `A−` vertauscht. Das ist kein Fehler: Der Eichen-Assistent erkennt es und rechnet für diese Zelle einen negativen Faktor.

### Aufbau der Platte

- Pro Zelle ein **festes Ende** (mit den zwei Gewindelöchern, aus dem die Kabel kommen) am Boden und ein **freies Ende**, auf dem die Platte liegt. Das freie Ende muss unten **Luft** haben, sonst kann sich die Zelle nicht biegen. Dafür gehören Abstandshalter unter das feste Ende und über das freie.
- Der Pfeil auf der Zelle zeigt die Richtung, in der die Last wirken soll.
- Die vier Zellen sitzen in den Ecken, alle gleich ausgerichtet. Die Platte muss **steif** sein und darf nichts anderes berühren.
- Keine Zelle über 5 kg belasten. Kabel locker verlegen und an der Platine entlasten.

## Installation

1. **HACS:** *HACS → ⋮ → Benutzerdefinierte Repositories* `https://github.com/RedDragonNode/ha-spielzeug-wiegestation` als **Integration** hinzufügen, **Spielzeug Wiegestation** installieren und Home Assistant neu starten.
2. **Firmware:** Das Board mit der Firmware aus [`esphome/`](esphome/README.md) einrichten (ESPHome Device Builder). Die Gerätedatei dafür hat nur ein paar Zeilen.
3. **Integration:** *Einstellungen → Geräte & Dienste → Integration hinzufügen → Spielzeug Wiegestation*. Die vier Zellen werden vorgeschlagen, wenn die Firmware aus diesem Projekt läuft. Alle Entities erscheinen auf der Geräteseite der Waage, neben den Rohwerten.

## Eichen

*Einstellungen → Geräte & Dienste → Spielzeug Wiegestation → Konfigurieren → Waage eichen.* Du brauchst ein Gewicht, dessen Masse du genau kennst: 500 g bis 1 kg sind gut (zum Beispiel ein Päckchen Zucker oder Mehl, ein Eichgewicht oder viele Münzen). Unter 100 g wird die Eichung ungenau.

1. **Leere Platte:** alles herunternehmen, kurz warten, bis die Waage ruhig ist, und bestätigen. Die Waage merkt sich den Nullpunkt jeder Zelle.
2. **Gewicht in der Mitte:** das Gewicht in die Mitte der Platte legen und das Gewicht in Gramm eintragen. Damit ist die Waage schon geeicht, alle vier Zellen haben denselben Faktor.
3. **Genauer (empfohlen):** dasselbe Gewicht nacheinander direkt über jede der vier Zellen legen, so nah wie möglich über die Stelle, an der die Zelle sitzt, nicht an die Kante der Platte. Daraus rechnet die Integration den Faktor jeder Zelle einzeln und den **Mitte-Ausgleich** (siehe unten). Weichen die fünf Messungen mit einem Faktor je Zelle um mehr als 3 % voneinander ab, wird nichts gespeichert, das spricht für eine wackelnde Platte oder ein verrutschtes Gewicht.

**Mitte-Ausgleich:** Eine Platte auf vier Zellen zeigt in der Mitte etwas weniger als direkt über einer Zelle, vermutlich weil sie sich dort ein wenig durchbiegt. An der Platte, mit der die Integration entwickelt wurde (OSB 53 × 53 cm, 18 mm, auf vier 5-kg-Zellen), waren es 0,8 %: 500 g zeigten in der Mitte 497 g, über den Zellen 501 g. Wie verteilt die Last liegt, sieht die Waage an den vier Zellen: Trägt eine Zelle alles, rechnet sie nichts dazu, tragen alle vier gleich viel, rechnet sie den gemessenen Unterschied dazu. Mit dem Ausgleich zeigte dieselbe Platte 500 g überall auf 499 bis 501 g und ein Spielzeug von 3,17 kg an sechs Stellen auf 3169 bis 3174 g (ohne: 3155 bis 3169 g). Am Ende meldet der Assistent, um wie viel Prozent die Mitte abwich. Eine Eichung aus einer älteren Version oder nur mit der Mitte rechnet ohne Ausgleich, bis du neu eichst.

Eine Zelle, die andersherum angeschlossen ist, erkennt der Assistent selbst. Dann geht es nur mit der Messung über jeder Zelle.

Die **Tara** setzt du mit der Taste `Tara`: Schale auflegen, Taste drücken, das Gewicht steht auf 0. Eichen setzt die Tara zurück.

## Spielzeug erkennen

Die Waage erkennt Spielzeug nur am **Gewicht**, nicht an der Lage auf der Platte. Wenn sie ruhig geworden ist, vergleicht sie ihr Gewicht mit dem der letzten ruhigen Zeit. Der Unterschied ist das, was aufgelegt oder weggenommen wurde. Passt er auf ein angelerntes Spielzeug (Gewicht plus oder minus Toleranz), ist es dieses.

**Anlernen:** Leg das Spielzeug allein auf die Waage und warte, bis `Waage ruhig` an ist. Dann *Einstellungen → Geräte & Dienste → Spielzeug Wiegestation → Spielzeug anlernen*. Das gemessene Gewicht ist schon eingetragen. Beim Speichern bekommt das Spielzeug eine **fortlaufende Nummer** und heißt zunächst „Spielzeug Nr. 7“, noch ohne Namen und noch ohne Meldung irgendwohin. Die **Toleranz** bestimmt, wie weit das Gewicht abweichen darf (leer = 1 % des Gewichts, mindestens 3 g). Jedes Spielzeug bekommt sein eigenes Gerät mit einem Sensor, der `an` ist, solange es auf der Platte liegt, dazu Verlauf und Logbuch wie bei jedem Gerät.

**Benennen:** Erst unter *Neu konfigurieren* am Eintrag des Spielzeugs gibst du ihm einen **Namen** und, wenn du willst, eine **Beschreibung** für den Steckbrief. Die Nummer bleibt dabei bestehen. Genau in diesem Moment, wenn das Spielzeug zum ersten Mal einen Namen bekommt, schickt die Integration das Ereignis `spielzeug_wiegestation_toy_named` mit dem Steckbrief und den beim Anlernen aufgenommenen Bildern – das ist der richtige Zeitpunkt für eine Discord-Meldung oder einen neuen Thread, nicht das Anlernen selbst. Name, Gewicht und Toleranz kannst du später jederzeit wieder ändern, dort löschst du das Spielzeug auch.

**Bilder beim Anlernen:** Unter *Konfigurieren → Kameras und Bilder* trägst du bis zu vier Kameras mit einem Kürzel ein (zum Beispiel `VL` für „vorne links“) und den Ordner, in den die Bilder sollen. Beim Anlernen holt die Integration von jeder Kamera ein Bild und legt es dort ab, benannt nach Kürzel und Nummer (`VL_007.jpg`). Liefert eine Kamera erst auf Knopfdruck ein frisches Standbild (wie `ring-mqtt`), trägst du die passenden Tasten ein: Sie werden zuerst gedrückt, drei Sekunden später kommen die Bilder. Die Bilder stehen auf der Geräteseite des Spielzeugs und lassen sich mit der Taste `Bilder aufnehmen` dort auch neu holen.

- Leg Spielzeuge nacheinander auf, mit etwa zwei Sekunden Pause, und nimm sie nacheinander weg. Zwei Spielzeuge, die zusammen aufgelegt werden, zählen als ein unbekanntes Ding. Nimmst du alles auf einmal herunter, meldet die Waage jedes Spielzeug einzeln als weggenommen.
- Ein Spielzeug unter der Schwelle „Belegt und Erkennung ab“ (Standard 5 g) wird nicht erkannt.
- Zwei Spielzeuge dürfen sich nicht überschneiden (Gewicht plus oder minus Toleranz). Das Anlernen speichert sie sonst nicht und nennt das andere Spielzeug.
- Nach einer Last kriecht die leere Platte um einige Gramm. Liegt nichts auf ihr, führt die Waage den Nullpunkt bis 10 g nach, damit „Belegt“ nicht hängen bleibt.
- Nach dem Start sieht die Waage, was schon auf der Platte liegt, und merkt es sich ohne Meldung.

### Ereignisse

Bei jeder Änderung schickt die Waage ein Ereignis auf den Bus von Home Assistant. Damit lösen Automationen aus, oder du verschickst eine Meldung mit der Vorlage **Eigenes Ereignis** von [Discord Hub](https://github.com/RedDragonNode/ha-discord-hub).

| Ereignis | wann |
|---|---|
| `spielzeug_wiegestation_toy_placed` | ein angelerntes Spielzeug wurde aufgelegt |
| `spielzeug_wiegestation_toy_removed` | ein angelerntes Spielzeug wurde weggenommen |
| `spielzeug_wiegestation_unknown_placed` | etwas aufgelegt, das zu keinem Spielzeug passt |
| `spielzeug_wiegestation_unknown_removed` | etwas Unbekanntes weggenommen |
| `spielzeug_wiegestation_toy_taught` | ein Spielzeug wurde angelernt (noch ohne Namen) |
| `spielzeug_wiegestation_toy_named` | ein Spielzeug hat zum ersten Mal einen Namen bekommen, mit Bildern |
| `spielzeug_wiegestation_toy_changed` | Name, Gewicht, Toleranz oder Beschreibung eines Spielzeugs wurden geändert |
| `spielzeug_wiegestation_toy_deleted` | ein Spielzeug wurde gelöscht |

Jedes Ereignis trägt `weight` (die gemessene Änderung in Gramm), `total` (das Gewicht auf der Platte danach), `station` (Name der Waage) und `entry_id`. Bei einem angelernten Spielzeug kommen `toy` (der Name oder, solange es keinen hat, „Spielzeug Nr. …“), `toy_id` und `thread_id` (der verknüpfte Thread, sonst leer) dazu. Die Ereignisse zum Anlernen, Benennen, Ändern und Löschen tragen den Steckbrief: `toy`, `toy_id`, `number` (die fortlaufende Nummer), `name` (leer, solange es keinen gibt), `weight` (das Gewicht des Spielzeugs), `tolerance`, `description`, `taught_at` (Datum), `thread_id`, `station` und `entry_id`. `toy_named` trägt zusätzlich `images`: die beim Anlernen abgelegten Bilder, als Liste von Dateiangaben für `discord_hub.send_message`.

### Meldung auf Discord

Mit [Discord Hub](https://github.com/RedDragonNode/ha-discord-hub) schickst du bei jedem Ereignis eine Nachricht, auch mit einem Bild der Kamera, die auf die Platte schaut. Dafür brauchst du keine Automation:

1. In Discord Hub *Meldung hinzufügen* und die Vorlage **Eigenes Ereignis** wählen.
2. Bei **Ereignis** `spielzeug_wiegestation_toy_placed` eintragen, bei **Ziel** deinen Kanal wählen.
3. **Titel:** `{{ trigger.toy }} liegt auf der Waage`, **Text:** `{{ trigger.weight | round(0) }} g, um {{ now().strftime('%H:%M') }} Uhr`.
4. **Schnappschuss der Kamera anhängen** einschalten und bei **Kamera** die Kamera wählen, die auf die Platte schaut.
5. Fürs Wegnehmen legst du eine zweite Meldung mit `spielzeug_wiegestation_toy_removed` an, am besten ohne Bild. Für Unbekanntes eine dritte mit `spielzeug_wiegestation_unknown_placed` (Titel zum Beispiel „Etwas Unbekanntes liegt auf der Waage“, Text `{{ trigger.weight | round(0) }} g`). Dort gibt es kein `trigger.toy`.

Das Ereignis kommt, wenn die Waage das Spielzeug erkannt hat, also etwa zwei Sekunden nach dem Auflegen. Das Spielzeug liegt dann ruhig auf der Platte, und das Bild zeigt es. Lässt sich das Bild nicht holen, geht die Nachricht trotzdem raus.

Mehr Kontrolle gibt eine Automation, hier nur für ein Spielzeug und mit dem Bild als Anhang:

```yaml
triggers:
  - trigger: event
    event_type: spielzeug_wiegestation_toy_placed
    event_data:
      toy: Teddy
actions:
  - action: discord_hub.send_message
    target:
      entity_id: notify.allgemein
    data:
      embeds:
        - title: "{{ trigger.event.data.toy }} liegt auf der Waage"
          description: "{{ trigger.event.data.weight | round(0) }} g"
          color: "#2ECC71"
          timestamp: true
      files: camera.spielzimmer
```

Nimm für Meldungen die Ereignisse, nicht die Sensoren der Spielzeuge: Lädt die Integration neu (beim Anlernen, Ändern oder Löschen eines Spielzeugs), springen die Sensoren kurz auf `aus`. Ein Ereignis löst dabei nicht aus.

### Ein Thread je Spielzeug im Discord-Forum

Mit [Discord Hub](https://github.com/RedDragonNode/ha-discord-hub) bekommt jedes Spielzeug, sobald es einen Namen hat, einen eigenen Thread in einem Forum, mit Steckbrief und den beim Anlernen aufgenommenen Bildern. Später landet jedes Auflegen und Wegnehmen in genau diesem Thread. Dafür brauchst du einen Bot in Discord Hub und das Forum als Kanal (*Discord Hub → Kanal hinzufügen*, im Beispiel heißt dessen `notify`-Entity `notify.spielzeug_forum`). Der Bot braucht im Forum die Berechtigungen *Beiträge erstellen*, *Nachrichten in Threads senden* und fürs Archivieren *Threads verwalten*.

So läuft es ab:

1. Du legst das Spielzeug auf die Waage und lernst es an. Hast du unter *Konfigurieren → Kameras und Bilder* Kameras eingetragen, nimmt die Integration dabei schon die Bilder auf, lange bevor es einen Namen hat.
2. Du gibst dem Spielzeug unter *Neu konfigurieren* einen Namen. Die Integration schickt das Ereignis `spielzeug_wiegestation_toy_named`, mit dem Steckbrief und den Bildern. Die erste Automation legt damit den Thread an: Der Titel ist der Name, der erste Beitrag ist der Steckbrief mit Gewicht, Toleranz, Datum und Beschreibung, dazu kommen die Bilder.
3. Discord Hub antwortet mit der `thread_id`. Der Dienst `spielzeug_wiegestation.set_toy_thread` merkt sie sich beim Spielzeug, sie steht danach in den Ereignissen und im Attribut `thread_id` des Spielzeug-Sensors.
4. Die zweite Automation schreibt jedes Auflegen und Wegnehmen in den Thread. Die dritte benennt den Thread um, wenn du das Spielzeug änderst, die vierte archiviert ihn, wenn du es löschst.

```yaml
# 1. Beim Benennen: Thread mit Steckbrief und den Bildern vom Anlernen anlegen und merken
triggers:
  - trigger: event
    event_type: spielzeug_wiegestation_toy_named
actions:
  - action: discord_hub.forum_post
    target:
      entity_id: notify.spielzeug_forum
    data:
      thread_name: "{{ trigger.event.data.toy }}"
      message: "Neues Spielzeug: {{ trigger.event.data.toy }}"
      embeds:
        - title: "{{ trigger.event.data.toy }}"
          description: "{{ trigger.event.data.description or '–' }}"
          color: "#2ECC71"
          fields:
            - name: "Gewicht"
              value: "{{ trigger.event.data.weight | round(0) }} g"
              inline: true
            - name: "Toleranz"
              value: "± {{ trigger.event.data.tolerance | round(0) }} g"
              inline: true
            - name: "Angelernt"
              value: "{{ trigger.event.data.taught_at }}"
              inline: true
      files: "{{ trigger.event.data.images }}"
    response_variable: post
  - action: spielzeug_wiegestation.set_toy_thread
    data:
      toy_id: "{{ trigger.event.data.toy_id }}"
      thread_id: "{{ post['notify.spielzeug_forum'].thread_id }}"
```

```yaml
# 2. Verlauf: Auflegen und Wegnehmen als Nachricht in den Thread des Spielzeugs
triggers:
  - trigger: event
    event_type: spielzeug_wiegestation_toy_placed
  - trigger: event
    event_type: spielzeug_wiegestation_toy_removed
conditions:
  - condition: template
    value_template: "{{ trigger.event.data.thread_id != '' }}"
actions:
  - action: discord_hub.send_message
    target:
      entity_id: notify.spielzeug_forum
    data:
      thread_id: "{{ trigger.event.data.thread_id }}"
      message: >-
        {{ now().strftime('%H:%M') }} Uhr: {{ trigger.event.data.toy }}
        {{ 'liegt auf der Waage' if trigger.event.event_type.endswith('placed') else 'wurde weggenommen' }}
```

```yaml
# 3. Name, Gewicht oder Beschreibung geändert: Thread umbenennen
triggers:
  - trigger: event
    event_type: spielzeug_wiegestation_toy_changed
conditions:
  - condition: template
    value_template: "{{ trigger.event.data.thread_id != '' }}"
actions:
  - action: discord_hub.update_thread
    target:
      entity_id: notify.spielzeug_forum
    data:
      thread_id: "{{ trigger.event.data.thread_id }}"
      name: "{{ trigger.event.data.toy }}"
  - action: discord_hub.send_message
    target:
      entity_id: notify.spielzeug_forum
    data:
      thread_id: "{{ trigger.event.data.thread_id }}"
      message: "Steckbrief aktualisiert: {{ trigger.event.data.weight | round(0) }} g, {{ trigger.event.data.description or '–' }}"
```

```yaml
# 4. Spielzeug gelöscht: Thread archivieren
triggers:
  - trigger: event
    event_type: spielzeug_wiegestation_toy_deleted
conditions:
  - condition: template
    value_template: "{{ trigger.event.data.thread_id != '' }}"
actions:
  - action: discord_hub.update_thread
    target:
      entity_id: notify.spielzeug_forum
    data:
      thread_id: "{{ trigger.event.data.thread_id }}"
      archived: true
```

## Entities

| Entity | Bedeutung |
|---|---|
| `sensor … Gewicht` | Gewicht in Gramm nach Tara, `unbekannt` bis zur Eichung |
| `binary_sensor … Waage ruhig` | das Gewicht hat sich in den eingestellten Sekunden höchstens um die Toleranz geändert |
| `binary_sensor … Belegt` | Gewicht über der Schwelle (fällt erst bei 60 % davon wieder aus, damit es nicht flackert) |
| `button … Tara` | setzt das Gewicht auf null |
| `sensor … Spielzeuge auf der Waage` | wie viele angelernte Spielzeuge die Erkennung auf der Platte sieht, die Namen stehen in den Attributen |
| `binary_sensor … <Name des Spielzeugs>` | `an`, solange dieses Spielzeug auf der Platte liegt; auf dem eigenen Gerät des Spielzeugs, mit Verlauf und Logbuch |
| `image … Bild <Kürzel>` | das beim Anlernen aufgenommene Bild dieser Kamera, auf der Geräteseite des Spielzeugs |
| `button … Bilder aufnehmen` | nimmt die Bilder des Spielzeugs neu auf |
| `sensor … Eichung` (Diagnose) | `Geeicht` oder `Nicht geeicht` |
| `sensor … Gewicht Zelle 1` bis `4` (Diagnose, aus) | Gewicht, das jede Zelle trägt (ohne Mitte-Ausgleich, die Summe kann darum etwas unter `Gewicht` liegen) |

Die Rohwerte der Firmware sind auf der Geräteseite als „Zelle 1“ bis „Zelle 4“ zu sehen.

### Einstellungen

*Konfigurieren → Schwellen einstellen:*

| Einstellung | Standard | Bedeutung |
|---|---|---|
| Ruhig nach | 2 s | so lange darf sich das Gewicht höchstens um die Toleranz ändern |
| Toleranz für „ruhig“ und Anzeige | 2 g | größte Schwankung, die noch als ruhig gilt. Das angezeigte Gewicht ändert sich auch erst, wenn es sich um mehr als die Toleranz bewegt |
| Belegt und Erkennung ab | 5 g | ab diesem Gewicht gilt die Platte als belegt, und eine Änderung dieser Größe zählt als Auflegen oder Wegnehmen eines Spielzeugs |

*Konfigurieren → Kameras und Bilder:*

| Einstellung | Bedeutung |
|---|---|
| Ordner für die Bilder | voller Pfad, zum Beispiel ein Netzwerkordner unter `/media/…`; leer legt die Bilder in den Medienordner von Home Assistant |
| Kamera 1 bis 4 | welche Kameras beim Anlernen ein Bild liefern |
| Kürzel Kamera 1 bis 4 | Anfang des Dateinamens dieser Kamera, zum Beispiel `VL` für „vorne links“ (Standard: die Nummer des Felds) |
| Knöpfe für ein frisches Bild | werden vor dem Abholen der Bilder gedrückt, drei Sekunden vorher, für Kameras, die nur auf Knopfdruck ein neues Standbild liefern (wie `ring-mqtt`) |

## Hinweise

- Die Rohwerte kommen etwa einmal pro Sekunde, wenn sich etwas ändert, sonst alle 15 Sekunden. Die Integration rechnet mit dem letzten Wert weiter. Für den Rekorder lohnt sich, die vier Rohwert-Sensoren und die Zellen-Gewichte vom Aufzeichnen auszunehmen.
- Keine Waage steht ganz still: Der HX711 rauscht um etwa ein Gramm. Damit der Sensor `Gewicht` deshalb nicht ständig neue Werte in die Datenbank schreibt, bleibt er stehen, solange das Gewicht nur um weniger als die Toleranz schwankt, und setzt sich auf den Mittelwert, sobald die Waage ruhig ist. Zeigt er nach dem Auflegen eines Gewichts 1 g neben dem Soll, ist das die Toleranz, kein Fehler der Eichung. Wer feiner wiegen will, stellt die Toleranz kleiner.
- Ohne Eichung rechnet die Waage nur mit einem Richtwert, damit „ruhig“ schon beim Eichen funktioniert. Das Gewicht zeigt sie erst danach.
- Die Eichung liegt im Speicher von Home Assistant (nicht im Repo) und bleibt beim Neuladen und Neustarten erhalten. Beim Löschen der Integration wird sie mit entfernt.
- Beim Update auf 0.6.0 bekommt jedes vorhandene Spielzeug einmalig eine Nummer (in der Reihenfolge, wie es in Home Assistant steht) und seinen bisherigen Namen, ohne dass ein neues `toy_named`-Ereignis kommt. Jedes Spielzeug bekommt dabei auch sein eigenes Gerät; die Bilder einer schon länger laufenden Waage holst du mit der Taste `Bilder aufnehmen` nach.

## Geplant

- Die Platte zum Nachbauen: Zeichnungen und 3D-Teile für die Halterungen der Zellen.
- Die Sensoren der Spielzeuge sollen beim Neuladen nicht mehr kurz auf `aus` springen.

## Lizenz

MIT, siehe [LICENSE](LICENSE).
