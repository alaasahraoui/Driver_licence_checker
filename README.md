# License Checker - Automated IVR Call Bot

An automated Flask application that calls an Italian IVR system, submits your license details via DTMF, and captures the voice response to extract your license points balance.

## ⚡ Quick Start

**Already installed? Just run these commands in separate terminals:**

### Terminal 1: Start Flask App
```powershell
.\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe app.py
```

### Terminal 2: Start ngrok Tunnel
```powershell
C:\ngrok\ngrok.exe http 5500
```

### Terminal 3: Trigger the Call (in browser or curl)
```
http://localhost:5500/start-auto-check
```

**That's it!** The app will call, submit your details, and save results to `license_history.xlsx`

---

## 📋 Prerequisites

- Python 3.10+
- Twilio account with a phone number
- ngrok (for exposing your local server to the internet)

## 🚀 Installation

### 1. Set up Virtual Environment

```powershell
# Create virtual environment (if not already done)
python -m venv .venv

# Activate it
.\.venv\Scripts\Activate.ps1
```

### 2. Install Dependencies

```powershell
.\.venv\Scripts\pip.exe install flask twilio pandas openpyxl
```

Or install all at once:

```powershell
.\.venv\Scripts\pip.exe install -r requirements.txt
```

### 3. Install ngrok

```powershell
# Download and extract to C:\ngrok
$ProgressPreference = 'SilentlyContinue'
Invoke-WebRequest -Uri "https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-windows-amd64.zip" -OutFile "ngrok.zip"
Expand-Archive -Path "ngrok.zip" -DestinationPath "C:\ngrok" -Force
```

Add ngrok to PATH:

```powershell
[Environment]::SetEnvironmentVariable("Path", $env:Path + ";C:\ngrok", [EnvironmentVariableTarget]::User)
```

## ⚙️ Configuration

Edit `app.py` and fill in the following in the **CONFIGURATION** section:

```python
TWILIO_SID = "ACxxxxxxxxxxxxxxxxxxxxxxxxxx"     # Your Twilio Account SID
TWILIO_TOKEN = "your_auth_token_here"          # Your Twilio Auth Token
TWILIO_PHONE = "+1234567890"                   # Your Twilio phone number
OFFICIAL_NUMBER = "+393533201096"              # Number to call (Italian IVR)
DOB_DTMF = "15041985"                          # Date of birth (DDMMYYYY)
LICENSE_NUM_DTMF = "1234567"                   # License number (numeric part)
```

### Get Twilio Credentials
1. Go to [Twilio Console](https://www.twilio.com/console)
2. Copy your **Account SID** and **Auth Token**
3. Get a verified phone number for testing

## 🏃 Running the App

### Terminal 1: Start Flask Server

```powershell
.\.venv\Scripts\python.exe app.py
```

Server will run on:
- Local: `http://127.0.0.1:5500`
- Network: `http://192.168.199.44:5500` (adjust IP as needed)

### Terminal 2: Start ngrok Tunnel

```powershell
C:\ngrok\ngrok.exe http 5500
```

Note the public URL (e.g., `https://haggishly-unrecognitory-arlen.ngrok.app`)

## 💻 Using the App

### Option 1: Manual Trigger (Testing)

1. Open your browser and navigate to:
   ```
   http://localhost:5500/start-auto-check
   ```
   Or use the ngrok URL:
   ```
   https://haggishly-unrecognitory-arlen.ngrok.app/start-auto-check
   ```

2. The app will:
   - Call the OFFICIAL_NUMBER
   - Automatically send your DOB via DTMF
   - Send your license number via DTMF
   - Listen for voice response (Italian)
   - Record the transcript to `license_history.xlsx`

### Option 2: Automated Scheduling

Use Windows Task Scheduler or a cron-like tool to trigger the endpoint periodically.

## 📊 Output

Results are saved to `license_history.xlsx` with columns:
- **Timestamp**: When the call was made
- **Points Balance**: Extracted from voice response
- **Transcript**: Full speech-to-text result
- **Status**: Success/Failure status

## 🔗 API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Health check |
| `/start-auto-check` | GET | Triggers the automated call |
| `/navigate_ivr` | POST | Handles IVR navigation (Twilio callback) |
| `/handle_transcription` | POST | Processes voice response and saves to Excel |

## 🐛 Troubleshooting

### "ModuleNotFoundError: No module named 'twilio'"
Make sure you're using the `.venv` Python:
```powershell
.\.venv\Scripts\python.exe app.py
```

### ngrok not found
Add `C:\ngrok` to your PATH or run with full path:
```powershell
C:\ngrok\ngrok.exe http 5500
```

### Twilio call not connecting
- Verify SID, Token, and phone number in `app.py`
- Ensure OFFICIAL_NUMBER is correct (with country code)
- Check Twilio console logs

### Voice response not captured
- Ensure microphone/speaker settings are correct
- Verify Italian language is supported in your Twilio account
- Check logs for speech recognition errors

## 📝 Notes

- The app runs in **debug mode** by default (auto-reload on code changes)
- For production, use a WSGI server like Gunicorn:
  ```powershell
  pip install gunicorn
  gunicorn --bind 0.0.0.0:5500 app:app
  ```

- ngrok session expires after ~2 hours on free tier; restart as needed

## 📞 Support

For Twilio issues, visit: https://www.twilio.com/docs
