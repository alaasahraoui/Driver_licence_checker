import os
import json
import datetime
import logging
import sys
import tempfile
import urllib.parse
import uuid

from flask import Flask, request, Response, jsonify
from twilio.rest import Client
from twilio.twiml.voice_response import VoiceResponse
from openai import OpenAI
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from dotenv import load_dotenv
import requests

# Google Cloud Imports
try:
    from google.cloud import storage
    from google.cloud import tasks_v2
    from google.protobuf import timestamp_pb2
except ImportError:
    # Allow local development without these libraries installed, 
    # but they are required for prod.
    storage = None
    tasks_v2 = None

# ==========================================
# Configuration & Setup
# ==========================================
load_dotenv()

# Logging Setup
# Cloud Run captures stdout/stderr.
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s', stream=sys.stdout)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Environment Variables
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
TWILIO_SID = os.getenv("TWILIO_SID")
TWILIO_TOKEN = os.getenv("TWILIO_TOKEN")
TWILIO_PHONE = os.getenv("TWILIO_PHONE", "+393494373097")
OFFICIAL_NUMBER = os.getenv("OFFICIAL_NUMBER", "+390645775962")
BASE_URL = os.getenv("BASE_URL") # Must be set to the Cloud Run Service URL (e.g., https://my-service-xyz.run.app)
GCS_BUCKET_NAME = os.getenv("GCS_BUCKET_NAME") 
TRANSCRIPTS_API_KEY = os.getenv("TRANSCRIPTS_API_KEY", "mock-secret-key")
START_API_KEY = os.getenv("START_API_KEY")

# Cloud Tasks Config
PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT") # Automatically set in Cloud Run
CLOUD_TASKS_QUEUE = os.getenv("CLOUD_TASKS_QUEUE", "transcribe-queue")
CLOUD_TASKS_LOCATION = os.getenv("CLOUD_TASKS_LOCATION", "europe-west1")

# Defaults
API_MODEL_NAME = "whisper-1" 
DEFAULT_DOB_DTMF = "20111996"
DEFAULT_LICENSE_NUM_DTMF = "**5529341*"

# Initialize Clients
openai_client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

# ==========================================
# Active Jobs Cache (In-Memory)
# ==========================================
# Note: In production with multiple instances, use Redis/Firestore.
active_jobs = {} 

# ==========================================
# Google Cloud Helpers
# ==========================================

def get_storage_client():
    if storage is None:
        logger.warning("google-cloud-storage not installed.")
        return None
    try:
        return storage.Client()
    except Exception as e:
        logger.error(f"Failed to init Storage Client: {e}")
        return None

def get_tasks_client():
    if tasks_v2 is None:
        logger.warning("google-cloud-tasks not installed.")
        return None
    try:
        return tasks_v2.CloudTasksClient()
    except Exception as e:
        logger.error(f"Failed to init Tasks Client: {e}")
        return None

def enqueue_transcription_task(payload: dict):
    """
    Enqueues a task to the Cloud Tasks queue to process the recording.
    """
    client = get_tasks_client()
    if not client or not PROJECT_ID:
        logger.warning("Cloud Tasks not configured or client missing. Skipping enqueue.")
        return False

    parent = client.queue_path(PROJECT_ID, CLOUD_TASKS_LOCATION, CLOUD_TASKS_QUEUE)
    
    # Construct the POST request for the worker
    url = f"{BASE_URL}/tasks/process_recording"
    
    task = {
        "http_request": {
            "http_method": tasks_v2.HttpMethod.POST,
            "url": url,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(payload).encode(),
        }
    }

    service_account_email = os.getenv("SERVICE_ACCOUNT_EMAIL")
    if service_account_email:
        task["http_request"]["oidc_token"] = {"service_account_email": service_account_email}
    else:
        logger.warning("SERVICE_ACCOUNT_EMAIL not set. Task might lack authentication.")

    try:
        response = client.create_task(request={"parent": parent, "task": task})
        logger.info(f"Task created: {response.name}")
        return True
    except Exception as e:
        logger.error(f"Failed to create task: {e}")
        return False

# ==========================================
# Worker Logic (Transcription)
# ==========================================

