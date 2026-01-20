# Azure AD Configuration for GCP Workload Identity Federation

## Overview

To use Azure AD tokens with GCP Workload Identity Federation, the Azure AD application needs to be configured to issue tokens with the correct audience claim that matches the GCP Workload Identity Pool.

## Problem

By default, Azure AD ID tokens have the audience (`aud`) claim set to the Azure AD Client ID. However, GCP WIF expects the audience to match the Workload Identity Pool resource name:

```
//iam.googleapis.com/projects/{PROJECT_NUMBER}/locations/global/workloadIdentityPools/{POOL_ID}/providers/{PROVIDER_ID}
```

## Solution: Configure Azure AD App to Expose an API

### Step 1: Expose an API in Azure AD

1. Go to [Azure Portal](https://portal.azure.com)
2. Navigate to **Azure Active Directory** → **App registrations**
3. Select your application (Client ID: `464dee32-de0e-427d-a8a0-ebdb533d16a3`)
4. Click **Expose an API** in the left menu

### Step 2: Set Application ID URI

There are two approaches:

#### Approach A: Use Default API URI (Recommended for Initial Testing)

1. Click **+ Add** next to "Application ID URI"
2. Use the default: `api://{CLIENT_ID}`
   - Example: `api://464dee32-de0e-427d-a8a0-ebdb533d16a3`
3. Click **Save**

#### Approach B: Use Custom GCP WIF Audience (Advanced)

1. Click **+ Add** next to "Application ID URI"
2. Enter the GCP WIF audience (requires custom domain verification):
   ```
   api://iam.googleapis.com/projects/673775515982/locations/global/workloadIdentityPools/azure-ad-pools/providers/azure-ad-provider
   ```
3. Click **Save**

**Note**: Custom URIs require domain verification in Azure AD. For testing, use Approach A.

### Step 3: Add a Scope

1. Click **+ Add a scope**
2. Fill in the details:
   - **Scope name**: `GCP.Access` or `default`
   - **Who can consent**: Admins and users
   - **Admin consent display name**: Access GCP via Workload Identity Federation
   - **Admin consent description**: Allows the application to access GCP resources using Azure AD credentials
   - **User consent display name**: Access GCP resources
   - **User consent description**: Allows you to access GCP resources using your Azure AD credentials
   - **State**: Enabled
3. Click **Add scope**

### Step 4: Update Application Code (if needed)

The application will automatically use the new scope. No code changes required if using the default `api://{CLIENT_ID}` approach.

## Alternative Solution: Configure GCP WIF to Accept Azure AD Tokens

Instead of changing the Azure AD configuration, you can configure GCP WIF to accept Azure AD's default token audience.

### Update GCP Workload Identity Provider Attribute Mapping

```bash
gcloud iam workload-identity-pools providers update-oidc azure-ad-provider \
  --project=your-project-id \
  --location=global \
  --workload-identity-pool=azure-ad-pools \
  --attribute-condition="assertion.aud=='464dee32-de0e-427d-a8a0-ebdb533d16a3' && assertion.tid=='0ebb1a0c-09ec-4dc1-8ca0-80453cd7fabe'"
```

This tells GCP WIF to accept tokens where:
- Audience (`aud`) = Azure AD Client ID
- Tenant ID (`tid`) = Your Azure AD Tenant ID

### Verify the Configuration

```bash
gcloud iam workload-identity-pools providers describe azure-ad-provider \
  --project=your-project-id \
  --location=global \
  --workload-identity-pool=azure-ad-pools
```

## Recommended Approach

**For immediate testing**, use the GCP WIF configuration update (Alternative Solution above) because:
1. ✅ No Azure AD changes required
2. ✅ Works with existing ID tokens
3. ✅ Faster to implement
4. ✅ Doesn't require admin consent for new scopes

**For production**, consider:
- Configuring Azure AD to expose an API for better security
- Using managed identities where possible
- Implementing proper token validation

## Testing

After applying either solution:

1. Restart the application:
   ```bash
   docker-compose down
   docker-compose build --no-cache
   docker-compose up
   ```

2. Sign in with Azure AD

3. Select GCP cloud provider

4. Check logs for successful token exchange:
   ```
   INFO:gcp_wif:Successfully exchanged Azure AD token for GCP federated token
   ```

## Troubleshooting

### Error: "The audience in ID Token does not match the expected audience"

**Cause**: GCP WIF is expecting a different audience than what Azure AD provides.

**Solution**: Apply the GCP WIF configuration update shown in the "Alternative Solution" section above.

### Error: "Invalid attribute condition"

**Cause**: The attribute condition in GCP WIF provider is incorrect.

**Solution**: Verify your Azure AD Tenant ID and Client ID in the attribute condition.

### Error: "Failed to exchange Azure AD token for GCP token"

**Cause**: Multiple possible causes - check the detailed error message.

**Solutions**:
1. Verify GCP WIF Pool and Provider exist
2. Check IAM permissions are granted
3. Verify attribute mappings are correct
4. Check attribute condition includes your tenant ID and client ID

## Additional Resources

- [Azure AD App Registration Guide](https://docs.microsoft.com/en-us/azure/active-directory/develop/quickstart-register-app)
- [GCP Workload Identity Federation](https://cloud.google.com/iam/docs/workload-identity-federation)
- [OAuth 2.0 Token Exchange (RFC 8693)](https://datatracker.ietf.org/doc/html/rfc8693)
