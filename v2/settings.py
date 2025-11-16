import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()  # loads .env if present

def _get(name: str, default: str = "") -> str:
    v = os.getenv(name, "").strip()
    return v if v else default

@dataclass(frozen=True)
class Settings:
    local_model: str
    cloud_model: str
    groq_api_key: str
    hf_token: str
    memory_passphrase: str
    speech_rate: int
    db_path: str = "aod_memory.sqlite"
    backup_path: str = "aod_memory_backup.jsonl"

def load_settings() -> Settings:
    def _int(v: str, default: int) -> int:
        try: return int(v)
        except: return default

    return Settings(
        local_model=_get("LOCAL_MODEL", "llama3"),
        cloud_model=_get("CLOUD_MODEL", "llama-3.1-8b-instant"),
        groq_api_key=_get("GROQ_API_KEY"),
        hf_token=_get("HF_TOKEN"),
        memory_passphrase=_get("AOD_MEMORY_PASSPHRASE", "AOD.rocks"),
        speech_rate=_int(_get("SPEECH_RATE", "185"), 185),
    )

SETTINGS = load_settings()

