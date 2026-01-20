# Docker Deployment Troubleshooting Guide

This guide helps resolve common issues when running the application with Docker.

## Quick Fix for Your Current Issue

The error `E: Unable to locate package software-properties-common` has been fixed in the latest commit. The package was unnecessary and has been removed from the Dockerfile.

**Solution:** Pull the latest changes and rebuild:
```bash
git pull origin copilot/implement-gcp-functionality
docker-compose build --no-cache
docker-compose up
```

---

## Issue: Environment Variable Warnings

### Problem
You see warnings like:
```
The "AZURE_TENANT_ID" variable is not set. Defaulting to a blank string.
The "GOOGLE_CLIENT_ID" variable is not set. Defaulting to a blank string.
```

### Solution

**Step 1: Create .env file**
```bash
# Copy the template
cp .env.template .env
```

**Step 2: Edit .env file with your credentials**

**For GCP Only (Minimal Setup):**
```bash
# GCP Configuration (Required for GCP functionality)
GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-client-secret
GOOGLE_REDIRECT_URI=http://localhost:8000/api/gcp/oauth2callback

# Application Configuration (Required)
SESSION_SECRET=your-strong-random-secret-key-here
```

**For All Clouds (Full Setup):**
```bash
# Azure Configuration (Optional - only if using Azure)
AZURE_TENANT_ID=your-tenant-id
AZURE_CLIENT_ID=your-client-id
AZURE_CLIENT_SECRET=your-client-secret
AZURE_SHARED_IMAGE_SUBSCRIPTION_ID=your-subscription-id
AZURE_SHARED_IMAGE_RESOURCE_GROUP=your-resource-group
AZURE_SHARED_IMAGE_GALLERY=your-gallery-name

# AWS Configuration (Optional - only if using AWS)
AWS_REGION=us-west-2
AWS_SSO_INSTANCE_ARN=your-sso-instance-arn
AWS_SSO_APP_OBJECT_ID=your-app-object-id
# If not using IAM role:
# AWS_ACCESS_KEY_ID=your-access-key
# AWS_SECRET_ACCESS_KEY=your-secret-key

# GCP Configuration (Required for GCP)
GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-client-secret
GOOGLE_REDIRECT_URI=http://localhost:8000/api/gcp/oauth2callback

# Application Configuration (Required)
SESSION_SECRET=your-very-strong-random-secret-key
```

**Step 3: Run Docker Compose**
```bash
docker-compose up --build
```

> **Important**: The `.env` file must be in the same directory as `docker-compose.yml`

---

## Common Docker Issues

### Issue 1: Build Fails - Package Not Found

**Error:**
```
E: Unable to locate package <package-name>
```

**Solution:**
This has been fixed in the latest code. Update and rebuild:
```bash
git pull origin copilot/implement-gcp-functionality
docker-compose build --no-cache
```

### Issue 2: Port Already in Use

**Error:**
```
Error starting userland proxy: listen tcp4 0.0.0.0:8000: bind: address already in use
```

**Solution:**
Option 1 - Stop the service using port 8000:
```bash
# Windows PowerShell
netstat -ano | findstr :8000
taskkill /PID <PID> /F

# Linux/Mac
lsof -i :8000
kill -9 <PID>
```

Option 2 - Use a different port:
Edit `docker-compose.yml`:
```yaml
ports:
  - "8080:8000"  # Change 8000 to 8080 or any available port
```

Then access the app at `http://localhost:8080`

### Issue 3: Permission Denied on Windows

**Error:**
```
docker: Error response from daemon: Bind mount failed: error mounting ...
```

**Solution:**
1. Open Docker Desktop
2. Go to Settings → Resources → File Sharing
3. Add the project directory to shared paths
4. Click "Apply & Restart"

### Issue 4: Container Exits Immediately

**Error:**
Container starts but stops immediately.

**Solution:**
Check logs:
```bash
docker-compose logs app
```

Common causes:
- Missing required environment variables (see Solution above)
- Python dependencies not installed
- Port conflict

### Issue 5: Cannot Access Application

**Error:**
Container is running but `http://localhost:8000` shows nothing.

**Solution:**

1. Check container is running:
```bash
docker-compose ps
```

2. Check logs:
```bash
docker-compose logs -f app
```

3. Try accessing from container IP:
```bash
docker inspect <container_id> | grep IPAddress
# Then access http://<ip>:8000
```

4. Verify port mapping:
```bash
docker-compose ps
# Should show: 0.0.0.0:8000->8000/tcp
```

---

## Docker Commands Reference

### Building and Running

```bash
# Build without cache (clean build)
docker-compose build --no-cache

# Build and run in detached mode
docker-compose up -d --build

# Run in foreground (see logs)
docker-compose up --build

# Stop containers
docker-compose down

# Stop and remove volumes
docker-compose down -v
```

