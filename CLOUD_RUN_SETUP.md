# Google Cloud Run Deployment Guide

Your project is ready to be deployed! The code is complete, but you need to set up the Google Cloud infrastructure.

## 1. Prerequisites

1.  **Create a Project**: Go to Google Cloud Console and create a project.
2.  **Enable APIs**: In "APIs & Services", enable:
    *   **Cloud Run API**
    *   **Cloud Build API**
    *   **Cloud Storage API**
    *   **Cloud Tasks API**

## 2. Infrastructure Setup (One-Time)

### A. Create a Storage Bucket
1.  Go to **Cloud Storage** > **Buckets** > **Create**.
2.  Name it uniquely (e.g., `my-transcripts-123`).
3.  Region: `europe-west1` (or your preferred region).
4.  **Important**: Note this name. You will set it as `GCS_BUCKET_NAME`.

### B. Create a Cloud Tasks Queue
1.  Open Cloud Shell (terminal icon in top-right).
2.  Run:
    ```bash
    gcloud tasks queues create transcribe-queue --location=europe-west1
    ```

### C. Grant Permissions
The "Compute Engine default service account" acts on behalf of your app.
1.  Go to **IAM & Admin**.
2.  Find the service account (usually `<project-num>-compute@...`).
3.  Add Roles:
    *   **Storage Object Admin**
    *   **Cloud Tasks Enqueuer**
    *   **Cloud Run Invoker**

## 3. Deploying

1.  **Upload & Unzip**:
    *   Upload `deploy_package.zip` to Cloud Shell.
    *   `unzip deploy_package.zip`
    *   `cd deploy_package`

2.  **Deploy Command**:
    *   Your secrets (API Keys) are in the included `.env` file, so they will be loaded automatically.
    *   You only need to set the **Bucket Name** during deployment.
    ```bash
    gcloud run deploy license-checker \
      --source . \
      --region europe-west1 \
      --allow-unauthenticated \
      --set-env-vars "GCS_BUCKET_NAME=[YOUR_BUCKET_NAME]"
    ```
    *(Replace `[YOUR_BUCKET_NAME]` with your actual bucket name)*.

## 4. Final Configuration

After deployment, you will get a **Service URL** (e.g., `https://license-checker-xyz.run.app`).

1.  **Update BASE_URL**:
    The app needs to know its own URL to create tasks.
    Run this to set it:
    ```bash
    gcloud run services update license-checker \
      --region europe-west1 \
      --update-env-vars "BASE_URL=[YOUR_SERVICE_URL]"
    ```

## 5. Usage

**Start a Call:**
`GET [YOUR_SERVICE_URL]/start/<LICENSE_PLATE>/<DOB_DDMMYYYY>`

**Headers:**
`X-API-Key: test-1234` (or whatever you set in .env)

**Example:**
`curl -H "X-API-Key: test-1234" https://license-checker-xyz.run.app/start/AB123/01011990`
