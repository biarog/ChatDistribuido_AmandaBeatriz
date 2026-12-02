
from flask import Flask
from config import Config
from app.redis_client import init_redis


def create_app(test_config=None):
    app = Flask(__name__)

    app.config.from_object(Config)

    # Apply test-specific configuration before initializing Redis.
    if test_config is not None:
        app.config.update(test_config)

    init_redis(app)

    from app.routes import main
    app.register_blueprint(main)

    return app
