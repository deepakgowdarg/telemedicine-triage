// Speech output (reading text aloud), using the browser's built-in voices
function speakText(text, rate, pitch, volume, lang) {
    if (!("speechSynthesis" in window)) {
                   document.getElementById("voiceNote").textContent =
                "No Kannada voice is installed on this computer. The text is shown on screen; the voice will read it in English.";
        return;
    }

    window.speechSynthesis.cancel();

    // Give Chrome a moment after cancel, otherwise some versions skip the new speech
    setTimeout(function () {
        const voices = window.speechSynthesis.getVoices();
        const matching = voices.find(v => v.lang === lang);
        const english = voices.find(v => v.lang.startsWith("en"));

        if (!matching && lang !== "en-IN") {
            alert("No Kannada voice is installed on this computer. The text is shown on screen; the voice will read it in English instead.");
        }

        const speech = new SpeechSynthesisUtterance(text);
        speech.rate = rate;
        speech.pitch = pitch;
        speech.volume = volume;
        speech.lang = lang;
        if (matching) {
            speech.voice = matching;
        } else if (english) {
            speech.voice = english;
            speech.lang = english.lang;
        }

        speech.onerror = function (event) {
            console.log("Speech error:", event.error);
        };

        window.speechSynthesis.speak(speech);
    }, 150);
}

function readEmergencyInstructions() {
    const rate = parseFloat(document.getElementById("voiceRate").value);
    const pitch = parseFloat(document.getElementById("voicePitch").value);
    const volume = parseFloat(document.getElementById("voiceVolume").value);
    const lang = document.getElementById("voiceLang").value;

    // Pick the Kannada or English text based on the language dropdown
    const sourceId = lang === "kn-IN" ? "emergencyTextKn" : "emergencyText";
    const text = document.getElementById(sourceId).textContent.replace(/\s+/g, " ").trim();

    speakText(text, rate, pitch, volume, lang);
}

function stopSpeaking() {
    if ("speechSynthesis" in window) {
        window.speechSynthesis.cancel();
    }
}

// Speech input (patient speaks, text appears in a box)
// Chrome sends the audio to Google's speech service, so internet is needed.
function startListening(targetId, langSelectId) {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    const status = document.getElementById("speechStatus");

    if (!SpeechRec) {
        alert("Speech input works in Google Chrome. Please open this page in Chrome.");
        return;
    }

    const recognition = new SpeechRec();
    recognition.lang = document.getElementById(langSelectId).value;
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    status.textContent = "Listening... please speak now.";

    recognition.onresult = function (event) {
        const spoken = event.results[0][0].transcript;
        const box = document.getElementById(targetId);
        box.value = box.value ? box.value + " " + spoken : spoken;
        status.textContent = "Captured: " + spoken;
    };

    recognition.onerror = function (event) {
        status.textContent = "Could not hear clearly (" + event.error + "). Please try again, or type.";
    };

    recognition.onend = function () {
        if (status.textContent === "Listening... please speak now.") {
            status.textContent = "Stopped. Speak again or type your notes.";
        }
    };

    recognition.start();
    // Reads the registration form's questions aloud, in the chosen language
function readRegisterForm() {
    const lang = document.getElementById("regLang").value;
    const useKannada = lang === "kn-IN";

    const prompts = Array.from(document.querySelectorAll("[data-prompt]")).map(function (el) {
        return useKannada && el.dataset.promptKn ? el.dataset.promptKn : el.dataset.prompt;
    });

    speakText(prompts.join(" "), 1, 1, 1, lang);
}
}