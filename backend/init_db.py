from alembic.config import Config
from alembic import command
from backend.db import seed
if __name__ == "__main__":
    command.upgrade(Config("alembic.ini"), "head")
    seed()

