# Google OAuth Setup Guide for Multi-Project Access

This guide explains how to generate OAuth 2.0 credentials that allow users to access **ALL their GCP projects** (not limited to a single project or service account).

## Why OAuth Instead of Service Account?

**Service Account Limitations:**
- ❌ Service account only has access to projects where it was explicitly granted permissions
- ❌ Requires creating service account in each project
- ❌ Requires downloading and managing JSON key files
- ❌ Users cannot see their own projects, only what the service account can access

**OAuth User Authentication Benefits:**
- ✅ User logs in with their own Google account
- ✅ Automatically sees ALL projects they have access to
- ✅ No need to create service accounts
- ✅ No JSON key file management
- ✅ Uses user's existing GCP permissions
- ✅ Token automatically refreshes

---

## Step-by-Step OAuth Setup

### Step 1: Create a GCP Project for the OAuth Application

You need **ONE** GCP project to host the OAuth configuration. This is NOT the project where VMs will be deployed - it's just for the OAuth setup.

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Click on the project dropdown at the top
3. Click **"New Project"**
4. Enter project details:
   - **Project Name**: `multi-cloud-portal-oauth` (or any name you prefer)
   - **Organization**: Select your organization (if applicable)
   - **Location**: Choose appropriate location
5. Click **"Create"**

> **Note**: You only create this project ONCE. All users will use the same OAuth credentials from this project to access their own projects.

---

### Step 2: Enable Required APIs

In the OAuth project you just created:

1. Go to **APIs & Services → Library**
2. Search and enable the following APIs:
   
   **a) Cloud Resource Manager API**
   - Search: "Cloud Resource Manager API"
   - Click on it
   - Click **"Enable"**
   - This allows listing all projects the user has access to

   **b) Compute Engine API**
   - Search: "Compute Engine API"
   - Click on it
   - Click **"Enable"**
   - This allows creating and managing VMs

   **c) Identity and Access Management (IAM) API** (Optional but recommended)
   - Search: "Identity and Access Management (IAM) API"
   - Click on it
   - Click **"Enable"**

> **Important**: These APIs are enabled in the OAuth project ONLY. Users don't need to enable APIs in their own projects - the OAuth application will access their projects using their credentials.

---

### Step 3: Configure OAuth Consent Screen

This screen is what users see when they log in.

1. Go to **APIs & Services → OAuth consent screen**
2. Select **User Type**:
   - **Internal**: If all users are within your Google Workspace organization (recommended for enterprises)
   - **External**: If users can be from any Google account (use this for broader access)
3. Click **"Create"**

4. Fill in **OAuth consent screen** details:

   **App Information:**
   - **App name**: `Multi-Cloud VM Portal` (or your preferred name)
   - **User support email**: Select your email from dropdown
   - **App logo**: (Optional) Upload a logo

   **App domain** (Optional but recommended):
   - **Application home page**: `https://your-domain.com` or `http://localhost:8000` for testing
   - **Application privacy policy link**: (Optional)
   - **Application terms of service link**: (Optional)

   **Authorized domains**:
   - Add your domain (e.g., `your-company.com`)
   - For testing: leave empty or add `localhost`

   **Developer contact information**:
   - Enter your email address

5. Click **"Save and Continue"**

6. **Scopes** screen:
   - Click **"Add or Remove Scopes"**
   - Search and add the following scopes:
     
     ```
     https://www.googleapis.com/auth/cloud-platform
     https://www.googleapis.com/auth/compute
     openid
     https://www.googleapis.com/auth/userinfo.email
     https://www.googleapis.com/auth/userinfo.profile
     ```
   
   - What each scope does:
     - `cloud-platform`: Full access to all GCP services
     - `compute`: Compute Engine access (VM management)
     - `openid`: User identity
     - `userinfo.email`: User's email address
     - `userinfo.profile`: User's profile information

7. Click **"Save and Continue"**

8. **Test users** (Only if you selected "External"):
   - Click **"Add Users"**
   - Add email addresses of users who can test the app
   - Click **"Add"**
   - Note: Once published, any Google account can use it

9. Click **"Save and Continue"**

10. Review the summary and click **"Back to Dashboard"**

> **For Production**: Click "Publish App" to make it available to all users. If you don't publish, only test users can log in.

---

### Step 4: Create OAuth 2.0 Credentials

Now create the actual OAuth client ID and secret:

1. Go to **APIs & Services → Credentials**
2. Click **"Create Credentials"** at the top
3. Select **"OAuth client ID"**

4. Configure OAuth client:
   - **Application type**: Select **"Web application"**
   - **Name**: `Multi-Cloud Portal` (or any descriptive name)

5. **Authorized JavaScript origins**:
   - Click **"Add URI"**
   - For local testing: `http://localhost:8000`
   - For production: `https://your-production-domain.com`
   - Example: `https://multicloud.your-company.com`

6. **Authorized redirect URIs**:
   - Click **"Add URI"**
   - **CRITICAL**: This must match exactly what's in your application
   - For local testing: `http://localhost:8000/api/gcp/oauth2callback`
   - For production: `https://your-production-domain.com/api/gcp/oauth2callback`
   
   > **Important**: The path `/api/gcp/oauth2callback` is defined in the backend code and must match exactly.

