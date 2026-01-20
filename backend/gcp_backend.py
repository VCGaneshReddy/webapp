#!/usr/bin/env python3
"""
GCP Backend Module for Multi-Cloud Portal
Provides GCP-specific functionality including OAuth2 authentication,
project listing, resource enumeration, and VM deployment.
Supports both Google OAuth and Azure AD Workload Identity Federation.
"""

from fastapi import APIRouter, HTTPException, Query, Request, Depends
from fastapi.responses import RedirectResponse, JSONResponse
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
import os
import json
import subprocess
import logging
from datetime import datetime, timezone
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request as GoogleRequest
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import traceback

logger = logging.getLogger(__name__)

# Import GCP WIF module if available
try:
    from gcp_wif import get_gcp_token_from_azure_session
    GCP_WIF_AVAILABLE = True
except ImportError:
    logger.warning("GCP WIF module not available - falling back to Google OAuth only")
    GCP_WIF_AVAILABLE = False
    get_gcp_token_from_azure_session = None

# OAuth 2.0 configuration - fallback to environment variables if not provided by user
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8000/api/gcp/oauth2callback")
SCOPES = [
    'https://www.googleapis.com/auth/cloud-platform',
    'https://www.googleapis.com/auth/compute',
    'openid',
    'https://www.googleapis.com/auth/userinfo.email',
    'https://www.googleapis.com/auth/userinfo.profile'
]

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TERRAFORM_BIN = os.getenv("TERRAFORM_BIN", "/usr/bin/terraform")

# Error message truncation limits
ERROR_MESSAGE_MAX_LENGTH = 1000
ERROR_MESSAGE_PREFIX_LENGTH = 500
ERROR_MESSAGE_SUFFIX_LENGTH = 500

# GCP image families - common Linux and Windows images
GCP_IMAGE_FAMILIES = [
    {"family": "debian-11", "project": "debian-cloud", "label": "Debian 11"},
    {"family": "debian-12", "project": "debian-cloud", "label": "Debian 12"},
    {"family": "ubuntu-2004-lts", "project": "ubuntu-os-cloud", "label": "Ubuntu 20.04 LTS"},
    {"family": "ubuntu-2204-lts", "project": "ubuntu-os-cloud", "label": "Ubuntu 22.04 LTS"},
    {"family": "ubuntu-2404-lts-amd64", "project": "ubuntu-os-cloud", "label": "Ubuntu 24.04 LTS"},
    {"family": "centos-stream-9", "project": "centos-cloud", "label": "CentOS Stream 9"},
    {"family": "rhel-8", "project": "rhel-cloud", "label": "Red Hat Enterprise Linux 8"},
    {"family": "rhel-9", "project": "rhel-cloud", "label": "Red Hat Enterprise Linux 9"},
    {"family": "rocky-linux-8", "project": "rocky-linux-cloud", "label": "Rocky Linux 8"},
    {"family": "rocky-linux-9", "project": "rocky-linux-cloud", "label": "Rocky Linux 9"},
    {"family": "windows-2019", "project": "windows-cloud", "label": "Windows Server 2019"},
    {"family": "windows-2022", "project": "windows-cloud", "label": "Windows Server 2022"},
]

router = APIRouter()

# In-memory session storage (in production, use Redis or database)
# TODO: For production deployment, implement persistent session storage
# Example: Use Redis with redis-py or a database table for sessions
oauth_sessions: Dict[str, Dict[str, Any]] = {}


class OAuthCredentials(BaseModel):
    client_id: str
    client_secret: str


class FirewallRuleRequest(BaseModel):
    project: str
    name: str
    description: Optional[str] = ""
    direction: str = "INGRESS"
    action: str = "allow"
    priority: int = 1000
    protocol: str
    ports: Optional[str] = None
    source_ranges: List[str] = ["0.0.0.0/0"]
    target_tags: List[str] = []
    network: str = "default"


class DeployVMRequest(BaseModel):
    project: str
    zone: str
    vm_name: str
    machine_type: str
    image_family: str
    image_project: str
    network: str
    subnetwork: str
    disk_size: int = 20
    disk_type: str = "pd-balanced"
    tags: List[str] = []
    external_ip: bool = True
    firewall_rules: List[str] = []


