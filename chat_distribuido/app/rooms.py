import uuid
import time

from app.redis_client import get_redis


def create_room(name):
    r = get_redis()

    room_id = uuid.uuid4().hex[:8]

    room_data = {
        "id": room_id,
        "name": name,
        "created_at": str(time.time())
    }

    # Store room information.
    # NX prevents accidentally overwriting an existing room.
    created = r.hsetnx(
        f"room:{room_id}",
        "id",
        room_id
    )

    if not created:
        return None

    r.hset(
        f"room:{room_id}",
        mapping=room_data
    )

    # Register room in the global room set.
    r.sadd("rooms", room_id)

    return room_data


def list_rooms():
    r = get_redis()

    room_ids = r.smembers("rooms")

    rooms = []

    for room_id in sorted(room_ids):
        room_data = r.hgetall(f"room:{room_id}")

        if room_data:
            rooms.append(room_data)

    return rooms


def room_exists(room_id):
    r = get_redis()

    return r.exists(f"room:{room_id}") == 1

def delete_room(room_id):
    r = get_redis()

    if not room_exists(room_id):
        return False

    # Get all message IDs belonging to this room.
    message_ids = r.zrange(
        f"room:{room_id}:messages",
        0,
        -1
    )

    # Delete individual message hashes.
    if message_ids:
        message_keys = [
            f"room:{room_id}:message:{msg_id}"
            for msg_id in message_ids
        ]

        r.delete(*message_keys)

    # Delete idempotency records belonging to this room.
    idempotency_keys = list(
        r.scan_iter(
            match=f"room:{room_id}:idempotency:*"
        )
    )

    if idempotency_keys:
        r.delete(*idempotency_keys)

    # Delete room data, messages, presence and event history.
    r.delete(
        f"room:{room_id}",
        f"room:{room_id}:messages",
        f"room:{room_id}:sequence",
        f"room:{room_id}:presence",
        f"room:{room_id}:events",
        f"room:{room_id}:event_sequence",
        f"room:{room_id}:event_history"
    )

    # Remove room ID from the global room set.
    r.srem("rooms", room_id)

    return True