
from flask import Flask
from config import Config
from app.redis_client import init_redis

def create_app():
    app = Flask(__name__)

    app.config.from_object(Config)

    # Initialize shared Redis/Valkey connection
    init_redis(app)

    from app.routes import main
    app.register_blueprint(main)

    return app
