import os
import re
import datetime
import pandas as pd
from flask import Flask, request
from twilio.rest import Client
from twilio.twiml.voice_response import VoiceResponse, Gather
from key import MY_TWILIO_SID, MY_TWILIO_TOKEN

app = Flask(__name__)

# ==========================================
# ⚙️ CONFIGURATION
# ==========================================

# 1. Your Twilio Login Info (imported from key.py)
TWILIO_SID = MY_TWILIO_SID
TWILIO_TOKEN = MY_TWILIO_TOKEN
TWILIO_PHONE = "+32470195128" # <--- PASTE YOUR TWILIO NUMBER HERE
#trial number +12404669122
# 2. The Number to Call
# currently set to YOUR mobile for testing
OFFICIAL_NUMBER = "+32470195128" 
#mynumber  = "+32470195128" 

# 3. Your Data
DOB_DTMF = "15041985"       # Day Month Year
LICENSE_NUM_DTMF = "1234567" # Numeric part of license

EXCEL_FILE = "license_history.xlsx"

# ==========================================
# 🚀 APP LOGIC
# ==========================================

def init_excel():
    if not os.path.isfile(EXCEL_FILE):
        df = pd.DataFrame(columns=["Timestamp", "Points Balance", "Transcript", "Status"])
        df.to_excel(EXCEL_FILE, index=False)

@app.route('/')
def home():
    return "Server is running on port 5500. Go to /start-auto-check to begin."

@app.route('/start-auto-check')
def start_auto_check():
    client = Client(TWILIO_SID, TWILIO_TOKEN)
    public_url = request.host_url.rstrip('/').replace("http://", "https://")
    
    call = client.calls.create(
        to=OFFICIAL_NUMBER,
        from_=TWILIO_PHONE,
        url=f"{public_url}/navigate_ivr",
        record=True
    )
    return f"<h1>Calling {OFFICIAL_NUMBER}...</h1><p>SID: {call.sid}</p>"

@app.route('/navigate_ivr', methods=['POST'])
def navigate_ivr():
    response = VoiceResponse()
    response.pause(length=3)
    response.play_digits(DOB_DTMF)
    response.pause(length=1)
    response.play_digits(LICENSE_NUM_DTMF + '#')
    
    gather = Gather(input='speech', language='it-IT', action='/handle_transcription', timeout=10)
    response.append(gather)
    return str(response)

@app.route('/handle_transcription', methods=['POST'])
def handle_transcription():
    speech_text = request.form.get('SpeechResult', '')
    print(f"--> I HEARD: '{speech_text}'")
    
    # Save to Excel
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if not os.path.isfile(EXCEL_FILE): init_excel()
    
    df_existing = pd.read_excel(EXCEL_FILE)
    new_data = pd.DataFrame([{
        "Timestamp": timestamp, 
        "Points Balance": speech_text, 
        "Transcript": speech_text, 
        "Status": "Success"
    }])
    
    pd.concat([df_existing, new_data], ignore_index=True).to_excel(EXCEL_FILE, index=False)
    
    resp = VoiceResponse()
    resp.hangup()
    return str(resp)

if __name__ == '__main__':
    # We keep your working settings: Port 5500 and 0.0.0.0
    init_excel()
    app.run(host='0.0.0.0', port=5500, debug=True)