
import json

from app.redis_client import get_redis


def stream_room_events(room_id, after_event_id=0):
    """
    Stream room events using Server-Sent Events (SSE).

    Replays persistent events after after_event_id,
    then listens for new Pub/Sub events.
    """

    r = get_redis()

    channel = f"room:{room_id}:events"
    history_key = f"room:{room_id}:event_history"
    sequence_key = f"room:{room_id}:event_sequence"

    pubsub = r.pubsub()

    try:
        # Subscribe before reading the event history.
        pubsub.subscribe(channel)

        # Wait for Valkey to confirm the subscription.
        while True:
            confirmation = pubsub.get_message(timeout=1.0)

            if (
                confirmation is not None
                and confirmation["type"] == "subscribe"
            ):
                break

        last_event_id = after_event_id

        # Capture the latest event ID after subscribing.
        replay_until = int(r.get(sequence_key) or 0)

        # Retrieve historical events in chronological order.
        previous_events = r.zrangebyscore(
            history_key,
            f"({last_event_id}",
            replay_until
        )

        for raw_event in previous_events:
            event_data = json.loads(raw_event)
            event_id = int(event_data["event_id"])

            if event_id <= last_event_id:
                continue

            yield (
                f"id: {event_id}\n"
                f"event: {event_data['type']}\n"
                f"data: {json.dumps(event_data)}\n\n"
            )

            last_event_id = event_id

        # Listen for new events.
        while True:
            event = pubsub.get_message(
                ignore_subscribe_messages=True,
                timeout=1.0
            )

            if event is None:
                yield ": keep-alive\n\n"
                continue

            event_data = json.loads(event["data"])
            event_id = int(event_data["event_id"])

            # Ignore events already delivered.
            if event_id <= last_event_id:
                continue

            yield (
                f"id: {event_id}\n"
                f"event: {event_data['type']}\n"
                f"data: {json.dumps(event_data)}\n\n"
            )

            last_event_id = event_id

    finally:
        pubsub.close()
