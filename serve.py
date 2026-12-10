"""Start the local web app: python serve.py, then open http://127.0.0.1:8000"""
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

if __name__ == "__main__":
    load_dotenv(Path(__file__).with_name(".env"))
    # 127.0.0.1 only: GMP-based research must stay private, never on the network.
    uvicorn.run("ipo_agents.api:app", host="127.0.0.1", port=8000)
