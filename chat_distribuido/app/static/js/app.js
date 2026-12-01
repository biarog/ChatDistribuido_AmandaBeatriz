
// ==========================================
// GLOBAL STATE
// ==========================================

let currentRoom = null;
let eventSource = null;
let heartbeatInterval = null;
let presenceInterval = null;

let lastSequence = 0;
let lastEventId = 0;
let lastSequenceDisplayed = 0;

const API = "";

const usernameInput = document.getElementById("username");
const roomList = document.getElementById("room-list");
const messagesContainer = document.getElementById("messages");
const onlineUsersList = document.getElementById("online-users");
const messageInput = document.getElementById("message-input");


// ==========================================
// HELPER FUNCTIONS
// ==========================================

function getUsername() {
    return usernameInput.value.trim();
}

function showError(message) {
    document.getElementById("error-message").textContent = message;
}

function clearError() {
    document.getElementById("error-message").textContent = "";
}

async function apiRequest(url, options = {}) {
    const response = await fetch(API + url, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...options.headers
        }
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(data.error || data.message || "Request failed.");
    }

    return data;
}

function formatTime(timestamp) {
    if (!timestamp) return "";

    const date = new Date(Number(timestamp) * 1000);

    if (Number.isNaN(date.getTime())) return "";

    return date.toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit"
    });
}


// ==========================================
// ROOM MANAGEMENT
// ==========================================

// GET /rooms

async function loadRooms() {
    try {
        clearError();

        const data = await apiRequest("/rooms");

        // Supports either {"rooms": [...]} or [...]
        const rooms = Array.isArray(data) ? data : (data.rooms || []);

        roomList.replaceChildren();

        rooms.forEach(room => {
            const li = document.createElement("li");

            const button = document.createElement("button");
            button.className = "room-button";
            button.textContent = room.name;
            button.dataset.roomId = room.id;

            if (currentRoom && currentRoom.id === room.id) {
                button.classList.add("active");
            }

            button.addEventListener("click", () => {
                joinRoom(room);
            });

            li.appendChild(button);
            roomList.appendChild(li);
        });

    } catch (error) {
        showError("Could not load rooms: " + error.message);
    }
}


// POST /rooms

document.getElementById("create-room-form")
    .addEventListener("submit", async (event) => {

        event.preventDefault();

        const name = document.getElementById("room-name")
            .value.trim();

        if (!name) return;

        try {
            clearError();

            const room = await apiRequest("/rooms", {
                method: "POST",
                body: JSON.stringify({ name })
            });

            document.getElementById("room-name").value = "";

            await loadRooms();

            // Open the newly created room
            await joinRoom(room);

        } catch (error) {
            showError("Could not create room: " + error.message);
        }
    });


// Refresh room list

document.getElementById("refresh-rooms")
    .addEventListener("click", loadRooms);


// ==========================================
// ENTERING AND LEAVING ROOMS
// ==========================================

async function joinRoom(room) {

    if (!getUsername()) {
        showError("Please enter a username first.");
        usernameInput.focus();
        return;
    }

    clearError();

    // Close the previous room connection
    closeRoomConnections();

    currentRoom = room;

    lastSequence = 0;
    lastEventId = 0;
    lastSequenceDisplayed = 0;

    document.getElementById("current-room-name")
        .textContent = room.name;

    document.getElementById("room-status")
        .textContent = "Connected to room";

    document.getElementById("welcome-message").hidden = true;
    document.getElementById("chat-content").hidden = false;
    document.getElementById("leave-room").hidden = false;

    messagesContainer.replaceChildren();
    onlineUsersList.replaceChildren();

    await loadMessages();

    // Start real-time communication after loading history
    connectToEvents();

    // Register presence and start periodic heartbeats
    await sendHeartbeat();

    heartbeatInterval = setInterval(sendHeartbeat, 10000);

    // Refresh online users periodically as a fallback
    await loadPresence();

    presenceInterval = setInterval(loadPresence, 10000);

    loadRooms();
}


function closeRoomConnections() {

    if (eventSource) {
        eventSource.close();
        eventSource = null;
    }

    if (heartbeatInterval) {
        clearInterval(heartbeatInterval);
        heartbeatInterval = null;
    }

    if (presenceInterval) {
        clearInterval(presenceInterval);
        presenceInterval = null;
    }
}


