# GCP Implementation Architecture

## OAuth Flow Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           GCP OAuth Login Flow                              │
└─────────────────────────────────────────────────────────────────────────────┘

1. User selects GCP and clicks "Login with Google"
   │
   ├──> Frontend: GET /api/gcp/auth/login
   │
   ├──> Backend: Creates OAuth flow with scopes:
   │    - https://www.googleapis.com/auth/cloud-platform
   │    - https://www.googleapis.com/auth/compute
   │    - openid, email, profile
   │
   ├──> Redirects to Google OAuth consent screen
   │
   ├──> User logs in with Google account
   │
   ├──> User grants permissions
   │
   ├──> Google redirects to: /api/gcp/oauth2callback?code=...&state=...
   │
   ├──> Backend exchanges code for access + refresh tokens
   │
   ├──> Backend gets user info from Google
   │
   ├──> Backend stores credentials in session:
   │    {
   │      "gcp_session_id": "gcp_12345_timestamp",
   │      "credentials": {
   │        "token": "ya29.a0...",
   │        "refresh_token": "1//...",
   │        "token_uri": "https://oauth2.googleapis.com/token",
   │        ...
   │      },
   │      "user_info": {
   │        "email": "user@example.com",
   │        "id": "12345"
   │      }
   │    }
   │
   └──> Redirects user back to main page (logged in)


2. User selects a project
   │
   ├──> Frontend: GET /api/gcp/projects
   │
   ├──> Backend: Checks session for credentials
   │
   ├──> Backend: If token expired, refreshes it automatically
   │
   ├──> Backend: Calls Google Cloud Resource Manager API
   │
   └──> Returns: List of ALL projects user has access to
        [
          {"id": "project-1", "name": "My Project", "number": "123"},
          {"id": "project-2", "name": "Another Project", "number": "456"}
        ]


3. User selects region, zone, etc.
   │
   ├──> Frontend: GET /api/gcp/regions?project=project-1
   ├──> Frontend: GET /api/gcp/zones?project=project-1
   ├──> Frontend: GET /api/gcp/networks?project=project-1
   │
   ├──> Backend: Uses stored credentials for each API call
   │
   └──> Returns: Resources dynamically


4. User deploys VM
   │
   ├──> Frontend: POST /api/gcp/deploy-vm
   │    {
   │      "project": "project-1",
   │      "zone": "us-west1-a",
   │      "vm_name": "my-vm",
   │      "machine_type": "n1-standard-1",
   │      ...
   │    }
   │
   ├──> Backend: Generates unique VM name (my-vm-20260109123456)
   │
   ├──> Backend: Updates gcp_vms.json:
   │    {
   │      "my-vm-20260109123456": {
   │        "vm_name": "my-vm-20260109123456",
   │        "machine_type": "n1-standard-1",
   │        ...
   │      }
   │    }
   │
   ├──> Backend: Calls Terraform with:
   │    - GOOGLE_OAUTH_ACCESS_TOKEN=ya29.a0... (from credentials)
   │    - TF_VAR_gcp_project=project-1
   │    - TF_VAR_gcp_region=us-west1
   │    - TF_VAR_vms={"my-vm-20260109123456": {...}}
   │
   ├──> Terraform: terraform init
   ├──> Terraform: terraform apply -auto-approve
   │    Using OAuth token from environment variable
   │
   ├──> Terraform: Uses for_each to create VM:
   │    resource "google_compute_instance" "vm" {
   │      for_each = var.vms
   │      name     = each.value.vm_name
   │      ...
   │    }
   │
   └──> Returns: Success with VM details
```

## Multi-VM State Management

### Before (Problem):
```
User creates VM-1:
terraform/gcp/terraform.tfstate
└── google_compute_instance.vm
    └── name: "vm-1"

User creates VM-2:
terraform/gcp/terraform.tfstate
└── google_compute_instance.vm
    └── name: "vm-2"  ❌ VM-1 is DELETED!
```

### After (Solution):
```
User creates VM-1:
gcp_vms.json
{
  "vm1-20260109120000": {
    "vm_name": "vm1-20260109120000",
    ...
  }
}

terraform/gcp/terraform.tfstate
└── google_compute_instance.vm["vm1-20260109120000"]
    └── name: "vm1-20260109120000"

User creates VM-2:
gcp_vms.json
{
  "vm1-20260109120000": {...},
  "vm2-20260109130000": {
    "vm_name": "vm2-20260109130000",
    ...
  }
}

terraform/gcp/terraform.tfstate
├── google_compute_instance.vm["vm1-20260109120000"]  ✅ Still exists!
└── google_compute_instance.vm["vm2-20260109130000"]  ✅ New VM added!
```

## Key Differences: Service Account vs OAuth

### Service Account Approach (NOT USED):
```
❌ Problems:
- Service account only sees projects it's granted access to
- Requires creating service account in each project
- Requires granting permissions manually
- User can't see their own projects
- Complex setup with JSON key files

How it would work:
1. Create service account
2. Download JSON key file
3. Grant service account permissions on each project
4. Set GOOGLE_APPLICATION_CREDENTIALS=/path/to/key.json
5. Limited to pre-configured projects
```

### OAuth Approach (IMPLEMENTED):
```
✅ Benefits:
- User logs in with their own Google account
- Sees ALL projects they have access to
- No service account setup needed
- No JSON key files to manage
- Uses user's existing GCP permissions
- Token automatically refreshes

