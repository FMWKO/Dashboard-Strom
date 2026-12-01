# Strommarkt Österreich – statisches Dashboard

## 1. Lokal prüfen
Ein Doppelklick auf `index.html` reicht wegen Browser-Sicherheitsregeln für JSON meist nicht. Lokal daher im Projektordner:

```bash
python -m http.server 8000
```

Dann `http://localhost:8000` öffnen. Keine Server-Software wird veröffentlicht; dies ist nur ein lokaler Entwicklungsserver.

## 2. Erstbefüllung

```bash
python scripts/update_data.py
```

Der erste Lauf lädt Erzeugung ab 2015 und Preise ab 2014 in Halbjahresblöcken. Zwischen Aufrufen desselben Endpunkts liegen mindestens 32 Sekunden. Spätere Läufe laden nur die letzten zehn Tage erneut und führen sie mit der Historie zusammen.

## 3. GitHub Pages veröffentlichen
1. Neues öffentliches oder privates GitHub-Repository anlegen.
2. Den gesamten Inhalt dieses Ordners hochladen/committen.
3. Unter **Settings → Pages → Build and deployment** `Deploy from a branch`, Branch `main`, Ordner `/ (root)` wählen.
4. Unter **Actions** den Workflow **Daten aktualisieren** einmal manuell starten. Der Cron läuft täglich 05:17 UTC.
5. Falls der Bot nicht pushen darf: **Settings → Actions → General → Workflow permissions → Read and write permissions** aktivieren.

## Azure Static Web Apps
1. Repository nach GitHub pushen.
2. Im Azure-Portal eine **Static Web App** anlegen und das Repository verbinden.
3. App location `/`, API location leer, Output location leer.
4. Der von Azure erzeugte Deploy-Workflow veröffentlicht die statischen Dateien; `update.yml` aktualisiert weiterhin die JSON-Daten.

## SharePoint
Modernes SharePoint führt beliebiges JavaScript in Seiten/Webparts nicht direkt aus. Praktikabel ist: Dashboard über GitHub Pages oder Azure Static Web Apps hosten und per **Einbetten-Webpart** einbinden. Für rein internes Hosting ist ein SPFx-Webpart oder eine Dokumentbibliothek mit entsprechend erlaubter HTML-Ausführung nötig; das ist administrativ aufwendiger.

## Wichtige fachliche Festlegungen
- Zeitzone `Europe/Vienna`; 92/96/100 Viertelstunden an DST-Tagen werden korrekt als vollständiger Tag erkannt.
- Preiszone bis 30.09.2018: `DE-AT-LU`; ab 01.10.2018: `AT`.
- Pumpstrom bleibt negativ und erhöht die Erzeugung nicht.
- `Nettoimport` folgt dem Vorzeichen der API-Reihe Cross-border electricity trading.
- Das Dashboard lädt bewusst keine API-Daten direkt im Browser nach. Dadurch bleibt es CORS-robust und belastet das Rate-Limit nicht. Der Aktualisieren-Knopf umgeht den Browser-Cache für die JSON-Dateien.

## API-Anpassung
Das Projekt nutzt die v2-Endpunkte. Ihre stabilen `snake_case`-Serien-IDs und expliziten lokalen ISO-Zeitstempel sind für robuste automatisierte Verarbeitung geeigneter als die älteren v1-Antworten.
