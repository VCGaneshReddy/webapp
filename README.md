# multi-cloud-service-terraform-python

A comprehensive web-based application to deploy and manage virtual machines across AWS, Azure, and Google Cloud Platform (GCP) from a unified interface with **Unified Single Sign-On (SSO)** using Azure Entra ID.

## 🚀 Features

- **Multi-Cloud Support**: Deploy VMs to AWS, Azure, and GCP
- **Unified Authentication**: 
  - **Azure Entra ID (OIDC)**: Single sign-on for all three clouds (Recommended)
  - **AWS**: STS AssumeRoleWithWebIdentity via Azure AD federation
  - **Azure**: Native access (same tenant)
  - **GCP**: Workload Identity Federation using Azure AD tokens
  - **Fallback**: Google OAuth2 for GCP (backward compatibility)
- **Multi-VM Support**: Create multiple VMs without overwriting existing ones
- **Dynamic Resource Discovery**: Auto-list projects, networks, and machine types
- **Terraform Integration**: Infrastructure as code for all deployments

## 🎯 Key Highlights

### Unified Single Sign-On Architecture

```
User → Azure Entra ID (OIDC) → JWT Token
  ├─ Azure: Native (same tenant, direct access)
  ├─ AWS: STS AssumeRoleWithWebIdentity (federation) 
  └─ GCP: Workload Identity Federation (token exchange)
```

**Benefits:**
- ✅ Single sign-on across all three cloud providers
- ✅ No need for separate cloud-specific credentials
- ✅ Centralized identity and access management
- ✅ Enhanced security with federated identity
- ✅ Automatic token refresh and session management

### Google Cloud Platform Implementation
- ✅ **User-based Google Login** (not service account)
- ✅ **Flexible OAuth Configuration**: Enter credentials directly in UI or use environment variables
- ✅ Lists **ALL projects** user has access to
- ✅ OAuth2 authentication with automatic token refresh
- ✅ Full resource enumeration (networks, subnets, machine types, etc.)
- ✅ **Enhanced Machine Type Selection**: Organized by series with CPU/memory details
- ✅ **Firewall Rules Management**: View and apply existing firewall rules
- ✅ **External IP Control**: Toggle external IP assignment per VM
- ✅ Terraform-based VM deployment

### Multi-VM Fix
- ✅ Fixed issue where creating a second VM would delete the first
- ✅ Uses Terraform `for_each` for proper state management
- ✅ Each VM gets a unique timestamped name
- ✅ Works across all cloud providers (AWS, Azure, GCP)

## 📋 Quick Start

### Prerequisites
- Python 3.8+
- Terraform 1.0+
- Cloud provider accounts (AWS/Azure/GCP)

### Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/DevOps1016/multi-cloud-service-terraform-python.git
   cd multi-cloud-service-terraform-python
   ```

2. **Configure credentials**
   ```bash
   cp .env.template .env
   # Edit .env with your credentials
   nano .env
   ```

3. **Run the application**
   ```bash
   ./start.sh
   ```

4. **Access the portal**
   Open http://localhost:8000 in your browser

## 🔑 Credential Setup

### Unified SSO with Azure Entra ID (Recommended)

This is the recommended approach for production deployments as it provides unified authentication across all clouds.

1. **Configure Azure AD Application** (see [GCP_WIF_SETUP_GUIDE.md](GCP_WIF_SETUP_GUIDE.md) for details)
   - Register application in Azure AD
   - Configure redirect URIs
   - Create client secret
   - Note Tenant ID, Client ID, and Client Secret

2. **Set up GCP Workload Identity Federation** (see [GCP_WIF_SETUP_GUIDE.md](GCP_WIF_SETUP_GUIDE.md))
   - Create Workload Identity Pool in GCP
   - Configure Azure AD as external IdP
   - Grant IAM permissions
   - (Optional) Set up service account impersonation

3. **Configure AWS Federation** (if needed)
   - Set up IAM OIDC provider pointing to Azure AD
   - Create IAM role with trust policy for Azure AD
   - Configure AssumeRoleWithWebIdentity

4. **Update `.env` file**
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
   GCP_SERVICE_ACCOUNT_EMAIL=your-sa@project.iam.gserviceaccount.com
   ```

### Alternative: Individual Cloud Authentication

For development or if unified SSO is not configured:

#### Google Cloud Platform (GCP) - OAuth Fallback

You have two options for configuring GCP OAuth credentials:

##### Option 1: Enter Credentials in the UI (Recommended for users)
1. Select **"GCP"** from the Cloud Provider dropdown
2. Enter your **OAuth Client ID** and **Client Secret** directly in the form
3. Click **"Login with Google"** to authenticate

