import os
import datetime
from flask import Flask, request
from twilio.rest import Client
from twilio.twiml.voice_response import VoiceResponse, Gather  # keep Gather import (structure preserved)
from key import MY_TWILIO_SID, MY_TWILIO_TOKEN

# NEW imports (needed to download + transcribe)
import requests

app = Flask(__name__)

# Configuration
TWILIO_SID = MY_TWILIO_SID
TWILIO_TOKEN = MY_TWILIO_TOKEN
TWILIO_PHONE = "+32470195128"
OFFICIAL_NUMBER = "+32470195128"

# NGROK URL - Set this manually or via environment variable
# Example: https://abc123.ngrok.io
NGROK_URL = os.getenv('NGROK_URL', '').rstrip('/')

# Test Data
DOB_DTMF = "15041985"
LICENSE_NUM_DTMF = "1234567"

# Output file
LOG_FILE = "conversation_history.txt"

# NEW: where we store audio + transcript
RECORDINGS_DIR = "recordings"
TRANSCRIPTS_DIR = "transcripts"

# ==========================================
# Initialize Log File
# ==========================================
def init_log():
    if not os.path.exists(LOG_FILE):
        with open(LOG_FILE, "w", encoding="utf-8") as f:
            f.write("=== CALL LOGS ===\n")

    # create folders for artifacts
    os.makedirs(RECORDINGS_DIR, exist_ok=True)
    os.makedirs(TRANSCRIPTS_DIR, exist_ok=True)

def log_message(message):
    """Save message to text file"""
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_entry = f"[{timestamp}] {message}\n"

    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(log_entry)
        print(log_entry.strip())
    except Exception as e:
        print(f"ERROR LOGGING: {e}")

# ==========================================
# NEW: Transcription helper (local)
# ==========================================
def transcribe_audio_local(audio_path: str) -> str:
    """
    Prototype transcription using faster-whisper (recommended).
    Requirements:
      pip install faster-whisper
      ffmpeg installed and available in PATH
    """
    try:
        from faster_whisper import WhisperModel
    except Exception:
        return "[transcription not available - install faster-whisper and ffmpeg]"

    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(audio_path, vad_filter=False)

    parts = []
    for seg in segments:
        t = (seg.text or "").strip()
        if t:
            parts.append(t)

    return " ".join(parts).strip() if parts else "[empty transcript]"

def save_transcript_file(call_sid: str, recording_sid: str, text: str) -> str:
    filename = f"{call_sid}_{recording_sid}.txt"
    path = os.path.join(TRANSCRIPTS_DIR, filename)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path

# ==========================================
# Routes
# ==========================================

@app.route('/')
def home():
    log_message("HOME PAGE ACCESSED")
    return (
        "Server is running on port 5500\n"
        f"NGROK_URL: {NGROK_URL if NGROK_URL else 'NOT SET - Use: set NGROK_URL=https://your-url.ngrok.io'}"
    )

@app.route('/start-auto-check')
def start_auto_check():
    try:
        if not NGROK_URL:
            msg = "ERROR: NGROK_URL not set. Set environment variable: set NGROK_URL=https://your-url.ngrok.io"
            log_message(msg)
            return f"<h1>{msg}</h1>"

        if TWILIO_PHONE == OFFICIAL_NUMBER:
            log_message("WARNING: TWILIO_PHONE and OFFICIAL_NUMBER are identical. They should be different in a real run.")

        client = Client(TWILIO_SID, TWILIO_TOKEN)

        call = client.calls.create(
            to=OFFICIAL_NUMBER,
            from_=TWILIO_PHONE,
            url=f"{NGROK_URL}/ivr",
            method="POST",
            record=True,

            # NEW: ask Twilio to notify us when the recording is ready
            recording_status_callback=f"{NGROK_URL}/save_transcript",
            recording_status_callback_method="POST",
            recording_status_callback_event=["in-progress", "completed", "absent"],

            # Optional but useful for logs/debugging
            status_callback=f"{NGROK_URL}/call_status",
            status_callback_method="POST",
            status_callback_event=["initiated", "ringing", "answered", "completed"]
        )

        msg = f"CALL INITIATED - SID: {call.sid} - Using URL: {NGROK_URL}/ivr"
        log_message(msg)
        return f"<h1>Calling {OFFICIAL_NUMBER}...</h1><p>{msg}</p>"
    except Exception as e:
        error_msg = f"ERROR STARTING CALL: {str(e)}"
        log_message(error_msg)
        return f"<h1>{error_msg}</h1>"

