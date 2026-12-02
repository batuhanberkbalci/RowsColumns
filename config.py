import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev")
    DATABASE_URL = os.environ["DATABASE_URL"]
    DEV_LOGIN = os.environ.get("DEV_LOGIN") == "1"
