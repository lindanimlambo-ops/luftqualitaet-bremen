# Luftqualität Bremen: Datenbank & Analyse

Wie beeinflussen Wetter und Wochentag die Luftqualität in Bremen?
Dieses Projekt baut eine kleine Umweltdatenbank aus offenen Daten auf, analysiert die NO2- und PM10-Werte einer Bremer Messstation seit 2016 und zeigt die Ergebnisse in einem interaktiven Dashboard.

Entstanden als Abschlussprojekt der Weiterbildung *Data Scientist* (DBE Academy).

## Fragestellung und Hypothese

- **Frage:** Wie stark hängen die Schadstoffwerte von Temperatur, Wind, Niederschlag und Wochentag ab?
- **Hypothese:** Bei Wind und Regen sinken die Werte; an Werktagen ist NO2 wegen des Verkehrs höher als am Wochenende.

## Datenquellen

| Quelle | Inhalt | Zugriff |
|---|---|---|
| [Umweltbundesamt - Luftdaten](https://luftdaten.umweltbundesamt.de) | NO2, PM10 (Tagesmittel) | REST-API |
| [Deutscher Wetterdienst - Open Data](https://opendata.dwd.de) | Temperatur, Wind, Niederschlag (Station Bremen) | CSV-Download |

Quellenangabe UBA: "Umweltbundesamt mit Daten der Messnetze der Länder und des Bundes".
Es werden nur öffentliche Umweltdaten ohne Personenbezug verwendet.

## Aufbau

Extraktion (API, CSV) -> Transformation (Bereinigung, Datenqualität) -> Laden (SQLite) -> Analyse -> Dashboard

| Datei | Zweck |
|---|---|
| `schema.sql` | Datenmodell (Sternschema): Stationen, Schadstoffe, Messwerte, Wetter, Analyse-View |
| `etl.py` | ETL-Pipeline: lädt UBA- und DWD-Daten, bereinigt sie und schreibt sie in `luftqualitaet.db` |
| `analyse.ipynb` | Explorative Analyse und Vorhersagemodell (folgt) |
| `dashboard.py` | Interaktives Streamlit-Dashboard (folgt) |

## Ausführen

    pip install pandas requests scikit-learn matplotlib streamlit
    python etl.py
    streamlit run dashboard.py

## Stand

- [ ] Datenbasis und ETL-Pipeline
- [ ] Explorative Analyse und Visualisierung
- [ ] Vorhersagemodell
- [ ] Interaktives Dashboard
- [ ] Dokumentation und Präsentation

## Autorin

Lindan Mlambo