def get_oauth_config_from_session(request: Request) -> Dict[str, str]:
    """Get OAuth client ID and secret from session or environment."""
    # First try to get from session (user-provided)
    client_id = request.session.get("gcp_client_id")
    client_secret = request.session.get("gcp_client_secret")
    
    # Fallback to environment variables
    if not client_id:
        client_id = GOOGLE_CLIENT_ID
    if not client_secret:
        client_secret = GOOGLE_CLIENT_SECRET
    
    return {
        "client_id": client_id,
        "client_secret": client_secret
    }


def get_credentials_from_session(request: Request) -> Optional[Credentials]:
    """Extract Google OAuth credentials from session."""
    session_id = request.session.get("gcp_session_id")
    if not session_id or session_id not in oauth_sessions:
        return None
    
    session_data = oauth_sessions[session_id]
    creds_info = session_data.get("credentials")
    if not creds_info:
        return None
    
    creds = Credentials(
        token=creds_info.get("token"),
        refresh_token=creds_info.get("refresh_token"),
        token_uri=creds_info.get("token_uri"),
        client_id=creds_info.get("client_id"),
        client_secret=creds_info.get("client_secret"),
        scopes=creds_info.get("scopes")
    )
    
    # Refresh token if expired
    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(GoogleRequest())
            # Update stored credentials
            oauth_sessions[session_id]["credentials"] = {
                "token": creds.token,
                "refresh_token": creds.refresh_token,
                "token_uri": creds.token_uri,
                "client_id": creds.client_id,
                "client_secret": creds.client_secret,
                "scopes": creds.scopes
            }
        except Exception as e:
            logger.error(f"Failed to refresh token: {e}")
            return None
    
    return creds


def require_gcp_auth(request: Request) -> Credentials:
    """Dependency to require GCP authentication.
    
    This function supports two authentication methods:
    1. Google OAuth (legacy/fallback)
    2. Azure AD Workload Identity Federation (preferred)
    """
    # First, try to get credentials from Google OAuth (legacy method)
    creds = get_credentials_from_session(request)
    if creds:
        return creds
    
    # Second, try to get credentials from Azure AD WIF (if available)
    if GCP_WIF_AVAILABLE and get_gcp_token_from_azure_session:
        try:
            gcp_token_data = get_gcp_token_from_azure_session(request)
            
            if gcp_token_data:
                # Create Credentials object from WIF token
                creds = Credentials(token=gcp_token_data["access_token"])
                return creds
        except Exception as e:
            logger.error(f"Failed to get GCP token from Azure AD: {e}")
    
    # No valid authentication found
    raise HTTPException(
        status_code=401, 
        detail="Not authenticated with GCP. Please login with Google OAuth or Azure AD."
    )


@router.post("/auth/set-credentials")
async def set_oauth_credentials(request: Request, credentials: OAuthCredentials):
    """Store OAuth credentials in session for user-provided credentials.
    
    Security Note: These credentials are stored in the session store without encryption.
    For production deployments:
    1. Use HTTPS to protect credentials in transit
    2. Configure secure session middleware with strong secret keys
    3. Consider implementing session encryption for sensitive data
    4. Use Redis or database-backed sessions instead of in-memory storage
    5. Implement session timeout and proper cleanup
    """
    if not credentials.client_id or not credentials.client_secret:
        raise HTTPException(status_code=400, detail="Both client_id and client_secret are required")
    
    # Store in session (consider encryption for production)
    request.session["gcp_client_id"] = credentials.client_id
    request.session["gcp_client_secret"] = credentials.client_secret
    
    logger.info("OAuth credentials stored in session")
    return {"status": "success", "message": "OAuth credentials stored successfully"}


@router.get("/auth/login")
async def gcp_login(request: Request):
    """Initiate Google OAuth2 login flow."""
    oauth_config = get_oauth_config_from_session(request)
    
    if not oauth_config["client_id"] or not oauth_config["client_secret"]:
        raise HTTPException(
            status_code=500,
            detail="Google OAuth not configured. Please provide OAuth Client ID and Secret."
        )
    
    # Create OAuth flow with user-provided or environment credentials
    flow = Flow.from_client_config(
        {
            "web": {
                "client_id": oauth_config["client_id"],
                "client_secret": oauth_config["client_secret"],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [REDIRECT_URI]
            }
        },
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI
    )
    
    authorization_url, state = flow.authorization_url(
        access_type='offline',
        include_granted_scopes='true',
        prompt='consent'  # Force consent to get refresh token
    )
    
    # Store state in session
    request.session["gcp_oauth_state"] = state
    
    return RedirectResponse(url=authorization_url)


