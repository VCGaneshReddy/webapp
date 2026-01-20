# GCP Workload Identity Federation Setup Guide

This guide explains how to configure Google Cloud Platform (GCP) Workload Identity Federation to enable unified Single Sign-On (SSO) using Azure Entra ID (formerly Azure AD) for multi-cloud access.

## Overview

Workload Identity Federation allows you to access GCP resources using Azure AD credentials without managing service account keys. The architecture works as follows:

```
User → Azure Entra ID (OIDC) → JWT Token
  ├─ Azure: Native (same tenant, direct access)
  ├─ AWS: STS AssumeRoleWithWebIdentity (federation)
  └─ GCP: Workload Identity Federation (token exchange)
```

## Prerequisites

1. **Azure AD Configuration**
   - Azure AD tenant with administrative access
   - Azure AD application registration with OIDC configured
   - Client ID and Client Secret from Azure AD app

2. **GCP Requirements**
   - GCP project with administrative access
   - Permissions to create Workload Identity Pools and Providers
   - Permissions to manage IAM policies
   - `gcloud` CLI installed and configured

3. **Application Setup**
   - Multi-Cloud Portal application running
   - Backend configured with Azure AD credentials

## Step 1: Configure Azure AD Application

1. **Register Application in Azure AD**
   ```bash
   # Navigate to Azure Portal → Azure Active Directory → App registrations
   # Click "New registration"
   ```

2. **Configure Redirect URIs**
   - Add redirect URI: `http://localhost:8000/auth/callback` (development)
   - Add redirect URI: `https://your-domain.com/auth/callback` (production)

