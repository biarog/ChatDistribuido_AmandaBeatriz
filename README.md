# Distributed Chat Application

A distributed real-time chat application developed as a final project for the Distributed Systems course.

The application uses **Flask**, **Redis**, **Server-Sent Events (SSE)**, **Docker**, and **Kubernetes** to provide communication between users connected to different application instances.

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Technologies](#technologies)
- [Features](#features)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Running with Docker Compose](#running-with-docker-compose)
- [API Endpoints](#api-endpoints)
- [Distributed Message Handling](#distributed-message-handling)
- [Presence Management](#presence-management)
- [Testing](#testing)
- [Kubernetes Deployment](#kubernetes-deployment)
- [Limitations](#limitations)

## Overview

This project implements a distributed chat system in which multiple Flask application instances share a Redis database.

Users can create chat rooms, send and delete messages, receive real-time events, and monitor other users' online status.

The main objective is to demonstrate distributed application concepts, including:

- Shared state between application replicas.
- Inter-instance communication.
- Atomic operations and message sequencing.
- Idempotent requests.
- Real-time event delivery.
- Distributed user presence management.
- Container orchestration and horizontal scaling.

## Architecture

The application follows a multi-instance architecture.

```text
                    Clients
                       |
                Flask Service
                       |
             +---------+---------+
             |                   |
       Flask Instance 1    Flask Instance 2
             |                   |
             +---------+---------+
                       |
                  Redis
             +---------+---------+
             |         |         |
          Messages  Pub/Sub   Presence
             |         |         |
             +---------+---------+
```

All Flask instances connect to the same Redis service.

Redis is responsible for storing shared application state and distributing events through Pub/Sub.

When a client sends a message to one Flask instance, the message is stored in Redis and published to the room's event channel. Other Flask instances receive the event and forward it to their connected clients through SSE.

This allows users connected to different replicas to communicate without requiring direct communication between Flask instances.

## Technologies

| Technology | Purpose |
|---|---|
| Python 3.12 | Application language |
| Flask | HTTP API and web application |
| Redis 7 | Shared storage and Pub/Sub |
| Redis Lua scripts | Atomic distributed operations |
| Server-Sent Events | Real-time event delivery |
| Gunicorn | Production WSGI server |
| Docker | Containerization |
| Docker Compose | Local multi-container environment |
| Kubernetes | Container orchestration |
| Minikube | Local Kubernetes cluster |
| pytest | Automated testing |
| uv | Python dependency and environment management |

## Features

### Chat rooms

- Create rooms with unique identifiers.
- List existing rooms.
- Delete rooms.
- Retrieve room message history.

### Messaging

- Send messages to chat rooms.
- Assign sequential message numbers.
- Retrieve message history.
- Retrieve messages after a given sequence number.
- Delete messages using logical deletion (tombstones).

Deleted messages retain their sequence number and deletion information, allowing clients to maintain consistent histories.

### Real-time communication

The application uses Redis Pub/Sub and Server-Sent Events.

Clients connect to:

`GET /rooms/{room_id}/events`

The SSE endpoint supports event replay using event IDs and the `Last-Event-ID` header.

Supported events include:

- `message`
- `delete`
- `online`
- `offline`

### Idempotency

Message creation requires an `Idempotency-Key` header.

The same key and request body return the original message instead of creating another one.

Reusing a key with a different request body returns HTTP `422`.

This prevents duplicate messages when clients retry requests.

### User presence

Clients periodically send heartbeat requests to indicate that they are online.

The heartbeat interval is 10 seconds, and the presence timeout is 30 seconds.

When a user stops sending heartbeats and expires, the application removes their presence and broadcasts an `offline` event.

Atomic Redis operations prevent multiple application instances from generating duplicate offline notifications for the same expiration.

## Project Structure

```text
ChatDistribuido_AmandaBeatriz/
├── pyproject.toml
├── uv.lock
├── README.md
└── chat_distribuido/
    ├── app/
    │   ├── __init__.py
    │   ├── routes.py
    │   ├── redis_client.py
    │   ├── rooms.py
    │   ├── messages.py
    │   ├── presence.py
    │   ├── events.py
    │   ├── templates/
    │   └── static/
    ├── tests/
    │   ├── conftest.py
    │   ├── test_rooms.py
    │   ├── test_messages.py
    │   ├── test_idempotency.py
    │   ├── test_presence.py
    │   ├── test_distributed.py
    │   └── test_sse.py
    ├── scripts/
    │   ├── demo.sh
    │   ├── presence_cleanup.py
    │   └── load_test.py
    ├── k8s/
    │   ├── flask-deployment.yaml
    │   ├── flask-service.yaml
    │   ├── redis-deployment.yaml
    │   ├── redis-service.yaml
    │   ├── configmap.yaml
    │   └── hpa.yaml
    ├── Dockerfile
    ├── docker-compose.yml
    ├── config.py
    └── run.py
```

## Getting Started

### Prerequisites

Install the following tools:

- Python 3.12
- uv
- Docker
- Docker Compose
- kubectl
- Minikube (for local Kubernetes deployment)

### Install dependencies

From the repository root:

```bash
uv sync
```

This installs the dependencies declared in `pyproject.toml` and uses `uv.lock` to reproduce the environment.

### Run Redis locally

The application expects Redis to be available at `localhost:6379` by default.

For example, using Docker:

```bash
docker run -d \
    --name chat-redis \
    -p 6379:6379 \
    redis:7-alpine
```

### Run the Flask application

From the `chat_distribuido` directory:

```bash
uv run python run.py --port 5000
```

The application will be available at:

`http://localhost:5000`

## Running with Docker Compose

Docker Compose starts one Redis container and two Flask application instances.

From the repository root:

```bash
docker-compose -f chat_distribuido/docker-compose.yml up -d --build
```

Check the running containers:

```bash
docker-compose -f chat_distribuido/docker-compose.yml ps
```

The application instances are available at:

| Instance | Address |
|---|---|
| Flask 1 | http://localhost:5001 |
| Flask 2 | http://localhost:5002 |

Both instances connect to the same Redis container.

Stop the environment:

```bash
docker-compose -f chat_distribuido/docker-compose.yml down
```

To also remove the Redis persistent volume:

```bash
docker-compose -f chat_distribuido/docker-compose.yml down -v
```

## API Endpoints

All endpoints use JSON unless otherwise specified.

| Method | Endpoint | Description |
|---|---|---|
| POST | `/rooms` | Create a room |
| GET | `/rooms` | List rooms |
| DELETE | `/rooms/{room_id}` | Delete a room |
| POST | `/rooms/{room_id}/messages` | Send a message |
| GET | `/rooms/{room_id}/messages` | Retrieve message history |
| DELETE | `/rooms/{room_id}/messages/{message_id}` | Delete a message |
| GET | `/rooms/{room_id}/events` | Subscribe to real-time events |
| POST | `/rooms/{room_id}/heartbeat` | Send a presence heartbeat |
| GET | `/rooms/{room_id}/presence` | Retrieve online users |

### Create a room

```bash
curl -X POST http://localhost:5001/rooms \
    -H "Content-Type: application/json" \
    -d '{"name":"General"}'
```

### Send a message

```bash
curl -X POST http://localhost:5001/rooms/ROOM_ID/messages \
    -H "Content-Type: application/json" \
    -H "Idempotency-Key: unique-request-key" \
    -d '{"username":"Alice","text":"Hello!"}'
```

### Retrieve message history

```bash
curl http://localhost:5001/rooms/ROOM_ID/messages
```

To retrieve messages after a sequence number:

```bash
curl "http://localhost:5001/rooms/ROOM_ID/messages?after_seq=10"
```

### Subscribe to events

```bash
curl -N http://localhost:5001/rooms/ROOM_ID/events
```

### Send a heartbeat

```bash
curl -X POST http://localhost:5001/rooms/ROOM_ID/heartbeat \
    -H "Content-Type: application/json" \
    -d '{"username":"Alice"}'
```

### Retrieve online users

```bash
curl http://localhost:5001/rooms/ROOM_ID/presence
```

## Distributed Message Handling

Redis is used as the shared state and coordination layer.

The application uses Redis data structures to manage:

- Room metadata.
- Message history.
- Message sequence numbers.
- Event sequence numbers and event history.
- User presence.
- Idempotency records.

Lua scripts are used for critical operations that must execute atomically.

Message creation combines sequence assignment, message storage, event-history insertion, and event publication into one atomic operation.

This prevents concurrent requests handled by different Flask instances from assigning conflicting sequence numbers or publishing incomplete message events.

Redis Pub/Sub distributes events between application replicas.

## Presence Management

Each client periodically sends a heartbeat every 10 seconds.

The application stores each user's last-seen timestamp in a Redis sorted set. Users who do not send a heartbeat within 30 seconds are considered offline.

Expired users are detected through two mechanisms:

- On-demand cleanup when the online-user list is requested.
- An optional background cleanup worker implemented in `scripts/presence_cleanup.py`, which checks registered rooms every 5 seconds.

The background worker is not automatically started by Docker Compose and must be launched separately:

```bash
uv run python scripts/presence_cleanup.py
```

An atomic Redis operation ensures that only one cleanup operation removes an expired user and publishes the corresponding offline event.

## Testing

The project includes automated tests for room management, messaging, idempotency, concurrent operations, presence, and SSE integration.

Run the test suite from the repository root:

```bash
uv run pytest chat_distribuido/tests -v
```

The test suite includes:

- Room creation, listing, and deletion.
- Message creation, retrieval, and deletion.
- Message sequence consistency.
- Idempotency and request replay.
- Concurrent message creation.
- Concurrent requests using the same idempotency key.
- Heartbeat registration and expiration.
- Duplicate offline-event prevention.
- Cross-instance SSE message, deletion, and presence delivery.

### SSE integration test

The SSE integration test requires two running Flask instances.

Set the instance URLs:

```bash
export CHAT_INSTANCE_1_URL=http://localhost:5001
export CHAT_INSTANCE_2_URL=http://localhost:5002
```

Run:

```bash
uv run pytest chat_distribuido/tests/test_sse.py -v -s
```

### Distributed load test

The load test distributes concurrent message requests across the supplied Flask instances.

From the `chat_distribuido` directory:

```bash
uv run python scripts/load_test.py \
    --urls http://localhost:5001 http://localhost:5002 \
    --messages 100 \
    --workers 20
```

The script verifies:

- Successful HTTP responses.
- Stored message count.
- Sequence continuity.
- Unique message IDs.
- Message content consistency.
- History retrieval through another application instance.

### Demonstration script

With Docker Compose running, execute:

```bash
cd chat_distribuido
./scripts/demo.sh
```

The script demonstrates:

1. Room creation.
2. Two simultaneous SSE connections.
3. Message delivery between Flask instances.
4. Message deletion propagation.
5. Online presence notification.
6. Heartbeat expiration and offline notification.

## Kubernetes Deployment

The Kubernetes configuration includes:

- Redis Deployment with one replica.
- Flask Deployment starting with two replicas.
- Flask ClusterIP Service.
- Redis ClusterIP Service.
- ConfigMap for application configuration.
- Readiness and liveness probes.
- Resource requests and limits.
- Horizontal Pod Autoscaler.

The Flask Deployment uses the image `chat-distribuido:1.0`.

The Horizontal Pod Autoscaler uses CPU utilization as its scaling metric, targeting 70% average CPU utilization. It maintains at least two Flask replicas and can scale up to five replicas.

Redis runs independently in its own Deployment and is accessed by Flask through the Kubernetes Service named `redis`.

The current Redis Deployment uses a single replica.

### Start Minikube

```bash
minikube start
```

### Build the application image

From the repository root:

```bash
docker build \
    -t chat-distribuido:1.0 \
    -f chat_distribuido/Dockerfile \
    .
```

Load the image into Minikube:

```bash
minikube image load chat-distribuido:1.0
```

### Apply Kubernetes manifests

```bash
kubectl apply -f chat_distribuido/k8s/
```

Check the Pods:

```bash
kubectl get pods
```

Check the Services:

```bash
kubectl get services
```

Check the deployments:

```bash
kubectl get deployments
```

### Access the application

Forward the Flask Service port:

```bash
kubectl port-forward service/flask 8080:80
```

The application will be available at:

`http://localhost:8080`

### Horizontal Pod Autoscaler

The HPA automatically adjusts the number of Flask replicas based on CPU utilization.

Check its status:

```bash
kubectl get hpa
```

Inspect resource usage:

```bash
kubectl top pods
```

The configured minimum and maximum replica counts are defined in `chat_distribuido/k8s/hpa.yaml`.

## Limitations

### Redis availability

Redis is a shared dependency and therefore represents a single point of failure in the current deployment.

If Redis becomes unavailable, Flask instances cannot access shared application state or coordinate events.

The current Kubernetes configuration uses a single Redis replica and does not implement Redis high availability or automatic failover.

### Event delivery

Redis Pub/Sub provides event distribution to connected subscribers. Event history is also stored in Redis to support replay when clients reconnect.

### Authentication

The current application identifies users by their supplied usernames. It does not implement a complete authentication or authorization system.

---

**Course:** Distributed Systems  
**Project:** Distributed Chat Application  
**Main technologies:** Flask, Redis, Docker, Kubernetes