7. Click **"Create"**

8. **Save Your Credentials**:
   A popup will appear with your credentials:
   
   ```
   Your Client ID
   1234567890-abcdefghijklmnopqrstuvwxyz123456.apps.googleusercontent.com
   
   Your Client Secret
   GOCSPX-AbCdEfGhIjKlMnOpQrStUvWxYz
   ```

   - Click **"Download JSON"** to save a backup
   - Or copy these values - you'll need them for the `.env` file

---

### Step 5: Configure Your Application

Now configure the application with your OAuth credentials:

1. **Copy the environment template**:
   ```bash
   cd /path/to/multi-cloud-service-terraform-python
   cp .env.template .env
   ```

2. **Edit the `.env` file**:
   ```bash
   nano .env
   # or use your preferred editor
   ```

3. **Add your OAuth credentials**:
   ```bash
   # GCP Configuration
   GOOGLE_CLIENT_ID=1234567890-abcdefghijklmnopqrstuvwxyz123456.apps.googleusercontent.com
   GOOGLE_CLIENT_SECRET=GOCSPX-AbCdEfGhIjKlMnOpQrStUvWxYz
   GOOGLE_REDIRECT_URI=http://localhost:8000/api/gcp/oauth2callback
   ```

   > **For Production**: Update `GOOGLE_REDIRECT_URI` to your production domain

4. **Save the file**

5. **Load the environment variables**:
   ```bash
   # Method 1: Using the start script (recommended)
   ./start.sh
   
   # Method 2: Manual
   export $(cat .env | grep -v '^#' | xargs)
   cd backend
   uvicorn unified_main:app --host 0.0.0.0 --port 8000 --reload
   ```

---

## How It Works: User Flow

### 1. User Selects GCP
```
User opens application → Selects "GCP" from dropdown
```

### 2. User Clicks "Login with Google"
```
Application redirects to Google OAuth consent screen
```

### 3. Google OAuth Consent Screen
```
┌─────────────────────────────────────────────────────┐
│  Multi-Cloud VM Portal wants to:                    │
│                                                     │
│  ✓ View and manage your Google Cloud projects      │
│  ✓ Create and manage Compute Engine VMs            │
│  ✓ See your email address                          │
│                                                     │
│  User sees which Google account to use:             │
│  • user@company.com                                 │
│  • personal@gmail.com                               │
│                                                     │
│  [Cancel]                        [Allow]            │
└─────────────────────────────────────────────────────┘
```

### 4. User Authorizes
```
User clicks "Allow" → Google generates OAuth tokens
```

### 5. Application Gets Access
```
Application receives:
• Access Token: Short-lived token for API calls
• Refresh Token: Long-lived token to get new access tokens
• User Info: Email, name, etc.
```

### 6. User Sees ALL Their Projects
```
Application calls: projects.list()
Response: ALL projects where user has ANY permission

Example for user john@company.com:
• dev-project-123
• prod-project-456
• test-project-789
• team-shared-project
• personal-sandbox

The user sees ALL of these, not just one!
```

---

## Project Access Explained

### How Users Get Access to Projects

Users see projects in the portal based on their **existing GCP IAM permissions**. You don't need to configure anything special in the OAuth setup for this to work.

**Example Scenarios:**

#### Scenario 1: Developer with Multiple Projects
```
User: developer@company.com

Existing GCP Permissions:
• Project "dev-env" → Owner role
• Project "staging" → Editor role
• Project "prod" → Viewer role (read-only)

What they see in portal:
✓ dev-env (can create VMs)
✓ staging (can create VMs)
✓ prod (can view but not create VMs)
```

#### Scenario 2: Manager with Organization Access
```
User: manager@company.com

Existing GCP Permissions:
• Organization → Viewer role at org level

What they see in portal:
✓ ALL projects in the organization (hundreds/thousands)
✓ Can view resources
✗ Cannot create VMs (unless specific project permissions granted)
```

#### Scenario 3: New User with No Access
```
User: newuser@company.com

Existing GCP Permissions:
• (none)

What they see in portal:
✓ Can log in successfully
✗ No projects listed
✗ Message: "No projects found. Contact your administrator."
```

### Granting Users Access to Projects

To allow a user to create VMs in a project, grant them IAM permissions **in GCP Console** (NOT in this application):

