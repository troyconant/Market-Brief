import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

LOOKBACK_HOURS = int(os.getenv("LOOKBACK_HOURS", "24"))
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", "data"))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
