const chatMessages = document.getElementById("chat-messages");
const queryInput = document.getElementById("query-input");
const sendBtn = document.getElementById("send-btn");

function appendMessage(role, text) {
    const message = document.createElement("div");
    message.className = `message ${role}`;

    const meta = document.createElement("div");
    meta.className = "message-meta";
    meta.textContent = role === "user" ? "Tu" : "Assistente";

    const bubble = document.createElement("div");
    bubble.className = "message-bubble";
    bubble.textContent = text;

    message.appendChild(meta);
    message.appendChild(bubble);
    chatMessages.appendChild(message);
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

async function sendQuery() {
    const text = queryInput.value.trim();

    if (!text) {
        return;
    }

    appendMessage("user", text);

    queryInput.value = "";
    sendBtn.disabled = true;
    sendBtn.textContent = "Invio...";

    try {
        const response = await fetch("/api/query/", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                text: text,
                session_id: "demo-session"
            })
        });

        if (!response.ok) {
            throw new Error(`Errore HTTP ${response.status}`);
        }

        const data = await response.json();

        const assistantText = [
            data.answer,
            "",
            `Fonti: ${data.sources.join(", ")}`,
            `Riferimenti: ${data.references || "N/D"}`
        ].join("\n");

        appendMessage("assistant", assistantText);
    } catch (error) {
        appendMessage("assistant", `Errore nella richiesta: ${error.message}`);
    } finally {
        sendBtn.disabled = false;
        sendBtn.textContent = "Invia";
        queryInput.focus();
    }
}

sendBtn.addEventListener("click", sendQuery);

queryInput.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        sendQuery();
    }
});
