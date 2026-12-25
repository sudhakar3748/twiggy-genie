
const mic = document.getElementById("voiceMic");
const speak = document.getElementById("voiceSpeak");
const voiceStatus = document.getElementById("voiceStatus");
const voiceInput = document.getElementById("message");

function voiceNotice(text) {
    voiceStatus.hidden = false;
    voiceStatus.textContent = text;
}

const Recognition =
    window.SpeechRecognition || window.webkitSpeechRecognition;

if (Recognition) {
    const recognition = new Recognition();
    recognition.lang = "en-IN";
    recognition.continuous = false;
    recognition.interimResults = false;

    let listening = false;
    let baseDraft = "";

    recognition.onstart = () => {
        listening = true;
        baseDraft = voiceInput.value;
        mic.classList.add("listening");
        voiceNotice("Listening... Speak your food request.");
    };

    recognition.onresult = (event) => {
        const latest = event.results[event.results.length - 1];
        const transcript = latest[0].transcript.trim();

        voiceInput.value = transcript.slice(0, 1200);

        voiceNotice(
            latest.isFinal
                ? "Review your request and press Send."
                : "Listening..."
        );
    };

    recognition.onerror = (event) => {
        voiceNotice("Voice input unavailable: " + event.error);
    };

    recognition.onend = () => {
        listening = false;
        mic.classList.remove("listening");
    };

    mic.onclick = () => {
        if (listening) {
            recognition.stop();
            return;
        }

        if (document.getElementById("send").disabled) {
            voiceNotice("Please wait for Genie to finish.");
            return;
        }

        try {
            recognition.start();
        } catch {
            voiceNotice("Please try the microphone again.");
        }
    };
} else {
    mic.disabled = true;
    mic.title = "Speech recognition is not supported in this browser.";
}

if ("speechSynthesis" in window) {
    speak.onclick = () => {
        if (window.speechSynthesis.speaking) {
            window.speechSynthesis.cancel();
            return;
        }

        if (document.getElementById("send").disabled) {
            voiceNotice("Please wait for Genie to finish.");
            return;
        }

        const replies = document.querySelectorAll(".message.bot .bubble");
        const reply = replies[replies.length - 1];

        if (!reply || !reply.textContent.trim()) {
            voiceNotice("No Genie response to read yet.");
            return;
        }

        const speech = new SpeechSynthesisUtterance(reply.textContent);
        speech.lang = "en-IN";
        speech.rate = 0.95;
        window.speechSynthesis.speak(speech);
    };
} else {
    speak.disabled = true;
}
