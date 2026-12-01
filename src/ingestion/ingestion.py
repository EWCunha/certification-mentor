from ingestion.manager import IngestionManager
from config.config import CONFIG


def ingest() -> list[dict]:
    persisted_enabled = CONFIG.conf["ingestion"]["enabled"]
    ingestion_manager = IngestionManager()
    ingestion_manager.run()

    if (
        persisted_enabled
        and CONFIG.get("ingestion")["enabled"]
        and CONFIG.get("ingestion")["memory"]["type"] != "runtime"
    ):
        CONFIG.conf["ingestion"]["enabled"] = False
        CONFIG.save()

    return ingestion_manager.sources


def main():
    from dotenv import load_dotenv

    load_dotenv()

    CONFIG.conf["ingestion"]["enabled"] = True
    ingest()
