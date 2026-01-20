# GCP VM Deployment Errors - Troubleshooting Guide

## ⚠️ IMPORTANT: If You're Still Getting Errors After Pulling Latest Code

If you pulled the latest code but still get the "scope mismatch" error, you need to do a **clean restart**:

### Quick Fix (Automated):
```bash
# Run the cleanup script
./cleanup-and-restart.sh
```

### Manual Fix:
```bash
# 1. Stop Docker
docker-compose down

# 2. Remove old state files
rm -f backend/gcp_vms.json
rm -rf terraform/gcp/.terraform
rm -f terraform/gcp/terraform.tfstate*

# 3. Clean rebuild
docker-compose build --no-cache

# 4. Start fresh
docker-compose up
```

**Why this is needed**: Old Docker layers or state files may contain the old code that passed the "network" field to Terraform. A clean rebuild ensures you're using the latest code.

---

## Common GCP Terraform Errors and Solutions

### Error: "Scope of the specified subnetwork doesn't match the scope of the instance"

#### Full Error Message:
```
Error: Error creating instance: googleapi: Error 400: Invalid value for field 
'resource.networkInterfaces[0]': '{...}'. Scope of the specified subnetwork 
doesn't match the scope of the instance, invalid
```

#### What This Means:
In Google Cloud Platform:
- **Networks** are **global** resources
- **Subnetworks** are **regional** resources (e.g., us-west1, us-east1)
- **VM Instances** are **zonal** resources (e.g., us-west1-a, us-east1-b)

The error occurs when you try to create a VM in a zone whose region doesn't match the subnetwork's region.

#### Example of the Problem:
```
✗ Wrong Configuration:
  - Subnetwork: projects/my-project/regions/us-west1/subnetworks/default
  - Zone: us-central1-a  ← Different region!
  
  Result: ERROR - us-central1 (zone region) ≠ us-west1 (subnetwork region)
```

```
✓ Correct Configuration:
  - Subnetwork: projects/my-project/regions/us-west1/subnetworks/default
  - Zone: us-west1-a  ← Same region!
  
  Result: SUCCESS - us-west1 (zone region) = us-west1 (subnetwork region)
```

---

## Solution 1: Clean Rebuild (If Error Persists)

**If you already pulled the latest code but still see the error, you need a clean rebuild.**

The error message showing `"network": "projects/..."` indicates old code is still running.

### Automated Cleanup:
```bash
./cleanup-and-restart.sh
```

### Manual Steps:
1. **Pull latest code**:
   ```bash
   git pull origin copilot/implement-gcp-functionality
   ```

2. **Stop Docker**:
   ```bash
   docker-compose down
   ```

3. **Remove old state** (these files may contain old VM configs):
   ```bash
   # GCP state
   rm -f backend/gcp_vms.json
   
   # Terraform state
   rm -rf terraform/gcp/.terraform
   rm -f terraform/gcp/terraform.tfstate
   rm -f terraform/gcp/terraform.tfstate.backup
   rm -f terraform/gcp/.terraform.lock.hcl
   ```

4. **Clean Docker rebuild** (forces rebuild without cache):
   ```bash
   docker-compose build --no-cache
   ```

5. **Start fresh**:
   ```bash
   docker-compose up
   ```

6. **Hard refresh the browser** (to get new JavaScript):
   - Windows/Linux: `Ctrl + Shift + R`
   - Mac: `Cmd + Shift + R`

---

## Solution 2: Frontend Automatically Fixes This (Latest Code)

**The application now automatically handles this** in the latest commit.

### How It Works:
1. User selects a **Zone** (e.g., `us-west1-a`)
2. Frontend extracts the region from the zone (e.g., `us-west1`)
3. Frontend automatically loads subnetworks for that region
4. Backend validates region/zone match before deployment

### What You Need to Do:
1. Pull the latest code:
   ```bash
   git pull origin copilot/implement-gcp-functionality
   ```

2. Reload the application page (hard refresh: Ctrl+Shift+R or Cmd+Shift+R)

3. Deploy VM with correct flow:
   - Select **Project**
   - Select **Zone** (this auto-loads matching subnetworks)
   - Select **Subnetwork** (only shows compatible ones)
   - Fill other details
   - Deploy

---

## Solution 2: Manual Verification (If Using Older Code)

### Step-by-Step Fix:

1. **Check your zone and subnetwork:**
   ```
   Zone selected: us-west1-a
   Zone region: us-west1 (first two parts of zone name)
   ```

2. **Ensure subnetwork is in the same region:**
   ```
   Subnetwork format: projects/{project}/regions/{region}/subnetworks/{name}
   
   Example:
   projects/my-project/regions/us-west1/subnetworks/default
                              ↑
                          Must match zone region
   ```

3. **If they don't match:**
   - Change your zone to match the subnetwork region, OR
   - Select a different subnetwork in the same region as your zone

### GCP Region-Zone Reference:

| Region | Available Zones |
|--------|----------------|
| us-west1 | us-west1-a, us-west1-b, us-west1-c |
| us-west2 | us-west2-a, us-west2-b, us-west2-c |
| us-central1 | us-central1-a, us-central1-b, us-central1-c, us-central1-f |
| us-east1 | us-east1-b, us-east1-c, us-east1-d |
| us-east4 | us-east4-a, us-east4-b, us-east4-c |
| europe-west1 | europe-west1-b, europe-west1-c, europe-west1-d |
| europe-west2 | europe-west2-a, europe-west2-b, europe-west2-c |
| asia-southeast1 | asia-southeast1-a, asia-southeast1-b, asia-southeast1-c |

---

## Solution 3: Using GCP Console to Verify

### Check Subnetwork Region:

1. Go to [VPC Networks](https://console.cloud.google.com/networking/networks/list)
2. Click on your network (e.g., "default")
3. Find your subnetwork in the list
4. Check the **Region** column
5. Select a zone in the same region

### Example:
```
Network: default
Subnetworks:
  - default (us-west1) → Use zones: us-west1-a, us-west1-b, us-west1-c
  - default (us-east1) → Use zones: us-east1-b, us-east1-c, us-east1-d
  - default (europe-west1) → Use zones: europe-west1-b, europe-west1-c, europe-west1-d
```

---

## Solution 4: Create Subnetwork in Your Preferred Region

If you want to use a specific zone but don't have a subnetwork in that region:

### Option A: Use GCP Console
1. Go to [VPC Networks](https://console.cloud.google.com/networking/networks/list)
2. Click on your network
3. Click **"ADD SUBNET"**
4. Fill in details:
   - **Name**: my-subnet
   - **Region**: Select the region matching your desired zone
   - **IP address range**: e.g., 10.0.1.0/24
5. Click **"ADD"**
6. Use this new subnetwork when deploying VMs

### Option B: Use gcloud CLI
```bash
gcloud compute networks subnets create my-subnet \
  --network=default \
  --region=us-west1 \
  --range=10.0.1.0/24
```

---

## Understanding GCP Network Hierarchy

```
Google Cloud Project
│
├── Network (Global)
│   └── example: "default"
│       │
│       ├── Subnetwork (Regional)
│       │   └── Region: us-west1
│       │       ├── default (10.138.0.0/20)
│       │       └── Can be used in zones:
│       │           • us-west1-a
│       │           • us-west1-b
│       │           • us-west1-c
│       │
│       ├── Subnetwork (Regional)
│       │   └── Region: us-east1
│       │       ├── default (10.142.0.0/20)
│       │       └── Can be used in zones:
│       │           • us-east1-b
│       │           • us-east1-c
│       │           • us-east1-d
│       │
│       └── Firewall Rules (Global)
│
└── VM Instance (Zonal)
    └── Must be in a zone whose region has a subnetwork
```

---

## Validation Added in Latest Code

The backend now validates region/zone compatibility before running Terraform:

```python
# Extract region from zone
zone_region = '-'.join(req.zone.split('-')[:-1])  # us-west1-a → us-west1

# Extract region from subnetwork self-link
subnet_region = extract_from_selflink(req.subnetwork)  # → us-west1

# Validate they match
if zone_region != subnet_region:
    raise HTTPException(
        status_code=400,
        detail=f"Zone region '{zone_region}' doesn't match subnetwork region '{subnet_region}'"
    )
```

This prevents the Terraform error by catching the mismatch before deployment.

---

## Testing Your Fix

After applying the fix, test with this flow:

1. **Login to GCP**
2. **Select Project**: e.g., "my-project"
3. **Select Zone**: e.g., "us-west1-a"
   - The region dropdown should auto-update to "us-west1"
   - Subnetwork dropdown should auto-load subnetworks in us-west1
4. **Select Subnetwork**: Pick one from the list (all will be compatible)
5. **Fill other fields**
6. **Deploy VM**

Expected result: ✅ VM deploys successfully

---

## Other Common GCP Errors

### Error: "Quota exceeded"
**Solution**: Check your project quotas in GCP Console → IAM & Admin → Quotas

### Error: "The user does not have permission"
**Solution**: Ensure user has Compute Instance Admin role in the project

### Error: "Resource not found"
**Solution**: Verify the network/subnetwork exists and is spelled correctly

### Error: "Invalid machine type"
**Solution**: Machine types are zone-specific. Select a machine type available in your chosen zone.

---

## Getting Help

If the error persists:

1. **Check logs**:
   ```bash
   docker-compose logs -f app
   ```

2. **Verify configuration**:
   - Zone: `us-west1-a`
   - Extracted region: `us-west1`
   - Subnetwork: Contains `/regions/us-west1/`

3. **Test with default network**:
   Use the "default" network which typically has subnetworks in all regions

4. **Check GCP Console**:
   Manually try creating a VM with the same configuration in GCP Console to verify it works

---

## Summary

**Problem**: Zone region and subnetwork region don't match

**Quick Fix**: 
- Latest code automatically loads compatible subnetworks when you select a zone
- Pull latest code and refresh the page

**Manual Fix**: 
- Ensure zone and subnetwork are in the same region
- Zone `us-west1-a` needs subnetwork in region `us-west1`

**Prevention**: 
- Backend now validates before deployment
- Frontend auto-loads matching subnetworks
- Clear error messages guide you to the fix

The fix has been applied in the latest commit. Pull and test!
