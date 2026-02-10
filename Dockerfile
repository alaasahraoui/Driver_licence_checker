# Use official Python image (full version to avoid missing build tools)
FROM python:3.11

# Allow statements and log messages to immediately appear in the Knative logs
ENV PYTHONUNBUFFERED=True

# Set working directory
WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Run with Gunicorn
# Timeout is set to 0 to allow Cloud Run to handle timeouts
CMD exec gunicorn --bind :$PORT --workers 1 --threads 8 --timeout 0 app:app
