import os
import json
import datetime
from flask import Flask, request, Response
from twilio.rest import Client
from twilio.twiml.voice_response import VoiceResponse, Gather  # keep Gather import (structure preserved)
from key import MY_TWILIO_SID, MY_TWILIO_TOKEN
import threading
from faster_whisper import WhisperModel

# NEW import (still useful if you also want to download the audio recording)
import requests

app = Flask(__name__)

# ==========================================
# Configuration
# ==========================================
TWILIO_SID = MY_TWILIO_SID
TWILIO_TOKEN = MY_TWILIO_TOKEN
TWILIO_PHONE = "+393494373097"
OFFICIAL_NUMBER = "+390645775962"
WHISPER_MODEL_NAME = os.getenv("WHISPER_MODEL", "small")  # tiny/base/small/medium/large-v3
WHISPER_LANGUAGE = os.getenv("WHISPER_LANGUAGE", "it")
_whisper_model = WhisperModel(WHISPER_MODEL_NAME, device="cpu", compute_type="int8")
# NGROK URL - Set this manually or via environment variable
# Example: https://abc123.ngrok.io
NGROK_URL = "https://haggishly-unrecognitory-arlena.ngrok-free.dev"

# Test Data
DOB_DTMF = "18052001"
LICENSE_NUM_DTMF = "**5933306*"
#birthdate:11031998
#drivers license:**5363386*
# Output log
LOG_FILE = "conversation_history.txt"

# Artifacts folders
RECORDINGS_DIR = "recordings"
TRANSCRIPTS_DIR = "transcripts"

# Real-Time Transcription settings (Twilio <Start><Transcription>)
# For debugging, use both_tracks + partialResults=true
RTT_TRACK = os.getenv("RTT_TRACK", "both_tracks")
RTT_LANGUAGE_CODE = os.getenv("RTT_LANGUAGE_CODE", "it-IT")
RTT_ENGINE = os.getenv("RTT_ENGINE", "google")  # depends on your account setup
RTT_PARTIAL_RESULTS = os.getenv("RTT_PARTIAL_RESULTS", "true")  # "true" or "false"

# ==========================================
# Initialize Log File + Folders
# ==========================================
def transcribe_audio_to_text(audio_path: str, out_txt_path: str):
    segments, info = _whisper_model.transcribe(
        audio_path,
        language=WHISPER_LANGUAGE,
        vad_filter=True
    )
    text = " ".join(seg.text.strip() for seg in segments).strip()

    with open(out_txt_path, "w", encoding="utf-8") as f:
        f.write(text + "\n")

    log_message(f"TRANSCRIPTION SAVED: {out_txt_path}")
    return text



def init_log():
    if not os.path.exists(LOG_FILE):
        with open(LOG_FILE, "w", encoding="utf-8") as f:
            f.write("=== CALL LOGS ===\n")

    os.makedirs(RECORDINGS_DIR, exist_ok=True)
    os.makedirs(TRANSCRIPTS_DIR, exist_ok=True)

def log_message(message: str):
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
# Transcript file helpers (Real-Time Transcription)
# ==========================================
def transcript_text_path(call_sid: str, transcription_sid: str) -> str:
    return os.path.join(TRANSCRIPTS_DIR, f"{call_sid}_{transcription_sid}.txt")

def transcript_events_path(call_sid: str, transcription_sid: str) -> str:
    return os.path.join(TRANSCRIPTS_DIR, f"{call_sid}_{transcription_sid}.jsonl")

def append_transcript_line(call_sid: str, transcription_sid: str, line: str):
    path = transcript_text_path(call_sid, transcription_sid)
    with open(path, "a", encoding="utf-8") as f:
        f.write(line.rstrip() + "\n")

def append_event_jsonl(call_sid: str, transcription_sid: str, payload: dict):
    path = transcript_events_path(call_sid, transcription_sid)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")

def safe_get_payload(req) -> dict:
    """
    Twilio webhooks are often form-encoded, but some features may send JSON.
    Support both.
    """
    payload = req.get_json(silent=True)
    if isinstance(payload, dict):
        return payload
    return req.values.to_dict()

# ==========================================
# Routes
# ==========================================
@app.route("/")
def home():
    log_message("HOME PAGE ACCESSED")
    return (
        "Server is running on port 5500\n"
        f"NGROK_URL: {NGROK_URL if NGROK_URL else 'NOT SET - Use: set NGROK_URL=https://your-url.ngrok.io'}\n"
        f"RTT_TRACK: {RTT_TRACK}, RTT_LANGUAGE_CODE: {RTT_LANGUAGE_CODE}, RTT_ENGINE: {RTT_ENGINE}, RTT_PARTIAL_RESULTS: {RTT_PARTIAL_RESULTS}"
    )

