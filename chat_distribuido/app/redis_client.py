
import redis
from flask import current_app

def get_redis():
    """Return the Redis/Valkey client."""
    return current_app.extensions["redis"]

def init_redis(app):
    """Initialize the Redis/Valkey connection."""

    client = redis.Redis(
        host=app.config["REDIS_HOST"],
        port=app.config["REDIS_PORT"],
        db=app.config["REDIS_DB"],
        decode_responses=True
    )

    # Check whether the server is reachable.
    client.ping()

    app.extensions["redis"] = client
