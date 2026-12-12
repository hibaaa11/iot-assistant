# Brancher des capteurs réels

Le tableau de bord lit les températures dans TimescaleDB. Le processus MQTT ci-dessous reçoit les mesures publiées par les capteurs et les enregistre dans `mesures`.

## Démarrer l'ingestion

Lancer l'infrastructure dans un terminal :

```bash
docker compose up -d
```

Dans un autre terminal, depuis la racine du projet :

```bash
source .venv/bin/activate
python assistant/mqtt_ingest.py
```

Le récepteur utilise le broker local `localhost:1883` et le préfixe `tdia2/groupkhadija_hiba_adam`. Les paramètres peuvent être remplacés dans `.env` :

```dotenv
MQTT_HOST=localhost
MQTT_PORT=1883
MQTT_TOPIC_PREFIX=tdia2/groupkhadija_hiba_adam
TELEMETRY_SOURCE=plc-atelier
DB_HOST=localhost
DB_PORT=5433
DB_NAME=iot
DB_USER=admin
DB_PASSWORD=admin123
```

Ne gardez `DB_PASSWORD` dans `.env` que pour l'environnement local; utilisez un secret protégé dans tout déploiement partagé.

## Format des mesures

Publier une mesure sur le topic correspondant à la machine et au capteur :

```text
tdia2/groupkhadija_hiba_adam/machine_1/temperature
```

Le payload JSON doit fournir une valeur numérique et une date ISO 8601 avec fuseau horaire. `source` identifie le capteur ou l'automate :

```json
{"temps":"2026-12-10T12:00:00Z","valeur":65.2,"source":"plc-atelier"}
```

Les machines autorisées sont `machine_1`, `machine_2` et `machine_3`; les capteurs sont `temperature`, `vibration` et `courant`. Le préfixe MQTT doit correspondre à celui configuré dans le récepteur. Node-RED ou le firmware du capteur doit publier chaque lecture selon ce format.

Le panneau se rafraîchit toutes les cinq secondes. Un relevé de plus de cinq minutes est marqué `Stale`; cette durée se règle avec `TELEMETRY_STALE_SECONDS`. Les anciens enregistrements sans source apparaissent `Unverified`. Les messages du simulateur sont marqués `Simulated` et ne sont pas des données physiques. Pour obtenir de vraies mesures, arrêtez `sensors/simulator.py` s'il tourne et ne chargez pas `sensors/history.sql`.

La configuration Mosquitto fournie autorise les connexions anonymes pour le labo local. Ne publiez pas le port 1883 sur un réseau non fiable; configurez une authentification et TLS avant tout déploiement partagé ou de production.