function leaveRoom() {

    closeRoomConnections();

    currentRoom = null;

    lastSequence = 0;
    lastEventId = 0;
    lastSequenceDisplayed = 0;

    messagesContainer.replaceChildren();
    onlineUsersList.replaceChildren();

    document.getElementById("current-room-name")
        .textContent = "Welcome!";

    document.getElementById("room-status")
        .textContent = "Select a room to start chatting.";

    document.getElementById("chat-content").hidden = true;
    document.getElementById("welcome-message").hidden = false;
    document.getElementById("leave-room").hidden = true;

    loadRooms();
}


document.getElementById("leave-room")
    .addEventListener("click", leaveRoom);


// ==========================================
// MESSAGE HISTORY
// ==========================================

// GET /rooms/{id}/messages


async function loadMessages() {

    if (!currentRoom) return;

    try {
        const messages = await apiRequest(
            `/rooms/${currentRoom.id}/messages`
        );

        messagesContainer.replaceChildren();

        lastSequence = 0;
        lastEventId = 0;

        messages.forEach(message => {

            // Track both cursors, including deleted messages
            lastSequence = Math.max(
                lastSequence,
                Number(message.seq || 0)
            );

            lastEventId = Math.max(
                lastEventId,
                Number(message.event_id || 0)
            );

            if (!message.deleted) {
                displayMessage(message);
            }
        });

        messagesContainer.scrollTop =
            messagesContainer.scrollHeight;

    } catch (error) {
        showError("Could not load messages: " + error.message);
    }
}



// ==========================================
// DISPLAYING MESSAGES
// ==========================================


function displayMessage(message) {

    const sequence = Number(message.seq || 0);

    // Always update the message sequence cursor
    if (sequence) {
        lastSequence = Math.max(lastSequence, sequence);
    }

    // Deleted messages should never be displayed
    if (message.deleted) return;

    // Prevent duplicate messages during SSE replay
    if (sequence && sequence <= lastSequenceDisplayed) {
        return;
    }

    const div = document.createElement("div");

    div.className = "message";

    const username = message.username;

    if (username === getUsername()) {
        div.classList.add("own");
    }

    const header = document.createElement("div");
    header.className = "message-header";

    const author = document.createElement("strong");
    author.textContent = username;

    const time = document.createElement("span");
    time.textContent = formatTime(message.timestamp);

    header.appendChild(author);
    header.appendChild(time);

    const content = document.createElement("p");
    content.className = "message-text";
    content.textContent = message.text || "";

    div.appendChild(header);
    div.appendChild(content);

    if (username === getUsername()) {

        const deleteButton = document.createElement("button");

        deleteButton.className = "delete-message";
        deleteButton.textContent = "Delete";

        deleteButton.addEventListener("click", () => {
            deleteMessage(message.id);
        });

        div.appendChild(deleteButton);
    }

    div.dataset.messageId = message.id;

    messagesContainer.appendChild(div);

    lastSequenceDisplayed = Math.max(
        lastSequenceDisplayed,
        sequence
    );

    messagesContainer.scrollTop =
        messagesContainer.scrollHeight;
}



// ==========================================
// SENDING MESSAGES
// ==========================================

// POST /rooms/{id}/messages

document.getElementById("message-form")
    .addEventListener("submit", async (event) => {

        event.preventDefault();

        if (!currentRoom) return;

        const username = getUsername();
        const text = messageInput.value.trim();

        if (!username || !text) return;

        try {
            clearError();

            await apiRequest(
                `/rooms/${currentRoom.id}/messages`,
                {
                    method: "POST",
                    headers: {
                        "Idempotency-Key": crypto.randomUUID()
                    },
                    body: JSON.stringify({
                        username,
                        text
                    })
                }
            );

            // SSE will display the message
            messageInput.value = "";
            messageInput.focus();

        } catch (error) {
            showError("Could not send message: " + error.message);
        }
    });


// ==========================================
// DELETING MESSAGES
// ==========================================

// DELETE /rooms/{id}/messages/{msg_id}

async function deleteMessage(messageId) {

    if (!currentRoom) return;

    if (!confirm("Are you sure you want to delete this message?")) {
        return;
    }

    try {
        clearError();

        await apiRequest(
            `/rooms/${currentRoom.id}/messages/${messageId}`,
            {
                method: "DELETE",
                body: JSON.stringify({
                    username: getUsername()
                })
            }
        );

        // Remove locally; SSE also propagates deletion
        removeMessage(messageId);

    } catch (error) {
        showError("Could not delete message: " + error.message);
    }
}


