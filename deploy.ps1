$ErrorActionPreference = "Stop"

# 1. Setup & Checks
Write-Host "Fetching active gcloud configuration..."
$project = gcloud config get-value project 2>$null
if (-not $project) {
    Write-Error "No active Google Cloud project found. Run 'gcloud auth login' and 'gcloud config set project [ID]' first."
    exit 1
}

$region = "europe-west1"
$bucketName = "${project}-transcripts"
$queueName = "transcribe-queue"

Write-Host "Target Project: $project" -ForegroundColor Cyan
Write-Host "Target Region:  $region" -ForegroundColor Cyan

# Fetch Project Number to determine Default Compute Service Account
$projectNum = gcloud projects describe $project --format="value(projectNumber)"
$computeSA = "${projectNum}-compute@developer.gserviceaccount.com"
Write-Host "Service Account: $computeSA" -ForegroundColor Cyan

# 2. Enable APIs
Write-Host "Enabling APIs (this may take a minute)..."
gcloud services enable run.googleapis.com cloudbuild.googleapis.com storage.googleapis.com cloudtasks.googleapis.com artifactregistry.googleapis.com containerregistry.googleapis.com iam.googleapis.com

# 3. Grant IAM Permissions
Write-Host "Granting Project Roles to Service Account..."
$roles = @(
    "roles/storage.admin", 
    "roles/cloudtasks.enqueuer", 
    "roles/run.invoker",
    "roles/artifactregistry.writer"
)
foreach ($role in $roles) {
    gcloud projects add-iam-policy-binding $project --member="serviceAccount:$computeSA" --role=$role > $null
}

# 4. Infrastructure: Bucket & Queue
Write-Host "Checking Storage Bucket: $bucketName..."
$bucketExists = gcloud storage buckets list --filter="name:$bucketName" --format="value(name)"
if (-not $bucketExists) {
    Write-Host "Creating Bucket: $bucketName..."
    gcloud storage buckets create gs://$bucketName --location=$region
}
else {
    Write-Host "Bucket $bucketName already exists."
}

Write-Host "Checking Cloud Tasks Queue: $queueName..."
$queueCheck = gcloud tasks queues list --location=$region --filter="name:projects/$project/locations/$region/queues/$queueName" --format="value(name)"
if (-not $queueCheck) {
    Write-Host "Creating Queue: $queueName..."
    gcloud tasks queues create $queueName --location=$region
}
else {
    Write-Host "Queue $queueName already exists."
}

# 5. Prepare Environment Variables from .env
$envArgs = ""
Get-Content .env | ForEach-Object {
    $line = $_.Trim()
    # Skip comments, empty lines, and vars we auto-configure
    if ($line -and -not $line.StartsWith("#") -and -not $line.StartsWith("BASE_URL=") -and -not $line.StartsWith("GCS_BUCKET_NAME=") -and -not $line.StartsWith("SERVICE_ACCOUNT_EMAIL=")) {
        $envArgs += "$line,"
    }
}
# Append Dynamic Config
$envArgs += "GCS_BUCKET_NAME=$bucketName,"
$envArgs += "CLOUD_TASKS_QUEUE=$queueName,"
$envArgs += "CLOUD_TASKS_LOCATION=$region,"
$envArgs += "SERVICE_ACCOUNT_EMAIL=$computeSA,"
$envArgs += "GOOGLE_CLOUD_PROJECT=$project"

# 6. Deploy
Write-Host "Deploying to Cloud Run..."
gcloud run deploy license-checker `
    --source . `
    --region $region `
    --allow-unauthenticated `
    --set-env-vars "$envArgs"

# 7. Post-Deploy Configuration (URL & Public Access)
$serviceUrl = gcloud run services describe license-checker --region $region --format="value(status.url)"

if ($serviceUrl) {
    Write-Host "Updating BASE_URL to: $serviceUrl" -ForegroundColor Cyan
    gcloud run services update license-checker `
        --region $region `
        --update-env-vars "BASE_URL=$serviceUrl" `
        --quiet
}

Write-Host "Deployment Complete!" -ForegroundColor Green
Write-Host "Service URL: $serviceUrl"
Write-Host "NOTE: If 'allow-unauthenticated' failed due to Organization Policy, you must enable public access manually or disable 'Domain Restricted Sharing'."
