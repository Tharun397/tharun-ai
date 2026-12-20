
async function sendMessage() {
    const input = document.getElementById("user-input");
    const message = input.value.trim();

    if (!message) {
        alert("Please enter your travel question!");
        return;
    }

    const chatBox = document.getElementById("chat-box");

    const userMessage = document.createElement("p");
    userMessage.textContent = "You: " + message;
    chatBox.appendChild(userMessage);

    input.value = "";

    try {
        const response = await fetch("/chat", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({ message: message })
        });

        const data = await response.json();

        const aiMessage = document.createElement("p");
        aiMessage.textContent = "AI: " + (data.reply || "No response received.");
        chatBox.appendChild(aiMessage);

    } catch (error) {
        const errorMessage = document.createElement("p");
        errorMessage.textContent = "Error connecting to server.";
        chatBox.appendChild(errorMessage);
    }
}