3. **Create Client Secret**
   - Go to "Certificates & secrets"
   - Create new client secret
   - **Save the secret value immediately** (it won't be shown again)

4. **Configure API Permissions**
   - Add Microsoft Graph permissions:
     - `openid`
     - `profile`
     - `email`
     - `offline_access`
   - Grant admin consent if required

5. **Note Configuration Values**
   ```
   AZURE_TENANT_ID=<your-tenant-id>
   AZURE_CLIENT_ID=<your-client-id>
   AZURE_CLIENT_SECRET=<your-client-secret>
   ```

## Step 2: Create GCP Workload Identity Pool

1. **Enable Required APIs**
   ```bash
   gcloud services enable iamcredentials.googleapis.com
   gcloud services enable sts.googleapis.com
   gcloud services enable cloudresourcemanager.googleapis.com
   ```

2. **Get Your Project Number**
   ```bash
   export PROJECT_ID="your-gcp-project-id"
   export PROJECT_NUMBER=$(gcloud projects describe $PROJECT_ID --format="value(projectNumber)")
   echo "Project Number: $PROJECT_NUMBER"
   ```

3. **Create Workload Identity Pool**
   ```bash
   gcloud iam workload-identity-pools create azure-ad-pool \
     --project=$PROJECT_ID \
     --location=global \
     --display-name="Azure AD Pool" \
     --description="Workload Identity Pool for Azure AD federation"
   ```

4. **Verify Pool Creation**
   ```bash
   gcloud iam workload-identity-pools list \
     --project=$PROJECT_ID \
     --location=global
   ```

## Step 3: Create Workload Identity Provider

1. **Configure Provider for Azure AD**
   ```bash
   export AZURE_TENANT_ID="your-azure-tenant-id"
   
   gcloud iam workload-identity-pools providers create-oidc azure-ad-provider \
     --project=$PROJECT_ID \
     --location=global \
     --workload-identity-pool=azure-ad-pool \
     --display-name="Azure AD Provider" \
     --attribute-mapping="google.subject=assertion.sub,attribute.email=assertion.email,attribute.name=assertion.name,attribute.oid=assertion.oid" \
     --attribute-condition="assertion.tid=='$AZURE_TENANT_ID'" \
     --issuer-uri="https://login.microsoftonline.com/$AZURE_TENANT_ID/v2.0"
   ```

2. **Verify Provider Creation**
   ```bash
   gcloud iam workload-identity-pools providers list \
     --project=$PROJECT_ID \
     --location=global \
     --workload-identity-pool=azure-ad-pool
   ```

## Step 4: Configure IAM Permissions

### Option A: Direct Access (User-based)

Grant IAM permissions directly to federated identities:

```bash
# Allow all users from Azure AD tenant to access GCP
gcloud projects add-iam-policy-binding $PROJECT_ID \
  --role=roles/compute.admin \
  --member="principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/azure-ad-pool/attribute.tid/$AZURE_TENANT_ID"

# Allow specific user by email
gcloud projects add-iam-policy-binding $PROJECT_ID \
  --role=roles/compute.admin \
  --member="principal://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/azure-ad-pool/subject/<azure-ad-user-oid>"
```

### Option B: Service Account Impersonation (Recommended)

1. **Create Service Account**
   ```bash
   gcloud iam service-accounts create multi-cloud-portal-sa \
     --project=$PROJECT_ID \
     --display-name="Multi-Cloud Portal Service Account" \
     --description="Service account for multi-cloud portal via WIF"
   ```

2. **Grant Permissions to Service Account**
   ```bash
   export SA_EMAIL="multi-cloud-portal-sa@$PROJECT_ID.iam.gserviceaccount.com"
   
   gcloud projects add-iam-policy-binding $PROJECT_ID \
     --member="serviceAccount:$SA_EMAIL" \
     --role=roles/compute.admin
   
   gcloud projects add-iam-policy-binding $PROJECT_ID \
     --member="serviceAccount:$SA_EMAIL" \
     --role=roles/compute.networkAdmin
   ```

3. **Allow Azure AD Users to Impersonate Service Account**
   ```bash
   # Allow all users from Azure AD tenant
   gcloud iam service-accounts add-iam-policy-binding $SA_EMAIL \
     --project=$PROJECT_ID \
     --role=roles/iam.workloadIdentityUser \
     --member="principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/azure-ad-pool/attribute.tid/$AZURE_TENANT_ID"
   
   # Or allow specific user
   gcloud iam service-accounts add-iam-policy-binding $SA_EMAIL \
     --project=$PROJECT_ID \
     --role=roles/iam.workloadIdentityUser \
     --member="principal://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/azure-ad-pool/subject/<azure-ad-user-oid>"
   ```

## Step 5: Configure Application

Update your `.env` file with the WIF configuration:

```bash
# Azure AD Configuration
AZURE_TENANT_ID=your-tenant-id
AZURE_CLIENT_ID=your-client-id
AZURE_CLIENT_SECRET=your-client-secret
AZURE_REDIRECT_URI=http://localhost:8000/auth/callback

# GCP Workload Identity Federation
GCP_PROJECT_NUMBER=123456789012
GCP_WIF_POOL_ID=azure-ad-pool
GCP_WIF_PROVIDER_ID=azure-ad-provider

# Optional: If using service account impersonation
GCP_SERVICE_ACCOUNT_EMAIL=multi-cloud-portal-sa@your-project.iam.gserviceaccount.com
```

## Step 6: Test the Configuration

1. **Start the Application**
   ```bash
   cd /path/to/multi-cloud-portal
   ./start.sh
   ```

2. **Test Azure AD Login**
   - Navigate to `http://localhost:8000`
   - Click "Sign In with Azure AD"
   - Complete the Azure AD login flow
   - Verify successful authentication

3. **Test GCP Access**
   - Select "GCP" from cloud provider dropdown
   - Verify projects list loads (using federated token)
   - Try deploying a VM
   - Check that resources are created successfully

4. **Check Token Exchange**
   ```bash
   # Check WIF status endpoint
   curl http://localhost:8000/api/gcp/wif/status
   ```

## Troubleshooting

### Issue: "Token exchange failed"

**Possible Causes:**
- Workload Identity Pool or Provider not configured correctly
- Azure AD token missing required claims
- Attribute mapping incorrect

**Solution:**
```bash
# Verify pool and provider exist
gcloud iam workload-identity-pools describe azure-ad-pool \
  --project=$PROJECT_ID \
  --location=global

# Check provider configuration
gcloud iam workload-identity-pools providers describe azure-ad-provider \
  --project=$PROJECT_ID \
  --location=global \
  --workload-identity-pool=azure-ad-pool
```

### Issue: "Permission denied" when accessing GCP resources

**Possible Causes:**
- IAM permissions not granted correctly
- Service account impersonation not configured
- Wrong principal identifier in IAM binding

**Solution:**
```bash
# Check IAM policy bindings
gcloud projects get-iam-policy $PROJECT_ID \
  --flatten="bindings[].members" \
  --filter="bindings.members:*workloadIdentityPools*"

# For service account impersonation
gcloud iam service-accounts get-iam-policy $SA_EMAIL \
  --project=$PROJECT_ID
```

### Issue: "Attribute condition not satisfied"

**Possible Causes:**
- Azure AD tenant ID in token doesn't match condition
- Token claims missing required attributes

**Solution:**
```bash
# Update attribute condition
gcloud iam workload-identity-pools providers update-oidc azure-ad-provider \
  --project=$PROJECT_ID \
  --location=global \
  --workload-identity-pool=azure-ad-pool \
  --attribute-condition="assertion.tid=='$AZURE_TENANT_ID'"
```

### Issue: "Failed to impersonate service account"

**Possible Causes:**
- Service account doesn't have required permissions
- Workload Identity User role not granted to federated identity

**Solution:**
```bash
# Grant Workload Identity User role
gcloud iam service-accounts add-iam-policy-binding $SA_EMAIL \
  --project=$PROJECT_ID \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/azure-ad-pool/attribute.tid/$AZURE_TENANT_ID"
```

## Security Best Practices

1. **Use HTTPS in Production**
   - Always use HTTPS for redirect URIs in production
   - Secure session cookies with `secure` flag

2. **Restrict Access**
   - Use attribute conditions to limit which Azure AD users can federate
   - Grant minimum required IAM permissions
   - Use service account impersonation for better control

3. **Monitor Access**
   - Enable Cloud Audit Logs for IAM and Compute Engine
   - Monitor federated identity usage
   - Set up alerts for unusual activity

4. **Token Management**
   - Configure appropriate token expiry times
   - Implement token refresh logic
   - Clear tokens on logout

5. **Credential Protection**
   - Never commit `.env` file to version control
   - Rotate Azure AD client secrets regularly
   - Use Azure Key Vault or GCP Secret Manager for production

## Advanced Configuration

### Multiple GCP Projects

To enable access to multiple GCP projects:

1. **Create WIF Pool in Each Project** (or use organization-level pool)
2. **Grant IAM Permissions in Each Project**
   ```bash
   for PROJECT in project1 project2 project3; do
     gcloud projects add-iam-policy-binding $PROJECT \
       --role=roles/compute.admin \
       --member="principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/azure-ad-pool/attribute.tid/$AZURE_TENANT_ID"
   done
   ```

### Conditional Access

Restrict access based on user attributes:

```bash
# Allow only specific email domain
gcloud iam workload-identity-pools providers update-oidc azure-ad-provider \
  --project=$PROJECT_ID \
  --location=global \
  --workload-identity-pool=azure-ad-pool \
  --attribute-condition="assertion.tid=='$AZURE_TENANT_ID' && assertion.email.endsWith('@yourdomain.com')"
```

### Custom Attribute Mapping

Map additional Azure AD claims:

```bash
gcloud iam workload-identity-pools providers update-oidc azure-ad-provider \
  --project=$PROJECT_ID \
  --location=global \
  --workload-identity-pool=azure-ad-pool \
  --attribute-mapping="google.subject=assertion.sub,attribute.email=assertion.email,attribute.department=assertion.extension_department,attribute.groups=assertion.groups"
```

## References

- [GCP Workload Identity Federation Documentation](https://cloud.google.com/iam/docs/workload-identity-federation)
- [Azure AD OIDC Documentation](https://docs.microsoft.com/en-us/azure/active-directory/develop/v2-protocols-oidc)
- [GCP IAM Best Practices](https://cloud.google.com/iam/docs/best-practices)
- [RFC 8693: OAuth 2.0 Token Exchange](https://datatracker.ietf.org/doc/html/rfc8693)

## Support

For issues or questions:
- Check application logs for detailed error messages
- Review GCP Cloud Audit Logs
- Verify Azure AD sign-in logs
- Create an issue on GitHub repository