How it works:
1. User clicks "Login with Google"
2. User authorizes the application
3. Application gets OAuth tokens
4. Application uses tokens to access GCP APIs
5. User sees all their projects immediately
6. Tokens refresh automatically when expired
```

## Resource Hierarchy

```
Google Account (user@example.com)
│
├── Organization (optional)
│   └── Folders (optional)
│       └── Projects
│
├── Project 1 (project-id-1)
│   ├── Regions
│   │   ├── us-west1
│   │   │   ├── Zones: us-west1-a, us-west1-b, us-west1-c
│   │   │   └── Subnetworks (regional)
│   │   └── us-east1
│   │       └── Zones: us-east1-a, us-east1-b, us-east1-c
│   │
│   ├── Networks (global)
│   │   ├── default
│   │   └── custom-network
│   │
│   ├── Firewall Rules (global)
│   │   ├── allow-ssh
│   │   └── allow-http
│   │
│   ├── Machine Types (per zone)
│   │   ├── n1-standard-1
│   │   ├── n1-standard-2
│   │   └── e2-medium
│   │
│   └── Images (global)
│       ├── debian-11
│       ├── ubuntu-2204-lts
│       └── rhel-9
│
└── Project 2 (project-id-2)
    └── ... (same structure)
```

## API Endpoints

### GCP Authentication
- `GET /api/gcp/auth/login` - Start OAuth flow
- `GET /api/gcp/oauth2callback` - OAuth callback handler
- `GET /api/gcp/auth/status` - Check login status
- `POST /api/gcp/auth/logout` - Logout

### GCP Resources
- `GET /api/gcp/projects` - List projects (requires auth)
- `GET /api/gcp/regions?project=PROJECT` - List regions
- `GET /api/gcp/zones?project=PROJECT` - List zones
- `GET /api/gcp/networks?project=PROJECT` - List VPC networks
- `GET /api/gcp/subnetworks?project=PROJECT&region=REGION` - List subnets
- `GET /api/gcp/machine-types?project=PROJECT&zone=ZONE` - List machine types
- `GET /api/gcp/images` - List common OS images
- `GET /api/gcp/firewall-rules?project=PROJECT` - List firewall rules

### GCP VM Operations
- `POST /api/gcp/deploy-vm` - Deploy a VM (requires auth)
- `GET /api/gcp/vms?project=PROJECT&zone=ZONE` - List VMs

## Security Model

```
Session-based Authentication:
┌─────────────────────────────────────────┐
│ Browser                                 │
│ - Sends cookie with session ID         │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│ FastAPI Backend                         │
│ - Session middleware validates cookie   │
│ - Looks up session_id in memory        │
│ - Retrieves OAuth credentials          │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│ In-Memory Session Store                 │
│ {                                       │
│   "gcp_session_id_123": {               │
│     "credentials": {...},               │
│     "user_info": {...}                  │
│   }                                     │
│ }                                       │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│ Google Cloud APIs                       │
│ - Uses OAuth token from session         │
│ - Auto-refreshes if expired             │
└─────────────────────────────────────────┘
```

## File Structure

```
multi-cloud-service-terraform-python/
│
├── backend/
│   ├── unified_main.py          # Main application
│   ├── gcp_backend.py           # GCP OAuth & APIs ⭐
│   ├── gcp_vms.json             # VM state (gitignored) ⭐
│   └── requirements.txt
│
├── frontend/
│   └── static/
│       └── unified_index.html   # UI with GCP support ⭐
│
├── terraform/
│   └── gcp/                     # ⭐ GCP Terraform
│       ├── main.tf              # Uses for_each
│       ├── variables.tf         # VM map variable
│       ├── outputs.tf           # Instance outputs
│       └── backend.tf           # State configuration
│
├── .env.template                # Environment variables template ⭐
├── Dockerfile                   # Docker image ⭐
├── docker-compose.yml           # Docker Compose config ⭐
├── start.sh                     # Quick start script ⭐
├── SETUP_GUIDE.md               # Comprehensive guide ⭐
└── README.md                    # Updated README ⭐

⭐ = New or significantly updated for GCP
```

## Testing Checklist

### Pre-deployment Testing
- [ ] Set up Google OAuth credentials
- [ ] Configure .env file
- [ ] Install dependencies
- [ ] Verify Terraform installation

### Functional Testing
- [ ] Start application
- [ ] Select GCP from dropdown
- [ ] Click "Login with Google"
- [ ] Verify redirect to Google
- [ ] Complete OAuth flow
- [ ] Verify projects list loads
- [ ] Select a project
- [ ] Verify zones, networks load
- [ ] Fill in VM details
- [ ] Deploy a VM
- [ ] Verify VM creation
- [ ] Deploy a second VM
- [ ] Verify first VM still exists

### Edge Cases
- [ ] Token expiration and refresh
- [ ] Logout and re-login
- [ ] Multiple browser tabs
- [ ] Network errors
- [ ] Invalid credentials
- [ ] Missing permissions

### Cross-Cloud Testing
- [ ] Switch between AWS, Azure, and GCP
- [ ] Verify each cloud works independently
- [ ] Check session persistence
- [ ] Test multiple VMs on each cloud