@retry(
    retry=retry_if_exception_type((Exception)), 
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10)
)
def transcribe_audio_openai(audio_path: str):
    logger.info(f"Calling OpenAI Whisper for {audio_path}")
    if not openai_client:
        raise Exception("OpenAI Client not initialized")
    
    with open(audio_path, "rb") as audio_file:
        transcript = openai_client.audio.transcriptions.create(
            model=API_MODEL_NAME, 
            file=audio_file,
            response_format="json"
        )
    return transcript.text

def process_recording_logic(payload):
    recording_url = payload.get("recording_url")
    job_id_key = payload.get("job_id")
    call_sid = payload.get("call_sid")
    recording_sid = payload.get("recording_sid")

    logger.info(f"Processing job: {job_id_key}, URL: {recording_url}")

    storage_client = get_storage_client()
    bucket = None
    if storage_client and GCS_BUCKET_NAME:
        bucket = storage_client.bucket(GCS_BUCKET_NAME)
        # Check if already exists (Idempotency)
        blob = bucket.blob(f"transcripts/{job_id_key}.txt")
        if blob.exists():
            logger.info(f"Transcript for {job_id_key} already exists. Skipping.")
            return

    # Download
    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
    audio_path = temp_file.name
    temp_file.close()

    try:
        # Download logic
        download_url = recording_url if recording_url.endswith((".wav", ".mp3")) else f"{recording_url}.wav"
        
        logger.info(f"Downloading from {download_url}")
        with requests.get(download_url, auth=(TWILIO_SID, TWILIO_TOKEN), stream=True, timeout=30) as r:
            r.raise_for_status()
            with open(audio_path, "wb") as f:
                for chunk in r.iter_content(chunk_size=8192):
                    f.write(chunk)
        
        logger.info(f"Downloaded to {audio_path}, size: {os.path.getsize(audio_path)} bytes")

        # Transcribe
        text = transcribe_audio_openai(audio_path)
        logger.info(f"Transcription result: {text[:50]}...")

        # Upload
        if bucket:
            # Upload Text
            blob_text = bucket.blob(f"transcripts/{job_id_key}.txt")
            blob_text.upload_from_string(text, content_type="text/plain; charset=utf-8")
            
            # Upload Metadata
            metadata = {
                "job_id": job_id_key,
                "call_sid": call_sid,
                "recording_sid": recording_sid,
                "timestamp": datetime.datetime.now().isoformat(),
                "model": API_MODEL_NAME,
                "status": "completed"
            }
            blob_meta = bucket.blob(f"transcripts/{job_id_key}.json")
            blob_meta.upload_from_string(json.dumps(metadata), content_type="application/json")
            
            logger.info(f"Uploaded to GCS: transcripts/{job_id_key}.txt")
        else:
            logger.warning("GCS not configured, transcription not saved to cloud.")

    finally:
        if os.path.exists(audio_path):
            os.remove(audio_path)
            logger.info("Cleaned up temp audio file.")

# ==========================================
# Routes
# ==========================================

@app.route("/health")
def health():
    gcs_ok = bool(get_storage_client() and GCS_BUCKET_NAME)
    tasks_ok = bool(get_tasks_client() and CLOUD_TASKS_QUEUE)
    return jsonify({
        "status": "ok",
        "gcs_configured": gcs_ok,
        "cloud_tasks_configured": tasks_ok,
        "base_url": BASE_URL
    }), 200

@app.route("/")
def home():
    return "Cloud Run Service Active", 200

# --- Cloud Tasks Worker Endpoint ---
@app.route("/tasks/process_recording", methods=["POST"])
def worker_process_recording():
    """
    Worker endpoint triggered by Cloud Tasks.
    """
    payload = request.get_json()
    if not payload:
        return "Invalid Payload", 400
    
    try:
        process_recording_logic(payload)
        return "OK", 200
    except Exception as e:
        logger.exception("Worker failed")
        return str(e), 500

# --- User/API Endpoints ---

