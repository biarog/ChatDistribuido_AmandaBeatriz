import os

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "development-secret")

    REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
    REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
    REDIS_DB = int(os.getenv("REDIS_DB", 0))

    MAX_MESSAGES = int(os.getenv("MAX_MESSAGES", 100))

    IDEMPOTENCY_TTL = int(os.getenv("IDEMPOTENCY_TTL", 86400))
