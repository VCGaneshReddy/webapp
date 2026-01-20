# Multi-Cloud VM Deployment Portal

A web-based application to deploy virtual machines across AWS, Azure, and Google Cloud Platform (GCP) with unified authentication and management.

## Features

- **Multi-Cloud Support**: Deploy VMs to AWS, Azure, and GCP from a single interface
- **Authentication**:
  - AWS: IAM role-based authentication with STS AssumeRole
  - Azure: Azure AD authentication with service principal
  - GCP: Google OAuth2 authentication (user-based, not service account)
- **Multi-VM Management**: Create multiple VMs without overwriting existing ones
- **Terraform Integration**: Uses Terraform for infrastructure as code
- **Dynamic Resource Discovery**: Automatically lists available projects, networks, machine types, etc.

## Architecture

### Backend
- **FastAPI**: Python web framework
- **AWS SDK (boto3)**: AWS resource management
- **Azure SDK**: Azure resource management
- **Google Cloud SDK**: GCP resource management via OAuth2
- **Terraform**: Infrastructure provisioning

### Frontend
- **HTML/JavaScript**: Single-page application
- **Bootstrap 5**: UI framework

## Prerequisites

### System Requirements
- Python 3.8+
- Terraform 1.0+
- pip (Python package manager)

### Cloud Provider Setup

#### AWS Setup
1. Configure AWS credentials with appropriate permissions
2. Create IAM role `MultiCloudAccessRole` in target accounts
3. Set up trust relationship for cross-account access
4. Configure AWS SSO (optional, for fine-grained access control)

#### Azure Setup
1. Create an Azure AD App Registration
2. Create a service principal
3. Grant necessary permissions:
   - Subscription Reader
   - Resource Group Contributor
   - Virtual Machine Contributor
   - Network Contributor
4. Note down:
   - Tenant ID
   - Client ID
   - Client Secret

#### GCP Setup
1. Create a Google Cloud Project
2. Enable required APIs:
   - Compute Engine API
   - Cloud Resource Manager API
3. Create OAuth 2.0 credentials:
   - Go to Google Cloud Console → APIs & Services → Credentials
   - Create OAuth 2.0 Client ID (Web application)
   - Add authorized redirect URI: `http://localhost:8000/api/gcp/oauth2callback` (adjust for your domain)
   - Note down Client ID and Client Secret
4. Configure OAuth consent screen

## Installation

### 1. Clone the Repository
```bash
git clone https://github.com/DevOps1016/multi-cloud-service-terraform-python.git
cd multi-cloud-service-terraform-python
```

### 2. Install Python Dependencies
```bash
pip install -r requirements.txt
```

### 3. Install Terraform
```bash
# Ubuntu/Debian
wget -O- https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/hashicorp.list
sudo apt update && sudo apt install terraform

# macOS
brew install terraform

# Or download from https://www.terraform.io/downloads
```

### 4. Configure Environment Variables

Create a `.env` file in the project root:

```bash
# Azure Configuration
AZURE_TENANT_ID=your-tenant-id
AZURE_CLIENT_ID=your-client-id
AZURE_CLIENT_SECRET=your-client-secret
AZURE_SHARED_IMAGE_SUBSCRIPTION_ID=your-shared-image-subscription-id
AZURE_SHARED_IMAGE_RESOURCE_GROUP=your-resource-group
AZURE_SHARED_IMAGE_GALLERY=your-gallery-name

# AWS Configuration
AWS_REGION=us-west-2
AWS_SSO_INSTANCE_ARN=arn:aws:sso:::instance/ssoins-xxxxx
AWS_SSO_APP_OBJECT_ID=your-app-object-id

# GCP Configuration
GOOGLE_CLIENT_ID=your-google-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-google-client-secret
GOOGLE_REDIRECT_URI=http://localhost:8000/api/gcp/oauth2callback

# Application Configuration
SESSION_SECRET=your-strong-random-secret-key-here
TERRAFORM_BIN=/usr/bin/terraform
PORT=8000
```

Load environment variables:
```bash
export $(cat .env | xargs)
```

## Running the Application

### Development Mode

#### Using Uvicorn (Recommended)
```bash
cd backend
uvicorn unified_main:app --host 0.0.0.0 --port 8000 --reload
```

#### Using Python
```bash
cd backend
python unified_main.py
```

### Production Mode (Docker)

