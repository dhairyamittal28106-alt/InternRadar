"""Isolated QA preview. Never uses personal Telegram credentials or real data."""
import os
import tempfile
os.environ["INTERNRADAR_DATA_DIR"]=tempfile.mkdtemp(prefix="internradar-ui-test-")
os.environ["TELEGRAM_API_ID"]=""
os.environ["TELEGRAM_API_HASH"]=""
from backend.db import Base,engine,seed
Base.metadata.create_all(engine)
seed()
if __name__=="__main__":
    import uvicorn
    uvicorn.run("backend.main:app",host="127.0.0.1",port=8001,access_log=False)