1. Go to [IAM & Admin](https://console.cloud.google.com/iam-admin/iam)
2. Select the project
3. Click **"Grant Access"**
4. Enter the user's email: `user@company.com`
5. Select role(s):
   - **Compute Instance Admin (v1)** - For VM management
   - **Compute Network Admin** - For network management
   - **Editor** - For broader permissions
6. Click **"Save"**

The user will immediately see this project in the portal on their next login or page refresh.

---

## Testing Your Setup

### Test 1: Verify OAuth Credentials
```bash
# Start the application
./start.sh

# You should see in the logs:
# INFO:     GCP backend routes registered
# INFO:     Uvicorn running on http://0.0.0.0:8000
```

### Test 2: Test Login Flow
1. Open browser: `http://localhost:8000`
2. Select **"GCP"** from Cloud Provider dropdown
3. Click **"Login with Google"**
4. You should be redirected to Google's OAuth consent screen
5. Sign in with your Google account
6. Click **"Allow"** to grant permissions
7. You should be redirected back to the application
8. Check the UI - it should say: "Logged in as: your-email@example.com"

### Test 3: Verify Project Listing
After logging in:
1. The **"Project"** dropdown should be enabled
2. Click on it - you should see ALL projects you have access to
3. If you see projects, OAuth is working correctly!

### Test 4: Test with Multiple Users
1. Have a colleague log in with their Google account
2. They should see THEIR projects, not yours
3. This confirms proper user isolation

---

## Common Issues and Solutions

### Issue 1: "Redirect URI Mismatch" Error
```
Error: redirect_uri_mismatch
```

**Solution:**
1. Check your `.env` file: `GOOGLE_REDIRECT_URI=http://localhost:8000/api/gcp/oauth2callback`
2. Go to GCP Console → Credentials
3. Edit your OAuth client
4. Verify "Authorized redirect URIs" contains EXACTLY: `http://localhost:8000/api/gcp/oauth2callback`
5. Note: No trailing slash, exact path

### Issue 2: "Access Blocked: This app is not verified"
```
Google hasn't verified this app
```

**Solution:**
- For testing: Click "Advanced" → "Go to Multi-Cloud Portal (unsafe)"
- For production: Submit app for verification or publish as "Internal" (if using Google Workspace)

### Issue 3: No Projects Listed
```
User logs in successfully but sees no projects
```

**Solution:**
1. Verify the user has access to at least one GCP project
2. Check IAM permissions in GCP Console
3. Ensure Cloud Resource Manager API is enabled
4. Check browser console for API errors

### Issue 4: "User not authenticated" Error
```
Error: Not authenticated with Google. Please login first.
```

**Solution:**
1. Clear browser cookies
2. Log out and log in again
3. Check that session middleware is configured in backend
4. Verify `SESSION_SECRET` is set in `.env`

---

## Security Best Practices

### For Production Deployment

1. **Use HTTPS**:
   - Change redirect URI to `https://your-domain.com/api/gcp/oauth2callback`
   - Update `GOOGLE_REDIRECT_URI` in `.env`
   - Update in GCP Console → Credentials

2. **Rotate Secrets Regularly**:
   - Generate new OAuth client credentials every 90 days
   - Update `.env` file
   - Restart application

3. **Restrict Access**:
   - For internal apps, use "Internal" user type in OAuth consent screen
   - For external apps, carefully review who can access

4. **Monitor Usage**:
   - Check OAuth consent screen analytics in GCP Console
   - Monitor API usage and quotas

5. **Secure Session Storage**:
   - For production, use Redis or database instead of in-memory storage
   - Set strong `SESSION_SECRET` in `.env`

---

## Frequently Asked Questions

### Q: Do I need to create OAuth credentials for each project?
**A:** No! You create OAuth credentials ONCE in a single project. All users use these same credentials to access their own projects.

### Q: Can users access projects they don't have permission for?
**A:** No. The OAuth token inherits the user's existing GCP IAM permissions. Users only see and can access projects they already have permission for.

### Q: What happens when a user leaves the organization?
**A:** When a user's Google account is disabled, they automatically lose access to the application. No additional configuration needed.

### Q: Can I limit which projects users can access?
**A:** Yes, but this is done through GCP IAM, not OAuth. Remove the user's IAM permissions on specific projects in GCP Console, and they won't see those projects in the portal.

### Q: How long do OAuth tokens last?
**A:** Access tokens last about 1 hour. Refresh tokens last indefinitely (until revoked). The application automatically refreshes expired tokens.

### Q: What if I change the OAuth client credentials?
**A:** Update the `.env` file with new credentials and restart the application. All users will need to log in again.

---

## Summary

**Key Takeaways:**

1. ✅ Create OAuth credentials in **ONE** GCP project
2. ✅ Enable Cloud Resource Manager API and Compute Engine API
3. ✅ Configure OAuth consent screen with required scopes
4. ✅ Create OAuth 2.0 client with correct redirect URI
5. ✅ Add credentials to `.env` file
6. ✅ Users log in with their Google account and see ALL their projects
7. ✅ No service account JSON files needed
8. ✅ No per-project configuration required

**The OAuth approach means:**
- One-time setup by admin
- Users automatically see all their accessible projects
- Seamless experience for users
- Secure authentication using Google's infrastructure

---

## Next Steps

After completing OAuth setup:

1. **Test the login flow** with your own account
2. **Invite test users** to verify multi-user access
3. **Deploy a test VM** to confirm end-to-end functionality
4. **Review logs** for any errors or issues
5. **Plan production deployment** with HTTPS and proper domain

For detailed deployment instructions, see:
- `SETUP_GUIDE.md` - Comprehensive setup guide
- `ARCHITECTURE.md` - Technical architecture details
- `README.md` - Quick start guide
