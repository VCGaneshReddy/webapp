# Visual Walkthrough

## UI Flow for GCP VM Deployment

### 1. Initial Page Load
```
┌────────────────────────────────────────────────────────────────┐
│  Multi-Cloud eStore                                            │
│  ISD eCloud Portal                                             │
├────────────────────────────────────────────────────────────────┤
│                                                                │
│  Cloud Provider: [-- Choose --]                                │
│                   ├─ AWS                                       │
│                   ├─ AZURE                                     │
│                   ├─ GCP         ← NEW!                        │
│                   └─ OCI (Coming Soon)                         │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

### 2. GCP Selected - Not Logged In
```
┌────────────────────────────────────────────────────────────────┐
│  Cloud Provider: [GCP]                                         │
├────────────────────────────────────────────────────────────────┤
│                                                                │
│  ╔════════════════════════════════════════════════════════╗   │
│  ║ ℹ️ Not logged in with Google                           ║   │
│  ║                                                        ║   │
│  ║ [Login with Google]  [Logout]                         ║   │
│  ╚════════════════════════════════════════════════════════╝   │
│                                                                │
│  Project: [-- Login First --] (disabled)                       │
│  Region:  [-- Select Project First --] (disabled)              │
│  Zone:    [-- Select Project First --] (disabled)              │
│  ...                                                           │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

### 3. OAuth Flow
```
┌────────────────────────────────────────────────────────────────┐
│  User clicks "Login with Google"                               │
│         ↓                                                      │
│  Redirected to Google OAuth                                    │
└────────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────────┐
│  Google Sign-In                                                │
├────────────────────────────────────────────────────────────────┤
│                                                                │
│  Choose an account                                             │
│                                                                │
│  ┌──────────────────────────────────────────────────────┐     │
│  │  👤 user@example.com                                 │     │
│  └──────────────────────────────────────────────────────┘     │
│                                                                │
│  ┌──────────────────────────────────────────────────────┐     │
│  │  Use another account                                 │     │
│  └──────────────────────────────────────────────────────┘     │
│                                                                │
└────────────────────────────────────────────────────────────────┘

                         ↓

┌────────────────────────────────────────────────────────────────┐
│  Multi-Cloud Portal wants to:                                  │
├────────────────────────────────────────────────────────────────┤
│                                                                │
│  ✓ View and manage your data across Google Cloud services     │
│  ✓ View and manage your Google Compute Engine resources       │
│  ✓ See your primary Google Account email address              │
│                                                                │
│  [Cancel]                            [Allow]                   │
│                                                                │
└────────────────────────────────────────────────────────────────┘

                         ↓

┌────────────────────────────────────────────────────────────────┐
│  Redirecting back to application...                            │
└────────────────────────────────────────────────────────────────┘
```

### 4. Logged In - Projects Loaded
```
┌────────────────────────────────────────────────────────────────┐
│  Cloud Provider: [GCP]                                         │
├────────────────────────────────────────────────────────────────┤
│                                                                │
│  ╔════════════════════════════════════════════════════════╗   │
│  ║ ✓ Logged in as: user@example.com                      ║   │
│  ║                                                        ║   │
│  ║ [Login with Google] (hidden)  [Logout]                ║   │
│  ╚════════════════════════════════════════════════════════╝   │
│                                                                │
│  Project: [-- Select Project --]                               │
│            ├─ my-project-1                                     │
│            ├─ production-project                               │
│            ├─ dev-environment                                  │
│            └─ test-project                                     │
│                                                                │
│  ℹ️ You have access to 4 projects                              │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

### 5. Project Selected - Resources Loading
```
┌────────────────────────────────────────────────────────────────┐
│  Project: [my-project-1] ✓                                     │
│                                                                │
│  Region: [-- Select Region --]                                 │
│           ├─ us-west1                                          │
│           ├─ us-east1                                          │
│           ├─ europe-west1                                      │
│           └─ asia-southeast1                                   │
│                                                                │
│  Zone: [-- Select Zone --]                                     │
│         ├─ us-west1-a                                          │
│         ├─ us-west1-b                                          │
│         └─ us-west1-c                                          │
│                                                                │
│  Network: [-- Select Network --]                               │
│            ├─ default                                          │
│            └─ custom-network                                   │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

