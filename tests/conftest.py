import os
import tempfile
os.environ["INTERNRADAR_DATA_DIR"]=tempfile.mkdtemp(prefix="internradar-test-")
# Tests never authenticate or contact Telegram.
os.environ["TELEGRAM_API_ID"]=""
os.environ["TELEGRAM_API_HASH"]=""
import pytest
from backend.db import Base,engine,seed
@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    seed()
    yield

