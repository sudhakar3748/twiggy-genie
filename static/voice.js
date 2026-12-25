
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
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;

    let listening = false;
    let stopping = false;
    let failed = false;
    let baseDraft = "";

    function mergeSpeech(a, b) {
        a = a.trim();
        b = b.trim();

        if (!a) return b;
        if (!b) return a;

        const x = a.toLowerCase();
        const y = b.toLowerCase();

        if (y === x || y.startsWith(x + " ")) return b;
        if (x.startsWith(y + " ")) return a;

        return a + " " + b;
    }

    recognition.onstart = () => {
        mic.classList.add("listening");
        voiceNotice("Listening... Click mic again to stop.");
    };

    recognition.onresult = (event) => {
        let finalText = "";
        let interimText = "";

        for (let i = 0; i < event.results.length; i++) {
            const result = event.results[i];
            const text = result[0].transcript;

            if (result.isFinal) {
                finalText = mergeSpeech(finalText, text);
            } else {
                interimText = text;
            }
        }

        const transcript = mergeSpeech(finalText, interimText);

        voiceInput.value = (
            baseDraft + " " + transcript
        ).trim().slice(0, 1200);
    };

    recognition.onerror = (event) => {
        failed = true;
        voiceNotice("Microphone error: " + event.error);
    };

    recognition.onend = () => {
        listening = false;
        stopping = false;
        mic.classList.remove("listening");

        if (!failed) {
            voiceNotice("Review your request and press Send.");
        }
        voiceInput.focus();
    };

    mic.onclick = () => {
        if (listening) {
            if (!stopping) {
                stopping = true;
                recognition.stop();
                voiceNotice("Finishing transcription...");
            }
            return;
        }

        if (document.getElementById("send").disabled) return;

        baseDraft = voiceInput.value.trim();
        failed = false;
        listening = true;

        try {
            recognition.start();
        } catch {
            listening = false;
            voiceNotice("Please try again.");
        }
    };

    document.getElementById("chatForm").addEventListener(
        "submit", (event) => {
            if (listening) {
                event.preventDefault();
                event.stopImmediatePropagation();
                voiceNotice("Click mic to stop recording first.");
            }
        }, true
    );

} else {
    mic.disabled = true;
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