@app.route('/ivr', methods=['POST'])
def ivr():
    log_message("IVR ENDPOINT CALLED")
    response = VoiceResponse()

    # Play DTMF tones
    response.pause(length=2)

    # FIX: Twilio Python uses response.play(digits="...") for DTMF
    response.play(digits=DOB_DTMF)

    response.pause(length=1)
    response.play(digits=LICENSE_NUM_DTMF + '#')

    # IMPORTANT: do not speak over the IVR.
    # Let the IVR talk while the call is being recorded.
    # Increase this if the IVR takes longer to speak the points.
    response.pause(length=60)

    response.hangup()
    return str(response)

@app.route('/call_status', methods=['POST'])
def call_status():
    data = request.values.to_dict()
    log_message(f"CALL_STATUS: {data}")
    return ("", 204)

@app.route('/save_transcript', methods=['POST'])
def save_transcript():
    """
    We keep the same route name, but it now receives Twilio's recording callbacks.
    When RecordingStatus == 'completed', we download the audio, transcribe it,
    and save transcript as a .txt next to the logs.
    """
    log_message("SAVE_TRANSCRIPT ENDPOINT CALLED")

    data = request.values.to_dict()
    log_message(f"RECEIVED DATA: {data}")

    recording_status = data.get("RecordingStatus", "")
    recording_url = data.get("RecordingUrl", "")
    recording_sid = data.get("RecordingSid", "UNKNOWN_REC_SID")
    call_sid = data.get("CallSid", "UNKNOWN_CALL_SID")

    if recording_status != "completed":
        log_message(f"RECORDING_STATUS: {recording_status} (waiting for completed)")
        return ("", 204)

    if not recording_url:
        log_message("ERROR: RecordingUrl missing in callback payload.")
        return ("", 204)

    # Twilio lets you fetch the audio by adding an extension (.wav is easiest for STT)
    audio_url = recording_url + ".wav"
    audio_path = os.path.join(RECORDINGS_DIR, f"{call_sid}_{recording_sid}.wav")

    try:
        log_message(f"DOWNLOADING RECORDING: {audio_url}")
        r = requests.get(audio_url, auth=(TWILIO_SID, TWILIO_TOKEN), timeout=60)
        r.raise_for_status()

        with open(audio_path, "wb") as f:
            f.write(r.content)

        log_message(f"RECORDING SAVED: {audio_path}")

        # Transcribe locally
        log_message("TRANSCRIBING RECORDING (local STT)...")
        transcript_text = transcribe_audio_local(audio_path)

        transcript_file_path = save_transcript_file(call_sid, recording_sid, transcript_text)
        log_message(f"TRANSCRIPT SAVED: {transcript_file_path}")
        log_message(f"TRANSCRIPT TEXT: {transcript_text}")

    except Exception as e:
        log_message(f"ERROR PROCESSING RECORDING: {str(e)}")

    return ("", 204)

# ==========================================
# Main
# ==========================================
if __name__ == '__main__':
    init_log()
    log_message("APP STARTED")
    if NGROK_URL:
        log_message(f"NGROK_URL SET TO: {NGROK_URL}")
    else:
        log_message("WARNING: NGROK_URL not set. Please set it before making calls.")
    app.run(host='0.0.0.0', port=5500, debug=True)
