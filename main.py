"""ReviewPulse local POC entry point:  streamlit run main.py

Opens local/reviews.db (real reviews) if it exists, else synthetic sample data (see reviewpulse/bootstrap.py),
starts the API in a background thread, then renders the UI.
Chat, reports and reply drafts need an Anthropic API key typed into the sidebar; the dashboard works without it.
"""

from __future__ import annotations

import runpy
import sys
import threading
import time
from pathlib import Path

import httpx
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))


@st.cache_resource
def start_backend() -> bool:
    """Pick the database and serve the API once per Streamlit process (not on every rerun)."""
    import uvicorn

    from reviewpulse.bootstrap import prepare_data
    from reviewpulse.config import get_settings

    prepare_data()
    settings = get_settings()

    port = httpx.URL(settings.api_url).port
    config = uvicorn.Config("reviewpulse.api:app", port=port, log_level="warning", loop="asyncio")
    threading.Thread(target=uvicorn.Server(config).run, daemon=True).start()

    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{settings.api_url}/health", timeout=1).status_code == 200:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    raise RuntimeError(f"API did not start on {settings.api_url}")


start_backend()
runpy.run_path(str(ROOT / "src/reviewpulse/services/ui/app.py"), run_name="__main__")