### 6. Complete Form - Ready to Deploy
```
┌────────────────────────────────────────────────────────────────┐
│  ✓ Logged in as: user@example.com                              │
│                                                                │
│  Project: [my-project-1] ✓                                     │
│  Region:  [us-west1] ✓                                         │
│  Zone:    [us-west1-a] ✓                                       │
│  Network: [default] ✓                                          │
│  Subnetwork: [default-us-west1] ✓                              │
│                                                                │
│  VM Name: [my-web-server]                                      │
│                                                                │
│  Machine Type: [n1-standard-1] ✓                               │
│                 (1 vCPU, 3.75 GB memory)                       │
│                                                                │
│  Image: [Ubuntu 22.04 LTS] ✓                                   │
│                                                                │
│  Disk Size (GB): [20]                                          │
│                                                                │
│  Network Tags: [http-server, https-server]                     │
│                (optional, comma-separated)                     │
│                                                                │
│  SSH Public Key: [ssh-rsa AAAAB3Nza...]                        │
│                  (optional)                                    │
│                                                                │
│  [Deploy VM]                                                   │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

### 7. Deployment in Progress
```
┌────────────────────────────────────────────────────────────────┐
│  [Deploy VM]                                                   │
│                                                                │
│  ⏳ Deploying VM...                                            │
│                                                                │
│  Backend is:                                                   │
│  1. Validating inputs                                          │
│  2. Generating unique VM name                                  │
│  3. Updating VM configuration store                            │
│  4. Running Terraform init                                     │
│  5. Running Terraform apply                                    │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

### 8. Deployment Success
```
┌────────────────────────────────────────────────────────────────┐
│  [Deploy VM]                                                   │
│                                                                │
│  ✅ Success! VM 'my-web-server-20260109123456' is             │
│     deploying on gcp                                           │
│                                                                │
│  Details:                                                      │
│  • Project: my-project-1                                       │
│  • Zone: us-west1-a                                            │
│  • Machine Type: n1-standard-1                                 │
│  • VM Name: my-web-server-20260109123456                       │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

### 9. Deploy Second VM - First VM Still Exists
```
┌────────────────────────────────────────────────────────────────┐
│  Previous deployment: my-web-server-20260109123456 ✓           │
│                                                                │
│  VM Name: [my-db-server]  ← New VM                             │
│                                                                │
│  [Deploy VM]                                                   │
│                                                                │
│  ✅ Success! VM 'my-db-server-20260109130000' is              │
│     deploying on gcp                                           │
│                                                                │
│  Both VMs are now running:                                     │
│  • my-web-server-20260109123456 ✓                              │
│  • my-db-server-20260109130000 ✓                               │
│                                                                │
└────────────────────────────────────────────────────────────────┘
```

## Terminal Output Examples

### Starting the Application
```bash
$ ./start.sh

===================================
Multi-Cloud Portal - Quick Start
===================================

✅ Found .env file
✅ Python 3.10.12 found
✅ Terraform v1.5.0 found
📦 Creating virtual environment...
📦 Installing Python dependencies...

✅ Setup complete!

🚀 Starting Multi-Cloud Portal...
   Access the application at: http://localhost:8000

   Press Ctrl+C to stop the server

INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
INFO:     Started reloader process [12345] using StatReload
INFO:     Started server process [12346]
INFO:     Waiting for application startup.
INFO:     GCP backend routes registered
INFO:     Application startup complete.
```

### OAuth Callback Success
```bash
INFO:     127.0.0.1:54321 - "GET /api/gcp/auth/login HTTP/1.1" 302 Found
INFO:     OAuth flow initiated for user
INFO:     127.0.0.1:54322 - "GET /api/gcp/oauth2callback?code=...&state=... HTTP/1.1" 302 Found
INFO:     OAuth callback successful for user@example.com
INFO:     User session created: gcp_12345_1704797000.123456
INFO:     127.0.0.1:54323 - "GET / HTTP/1.1" 200 OK
```

### VM Deployment Logs
```bash
INFO:     127.0.0.1:54324 - "POST /api/gcp/deploy-vm HTTP/1.1" 200 OK
INFO:     Deploying VM: my-web-server in project my-project-1
INFO:     Generated unique VM name: my-web-server-20260109123456
INFO:     Updated gcp_vms.json with new VM configuration
INFO:     Running terraform init in /app/terraform/gcp
INFO:     Terraform initialized successfully
INFO:     Running terraform apply (auto-approve)
INFO:     Terraform apply completed successfully
INFO:     VM deployment successful: my-web-server-20260109123456
```

## File Structure After Deployment

```
backend/
├── gcp_vms.json              ← Created after first deployment
│   {
│     "my-web-server-20260109123456": {
│       "vm_name": "my-web-server-20260109123456",
│       "machine_type": "n1-standard-1",
│       "project": "my-project-1",
│       ...
│     },
│     "my-db-server-20260109130000": {
│       "vm_name": "my-db-server-20260109130000",
│       ...
│     }
│   }

