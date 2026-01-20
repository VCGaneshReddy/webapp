# Fixing Google OAuth "Access Blocked" Error (Error 403)

## The Problem

When trying to log in with Google, you see:

```
Sign in with Google
Access blocked: Multi-Cloud VM Portal has not completed the Google verification process

Multi-Cloud VM Portal has not completed the Google verification process. The app is currently being tested, and can only be accessed by developer-approved testers.

Error 403: access_denied
```

## Why This Happens

Your OAuth app is in **Testing mode** and your email is not added as a test user. Google restricts testing apps to only allow pre-approved email addresses.

---

## Solution: Two Options

### Option 1: Add Your Email as Test User (Quick Fix - Recommended for Testing)

This is the fastest solution for development and testing.

#### Steps:

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Select your OAuth project (the one where you created OAuth credentials)
3. Navigate to: **APIs & Services → OAuth consent screen**
4. Scroll down to **"Test users"** section
5. Click **"+ ADD USERS"**
6. Enter your email address: `siva.konda@bilvantis.io`
7. Click **"Save"**
8. Wait 1-2 minutes for changes to propagate
9. Try logging in again

**Important:** You can add multiple test users (up to 100):
- Add all team members who need to test the app
- Each email must be added individually
- Changes take effect within 1-2 minutes

#### Screenshot Guide:
```
OAuth consent screen page
├── App information
├── App domain
├── Scopes
└── Test users  ← Click "ADD USERS" here
    ├── user1@example.com
    ├── user2@example.com
    └── [+ ADD USERS] button
```

---

### Option 2: Publish the App (For Production Use)

If you want anyone with a Google account to be able to log in, publish the app.

#### Steps:

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Navigate to: **APIs & Services → OAuth consent screen**
3. Click **"PUBLISH APP"** button at the top
4. Confirm by clicking **"CONFIRM"**

#### Important Notes:

**For External Users:**
- Publishing makes the app available to ANY Google account
- Google will show a warning: "This app isn't verified" (this is normal for new apps)
- Users can click "Advanced" → "Go to Multi-Cloud VM Portal (unsafe)" to proceed

**For Internal Users (Google Workspace):**
- If you selected "Internal" user type during setup, the app is automatically available to all users in your organization
- No verification needed
- No warning messages

**App Verification (Optional):**
- For production apps, submit for Google verification to remove the warning
- Verification takes 4-6 weeks
- Required only if you want to remove the "unverified" warning
- See: https://support.google.com/cloud/answer/9110914

---

## Step-by-Step: Complete Fix

### 1. Check Current Status

Go to **APIs & Services → OAuth consent screen** and check:
- **Publishing status**: Is it "Testing" or "In production"?
- **User type**: Is it "External" or "Internal"?
- **Test users**: How many users are listed?

### 2. Decide on Solution

**If you're just testing/developing:**
- Use Option 1: Add yourself as a test user
- Quick and simple
- No verification needed

**If deploying for team/organization:**
- If you have Google Workspace: Use "Internal" user type
- If external users: Publish the app (Option 2)

### 3. Apply the Fix

Follow Option 1 or Option 2 steps above.

### 4. Clear Browser Cache (Important!)

After making changes:
1. Clear your browser cache and cookies for Google accounts
2. Or use Incognito/Private browsing mode
3. Try logging in again

### 5. Verify It Works

1. Open your application: `http://localhost:8000`
2. Select "GCP" from cloud provider dropdown
3. Click "Login with Google"
4. You should now see the normal Google login screen
5. After authorizing, you should be redirected back to the app

---

## Common Issues and Solutions

### Issue 1: Still Getting Error After Adding Test User

**Solution:**
- Wait 2-3 minutes for changes to propagate
- Clear browser cache and cookies
- Try in Incognito/Private mode
- Verify you added the exact email address you're using to log in

### Issue 2: "This app isn't verified" Warning

**This is NORMAL** for unpublished apps. Two options:

**Option A - Bypass the warning (for testing):**
1. Click "Advanced" at the bottom
2. Click "Go to Multi-Cloud VM Portal (unsafe)"
3. This is safe if you trust your own application

**Option B - Get verified (for production):**
1. Submit app for verification in Google Cloud Console
2. Takes 4-6 weeks
3. Only needed if you want to remove the warning

### Issue 3: "Invalid redirect URI" Error

**Solution:**
Make sure redirect URI in GCP Console matches exactly:
- Local: `http://localhost:8000/api/gcp/oauth2callback`
- Production: `https://your-domain.com/api/gcp/oauth2callback`
- No trailing slashes
- Exact path match required

### Issue 4: Wrong Email Address

**Problem:**
You added `user@example.com` as test user, but trying to log in with `user@different.com`

**Solution:**
- Add the exact email you're using to log in
- Email addresses are case-sensitive
- Include the full email with domain

---

## For Your Specific Case

Based on your error message, here's what to do:

### Quick Fix (5 minutes):

```bash
# 1. Go to Google Cloud Console
https://console.cloud.google.com/

# 2. Navigate to APIs & Services → OAuth consent screen

# 3. Add your email as test user:
- Click "+ ADD USERS"
- Enter: siva.konda@bilvantis.io
- Click "Save"

# 4. Wait 2 minutes

# 5. Clear browser cache or use Incognito mode

# 6. Try logging in again at:
http://localhost:8000
```

### Alternative: Use Internal User Type (If You Have Google Workspace)

If `bilvantis.io` is a Google Workspace domain:

1. Go to **APIs & Services → OAuth consent screen**
2. If you can change user type to "Internal":
   - Click "BACK TO DASHBOARD"
   - Click "MAKE INTERNAL" (if available)
   - This makes the app available to ALL users in your organization
   - No test users needed
   - No verification needed

---

## Verification Status Explained

### Testing Mode (Current State):
```
Status: Testing
- Only test users can log in
- Up to 100 test users
- No expiration
- Good for development
```

### Published Mode:
```
Status: In production
- Anyone with Google account can log in
- Shows "unverified" warning (unless verified)
- Good for production with known users
```

### Verified Mode:
```
Status: In production + Verified
- Anyone with Google account can log in
- No warnings shown
- Requires Google's verification process
- Good for public production apps
```

---

## Testing After Fix

After adding yourself as a test user, test the flow:

1. **Login Test:**
   ```
   http://localhost:8000
   → Select GCP
   → Click "Login with Google"
   → Should see Google login (no error)
   → Enter email: siva.konda@bilvantis.io
   → Enter password
   → Click "Allow"
   → Should redirect back to app
   ```

2. **Verify Projects Load:**
   - After successful login, the "Project" dropdown should show your GCP projects
   - If you see projects, OAuth is working correctly!

3. **Test VM Deployment:**
   - Select a project
   - Fill in VM details
   - Deploy a test VM

---

## Summary

**Your issue:** OAuth app is in Testing mode, and your email is not a test user.

**Quick fix:** Add `siva.konda@bilvantis.io` as a test user in OAuth consent screen.

**Time:** 2-3 minutes

**Steps:**
1. GCP Console → APIs & Services → OAuth consent screen
2. Scroll to "Test users" → Click "+ ADD USERS"
3. Enter your email → Save
4. Wait 1-2 minutes
5. Clear browser cache
6. Try login again

**For production:** Click "PUBLISH APP" to allow any Google user to log in.

---

## Additional Resources

- [Google OAuth Consent Screen Docs](https://support.google.com/cloud/answer/10311615)
- [OAuth Verification Process](https://support.google.com/cloud/answer/9110914)
- [OAuth Best Practices](https://cloud.google.com/docs/authentication/best-practices-applications)

Need help? Check the detailed setup guide in `OAUTH_SETUP_GUIDE.md` or the troubleshooting guide in `DOCKER_TROUBLESHOOTING.md`.
