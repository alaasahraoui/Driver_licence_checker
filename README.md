# License Checker - Automated IVR Call Bot

An automated Flask application that calls an Italian IVR system, submits your license details via DTMF, and uses OpenAI's high-quality transcription to capture the voice response.

## ⚡ Quick Start

### 1. Configure Environment
Create a `.env` file in the root directory (or use `key.py` as a reference if migrating):

```ini
OPENAI_API_KEY=sk-proj-xxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_TOKEN=your_auth_token_here
TWILIO_PHONE=+39xxxxxxxxxx
OFFICIAL_NUMBER=+39xxxxxxxxxx
NGROK_URL=https://your-ngrok-url.ngrok-free.app
DATA_DIR=./data
```

### 2. Start the App locally
Run the following in your terminal:

```powershell
# Install dependencies
.\.venv\Scripts\pip.exe install -r requirements.txt

# Start the Flask app
.\.venv\Scripts\python.exe app.py
```

### 3. Start ngrok Tunnel (in a separate terminal)
```powershell
ngrok http 5500
```
*Remember to update `NGROK_URL` in your `.env` file with the new https URL provided by ngrok.*

### 4. Trigger the Call
Open your browser or use curl:
```
http://localhost:5500/start-auto-check
```

---

## 🛠 Features

- **OpenAI Transcription**: Uses OpenAI's `whisper-1` model for high-accuracy Italian transcription.
- **Asynchronous Processing**: Downloads and processes recordings in the background without blocking the webhook.
- **Robust Error Handling**: Retries API calls automatically on transient failures.
- **Docker Ready**: Includes `Dockerfile` and `wsgi.py` for easy deployment.

## 📂 Project Structure

- `app.py`: Main Flask application with Twilio and OpenAI logic.
- `.env`: Configuration secrets (API keys, phone numbers).
- `data/`: Directory where recordings and transcripts are saved.
- `requirements.txt`: Python dependencies.
- `Dockerfile`: Container definition for deployment.

## 🐳 Docker Deployment

The app is ready for deployment on platforms like Fly.io or Render.

1. **Build the image**:
   ```bash
   docker build -t license-checker .
   ```

2. **Run container**:
   ```bash
   docker run -p 8000:8000 --env-file .env license-checker
   ```

## 🔗 API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Health check and status |
| `/start-auto-check` | GET | Initiates the outbound call |
| `/ivr` | POST | Twilio webhook for call flow (DTMF) |
| `/save_transcript` | POST | Webhook for processing completed recordings |