terraform/gcp/
├── terraform.tfstate          ← Terraform state with both VMs
│   {
│     "resources": [
│       {
│         "type": "google_compute_instance",
│         "name": "vm",
│         "instances": [
│           {
│             "index_key": "my-web-server-20260109123456",
│             ...
│           },
│           {
│             "index_key": "my-db-server-20260109130000",
│             ...
│           }
│         ]
│       }
│     ]
│   }
```

## Comparison: Before vs After

### Before (Problem)
```
┌─────────────────────────────────────────────────────────────┐
│ User Deploys VM-1:                                          │
│ • VM Name: web-server                                       │
│ • Terraform creates: google_compute_instance.vm             │
│ • Result: ✅ VM-1 created                                   │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│ User Deploys VM-2:                                          │
│ • VM Name: db-server                                        │
│ • Terraform updates: google_compute_instance.vm             │
│ • Result: ❌ VM-1 DELETED, only VM-2 exists                 │
└─────────────────────────────────────────────────────────────┘
```

### After (Solution)
```
┌─────────────────────────────────────────────────────────────┐
│ User Deploys VM-1:                                          │
│ • VM Name: web-server → web-server-20260109123456          │
│ • Terraform creates:                                        │
│   google_compute_instance.vm["web-server-20260109123456"]  │
│ • Result: ✅ VM-1 created                                   │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│ User Deploys VM-2:                                          │
│ • VM Name: db-server → db-server-20260109130000            │
│ • Terraform creates:                                        │
│   google_compute_instance.vm["db-server-20260109130000"]   │
│ • Result: ✅ VM-2 created, VM-1 still exists               │
└─────────────────────────────────────────────────────────────┘
```

## Error Handling Examples

### Not Logged In
```
┌────────────────────────────────────────────────────────────┐
│ User tries to deploy without logging in:                  │
│                                                            │
│ ❌ Error: Not authenticated with Google.                  │
│    Please login first.                                    │
│                                                            │
│ [Login with Google]                                       │
└────────────────────────────────────────────────────────────┘
```

### Token Expired
```
┌────────────────────────────────────────────────────────────┐
│ Token expired during operation:                           │
│                                                            │
│ ⏳ Refreshing authentication token...                     │
│ ✅ Token refreshed successfully                           │
│ ⏳ Retrying operation...                                  │
│                                                            │
└────────────────────────────────────────────────────────────┘
```

### Invalid Configuration
```
┌────────────────────────────────────────────────────────────┐
│ Missing required field:                                   │
│                                                            │
│ ❌ Please fill all required fields.                       │
│                                                            │
│ Missing:                                                   │
│ • VM Name                                                  │
│ • Machine Type                                             │
│                                                            │
└────────────────────────────────────────────────────────────┘
```

## Success Indicators

### Dashboard View (Conceptual - Not Yet Implemented)
```
┌──────────────────────────────────────────────────────────────┐
│  My VMs                                                      │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  GCP - my-project-1                                          │
│  ├─ my-web-server-20260109123456                            │
│  │  Status: ✅ Running                                      │
│  │  Zone: us-west1-a                                        │
│  │  IP: 35.197.123.45                                       │
│  │                                                           │
│  └─ my-db-server-20260109130000                             │
│     Status: ✅ Running                                       │
│     Zone: us-west1-a                                         │
│     IP: 35.197.123.46                                        │
│                                                              │
│  AWS - Account 600198011871                                  │
│  └─ app-server-20260109140000                               │
│     Status: ✅ Running                                       │
│     Region: us-west-2                                        │
│     IP: 54.123.45.67                                         │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

This visual walkthrough demonstrates the complete user experience from login through deployment, showing how the OAuth flow works and how multiple VMs are managed without conflicts.
