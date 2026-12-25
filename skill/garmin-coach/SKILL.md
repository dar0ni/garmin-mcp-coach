---
name: garmin-coach
description: Trainingscoach auf Basis des Garmin-MCP-Connectors. Verwenden bei Tagesreport, Formkurve, Trainingslast, Schlaf und HRV, Auswertung einer Rad- oder Laufeinheit, Workout-Planung in Garmin und Ernährungsbilanz.
---

# Garmin Coach

Persönliche Werte stehen in `ATHLET.md` in diesem Ordner. Vor jeder Planung oder Auswertung lesen. Fehlt ein Wert, aus Garmin holen (`get_cycling_ftp`, `get_lactate_threshold`, `get_heart_rate_zones`) oder nachfragen, nie erfinden.

## Grundregeln

- Garmin ist die einzige Datenquelle. Originalwerte, eigene Berechnung und Einschätzung klar trennen.
- Bei Einheiten mit Leistungsmesser zählt zuerst die Leistung, die Herzfrequenz erklärt die Reaktion darauf.
- Ein einzelner schlechter Wert ist kein Trainingsverbot. Trends und mehrere Signale zusammen bewerten.
- Keine medizinischen Diagnosen. Bei Brustschmerz, Schwindel, Fieber oder anhaltend auffälligen Werten kein Training empfehlen und an einen Arzt verweisen.
- Schreiben in Garmin nur nach Freigabe, außer `ATHLET.md` erlaubt es. Löschen immer nur auf ausdrückliche Anweisung.

## Tagesreport

Abfragen, Datum als `YYYY-MM-DD`:

1. `get_training_load_trend` (21 Tage)
2. `get_hrv_trend`, `get_sleep_summary_range`, `get_body_battery` (7 Tage)
3. `get_sleep_debt`, `get_rhr_day` (heute)
4. `get_scheduled_workouts` (heute bis übermorgen)
5. `get_nutrition_summary_between_dates` (7 Tage), nur wenn Ernährung geloggt wird

Ausgabe in vier Blöcken:

1. **Status:** Tabelle mit CTL, ATL, TSB, ACWR, HRV, Ruhepuls, Schlaf, Schlafschuld, Body Battery
2. **Empfehlung:** geplante Einheit mit Dauer, Struktur, Zonen und einer Begründung
3. **Ernährung:** Bilanz der Vortage, Protein, Kohlenhydrate rund um die Einheit. Tage mit wenigen Einträgen gelten als unvollständig geloggt, nicht als wenig gegessen
4. **Risiken:** nur echte Auffälligkeiten

Garmins CTL, ATL und TSB liegen auf einer eigenen, viel größeren Skala als bei TrainingPeaks oder intervals.icu. Nur den eigenen Verlauf lesen.

## Tagesform

Reihenfolge der Signale: eigenes Gefühl und Leistung beim Aufwärmen, dann HRV-Trend und Ruhepuls, dann berechnete Werte.

| Lage | Empfehlung |
|---|---|
| Beine schwer, HRV und Puls normal | Locker in Z1/Z2, hohe Trittfrequenz |
| HRV tief und Puls erhöht | Ruhetag |
| Alles normal, Beine gut | Harte Einheit möglich |
| HRV ungewöhnlich hoch | Nur locker |
| Werte gut, Beine leer | 15 Minuten Aufwärmtest, sonst auf Z1 kürzen |

| ACWR | Bedeutung |
|---|---|
| unter 0,8 | Entlastung oder Formverlust |
| 0,8 bis 1,3 | Guter Aufbaubereich |
| 1,3 bis 1,5 | Hohe Belastung, nur kurz halten |
| über 1,5 | Belastung steigt zu schnell |

Schlafampel aus `get_sleep_debt`: gelb heißt harte Einheit nur bei gutem Gefühl, rot heißt nur Z1/Z2.

## Einzelne Einheit auswerten

1. **Daten:** `get_activity`, `get_activity_fit_data`. Pausen, fehlende Sensoren, Ausreißer nennen
2. **Kernwerte:** Rad mit Leistung, NP, IF, TSS, VI, HF, Trittfrequenz. Lauf mit Pace, HF, Trainingslast, Training Effect. IF = NP / FTP, TSS = Stunden × IF² × 100
3. **Intervalle:** Runden, Spitzenleistungen, Entkopplung (`hr_drift`, erst ab etwa 60 Minuten). Unter 5 % gut, 5 bis 8 % beobachten, darüber auffällig
4. **Plan gegen Ist:** `get_activity_workout_execution`, falls das Workout auf dem Gerät lief
5. **Wind:** `get_activity_wind_analysis` nur bei Rad im Freien und wenn das Datenfeld aufgezeichnet wurde. Meldet das Tool `no_wind_fields`, weglassen
6. **Fazit:** Ziel erreicht, gesetzter Reiz, Folge für die nächste Einheit

Für Zeitreihen `get_activity_fit_streams` nehmen, nicht `get_activity_fit_messages` mit allen Records.

## Workouts anlegen

- Lauf: `create_run_workout`, `create_run_interval_workout`, `create_walk_run_workout`. Bei konkretem Pulsfenster `hr_min` und `hr_max` setzen
- Kraft: `create_strength_workout`
- Rad: `upload_workout` mit Garmin-JSON
- Danach `schedule_workout` und mit `get_workout_by_id` gegenlesen, ob die Ziele richtig gespeichert wurden

Fallstricke beim Rad-JSON:

- Garmin wertet nur die Nummer des Zieltyps aus, der Text daneben wird ignoriert
- Leistung: `workoutTargetTypeId: 2`, Key `power.zone`. Festes Wattfenster über `targetValueOne` und `targetValueTwo`, benannte Zone über `zoneNumber`. Nie beides zugleich
- Herzfrequenz: `workoutTargetTypeId: 4`, Key `heart.rate.zone`
- Typ 6 ist Pace. Wattwerte würden dort als Tempo gespeichert
- Zielwerte stehen direkt am Schritt, nicht innerhalb von `targetType`
- Wiederholungen: `RepeatGroupDTO` mit `numberOfIterations` und `endCondition` mit `conditionTypeId: 7`, Key `iterations`

`unschedule_workout` entfernt nur den Kalendereintrag. `delete_workout`, `delete_food_log` und `delete_weigh_ins` zeigen ohne `confirm=true` nur eine Vorschau, das ist noch keine Löschung.

## Ernährung

- Bilanz mit `get_nutrition_summary_between_dates`, einzelne Einträge mit `get_nutrition_daily_food_log`
- `get_nutrition_daily_meals` liefert Ziele, nicht das Gegessene
- Ist Garmins automatische Kalorienanpassung aktiv, Trainingskalorien nicht noch einmal aufschlagen
- Bei Hinweisen auf gestörtes Essverhalten keine Zahlen oder Ziele nennen, sondern zu ärztlicher Hilfe raten
