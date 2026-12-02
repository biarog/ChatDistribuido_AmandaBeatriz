
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import cycle
from uuid import uuid4

import requests


def create_room(base_url):
    response = requests.post(
        f"{base_url}/rooms",
        json={"name": "Distributed Load Test Room"},
        timeout=10,
    )
    response.raise_for_status()

    room_id = response.json()["id"]
    print(f"Created room: {room_id} via {base_url}")

    return room_id


def send_message(base_url, room_id, index):
    key = f"load-test-{uuid4()}"

    try:
        response = requests.post(
            f"{base_url}/rooms/{room_id}/messages",
            json={
                "username": f"LoadTestUser{index}",
                "text": f"Load test message {index}",
            },
            headers={"Idempotency-Key": key},
            timeout=30,
        )

        return {
            "status": response.status_code,
            "data": response.json(),
            "instance": base_url,
        }

    except requests.RequestException as error:
        return {
            "status": None,
            "error": str(error),
            "instance": base_url,
        }


def get_messages(base_url, room_id):
    response = requests.get(
        f"{base_url}/rooms/{room_id}/messages",
        timeout=30,
    )
    response.raise_for_status()

    return response.json()


def run_load_test(urls, number_of_messages, workers):
    room_id = create_room(urls[0])

    results = []

    instance_cycle = cycle(urls)

    print(
        f"Sending {number_of_messages} messages "
        f"using {workers} concurrent workers..."
    )
    print(f"Distributing requests across: {', '.join(urls)}")

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [
            executor.submit(
                send_message,
                next(instance_cycle),
                room_id,
                index,
            )
            for index in range(number_of_messages)
        ]

        for future in as_completed(futures):
            results.append(future.result())

    successful = [
        result for result in results
        if result["status"] == 201
    ]

    failed = [
        result for result in results
        if result["status"] != 201
    ]

    history_url = urls[-1]
    messages = get_messages(history_url, room_id)

    sequences = sorted(message["seq"] for message in messages)
    expected_sequences = list(range(1, len(messages) + 1))

    message_ids = [message["id"] for message in messages]

    # Verify that all submitted message contents were stored.
    expected_texts = {
        f"Load test message {index}"
        for index in range(number_of_messages)
    }

    stored_texts = {
        message["text"]
        for message in messages
    }

    requests_per_instance = {
        url: sum(result["instance"] == url for result in results)
        for url in urls
    }

    checks = {
        "All requests returned HTTP 201": len(successful) == number_of_messages,
        "No failed requests": len(failed) == 0,
        "All messages were stored": len(messages) == number_of_messages,
        "No sequence gaps or duplicates": sequences == expected_sequences,
        "No duplicate message IDs": len(message_ids) == len(set(message_ids)),
        "Successful responses match stored messages": len(successful) == len(messages),
        "History is accessible through the final instance": (
            len(messages) == number_of_messages
        ),
        "History retrieved through a different instance": (
            len(urls) > 1
            and urls[0] != history_url
            and len(messages) == number_of_messages
        ),
        "All submitted message contents were stored": (
            stored_texts == expected_texts
        ),
    }

    print("\n========== DISTRIBUTED LOAD TEST ==========")
    print(f"Room ID: {room_id}")
    print(f"Requests sent: {number_of_messages}")
    print(f"Successful requests (201): {len(successful)}")
    print(f"Failed requests: {len(failed)}")
    print(f"Messages stored: {len(messages)}")

    print("\nRequests per instance:")

    for url, count in requests_per_instance.items():
        print(f"  {url}: {count}")

    print("\nChecks:")

    for description, passed in checks.items():
        print(f"[{'PASS' if passed else 'FAIL'}] {description}")

    if failed:
        print("\nFailed request details:")

        for result in failed[:10]:
            print(result)

    print("===========================================")

    return all(checks.values())


def main():
    parser = argparse.ArgumentParser(
        description="Distributed HTTP load test for the chat API"
    )

    parser.add_argument(
        "--urls",
        nargs="+",
        default=["http://localhost:5001"],
        help="One or more Flask API addresses",
    )

    parser.add_argument(
        "--messages",
        type=int,
        default=100,
        help="Number of messages to send",
    )

    parser.add_argument(
        "--workers",
        type=int,
        default=20,
        help="Number of concurrent workers",
    )

    args = parser.parse_args()

    if args.messages < 1 or args.workers < 1:
        parser.error("--messages and --workers must be positive integers")

    urls = [url.rstrip("/") for url in args.urls]

    success = run_load_test(
        urls,
        args.messages,
        args.workers,
    )

    raise SystemExit(0 if success else 1)


if __name__ == "__main__":
    main()