@router.get("/oauth2callback")
async def oauth2callback(request: Request, code: str = Query(...), state: str = Query(...)):
    """Handle OAuth2 callback from Google."""
    # Verify state
    stored_state = request.session.get("gcp_oauth_state")
    if not stored_state or stored_state != state:
        raise HTTPException(status_code=400, detail="Invalid state parameter")
    
    oauth_config = get_oauth_config_from_session(request)
    
    # Exchange code for credentials
    flow = Flow.from_client_config(
        {
            "web": {
                "client_id": oauth_config["client_id"],
                "client_secret": oauth_config["client_secret"],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [REDIRECT_URI]
            }
        },
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI,
        state=state
    )
    
    try:
        flow.fetch_token(code=code)
        credentials = flow.credentials
        
        # Get user info
        user_info_service = build('oauth2', 'v2', credentials=credentials)
        user_info = user_info_service.userinfo().get().execute()
        
        # Store credentials in session
        session_id = f"gcp_{user_info.get('id')}_{datetime.now(timezone.utc).timestamp()}"
        oauth_sessions[session_id] = {
            "credentials": {
                "token": credentials.token,
                "refresh_token": credentials.refresh_token,
                "token_uri": credentials.token_uri,
                "client_id": credentials.client_id,
                "client_secret": credentials.client_secret,
                "scopes": credentials.scopes
            },
            "user_info": user_info
        }
        
        request.session["gcp_session_id"] = session_id
        request.session["gcp_user_email"] = user_info.get("email")
        
        # Redirect back to main page
        return RedirectResponse(url="/")
        
    except Exception as e:
        logger.exception("OAuth callback failed")
        raise HTTPException(status_code=500, detail=f"OAuth failed: {str(e)}")


def get_gcp_access_token(request: Request) -> Optional[str]:
    """Get GCP access token from either Google OAuth or Azure AD WIF.
    
    Returns:
        Access token string or None if not authenticated
    """
    # Try Google OAuth first
    creds = get_credentials_from_session(request)
    if creds and creds.token:
        return creds.token
    
    # Try Azure AD WIF (if available)
    if GCP_WIF_AVAILABLE and get_gcp_token_from_azure_session:
        try:
            gcp_token_data = get_gcp_token_from_azure_session(request)
            
            if gcp_token_data:
                return gcp_token_data.get("access_token")
        except Exception as e:
            logger.error(f"Failed to get GCP token from Azure AD: {e}")
    
    return None


@router.get("/auth/status")
async def auth_status(request: Request):
    """Check GCP authentication status."""
    # Check Google OAuth
    creds = get_credentials_from_session(request)
    if creds:
        user_email = request.session.get("gcp_user_email")
        return {
            "authenticated": True,
            "method": "google_oauth",
            "user_email": user_email
        }
    
    # Check Azure AD WIF (if available)
    if GCP_WIF_AVAILABLE and get_gcp_token_from_azure_session:
        try:
            gcp_token_data = get_gcp_token_from_azure_session(request)
            
            if gcp_token_data:
                user_info = request.session.get("user", {})
                return {
                    "authenticated": True,
                    "method": "azure_ad_wif",
                    "user_email": user_info.get("email"),
                    "expires_at": gcp_token_data.get("expires_at")
                }
        except Exception as e:
            logger.error(f"Error checking Azure AD WIF status: {e}")
    
    return {
        "authenticated": False,
        "method": None
    }


@router.post("/auth/logout")
async def gcp_logout(request: Request):
    """Logout from GCP."""
    session_id = request.session.get("gcp_session_id")
    if session_id and session_id in oauth_sessions:
        del oauth_sessions[session_id]
    
    request.session.pop("gcp_session_id", None)
    request.session.pop("gcp_user_email", None)
    request.session.pop("gcp_oauth_state", None)
    
    return {"status": "logged out"}


@router.get("/projects")
async def list_projects(request: Request, creds: Credentials = Depends(require_gcp_auth)):
    """List all GCP projects accessible to the user."""
    try:
        service = build('cloudresourcemanager', 'v1', credentials=creds)
        projects = []
        page_token = None
        
        while True:
            response = service.projects().list(
                pageToken=page_token,
                filter='lifecycleState:ACTIVE'
            ).execute()
            
            projects.extend(response.get('projects', []))
            page_token = response.get('nextPageToken')
            
            if not page_token:
                break
        
        return [
            {
                "id": p.get("projectId"),
                "name": p.get("name"),
                "number": p.get("projectNumber")
            }
            for p in projects
        ]
        
    except HttpError as e:
        logger.exception("Failed to list projects")
        raise HTTPException(status_code=500, detail=f"Failed to list projects: {str(e)}")