Build and run with Docker:
```bash
docker build -t multi-cloud-portal .
docker run -p 8000:8000 \
  -e AZURE_TENANT_ID=$AZURE_TENANT_ID \
  -e AZURE_CLIENT_ID=$AZURE_CLIENT_ID \
  -e AZURE_CLIENT_SECRET=$AZURE_CLIENT_SECRET \
  -e GOOGLE_CLIENT_ID=$GOOGLE_CLIENT_ID \
  -e GOOGLE_CLIENT_SECRET=$GOOGLE_CLIENT_SECRET \
  -e SESSION_SECRET=$SESSION_SECRET \
  multi-cloud-portal
```

### Access the Application
Open your browser and navigate to:
```
http://localhost:8000
```

## Usage Guide

### Deploying a VM

#### AWS Deployment
1. Select "AWS" from the Cloud Provider dropdown
2. Sign in with Azure AD (for RBAC)
3. Select AWS Account
4. Choose VPC, Subnet, and Security Group
5. Enter VM name
6. Select AMI (Amazon Machine Image)
7. Choose instance type
8. Create or select an SSH key pair
9. Click "Deploy VM"

#### Azure Deployment
1. Select "AZURE" from the Cloud Provider dropdown
2. Sign in with Azure AD
3. Select Subscription
4. Choose Resource Group
5. Select Virtual Network and Subnet
6. Choose Network Security Group
7. Select VM image from shared gallery
8. Choose VM size
9. Configure authentication (username/password)
10. Click "Deploy VM"

#### GCP Deployment
1. Select "GCP" from the Cloud Provider dropdown
2. Click "Login with Google"
3. Authorize the application to access your GCP resources
4. Select Project from your accessible projects
5. Choose Region and Zone
6. Select Network and Subnetwork
7. Enter VM name
8. Select Machine Type
9. Choose OS Image
10. (Optional) Add SSH public keys
11. (Optional) Add network tags
12. Click "Deploy VM"

### Multi-VM Support

The application now properly supports creating multiple VMs without overwriting existing ones:

- **AWS**: Uses Terraform's `for_each` to manage multiple instances in a map
- **Azure**: Each VM is created independently via Azure SDK
- **GCP**: Uses Terraform's `for_each` to manage multiple instances

Each VM gets a unique timestamped name (e.g., `myvm-20260109123456`) to avoid conflicts.

### Google OAuth Authentication

When you select GCP:
1. Click "Login with Google"
2. You'll be redirected to Google's OAuth consent screen
3. Sign in with your Google account
4. Grant permissions to the application
5. You'll be redirected back to the portal
6. The application will list all GCP projects you have access to

**Important Notes:**
- This uses your personal Google account, not a service account
- You'll see ALL projects where you have permissions
- You can switch between projects easily
- Your OAuth token is stored in your session (server-side)
- Token is automatically refreshed when expired

## Credential Configuration Steps

### AWS Credentials

#### Option 1: Environment Variables
```bash
export AWS_ACCESS_KEY_ID=your-access-key
export AWS_SECRET_ACCESS_KEY=your-secret-key
export AWS_SESSION_TOKEN=your-session-token  # If using temporary credentials
```

#### Option 2: AWS CLI Configuration
```bash
aws configure
# Enter your credentials when prompted
```

#### Option 3: IAM Role (EC2 Instance)
If running on EC2, attach an IAM role with appropriate permissions.

### Azure Credentials

Set environment variables:
```bash
export AZURE_TENANT_ID=your-tenant-id
export AZURE_CLIENT_ID=your-client-id
export AZURE_CLIENT_SECRET=your-client-secret
```

Or use Azure CLI:
```bash
az login
```

### GCP Credentials

For this application, you don't need to configure service account credentials manually. Instead:

1. **Set OAuth Client Credentials**:
   ```bash
   export GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
   export GOOGLE_CLIENT_SECRET=your-client-secret
   ```

2. **Use the Login Button**: When you select GCP in the UI, click "Login with Google" to authenticate

3. **Optional - For Terraform Only**: If you want to use `gcloud` CLI alongside:
   ```bash
   gcloud auth application-default login
   ```

## Troubleshooting

### Common Issues

#### "Not authenticated with Google" Error
- Make sure you clicked "Login with Google" after selecting GCP
- Check that your OAuth credentials are correctly configured
- Verify the redirect URI in Google Cloud Console matches your application URL

#### "Failed to list projects" Error
- Ensure your Google account has permissions to access GCP projects
- Check that Cloud Resource Manager API is enabled
- Verify your OAuth token hasn't expired (the app should auto-refresh)