#### Option 2: Use Environment Variables (Recommended for deployments)
1. **Create OAuth 2.0 Credentials**:
   - Go to [Google Cloud Console](https://console.cloud.google.com/)
   - Navigate to: APIs & Services → Credentials
   - Create OAuth 2.0 Client ID (Web application)
   - Add authorized redirect URI: `http://localhost:8000/api/gcp/oauth2callback`
   - Copy Client ID and Client Secret to `.env`

2. **Enable Required APIs**:
   - Compute Engine API
   - Cloud Resource Manager API

3. **Configure OAuth Consent Screen**:
   - Set up consent screen for your application
   - Add test users if needed

### AWS
Set up IAM role with cross-account access. See [SETUP_GUIDE.md](SETUP_GUIDE.md) for details.

### Azure
Create service principal with required permissions. See [SETUP_GUIDE.md](SETUP_GUIDE.md) for details.

## 📖 Usage

### Using Unified SSO (Recommended)

1. Click **"Sign In with Azure AD"** (top right)
2. Complete Azure AD authentication
3. Select cloud provider (AWS, Azure, or GCP)
4. For GCP: Projects automatically load via Workload Identity Federation
5. Configure and deploy VMs across any cloud

### Deploying a GCP VM with Unified SSO

1. Ensure you're signed in with Azure AD (button at top right)
2. Select **"GCP"** from Cloud Provider dropdown
3. Status will show "Azure AD authenticated. GCP access ready via Workload Identity Federation."
4. Select **Project** from your accessible projects (loaded automatically)
5. Choose **Region** and **Zone**
6. Select **Network** and **Subnetwork**
7. Enter **VM Name**
8. Select **Machine Type** (organized by series with CPU/memory details)
9. Select **OS Image**
10. (Optional) Configure **Disk Size**
11. (Optional) Add **Network Tags** for firewall rules
12. (Optional) Select **Firewall Rules** to apply
13. (Optional) Add **SSH Public Key**
14. Toggle **External IP** assignment (enabled by default)
15. Click **"Deploy VM"**

### Deploying a GCP VM with Google OAuth (Fallback)

1. Select **"GCP"** from Cloud Provider dropdown
2. Enter **OAuth Client ID** and **Client Secret** (if not set in environment variables)
3. Click **"Login with Google"** button
4. Sign in with your Google account
5. Authorize the application
6. Select **Project** from your accessible projects
7. Choose **Region** and **Zone**
8. Select **Network** and **Subnetwork**
9. Enter **VM Name**
10. Select **Machine Type** (organized by series with CPU/memory details)
11. Select **OS Image**
12. (Optional) Configure **Disk Size**
13. (Optional) Add **Network Tags** for firewall rules
14. (Optional) Select **Firewall Rules** to apply
15. (Optional) Add **SSH Public Key**
16. Toggle **External IP** assignment (enabled by default)
17. Click **"Deploy VM"**

### New GCP Features

#### Machine Type Selection
Machine types are now organized by series with detailed information:
- **General Purpose** (N1, N2, N2D, E2): Balanced price/performance
- **Compute-Optimized** (C2, C2D, C3): High CPU performance
- **Memory-Optimized** (M1, M2, M3): High memory workloads
- **Scale-out** (T2A, T2D): Cost-effective for scale-out workloads

Each option shows vCPUs and memory for easy selection.

#### Firewall Rules
- View all firewall rules in your project
- Select rules to apply their network tags to your VM
- Rules display direction and priority information

#### External IP Control
- Toggle to enable/disable external IP assignment
- Enabled by default for internet access
- Disable for internal-only VMs to enhance security

### Creating Multiple VMs

The application now properly supports multiple VMs:
- Each VM gets a unique timestamped name (e.g., `myvm-20260109123456`)
- Terraform manages each VM independently using `for_each`
- Creating a new VM **DOES NOT** delete existing VMs
- Works for all cloud providers

## 🐳 Docker Deployment

```bash
# Using Docker Compose
docker-compose up -d

# Using Docker directly
docker build -t multi-cloud-portal .
docker run -p 8000:8000 --env-file .env multi-cloud-portal
```

## 📚 Documentation

- **[SETUP_GUIDE.md](SETUP_GUIDE.md)**: Comprehensive setup and configuration guide
- **[API Docs](http://localhost:8000/docs)**: Interactive API documentation (when running)
- **[ReDoc](http://localhost:8000/redoc)**: Alternative API documentation

## 🏗️ Architecture

```
┌─────────────┐
│   Browser   │
│  (Frontend) │
└──────┬──────┘
       │
       ▼
┌─────────────────────────────┐
│      FastAPI Backend        │
├─────────────────────────────┤
│  - unified_main.py          │
│  - gcp_backend.py (OAuth2)  │
│  - AWS/Azure handlers       │
└───────┬─────────────────────┘
        │
        ▼
┌───────────────────────────────┐
│   Cloud Provider APIs         │
├───────────────────────────────┤
│  - AWS (boto3 + STS)          │
│  - Azure (SDK + AAD)          │
│  - GCP (Google API + OAuth2)  │
└───────────────────────────────┘
        │
        ▼
┌───────────────────────────────┐
│        Terraform              │
├───────────────────────────────┤
│  - terraform/aws/             │
│  - terraform/azure/           │
│  - terraform/gcp/             │
└───────────────────────────────┘
```

## 🔒 Security

- OAuth tokens stored in server-side sessions
- Automatic token refresh for GCP
- Environment variables for secrets
- HTTPS recommended for production
- RBAC-based access control

## 🤝 Contributing

Contributions are welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Test thoroughly
5. Submit a pull request

## 📝 License

[Specify your license]

## 🐛 Troubleshooting

### "Not authenticated with Google"
- Click "Login with Google" after selecting GCP
- Check OAuth credentials in `.env`
- Verify redirect URI matches in Google Cloud Console

### "Failed to list projects"
- Ensure Cloud Resource Manager API is enabled
- Check your Google account has project access
- Verify OAuth token hasn't expired

### Terraform errors
- Check Terraform installation: `terraform --version`
- Verify environment variables are set
- Review logs in `terraform/[cloud]/`

For more troubleshooting, see [SETUP_GUIDE.md](SETUP_GUIDE.md).

## 📧 Support

For issues or questions, please create an issue on GitHub.