@app.route("/start-auto-check")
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

            # Keep recording if you also want the audio saved
            record=True,

            # Recording callbacks (audio download handled in /save_transcript)
            recording_status_callback=f"{NGROK_URL}/save_transcript",
            recording_status_callback_method="POST",
            recording_status_callback_event=["in-progress", "completed", "absent"],

            # Optional call status callbacks
            status_callback=f"{NGROK_URL}/call_status",
            status_callback_method="POST",
            status_callback_event=["initiated", "ringing", "answered", "completed"],
        )

        msg = f"CALL INITIATED - SID: {call.sid} - Using URL: {NGROK_URL}/ivr"
        log_message(msg)
        return f"<h1>Calling {OFFICIAL_NUMBER}...</h1><p>{msg}</p>"
    except Exception as e:
        error_msg = f"ERROR STARTING CALL: {str(e)}"
        log_message(error_msg)
        return f"<h1>{error_msg}</h1>"

@app.route("/ivr", methods=["POST"])
def ivr():
    log_message("IVR ENDPOINT CALLED")

    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Pause length="48"/>
  <Play digits="{DOB_DTMF}#"/>
  <Pause length="8"/>
  <Play digits="{LICENSE_NUM_DTMF}#"/>
  <Pause length="90"/>
  <Hangup/>
</Response>
"""
    return Response(twiml, mimetype="text/xml")
    """
    TwiML:
    1) Starts Twilio Real-Time Transcription (<Start><Transcription>).
    2) Sends DTMF digits.
    3) Waits while the IVR speaks (so it can be transcribed).
    """
    log_message("IVR ENDPOINT CALLED")

    if not NGROK_URL:
        r = VoiceResponse()
        r.hangup()
        return str(r)

    transcription_callback_url = f"{NGROK_URL}/transcription"

    # Build TwiML manually to avoid SDK version issues with newer nouns/attrs
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Start>
    <Transcription
      statusCallbackUrl="{transcription_callback_url}"
      track="{RTT_TRACK}"
      languageCode="{RTT_LANGUAGE_CODE}"
      transcriptionEngine="{RTT_ENGINE}"
      partialResults="{RTT_PARTIAL_RESULTS}"
    />
  </Start>

  <Pause length="48"/>
  <Play digits="{DOB_DTMF}#"/>
  <Pause length="8"/>
  <Play digits="{LICENSE_NUM_DTMF}#"/>

  <!-- Increase if the IVR takes longer to speak -->
  <Pause length="90"/>

  <Hangup/>
</Response>
"""
    return Response(twiml, mimetype="text/xml")

@app.route("/call_status", methods=["POST"])
def call_status():
    data = request.values.to_dict()
    log_message(f"CALL_STATUS: {data}")
    return ("", 204)

@app.route("/transcription", methods=["POST"])
def transcription():
    """
    Receives Twilio Real-Time Transcription events.
    Saves:
    - transcripts/{CallSid}_{TranscriptionSid}.txt  (human readable)
    - transcripts/{CallSid}_{TranscriptionSid}.jsonl (all events for debugging)
    """
    payload = safe_get_payload(request)

    event = payload.get("TranscriptionEvent", "")
    call_sid = payload.get("CallSid", "UNKNOWN_CALL_SID")
    transcription_sid = payload.get("TranscriptionSid", "UNKNOWN_TRANSCRIPTION_SID")
    track = payload.get("Track", payload.get("track", ""))
    seq = payload.get("SequenceId", payload.get("SequenceID", ""))
    ts = payload.get("Timestamp", "")

    log_message(f"TRANSCRIPTION EVENT: {event} call={call_sid} transcription={transcription_sid} seq={seq} track={track}")

    # Always keep a JSONL trail for debugging
    try:
        append_event_jsonl(call_sid, transcription_sid, payload)
    except Exception as e:
        log_message(f"ERROR WRITING JSONL EVENT: {e}")

    if event == "transcription-started":
        append_transcript_line(
            call_sid,
            transcription_sid,
            f"[{ts}] [started] track={payload.get('Track','')} engine={payload.get('TranscriptionEngine','')}"
        )
        return ("", 204)

    if event == "transcription-content":
        # TranscriptionData is a JSON string in many payloads
        raw = payload.get("TranscriptionData", "{}")
        final_flag = str(payload.get("Final", "")).lower() == "true"

        try:
            td = json.loads(raw) if isinstance(raw, str) else (raw or {})
        except Exception:
            td = {}

        text = (td.get("transcript") or td.get("Transcript") or "").strip()

        if text:
            # CHANGE: save partials too (so you don't end up with empty transcript)
            marker = "final" if final_flag else "partial"
            append_transcript_line(call_sid, transcription_sid, f"[{ts}] [{track}] ({marker}) {text}")
            log_message(f"TRANSCRIPT ({marker}): {text}")

        return ("", 204)

    if event == "transcription-stopped":
        append_transcript_line(call_sid, transcription_sid, f"[{ts}] [stopped]")
        log_message("TRANSCRIPTION STOPPED")
        return ("", 204)

    if event == "transcription-error":
        append_transcript_line(call_sid, transcription_sid, f"[{ts}] [error] {json.dumps(payload, ensure_ascii=False)}")
        log_message("TRANSCRIPTION ERROR RECEIVED")
        return ("", 204)

    return ("", 204)

