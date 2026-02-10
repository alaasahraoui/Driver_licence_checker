# Cloud Run Deployment Guide

This guide details how to deploy the License Checker backend to Google Cloud Run with Cloud Tasks for reliable background processing.

## Prerequisites

- Google Cloud Project with Billing enabled.
- `gcloud` CLI installed and authenticated.

## 1. Enable APIs

```bash
gcloud services enable run.googleapis.com \
    cloudtasks.googleapis.com \
    artifactregistry.googleapis.com \
    storage.googleapis.com \
    compute.googleapis.com
```

## 2. Setup Resources

### Create Cloud Storage Bucket
(Skip if you already have one)
```bash
export GCS_BUCKET_NAME=your-gcs-bucket-name-unique
gcloud storage buckets create gs://$GCS_BUCKET_NAME --location=europe-west1
```

### Create Cloud Tasks Queue
```bash
gcloud tasks queues create transcribe-queue \
    --location=europe-west1
```

## 3. Build & Deploy

### Submit Build
```bash
gcloud builds submit --tag gcr.io/$(gcloud config get-value project)/license-checker
```

### Deploy to Cloud Run
Replace the placeholder values with your actual keys.

```bash
gcloud run deploy license-checker \
  --image gcr.io/$(gcloud config get-value project)/license-checker \
  --region europe-west1 \
  --allow-unauthenticated \
  --set-env-vars="GCS_BUCKET_NAME=$GCS_BUCKET_NAME" \
  --set-env-vars="CLOUD_TASKS_QUEUE=transcribe-queue" \
  --set-env-vars="CLOUD_TASKS_LOCATION=europe-west1" \
  --set-env-vars="OPENAI_API_KEY=sk-..." \
  --set-env-vars="TWILIO_SID=AC..." \
  --set-env-vars="TWILIO_TOKEN=..." \
  --set-env-vars="TWILIO_PHONE=+1234567890" \
  --set-env-vars="OFFICIAL_NUMBER=+390645775962" \
  --set-env-vars="START_API_KEY=your-start-secret" \
  --set-env-vars="TRANSCRIPTS_API_KEY=your-transcript-secret"
```

### **CRITICAL: Post-Deploy Configuration**

After deployment, Cloud Run gives you a URL (e.g., `https://license-checker-xyz.a.run.app`).

1. **Update `BASE_URL` Env Var**:
   You must update the service with its own URL so it knows where to tell Twilio and Cloud Tasks to call back.
   ```bash
   export SERVICE_URL=$(gcloud run services describe license-checker --region europe-west1 --format 'value(status.url)')
   
   gcloud run services update license-checker \
     --region europe-west1 \
     --set-env-vars="BASE_URL=$SERVICE_URL"
   ```

2. **Configure Twilio**:
   - Go to Twilio Console > Phone Numbers > Active Numbers.
   - Set Voice Webhook to: `$SERVICE_URL/start_call` (or handle via API logic).
   - Actually, your app initiates calls via API, so just ensure `BASE_URL` is set correctly above. The `initiate_call_logic` uses `BASE_URL` to tell Twilio where to send callbacks (`/save_transcript`).

## 4. Verification Checklist

1. **Health Check**:
   Visit `$SERVICE_URL/health`.
   Expect: `{"status": "ok", "gcs_configured": true, ...}`

2. **Trigger Flow**:
   Call the start endpoint:
   ```bash
   curl -H "X-API-Key: your-start-secret" \
     "$SERVICE_URL/start/5529341/20111996"
   ```

3. **Verify Task Enqueue**:
   Check Cloud Tasks logs or the queue in Console. You should see a task created when Twilio sends the recording callback.

4. **Verify GCS**:
   Check your bucket for `transcripts/{job_id}.txt`.

## Cloud Tasks Payload Schema

The worker expects this JSON at `POST /tasks/process_recording`:

```json
{
  "job_id": "uuid-or-unique-key",
  "recording_url": "https://api.twilio.com/...",
  "call_sid": "CA...",
  "recording_sid": "RE..."
}
```