### Debugging

```bash
# View logs
docker-compose logs app

# Follow logs (live)
docker-compose logs -f app

# Execute command in running container
docker-compose exec app bash

# Check running containers
docker-compose ps

# View container resource usage
docker stats
```

### Cleanup

```bash
# Remove stopped containers
docker-compose down

# Remove containers and volumes
docker-compose down -v

# Remove all images
docker-compose down --rmi all

# Clean up Docker system
docker system prune -a
```

---

## Step-by-Step: First Time Setup on Windows

### 1. Prerequisites
- Docker Desktop installed and running
- Git installed
- Project cloned to local directory

### 2. Navigate to Project
```powershell
cd C:\Users\YourUsername\path\to\multi-cloud-service-terraform-python
```

### 3. Create .env File
```powershell
# Copy template
Copy-Item .env.template .env

# Edit with Notepad
notepad .env
```

Add at minimum:
```
GOOGLE_CLIENT_ID=your-client-id
GOOGLE_CLIENT_SECRET=your-client-secret
GOOGLE_REDIRECT_URI=http://localhost:8000/api/gcp/oauth2callback
SESSION_SECRET=change-this-to-a-random-string
```

Save and close.

### 4. Build and Run
```powershell
docker-compose build --no-cache
docker-compose up
```

### 5. Access Application
Open browser: `http://localhost:8000`

### 6. Stop Application
Press `Ctrl+C` in the terminal, then:
```powershell
docker-compose down
```

---

## Alternative: Run Without Docker

If Docker continues to have issues, run directly with Python:

### Windows PowerShell:
```powershell
# Create virtual environment
python -m venv venv
.\venv\Scripts\Activate

# Install dependencies
pip install -r requirements.txt

# Set environment variables from .env
Get-Content .env | ForEach-Object {
    if ($_ -match '^([^#].+?)=(.*)$') {
        [Environment]::SetEnvironmentVariable($matches[1], $matches[2])
    }
}

# Run application
cd backend
python -m uvicorn unified_main:app --host 0.0.0.0 --port 8000 --reload
```

### Linux/Mac:
```bash
# Use the provided script
./start.sh
```

---

## Verifying Docker Build

After building, verify the image:

```bash
# List images
docker images | grep multi-cloud

# Should show:
# multi-cloud-service-terraform-python-copilot-implement-gcp-functionality-app

# Check image size (should be ~500MB)
docker images multi-cloud-service-terraform-python-copilot-implement-gcp-functionality-app

# Test run container
docker-compose up
# Should show:
# INFO:     Uvicorn running on http://0.0.0.0:8000
# INFO:     GCP backend routes registered
```

---

## Production Considerations

### 1. Use Docker Secrets
Instead of .env file, use Docker secrets:

```yaml
# docker-compose.yml
services:
  app:
    secrets:
      - google_client_id
      - google_client_secret
      
secrets:
  google_client_id:
    file: ./secrets/google_client_id.txt
  google_client_secret:
    file: ./secrets/google_client_secret.txt
```

### 2. Use Multi-Stage Build
For smaller images, use multi-stage Dockerfile:

```dockerfile
FROM python:3.10-slim AS builder
# Build dependencies
...

FROM python:3.10-slim
# Copy only needed files from builder
...
```

### 3. Health Check
Add health check to docker-compose.yml:

```yaml
healthcheck:
  test: ["CMD", "curl", "-f", "http://localhost:8000/healthz"]
  interval: 30s
  timeout: 10s
  retries: 3
```

### 4. Resource Limits
Set resource limits:

```yaml
deploy:
  resources:
    limits:
      cpus: '2'
      memory: 2G
    reservations:
      cpus: '1'
      memory: 1G
```

---

## Getting Help

If issues persist:

1. **Check Logs:**
   ```bash
   docker-compose logs -f app > logs.txt
   ```
   Review logs.txt for error messages

2. **Check Docker Status:**
   ```bash
   docker info
   docker version
   ```

3. **Clean Start:**
   ```bash
   docker-compose down -v
   docker system prune -a
   docker-compose build --no-cache
   docker-compose up
   ```

4. **Report Issue:**
   - Include error message
   - Include output of `docker version`
   - Include output of `docker-compose logs`
   - Specify your OS and Docker version

---

## Summary

**Quick Fix for Current Issue:**
```bash
git pull origin copilot/implement-gcp-functionality
cp .env.template .env
# Edit .env with your credentials
docker-compose build --no-cache
docker-compose up
```

**Key Points:**
- ✅ Dockerfile fixed - `software-properties-common` removed
- ✅ Create .env file before running docker-compose
- ✅ At minimum, set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, SESSION_SECRET
- ✅ Access application at http://localhost:8000
- ✅ Use `docker-compose logs -f app` to debug issues

The application should now build and run successfully with Docker!