@router.get("/zones")
async def list_zones(
    request: Request,
    project: str = Query(...),
    region: Optional[str] = Query(None),
    creds: Credentials = Depends(require_gcp_auth)
):
    """List all zones in a GCP project, optionally filtered by region."""
    try:
        service = build('compute', 'v1', credentials=creds)
        result = service.zones().list(project=project).execute()
        
        zones = result.get('items', [])
        filtered_zones = []
        
        for z in zones:
            if z.get("status") != "UP":
                continue
            
            # Extract region name from self-link or region field
            region_value = z.get("region", "")
            if region_value:
                # Handle self-link format: https://www.googleapis.com/compute/v1/projects/{project}/regions/{region}
                region_name = region_value.split('/')[-1] if '/' in region_value else region_value
            else:
                region_name = ""
            
            filtered_zones.append({
                "name": z.get("name"),
                "description": z.get("description"),
                "status": z.get("status"),
                "region": region_name
            })
        
        # If region is specified, filter zones to only those in that region
        if region:
            filtered_zones = [z for z in filtered_zones if z["region"] == region]
        
        return filtered_zones
        
    except HttpError as e:
        logger.exception("Failed to list zones")
        raise HTTPException(status_code=500, detail=f"Failed to list zones: {str(e)}")


@router.get("/networks")
async def list_networks(
    request: Request,
    project: str = Query(...),
    creds: Credentials = Depends(require_gcp_auth)
):
    """List all VPC networks in a GCP project."""
    try:
        service = build('compute', 'v1', credentials=creds)
        result = service.networks().list(project=project).execute()
        
        networks = result.get('items', [])
        return [
            {
                "id": n.get("id"),
                "name": n.get("name"),
                "selfLink": n.get("selfLink"),
                "autoCreateSubnetworks": n.get("autoCreateSubnetworks")
            }
            for n in networks
        ]
        
    except HttpError as e:
        logger.exception("Failed to list networks")
        raise HTTPException(status_code=500, detail=f"Failed to list networks: {str(e)}")


@router.get("/subnetworks")
async def list_subnetworks(
    request: Request,
    project: str = Query(...),
    region: str = Query(...),
    creds: Credentials = Depends(require_gcp_auth)
):
    """List all subnetworks in a specific region."""
    try:
        service = build('compute', 'v1', credentials=creds)
        result = service.subnetworks().list(
            project=project,
            region=region
        ).execute()
        
        subnetworks = result.get('items', [])
        return [
            {
                "id": s.get("id"),
                "name": s.get("name"),
                "selfLink": s.get("selfLink"),
                "ipCidrRange": s.get("ipCidrRange"),
                "network": s.get("network")
            }
            for s in subnetworks
        ]
        
    except HttpError as e:
        logger.exception("Failed to list subnetworks")
        raise HTTPException(status_code=500, detail=f"Failed to list subnetworks: {str(e)}")


@router.get("/firewall-rules")
async def list_firewall_rules(
    request: Request,
    project: str = Query(...),
    creds: Credentials = Depends(require_gcp_auth)
):
    """List all firewall rules in a GCP project."""
    try:
        service = build('compute', 'v1', credentials=creds)
        result = service.firewalls().list(project=project).execute()
        
        firewalls = result.get('items', [])
        return [
            {
                "id": f.get("id"),
                "name": f.get("name"),
                "network": f.get("network"),
                "direction": f.get("direction"),
                "priority": f.get("priority"),
                "targetTags": f.get("targetTags", [])
            }
            for f in firewalls
        ]
        
    except HttpError as e:
        logger.exception("Failed to list firewall rules")
        raise HTTPException(status_code=500, detail=f"Failed to list firewall rules: {str(e)}")