@app.route("/start/<plate>/<dob>", methods=["GET"])
def start_custom_check(plate, dob):
    if not START_API_KEY:
        return jsonify({"error": "Configuration error"}), 500
    
    if request.headers.get("X-API-Key") != START_API_KEY:
        return jsonify({"error": "unauthorized"}), 401

    if not dob.isdigit() or len(dob) != 8:
        return jsonify({"error": "Invalid DOB"}), 400
    
    # Logic verified: Digits kept as is, Letters replaced by *
    # Example: CT5933306P -> **5933306*
    license_dtmf = "".join(c if c.isdigit() else "*" for c in plate.upper())
    
    job_id = str(uuid.uuid4())

    # Cache job data (For IVR)
    active_jobs[job_id] = {
        "dob_dtmf": dob,
        "license_dtmf": license_dtmf,
        "created_at": datetime.datetime.now().isoformat()
    }

    # Initiate Call
    client = Client(TWILIO_SID, TWILIO_TOKEN)
    params = urllib.parse.urlencode({"job_id": job_id, "dob": dob, "license": license_dtmf})
    ivr_url = f"{BASE_URL}/ivr?{params}"
    rec_callback = f"{BASE_URL}/save_transcript?job_id={job_id}"
    
    try:
        call = client.calls.create(
            to=OFFICIAL_NUMBER,
            from_=TWILIO_PHONE,
            url=ivr_url,
            method="POST",
            record=True,
            recording_status_callback=rec_callback,
            recording_status_callback_method="POST",
            recording_status_callback_event=["completed"]
        )
        return jsonify({"job_id": job_id, "call_sid": call.sid}), 200
    except Exception as e:
        logger.error(f"Twilio Error: {e}")
        return jsonify({"error": str(e)}), 500

@app.route("/ivr", methods=["POST"])
def ivr():
    job_id = request.args.get("job_id")
    dob = request.args.get("dob")
    lic = request.args.get("license")

    if not dob or not lic:
        job = active_jobs.get(job_id)
        if job:
            dob = job.get("dob_dtmf")
            lic = job.get("license_dtmf")

    resp = VoiceResponse()
    if not dob or not lic:
        resp.say("System Error. Missing Data.")
        resp.hangup()
    else:
        # Adjusted timing for Italian Portale Automobilista
        resp.pause(length=55) 
        resp.play(digits=f"{dob}#")
        resp.pause(length=8)
        resp.play(digits=f"{lic}#")
        # Wait for the system to read the balance
        resp.pause(length=20)
        resp.hangup()
    
    return Response(str(resp), mimetype="text/xml")

@app.route("/save_transcript", methods=["POST"])
def save_transcript():
    """
    Twilio Recording Status Callback.
    Fast return. Enqueues task.
    """
    data = request.values.to_dict()
    recording_url = data.get("RecordingUrl")
    recording_status = data.get("RecordingStatus")
    
    if recording_status != "completed" or not recording_url:
        return "", 200

    job_id = request.args.get("job_id")
    call_sid = data.get("CallSid")
    recording_sid = data.get("RecordingSid")
    
    # Use job_id if present, else fallback to something unique
    final_job_id = job_id if job_id else f"{call_sid}_{recording_sid}"

    payload = {
        "job_id": final_job_id,
        "recording_url": recording_url,
        "call_sid": call_sid,
        "recording_sid": recording_sid
    }

    # Enqueue to Cloud Tasks
    success = enqueue_transcription_task(payload)
    if success:
        logger.info(f"Enqueued transcription for {final_job_id}")
    else:
        logger.error(f"Failed to enqueue transcription for {final_job_id}")

    return "", 200

@app.route("/transcripts/<job_id>", methods=["GET"])
def get_transcript(job_id):
    if request.headers.get("X-API-Key") != TRANSCRIPTS_API_KEY:
        return jsonify({"error": "unauthorized"}), 401
    
    storage_client = get_storage_client()
    if not storage_client or not GCS_BUCKET_NAME:
        return jsonify({"error": "Storage not configured"}), 503

    bucket = storage_client.bucket(GCS_BUCKET_NAME)
    blob = bucket.blob(f"transcripts/{job_id}.txt")
    
    if not blob.exists():
        return jsonify({"error": "Not found"}), 404
    
    content = blob.download_as_text()
    return jsonify({"id": job_id, "text": content})

if __name__ == "__main__":
    # Local dev wrapper
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=True)