def process_recording(recording_url: str, call_sid: str, recording_sid: str):
    audio_url = recording_url + ".wav"
    audio_path = os.path.join(RECORDINGS_DIR, f"{call_sid}_{recording_sid}.wav")
    out_txt_path = os.path.join(TRANSCRIPTS_DIR, f"{call_sid}_{recording_sid}.txt")

    # Idempotent: if we already did it, skip
    if os.path.exists(out_txt_path):
        log_message(f"SKIP: transcript already exists {out_txt_path}")
        return

    try:
        # Download (skip if already downloaded)
        if not os.path.exists(audio_path):
            log_message(f"DOWNLOADING RECORDING: {audio_url}")
            r = requests.get(audio_url, auth=(TWILIO_SID, TWILIO_TOKEN), timeout=60)
            r.raise_for_status()
            with open(audio_path, "wb") as f:
                f.write(r.content)
            log_message(f"RECORDING SAVED: {audio_path}")

        # Transcribe to continuous text
        transcribe_audio_to_text(audio_path, out_txt_path)

    except Exception as e:
        log_message(f"ERROR PROCESSING RECORDING: {e}")


@app.route("/save_transcript", methods=["POST"])
def save_transcript():
    log_message("SAVE_TRANSCRIPT (recording callback) ENDPOINT CALLED")
    data = request.values.to_dict()
    log_message(f"RECEIVED RECORDING CALLBACK DATA: {data}")

    recording_status = data.get("RecordingStatus", "")
    recording_url = data.get("RecordingUrl", "")
    recording_sid = data.get("RecordingSid", "UNKNOWN_REC_SID")
    call_sid = data.get("CallSid", "UNKNOWN_CALL_SID")

    if recording_status != "completed":
        return ("", 204)

    if not recording_url:
        log_message("ERROR: RecordingUrl missing in callback payload.")
        return ("", 204)

    # Do the heavy work after returning quickly to Twilio
    t = threading.Thread(
        target=process_recording,
        args=(recording_url, call_sid, recording_sid),
        daemon=True
    )
    t.start()

    return ("", 204)

    """
    RecordingStatusCallback:
    Downloads the audio recording and saves it locally.
    (Transcription is handled via /transcription real-time events.)
    """
    log_message("SAVE_TRANSCRIPT (recording callback) ENDPOINT CALLED")

    data = request.values.to_dict()
    log_message(f"RECEIVED RECORDING CALLBACK DATA: {data}")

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

    audio_url = recording_url + ".wav"
    audio_path = os.path.join(RECORDINGS_DIR, f"{call_sid}_{recording_sid}.wav")

    try:
        log_message(f"DOWNLOADING RECORDING: {audio_url}")
        r = requests.get(audio_url, auth=(TWILIO_SID, TWILIO_TOKEN), timeout=60)
        r.raise_for_status()

        with open(audio_path, "wb") as f:
            f.write(r.content)

        log_message(f"RECORDING SAVED: {audio_path}")
    except Exception as e:
        log_message(f"ERROR DOWNLOADING RECORDING: {str(e)}")

    return ("", 204)

# ==========================================
# Main
# ==========================================
if __name__ == "__main__":
    init_log()
    log_message("APP STARTED")
    if NGROK_URL:
        log_message(f"NGROK_URL SET TO: {NGROK_URL}")
    else:
        log_message("WARNING: NGROK_URL not set. Please set it before making calls.")

    app.run(host="0.0.0.0", port=5500, debug=True)