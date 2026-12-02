
import json
import os
import queue
import threading

import pytest
import requests


INSTANCE_1 = os.getenv("CHAT_INSTANCE_1_URL")
INSTANCE_2 = os.getenv("CHAT_INSTANCE_2_URL")

pytestmark = pytest.mark.skipif(
    not INSTANCE_1 or not INSTANCE_2,
    reason="Set CHAT_INSTANCE_1_URL and CHAT_INSTANCE_2_URL to run SSE integration tests",
)



def read_sse_events(response, event_queue, ready):
    current_event = {}

    try:
        for line in response.iter_lines(decode_unicode=True):
            # The first received line confirms that the SSE stream is active.
            ready.set()

            if not line:
                if "data" in current_event:
                    current_event["data"] = json.loads(current_event["data"])
                    event_queue.put(current_event)

                current_event = {}
                continue

            if line.startswith(":"):
                continue

            field, _, value = line.partition(":")

            if value.startswith(" "):
                value = value[1:]

            current_event[field] = value

    except (requests.RequestException, OSError, AttributeError):
        # Closing the response can interrupt iter_lines().
        # This is expected during test cleanup.
        pass



def wait_for_event(event_queue, expected_type, timeout=10):
    while True:
        event = event_queue.get(timeout=timeout)

        if event.get("event") == expected_type:
            return event


def test_sse_events_are_shared_between_instances():
    event_queue = queue.Queue()
    ready = threading.Event()

    room_response = requests.post(
        f"{INSTANCE_1}/rooms",
        json={"name": "SSE Integration Test"},
        timeout=10,
    )
    room_response.raise_for_status()

    room_id = room_response.json()["id"]

    sse_response = None
    reader_thread = None

    try:
        # Open the SSE connection through Flask instance 2.
        sse_response = requests.get(
            f"{INSTANCE_2}/rooms/{room_id}/events",
            stream=True,
            timeout=(10, None),
        )
        sse_response.raise_for_status()

        reader_thread = threading.Thread(
            target=read_sse_events,
            args=(sse_response, event_queue, ready),
            daemon=True,
        )
        reader_thread.start()

        # The server sends a keep-alive after subscribing.
        # Wait until the reader receives the first response data.
        if not ready.wait(timeout=5):
            pass

        # Send a message through Flask instance 1.
        message_response = requests.post(
            f"{INSTANCE_1}/rooms/{room_id}/messages",
            json={
                "username": "Alice",
                "text": "Cross-instance SSE message",
            },
            headers={"Idempotency-Key": "sse-integration-message-001"},
            timeout=10,
        )
        message_response.raise_for_status()

        message = message_response.json()

        received_message = wait_for_event(event_queue, "message")

        assert received_message["data"]["id"] == message["id"]
        assert received_message["data"]["text"] == "Cross-instance SSE message"

        # Delete the message through Flask instance 1.
        delete_response = requests.delete(
            f"{INSTANCE_1}/rooms/{room_id}/messages/{message['id']}",
            json={"username": "Alice"},
            timeout=10,
        )
        delete_response.raise_for_status()

        received_delete = wait_for_event(event_queue, "delete")

        assert received_delete["data"]["id"] == message["id"]
        assert received_delete["data"]["deleted"] is True

        # Register a user through Flask instance 1.
        heartbeat_response = requests.post(
            f"{INSTANCE_1}/rooms/{room_id}/heartbeat",
            json={"username": "Alice"},
            timeout=10,
        )
        heartbeat_response.raise_for_status()

        received_online = wait_for_event(event_queue, "online")

        assert received_online["data"]["username"] == "Alice"

        print("\nSSE cross-instance integration test passed:")
        print(f"Room: {room_id}")
        print(f"Message event ID: {received_message['id']}")
        print(f"Delete event ID: {received_delete['id']}")
        print(f"Online event ID: {received_online['id']}")

    finally:
        if sse_response is not None:
            sse_response.close()

        if reader_thread is not None:
            reader_thread.join(timeout=2)
