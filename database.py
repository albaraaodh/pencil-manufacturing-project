"""InfluxDB writer for the local pencil factory. No online account needed."""
import os
from pathlib import Path
from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS


def _get_token():
    # Prefer the terminal environment; otherwise read .env in this folder or its parent.
    token = os.environ.get("INFLUX_TOKEN", "").strip()
    if token:
        return token
    for folder in (Path(__file__).resolve().parent, Path(__file__).resolve().parent.parent):
        path = folder / ".env"
        if path.is_file():
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                if line.strip().startswith("INFLUX_TOKEN="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("INFLUX_TOKEN not found. Put .env beside main.py or in its parent folder.")


def save_production(total, good, defective, state, result="", reason=""):
    """Store a timestamped snapshot. Called by the HMI's background writer."""
    point = (Point("pencil_production")
             .field("total", int(total))
             .field("good", int(good))
             .field("defective", int(defective))
             .field("machine_running", state == "RUNNING")
             .tag("state", state))
    if result:
        point = point.tag("result", result)
    if reason:
        point = point.field("reason", reason)
    with InfluxDBClient(url="http://localhost:8087", token=_get_token(), org="pencil-factory", timeout=5000) as client:
        client.write_api(write_options=SYNCHRONOUS).write(bucket="production", record=point)
