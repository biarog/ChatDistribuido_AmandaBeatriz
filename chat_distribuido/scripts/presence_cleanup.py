
import time
import logging

from app import create_app
from app.redis_client import get_redis
from app.presence import cleanup_expired_users


# How often the worker checks for expired users.
CHECK_INTERVAL = 5

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

logger = logging.getLogger(__name__)


def main():
    app = create_app()

    logger.info("Presence cleanup worker started.")

    with app.app_context():
        r = get_redis()

        try:
            while True:
                # Retrieve all registered room IDs.
                room_ids = r.smembers("rooms")

                for room_id in room_ids:
                    expired_users = cleanup_expired_users(room_id)

                    for username in expired_users:
                        logger.info(
                            "User %s went offline in room %s",
                            username,
                            room_id
                        )

                time.sleep(CHECK_INTERVAL)

        except KeyboardInterrupt:
            logger.info("Presence cleanup worker stopped.")


if __name__ == "__main__":
    main()
