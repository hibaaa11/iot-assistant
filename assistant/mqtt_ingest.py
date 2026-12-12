import json
import logging
import math
import os
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
import psycopg2


MACHINES = {"machine_1", "machine_2", "machine_3"}
SENSORS = {"temperature", "vibration", "courant"}


def load_env(path=".env"):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as env_file:
            for line in env_file:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ.setdefault(key.strip(), value.strip())


def parse_message(topic, payload, topic_prefix):
    prefix = topic_prefix.strip("/") + "/"
    if not topic.startswith(prefix):
        raise ValueError("MQTT topic is outside the configured prefix")

    parts = topic[len(prefix):].split("/")
    if len(parts) != 2 or parts[0] not in MACHINES or parts[1] not in SENSORS:
        raise ValueError("MQTT topic must end with <machine>/<sensor>")

    message = json.loads(payload)
    if not isinstance(message, dict):
        raise ValueError("MQTT payload must be a JSON object")
    timestamp = message.get("temps", message.get("timestamp"))
    if not isinstance(timestamp, str):
        raise ValueError("Payload must contain an ISO timestamp in 'temps' or 'timestamp'")
    measured_at = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    if measured_at.tzinfo is None:
        raise ValueError("Measurement timestamp must include a timezone")

    value = message.get("valeur", message.get("value"))
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Payload must contain a finite numeric 'valeur'")
    try:
        numeric_value = float(value)
    except OverflowError as error:
        raise ValueError("Payload must contain a finite numeric 'valeur'") from error
    if not math.isfinite(numeric_value):
        raise ValueError("Payload must contain a finite numeric 'valeur'")

    source = message.get("source") or os.getenv("TELEMETRY_SOURCE", "mqtt-device")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Telemetry source must be a non-empty string")

    return parts[0], parts[1], measured_at.astimezone(timezone.utc), numeric_value, source.strip()


def get_connection():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5433"),
        dbname=os.getenv("DB_NAME", "iot"),
        user=os.getenv("DB_USER", "admin"),
        password=os.getenv("DB_PASSWORD", "admin123"),
    )


def main():
    load_env()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    topic_prefix = os.getenv("MQTT_TOPIC_PREFIX", "tdia2/groupkhadija_hiba_adam").strip("/")
    connection = get_connection()
    with connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS mesures (
                    temps TIMESTAMPTZ NOT NULL,
                    machine TEXT NOT NULL,
                    capteur TEXT NOT NULL,
                    valeur DOUBLE PRECISION NOT NULL
                )
                """
            )
            cursor.execute(
                "ALTER TABLE mesures ADD COLUMN IF NOT EXISTS source TEXT NOT NULL DEFAULT 'legacy'"
            )

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            logging.error("Could not connect to MQTT broker: %s", reason_code)
            return
        client.subscribe(f"{topic_prefix}/#")
        logging.info("Listening on %s/#", topic_prefix)

    def on_message(client, userdata, message):
        try:
            machine, sensor, measured_at, value, source = parse_message(
                message.topic, message.payload, topic_prefix
            )
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO mesures (temps, machine, capteur, valeur, source)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (measured_at, machine, sensor, value, source),
                )
            connection.commit()
            logging.info("Stored %s/%s=%s from %s", machine, sensor, value, source)
        except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as error:
            logging.warning("Ignoring invalid MQTT message on %s: %s", message.topic, error)
        except psycopg2.Error:
            connection.rollback()
            logging.exception("Could not store MQTT message on %s", message.topic)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(
        os.getenv("MQTT_HOST", "localhost"),
        int(os.getenv("MQTT_PORT", "1883")),
        keepalive=60,
    )
    logging.info("Starting MQTT to TimescaleDB ingestion")
    try:
        client.loop_forever()
    finally:
        client.disconnect()
        connection.close()


if __name__ == "__main__":
    main()