@router.post("/create-firewall-rule")
async def create_firewall_rule(
    request: Request,
    req: FirewallRuleRequest,
    creds: Credentials = Depends(require_gcp_auth)
):
    """Create a new firewall rule in GCP."""
    try:
        service = build('compute', 'v1', credentials=creds)
        
        # Build the firewall rule configuration
        firewall_body = {
            "name": req.name,
            "description": req.description or f"Created via Multi-Cloud Portal",
            "network": f"projects/{req.project}/global/networks/{req.network}",
            "direction": req.direction,
            "priority": req.priority,
            "targetTags": req.target_tags if req.target_tags else [],
            "sourceRanges": req.source_ranges if req.direction == "INGRESS" else [],
        }
        
        # Add allowed or denied based on action
        if req.action == "allow":
            allowed = []
            if req.protocol == "all":
                allowed.append({"IPProtocol": "all"})
            elif req.protocol == "icmp":
                allowed.append({"IPProtocol": "icmp"})
            else:
                protocol_rule = {"IPProtocol": req.protocol}
                if req.ports:
                    protocol_rule["ports"] = [req.ports]
                allowed.append(protocol_rule)
            firewall_body["allowed"] = allowed
        else:
            denied = []
            if req.protocol == "all":
                denied.append({"IPProtocol": "all"})
            elif req.protocol == "icmp":
                denied.append({"IPProtocol": "icmp"})
            else:
                protocol_rule = {"IPProtocol": req.protocol}
                if req.ports:
                    protocol_rule["ports"] = [req.ports]
                denied.append(protocol_rule)
            firewall_body["denied"] = denied
        
        logger.info(f"Creating firewall rule: {req.name} in project {req.project}")
        logger.debug(f"Firewall rule body: {firewall_body}")
        
        # Create the firewall rule
        operation = service.firewalls().insert(
            project=req.project,
            body=firewall_body
        ).execute()
        
        logger.info(f"Firewall rule creation operation: {operation.get('name')}")
        
        return {
            "status": "success",
            "name": req.name,
            "operation": operation.get("name"),
            "message": f"Firewall rule '{req.name}' is being created"
        }
        
    except HttpError as e:
        logger.exception("Failed to create firewall rule")
        error_detail = str(e)
        if hasattr(e, 'content'):
            try:
                error_detail = json.loads(e.content).get('error', {}).get('message', str(e))
            except:
                pass
        raise HTTPException(status_code=500, detail=f"Failed to create firewall rule: {error_detail}")
    except Exception as e:
        logger.exception("Unexpected error creating firewall rule")
        raise HTTPException(status_code=500, detail=f"Unexpected error: {str(e)}")


@router.get("/machine-types")
async def list_machine_types(
    request: Request,
    project: str = Query(...),
    zone: str = Query(...),
    creds: Credentials = Depends(require_gcp_auth)
):
    """List all machine types available in a zone."""
    try:
        service = build('compute', 'v1', credentials=creds)
        result = service.machineTypes().list(
            project=project,
            zone=zone
        ).execute()
        
        machine_types = result.get('items', [])
        return [
            {
                "name": mt.get("name"),
                "description": mt.get("description"),
                "guestCpus": mt.get("guestCpus"),
                "memoryMb": mt.get("memoryMb")
            }
            for mt in machine_types
        ]
        
    except HttpError as e:
        logger.exception("Failed to list machine types")
        raise HTTPException(status_code=500, detail=f"Failed to list machine types: {str(e)}")


@router.get("/images")
async def list_images():
    """List common GCP OS images."""
    return GCP_IMAGE_FAMILIES


@router.get("/regions")
async def list_regions(
    request: Request,
    project: str = Query(...),
    creds: Credentials = Depends(require_gcp_auth)
):
    """List all regions in a GCP project."""
    try:
        service = build('compute', 'v1', credentials=creds)
        result = service.regions().list(project=project).execute()
        
        regions = result.get('items', [])
        return [
            {
                "name": r.get("name"),
                "description": r.get("description"),
                "status": r.get("status")
            }
            for r in regions
            if r.get("status") == "UP"
        ]
        
    except HttpError as e:
        logger.exception("Failed to list regions")
        raise HTTPException(status_code=500, detail=f"Failed to list regions: {str(e)}")


def update_gcp_vms_store(new_vm_config: Dict[str, Any], unique_vm_name: str) -> Dict[str, Any]:
    """Update GCP VMs store with new VM configuration."""
    vms_path = os.path.join(BASE_DIR, "gcp_vms.json")
    vms = {}
    if os.path.isfile(vms_path):
        try:
            with open(vms_path, "r") as f:
                vms = json.load(f)
        except Exception:
            vms = {}
    
    vms[unique_vm_name] = new_vm_config
    
    with open(vms_path, "w") as f:
        json.dump(vms, f, indent=2)
    
    return vms