#### Terraform Errors
- Check Terraform installation: `terraform --version`
- Verify environment variables are set correctly
- Review Terraform logs in `terraform/[cloud]/terraform.tfstate`

#### AWS AssumeRole Failures
- Verify the IAM role exists in the target account
- Check trust relationships allow your account to assume the role
- Ensure IAM permissions are correctly configured

#### Azure Authentication Issues
- Verify service principal credentials
- Check service principal has necessary RBAC roles
- Ensure subscription is active

### Logs

View application logs:
```bash
# Development mode
# Logs appear in the terminal

# Production mode (Docker)
docker logs multi-cloud-portal
```

Enable debug logging:
```python
# In backend/unified_main.py or backend/gcp_backend.py
logging.basicConfig(level=logging.DEBUG)
```

## Multi-VM State Management Fix

### Problem
Previously, when creating a second VM, the first VM would be deleted because Terraform state wasn't properly managing multiple resources.

### Solution
Updated all Terraform configurations to use `for_each` loops with VM maps:

**AWS** (`terraform/aws/main.tf`):
```hcl
resource "aws_instance" "vm" {
  for_each = var.vms
  ami      = each.value.ami_id
  # ... other configuration
}
```

**GCP** (`terraform/gcp/main.tf`):
```hcl
resource "google_compute_instance" "vm" {
  for_each     = var.vms
  name         = each.value.vm_name
  # ... other configuration
}
```

### How It Works
1. Each VM configuration is stored in a JSON file (`aws_vms.json` or `gcp_vms.json`)
2. The backend adds new VMs to the map without removing existing ones
3. Terraform's `for_each` creates/manages each VM independently
4. Unique timestamped names prevent conflicts

## Security Considerations

1. **Secrets Management**: 
   - Never commit `.env` file to version control
   - Use Azure Key Vault, AWS Secrets Manager, or GCP Secret Manager in production
   - Rotate credentials regularly

2. **Network Security**:
   - Use HTTPS in production (configure reverse proxy like nginx)
   - Implement proper firewall rules
   - Use private subnets for VMs when possible

3. **Authentication**:
   - Enable MFA for cloud provider accounts
   - Use least-privilege access principles
   - Regularly audit access permissions

4. **OAuth Security**:
   - Keep OAuth client secret secure
   - Use HTTPS for redirect URIs in production
   - Implement CSRF protection (handled by session middleware)

## Development

### Project Structure
```
.
├── backend/
│   ├── unified_main.py          # Main FastAPI application
│   ├── gcp_backend.py           # GCP-specific backend logic
│   ├── main.py                  # AWS backend (legacy)
│   ├── main_azure.py            # Azure backend (legacy)
│   └── requirements.txt         # Backend dependencies
├── frontend/
│   └── static/
│       └── unified_index.html   # Main UI
├── terraform/
│   ├── aws/
│   │   ├── main.tf
│   │   ├── variables.tf
│   │   └── outputs.tf
│   ├── azure/
│   │   └── main.tf
│   └── gcp/
│       ├── main.tf
│       ├── variables.tf
│       ├── outputs.tf
│       └── backend.tf
├── requirements.txt             # Python dependencies
└── README.md                    # This file
```

### Contributing
1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Test thoroughly
5. Submit a pull request

## API Documentation

Once the application is running, access the automatic API documentation:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

### Key Endpoints

#### GCP Endpoints
- `GET /api/gcp/auth/login` - Initiate Google OAuth login
- `GET /api/gcp/auth/status` - Check authentication status
- `POST /api/gcp/auth/logout` - Logout from Google
- `GET /api/gcp/projects` - List accessible GCP projects
- `GET /api/gcp/zones` - List zones in a project
- `GET /api/gcp/networks` - List VPC networks
- `GET /api/gcp/subnetworks` - List subnetworks
- `GET /api/gcp/machine-types` - List available machine types
- `GET /api/gcp/images` - List available OS images
- `POST /api/gcp/deploy-vm` - Deploy a VM

#### AWS Endpoints
- `GET /accounts/aws` - List AWS accounts
- `GET /vpcs/aws` - List VPCs
- `GET /subnets/aws` - List subnets
- `POST /deploy` - Deploy AWS VM

#### Azure Endpoints
- `GET /api/azure/subscriptions` - List subscriptions
- `GET /api/azure/resource-groups` - List resource groups
- `GET /api/azure/vnets` - List virtual networks
- `POST /api/azure/deploy-vm` - Deploy Azure VM

## License

[Specify your license here]

## Support

For issues or questions:
- Create an issue on GitHub
- Contact: [Your contact information]
