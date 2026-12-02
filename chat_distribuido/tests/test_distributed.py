
from concurrent.futures import ThreadPoolExecutor


def create_room(client):
    response = client.post(
        "/rooms",
        json={"name": "Concurrent Test Room"}
    )
    return response.get_json()["id"]


def test_concurrent_messages_have_unique_sequences(client, app):
    room_id = create_room(client)

    number_of_messages = 50

    def send_message(i):
        # Each thread gets its own Flask test client.
        with app.test_client() as thread_client:
            response = thread_client.post(
                f"/rooms/{room_id}/messages",
                json={
                    "username": f"User{i}",
                    "text": f"Concurrent message {i}"
                },
                headers={
                    "Idempotency-Key": f"concurrent-{i}"
                }
            )

            return response.status_code, response.get_json()

    with ThreadPoolExecutor(max_workers=10) as executor:
        results = list(
            executor.map(send_message, range(number_of_messages))
        )

    # Every request should create a new message.
    assert all(status == 201 for status, _ in results)

    response = client.get(
        f"/rooms/{room_id}/messages"
    )

    messages = response.get_json()

    assert len(messages) == number_of_messages

    sequences = sorted(
        message["seq"] for message in messages
    )

    # No duplicate or missing sequence numbers.
    assert sequences == list(
        range(1, number_of_messages + 1)
    )

    # No duplicate message IDs.
    message_ids = [
        message["id"] for message in messages
    ]

    assert len(message_ids) == len(set(message_ids))


def test_concurrent_same_idempotency_key(client, app):
    room_id = create_room(client)

    number_of_requests = 10

    def send_same_message(_):
        with app.test_client() as thread_client:
            response = thread_client.post(
                f"/rooms/{room_id}/messages",
                json={
                    "username": "Alice",
                    "text": "Same concurrent message"
                },
                headers={
                    "Idempotency-Key": "same-concurrent-key"
                }
            )

            return response.status_code, response.get_json()

    with ThreadPoolExecutor(max_workers=10) as executor:
        results = list(
            executor.map(send_same_message, range(number_of_requests))
        )

    statuses = [status for status, _ in results]

    # Exactly one request creates the message.
    assert statuses.count(201) == 1

    # All remaining requests replay the original message.
    assert statuses.count(200) == number_of_requests - 1

    message_ids = {
        message["id"] for _, message in results
    }

    assert len(message_ids) == 1

    history = client.get(
        f"/rooms/{room_id}/messages"
    ).get_json()

    assert len(history) == 1
    assert history[0]["seq"] == 1