def run_terraform_gcp(vms: Dict[str, Any], project: str, region: str, creds: Credentials = None, access_token: str = None) -> Dict[str, Any]:
    """Run Terraform to deploy GCP VMs.
    
    Args:
        vms: VM configurations
        project: GCP project ID
        region: GCP region
        creds: Google OAuth credentials (optional, for backward compatibility)
        access_token: GCP access token (optional, from WIF or OAuth)
    """
    module_path = os.path.join(BASE_DIR, "../terraform/gcp")
    
    if not os.path.isdir(module_path):
        raise HTTPException(status_code=400, detail="GCP Terraform module not found")
    
    # Get access token from either creds or direct token parameter
    token = access_token
    if not token and creds:
        token = creds.token
    
    if not token:
        raise HTTPException(status_code=401, detail="GCP access token not available")
    
    env = os.environ.copy()
    
    # Set GCP credentials via environment
    env["GOOGLE_OAUTH_ACCESS_TOKEN"] = token
    env["TF_VAR_gcp_project"] = project
    env["TF_VAR_gcp_region"] = region
    env["TF_VAR_vms"] = json.dumps(vms)
    
    try:
        logger.info("Running terraform init in %s", module_path)
        subprocess.run(
            [TERRAFORM_BIN, "init"],
            cwd=module_path,
            check=True,
            env=env,
            capture_output=True,
            text=True
        )
        
        logger.info("Running terraform apply (auto-approve)")
        result = subprocess.run(
            [TERRAFORM_BIN, "apply", "-auto-approve"],
            cwd=module_path,
            check=True,
            env=env,
            capture_output=True,
            text=True
        )
        
        logger.info("Terraform apply completed successfully")
        logger.debug("Terraform output: %s", result.stdout)
        
    except subprocess.CalledProcessError as e:
        error_msg = (e.stderr or e.stdout or str(e)).strip()
        logger.exception("Terraform execution failed: %s", error_msg)
        # Sanitize error before sending to client
        sanitized_error = sanitize_terraform_error(error_msg)
        raise HTTPException(
            status_code=500,
            detail=f"Terraform deployment failed. Please check your configuration. Error: {sanitized_error}"
        )
    except Exception as e:
        logger.exception("Unexpected error running terraform: %s", e)
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred during deployment. Please contact support."
        )
    
    return {"status": "success"}


def sanitize_terraform_error(error_msg: str) -> str:
    """Sanitize Terraform error messages to remove sensitive information."""
    import re
    
    # Remove potential credentials/tokens from error messages
    sanitized = re.sub(r'(token|password|secret|key)["\s:=]+[^\s"]+', r'\1=***REDACTED***', error_msg, flags=re.IGNORECASE)
    
    # Remove file paths that might contain sensitive info
    sanitized = re.sub(r'/home/[^\s]+', '/***PATH_REDACTED***', sanitized)
    sanitized = re.sub(r'[A-Z]:\\[^\s]+', '***PATH_REDACTED***', sanitized)
    
    # Keep the error message concise using configured limits
    if len(sanitized) > ERROR_MESSAGE_MAX_LENGTH:
        sanitized = (sanitized[:ERROR_MESSAGE_PREFIX_LENGTH] + 
                    "\n... [truncated] ...\n" + 
                    sanitized[-ERROR_MESSAGE_SUFFIX_LENGTH:])
    
    return sanitized


def run_terraform_plan_gcp(vms: Dict[str, Any], project: str, region: str, creds: Credentials) -> str:
    """Run Terraform plan to preview GCP VM deployment without applying."""
    module_path = os.path.join(BASE_DIR, "../terraform/gcp")
    
    if not os.path.isdir(module_path):
        raise HTTPException(status_code=400, detail="GCP Terraform module not found")
    
    # Validate OAuth token
    if not creds.token:
        raise HTTPException(status_code=401, detail="OAuth token not available")
    
    env = os.environ.copy()
    
    # Set GCP credentials via environment
    env["GOOGLE_OAUTH_ACCESS_TOKEN"] = creds.token
    env["TF_VAR_gcp_project"] = project
    env["TF_VAR_gcp_region"] = region
    env["TF_VAR_vms"] = json.dumps(vms)
    
    try:
        logger.info("Running terraform init in %s", module_path)
        subprocess.run(
            [TERRAFORM_BIN, "init"],
            cwd=module_path,
            check=True,
            env=env,
            capture_output=True,
            text=True
        )
        
        logger.info("Running terraform plan")
        result = subprocess.run(
            [TERRAFORM_BIN, "plan", "-no-color"],
            cwd=module_path,
            check=True,
            env=env,
            capture_output=True,
            text=True
        )
        
        logger.info("Terraform plan completed successfully")
        return result.stdout
        
    except subprocess.CalledProcessError as e:
        error_msg = (e.stderr or e.stdout or str(e)).strip()
        logger.exception("Terraform plan failed: %s", error_msg)
        # Sanitize error before sending to client
        sanitized_error = sanitize_terraform_error(error_msg)
        raise HTTPException(
            status_code=500,
            detail=f"Terraform plan failed. Please check your configuration and try again. Error: {sanitized_error}"
        )
    except Exception as e:
        logger.exception("Unexpected error running terraform plan: %s", e)
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred while generating the plan. Please contact support."
        )