function removeMessage(messageId) {

    const message = messagesContainer.querySelector(
        `[data-message-id="${CSS.escape(String(messageId))}"]`
    );

    if (message) {
        message.remove();
    }
}


// ==========================================
// SERVER-SENT EVENTS (SSE)
// ==========================================

// GET /rooms/{id}/events


function connectToEvents() {

    if (!currentRoom) return;

    const roomId = currentRoom.id;

    eventSource = new EventSource(
        `/rooms/${roomId}/events?after_event_id=${lastEventId}`
    );

    // --------------------------------------
    // NEW MESSAGE
    // --------------------------------------

    eventSource.addEventListener("message", (event) => {

        if (!currentRoom || currentRoom.id !== roomId) return;

        const data = JSON.parse(event.data);

        lastEventId = Math.max(
            lastEventId,
            Number(data.event_id || event.lastEventId || 0)
        );

        displayMessage(data);
    });


    // --------------------------------------
    // MESSAGE DELETION
    // --------------------------------------

    eventSource.addEventListener("delete", (event) => {

        if (!currentRoom || currentRoom.id !== roomId) return;

        const data = JSON.parse(event.data);

        lastEventId = Math.max(
            lastEventId,
            Number(data.event_id || event.lastEventId || 0)
        );

        removeMessage(data.id);
    });


    // --------------------------------------
    // USER COMES ONLINE
    // --------------------------------------

    eventSource.addEventListener("online", (event) => {
        if (!currentRoom || currentRoom.id !== roomId) return;

        const data = JSON.parse(event.data);

        lastEventId = Math.max(
            lastEventId,
            Number(data.event_id || event.lastEventId || 0)
        );

        addOnlineUser(data.username);
    });


    // --------------------------------------
    // USER GOES OFFLINE
    // --------------------------------------

    eventSource.addEventListener("offline", (event) => {
        if (!currentRoom || currentRoom.id !== roomId) return;

        const data = JSON.parse(event.data);

        lastEventId = Math.max(
            lastEventId,
            Number(data.event_id || event.lastEventId || 0)
        );

        removeOnlineUser(data.username);
    });


    // --------------------------------------
    // CONNECTION STATUS
    // --------------------------------------

    eventSource.onopen = () => {

        document.getElementById("room-status")
            .textContent = "Connected to room";
    };

    eventSource.onerror = () => {

        document.getElementById("room-status")
            .textContent = "Reconnecting...";
    };
}



// ==========================================
// ONLINE PRESENCE
// ==========================================

// POST /rooms/{id}/heartbeat

async function sendHeartbeat() {

    if (!currentRoom) return;

    try {
        await apiRequest(
            `/rooms/${currentRoom.id}/heartbeat`,
            {
                method: "POST",
                body: JSON.stringify({
                    username: getUsername()
                })
            }
        );

    } catch (error) {
        console.error("Heartbeat failed:", error);
    }
}


// GET /rooms/{id}/presence

async function loadPresence() {

    if (!currentRoom) return;

    try {
        const data = await apiRequest(
            `/rooms/${currentRoom.id}/presence`
        );

        updatePresence(data);

    } catch (error) {
        console.error("Could not load presence:", error);
    }
}


function updatePresence(data) {

    // Accept either {"users": [...]} or an array
    const users = Array.isArray(data)
        ? data
        : (data.users || data.online_users || []);

    onlineUsersList.replaceChildren();

    users.forEach(user => {

        // Supports both strings and user objects
        const username = typeof user === "string"
            ? user
            : user.username;

        if (!username) return;

        const li = document.createElement("li");
        li.textContent = username;

        onlineUsersList.appendChild(li);
    });
}


function addOnlineUser(username) {
    if (!username) return;

    // Avoid duplicate entries
    const alreadyExists = Array.from(onlineUsersList.children)
        .some(li => li.dataset.username === username);

    if (alreadyExists) return;

    const li = document.createElement("li");

    li.dataset.username = username;
    li.textContent = username;

    onlineUsersList.appendChild(li);
}


function removeOnlineUser(username) {
    if (!username) return;

    const userElement = Array.from(onlineUsersList.children)
        .find(li => li.dataset.username === username);

    if (userElement) {
        userElement.remove();
    }
}

// ==========================================
// INITIALIZATION
// ==========================================

loadRooms();