@router.post("/plan-vm")
async def plan_vm(
    request: Request,
    req: DeployVMRequest,
    creds: Credentials = Depends(require_gcp_auth)
):
    """Generate a Terraform plan for VM deployment without applying."""
    try:
        # Generate unique VM name
        unique_vm_name = f"{req.vm_name}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        
        # Extract region from zone
        zone_region = '-'.join(req.zone.split('-')[:-1])
        
        logger.info(f"Planning VM {unique_vm_name} in zone {req.zone} (region: {zone_region})")
        
        # Handle subnetwork - ensure it's in proper self-link format
        subnetwork_link = req.subnetwork
        
        # If it's a full URL (from GCP API), extract the self-link part
        if subnetwork_link.startswith('https://'):
            # Extract everything after the API base URL
            # Format: https://www.googleapis.com/compute/v1/projects/.../regions/.../subnetworks/...
            if 'projects/' in subnetwork_link:
                subnetwork_link = subnetwork_link.split('projects/', 1)[1]
                subnetwork_link = 'projects/' + subnetwork_link
                logger.info(f"Extracted self-link from full URL: {subnetwork_link}")
        elif not subnetwork_link.startswith('projects/'):
            subnetwork_link = f"projects/{req.project}/regions/{zone_region}/subnetworks/{req.subnetwork}"
            logger.info(f"Constructed subnetwork self-link: {subnetwork_link}")
        
        # Validate subnetwork region matches zone region
        if '/regions/' in subnetwork_link:
            subnet_parts = subnetwork_link.split('/')
            if 'regions' in subnet_parts:
                region_idx = subnet_parts.index('regions') + 1
                subnet_region = subnet_parts[region_idx]
                
                if subnet_region != zone_region:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Zone region '{zone_region}' doesn't match subnetwork region '{subnet_region}'. "
                               f"Please select a subnetwork in the same region as your zone."
                    )
        
        # Prepare VM configuration
        vm_config = {
            "vm_name": unique_vm_name,
            "machine_type": req.machine_type,
            "zone": req.zone,
            "project": req.project,
            "image": f"projects/{req.image_project}/global/images/family/{req.image_family}",
            "subnetwork": subnetwork_link,
            "disk_size": req.disk_size,
            "disk_type": req.disk_type,
            "tags": req.tags,
            "external_ip": req.external_ip,
            "firewall_rules": req.firewall_rules
        }
        
        # Create a temporary VMs store for plan (don't save to file)
        vms = {unique_vm_name: vm_config}
        
        # Run Terraform plan
        plan_output = run_terraform_plan_gcp(vms, req.project, zone_region, creds)
        
        return {
            "status": "success",
            "plan": plan_output,
            "vm_name": unique_vm_name,
            "config": vm_config
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("VM plan generation failed")
        raise HTTPException(
            status_code=500,
            detail=f"VM plan generation failed: {str(e)}"
        )


@router.post("/deploy-vm")
async def deploy_vm(
    request: Request,
    req: DeployVMRequest,
    creds: Credentials = Depends(require_gcp_auth)
):
    """Deploy a VM in GCP."""
    try:
        # Generate unique VM name
        unique_vm_name = f"{req.vm_name}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        
        # Extract region from zone (e.g., us-central1-a -> us-central1)
        zone_region = '-'.join(req.zone.split('-')[:-1])
        
        logger.info(f"Deploying VM {unique_vm_name} in zone {req.zone} (region: {zone_region})")
        logger.info(f"Network: {req.network}, Subnetwork: {req.subnetwork}")
        
        # Handle subnetwork - ensure it's in proper self-link format
        subnetwork_link = req.subnetwork
        
        # If it's a full URL (from GCP API), extract the self-link part
        if subnetwork_link.startswith('https://'):
            # Extract everything after the API base URL
            # Format: https://www.googleapis.com/compute/v1/projects/.../regions/.../subnetworks/...
            if 'projects/' in subnetwork_link:
                subnetwork_link = subnetwork_link.split('projects/', 1)[1]
                subnetwork_link = 'projects/' + subnetwork_link
                logger.info(f"Extracted self-link from full URL: {subnetwork_link}")
        elif not subnetwork_link.startswith('projects/'):
            # If it's just a name, construct the full self-link
            subnetwork_link = f"projects/{req.project}/regions/{zone_region}/subnetworks/{req.subnetwork}"
            logger.info(f"Constructed subnetwork self-link: {subnetwork_link}")
        
        # Validate subnetwork region matches zone region
        # Subnetwork selfLink format: projects/{project}/regions/{region}/subnetworks/{name}
        if '/regions/' in subnetwork_link:
            # Extract region from subnetwork self-link
            subnet_parts = subnetwork_link.split('/')
            if 'regions' in subnet_parts:
                region_idx = subnet_parts.index('regions') + 1
                subnet_region = subnet_parts[region_idx]
                
                logger.info(f"Validating: zone_region={zone_region}, subnet_region={subnet_region}")
                
                if subnet_region != zone_region:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Zone region '{zone_region}' doesn't match subnetwork region '{subnet_region}'. "
                               f"Please select a subnetwork in the same region as your zone."
                    )
        
        # Prepare VM configuration - DO NOT include network field
        # Only subnetwork should be passed to Terraform
        vm_config = {
            "vm_name": unique_vm_name,
            "machine_type": req.machine_type,
            "zone": req.zone,
            "project": req.project,
            "image": f"projects/{req.image_project}/global/images/family/{req.image_family}",
            "subnetwork": subnetwork_link,  # Use the validated full self-link
            "disk_size": req.disk_size,
            "disk_type": req.disk_type,
            "tags": req.tags,
            "external_ip": req.external_ip,
            "firewall_rules": req.firewall_rules
        }
        
        logger.info(f"VM config prepared: {vm_config}")
        logger.info(f"Disk type: {req.disk_type}, Disk size: {req.disk_size} GB")
        logger.info(f"External IP enabled: {req.external_ip}")
        logger.info(f"Firewall rules: {req.firewall_rules}")
        
        # Update VMs store
        vms = update_gcp_vms_store(vm_config, unique_vm_name)
        
        # Get access token (supports both OAuth and WIF)
        access_token = get_gcp_access_token(request)
        if not access_token:
            raise HTTPException(
                status_code=401,
                detail="GCP access token not available"
            )
        
        # Run Terraform with access token
        result = run_terraform_gcp(vms, req.project, zone_region, access_token=access_token)
        
        return {
            "status": "success",
            "cloud": "gcp",
            "vm_name": unique_vm_name,
            "project": req.project,
            "zone": req.zone,
            "machine_type": req.machine_type,
            **result
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("VM deployment failed")
        raise HTTPException(
            status_code=500,
            detail=f"VM deployment failed: {str(e)}"
        )


@router.get("/vms")
async def list_vms(
    request: Request,
    project: str = Query(...),
    zone: str = Query(None),
    creds: Credentials = Depends(require_gcp_auth)
):
    """List VMs in a GCP project."""
    try:
        service = build('compute', 'v1', credentials=creds)
        
        if zone:
            # List VMs in specific zone
            result = service.instances().list(
                project=project,
                zone=zone
            ).execute()
            instances = result.get('items', [])
        else:
            # List VMs across all zones
            result = service.instances().aggregatedList(project=project).execute()
            instances = []
            for zone_name, zone_data in result.get('items', {}).items():
                if 'instances' in zone_data:
                    instances.extend(zone_data['instances'])
        
        vms_list = []
        for vm in instances:
            # Extract network interface details
            network_interfaces = vm.get("networkInterfaces", [])
            internal_ip = None
            external_ip = None
            
            if network_interfaces:
                # Get internal IP from first network interface
                internal_ip = network_interfaces[0].get("networkIP")
                
                # Get external IP from access_config if present
                access_configs = network_interfaces[0].get("accessConfigs", [])
                if access_configs:
                    external_ip = access_configs[0].get("natIP")
            
            vms_list.append({
                "id": vm.get("id"),
                "name": vm.get("name"),
                "zone": vm.get("zone").split("/")[-1] if vm.get("zone") else None,
                "machineType": vm.get("machineType").split("/")[-1] if vm.get("machineType") else None,
                "status": vm.get("status"),
                "internalIP": internal_ip,
                "externalIP": external_ip
            })
        
        return vms_list
        
    except HttpError as e:
        logger.exception("Failed to list VMs")
        raise HTTPException(status_code=500, detail=f"Failed to list VMs: {str(e)}")
