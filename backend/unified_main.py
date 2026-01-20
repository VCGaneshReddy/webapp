#!/usr/bin/env python3
# Full backend (optimized for performance: tenant-level RBAC queries, caching, parallel RG fetch,
# reduced debug logging). This is a drop-in replacement for the existing backend file.
#
# NOTE: adjust environment variables for AZURE_CLIENT_SECRET/CLIENT_ID/TENANT and
# TF/terraform settings. For production, rotate secrets and use KeyVault.
#
# This file intentionally contains every line (no skipping).

from fastapi import FastAPI, HTTPException, Form, Query, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from pydantic import BaseModel
import subprocess
import json
import os
import boto3
from botocore.exceptions import ClientError
from datetime import datetime, timezone
from azure.identity import ClientSecretCredential
from azure.mgmt.resource import SubscriptionClient, ResourceManagementClient
from azure.mgmt.network import NetworkManagementClient
from azure.mgmt.compute import ComputeManagementClient
from azure.mgmt.authorization import AuthorizationManagementClient
from azure.core.exceptions import HttpResponseError
import requests
import traceback
import logging
import base64
from typing import Optional, Dict, Any, List, Set
from concurrent.futures import ThreadPoolExecutor, as_completed
from cachetools import TTLCache, cached
import re

# Import GCP backend router
try:
    from gcp_backend import router as gcp_router
    GCP_AVAILABLE = True
except ImportError as e:
    logger.warning("GCP backend not available: %s", e)
    GCP_AVAILABLE = False
    gcp_router = None

# Import Azure AD auth router
try:
    from azure_ad_auth import router as azure_ad_router
    AZURE_AD_AUTH_AVAILABLE = True
except ImportError as e:
    logger.warning("Azure AD auth not available: %s", e)
    AZURE_AD_AUTH_AVAILABLE = False
    azure_ad_router = None

# Import GCP WIF router
try:
    from gcp_wif import router as gcp_wif_router
    GCP_WIF_AVAILABLE = True
except ImportError as e:
    logger.warning("GCP WIF not available: %s", e)
    GCP_WIF_AVAILABLE = False
    gcp_wif_router = None

# Basic logger configuration - production: set to WARNING/ERROR for azure libs to avoid noisy I/O logs
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("multi-cloud-portal")
# Reduce very verbose azure/http logs that slowed the app in production
logging.getLogger("azure.core.pipeline.policies.http_logging_policy").setLevel(logging.WARNING)
logging.getLogger("azure.identity").setLevel(logging.WARNING)
logging.getLogger("azure.mgmt").setLevel(logging.WARNING)
logging.getLogger("botocore").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_PATH = os.path.join(BASE_DIR, "../frontend/static/unified_index.html")
TERRAFORM_BIN = os.getenv("TERRAFORM_BIN", "/usr/bin/terraform")

TENANT_ID = os.getenv("AZURE_TENANT_ID")
CLIENT_ID = os.getenv("AZURE_CLIENT_ID")
CLIENT_SECRET = os.getenv("AZURE_CLIENT_SECRET")

AWS_SSO_INSTANCE_ARN = os.getenv("AWS_SSO_INSTANCE_ARN")
AWS_SSO_APP_OBJECT_ID = os.getenv("AWS_SSO_APP_OBJECT_ID", "YOUR_AWS_SSO_APP_OBJECT_ID")

# Image/AMIs and settings (unchanged)
AMI_MAP = {
    "RHEL8.10-AWS-ISD": "ami-0f6931f6e7509df92",
    "RHEL9.6-AWS-ISD": "ami-082e2c722b8c50965",
    "ISD-Win2k19-Image": "ami-068a39310845aa93e",
    "ISD-Win2K22-Image": "ami-03bc70cc76785d5dc"
}

AZURE_SHARED_IMAGE_SUBSCRIPTION_ID = os.getenv("AZURE_SHARED_IMAGE_SUBSCRIPTION_ID", "ef41a7a7-df63-46b8-83ec-a397b194a107")
AZURE_SHARED_IMAGE_RESOURCE_GROUP = os.getenv("AZURE_SHARED_IMAGE_RESOURCE_GROUP", "ISD-eCloud")
AZURE_SHARED_IMAGE_GALLERY = os.getenv("AZURE_SHARED_IMAGE_GALLERY", "eCloud_Images")
AZURE_SHARED_IMAGES = [
    {"name": "linux_rhel86", "label": "Linux RHEL 8.6", "os_type": "Linux"},
    {"name": "Win2K19-Wholesale", "label": "Windows Server 2019", "os_type": "Windows"},
    {"name": "Win2K22-Wholesale", "label": "Windows Server 2022", "os_type": "Windows"},
]

ADMIN_EMAILS = [
    "NVelagaleti.consultant@isd.lacounty.gov",
    "GYiu@isd.lacounty.gov",
    "tchen2@isd.lacounty.gov",
    "CWilliamsJr@isd.lacounty.gov",
    "KTou@isd.lacounty.gov",
    "FChang@isd.lacounty.gov",
    "RParker@isd.lacounty.gov",
    "NChea@isd.lacounty.gov",
    "MPerez2@isd.lacounty.gov",
    "JSuzara@isd.lacounty.gov",
    "DSargsyan2@isd.lacounty.gov",
    "PKakanoori.consultant@isd.lacounty.gov",
    "ESangalang@isd.lacounty.gov",
    "TLee2@isd.lacounty.gov",
    "DPULIMAMIDI.consultant@isd.lacounty.gov"
]

ALLOWED_AWS_ACCOUNTS = [
    {"account_id": "792294445508", "account_name": "Animal Care"},
    {"account_id": "919672611458", "account_name": "APD-AWS1"},
    {"account_id": "443914036196", "account_name": "Assessor"},
    {"account_id": "332070355516", "account_name": "Audit"},
    {"account_id": "761763126862", "account_name": "AWS CONNECT"},
    {"account_id": "280928810037", "account_name": "AWS Connect - CleanLA"},
    {"account_id": "533267447517", "account_name": "AWS_CEO-Mimi"},
    {"account_id": "011528284338", "account_name": "AWS-AAB_CONNECT-DEV"},
    {"account_id": "017820666232", "account_name": "AWS-AAB_CONNECT-PROD"},
    {"account_id": "017820666235", "account_name": "AWS-AAB_CONNECT-TEST"},
    {"account_id": "058264242063", "account_name": "AWS-ASESSOR_DEV"},
    {"account_id": "533266964199", "account_name": "AWS-ASESSOR_PROD"},
    {"account_id": "339713154018", "account_name": "AWS-ASESSOR_TEST"},
    {"account_id": "589636153376", "account_name": "AWS-ASESSOR_Veeam"},
    {"account_id": "888577053709", "account_name": "AWS-AUDITOR_CONNECT-DEV"},
    {"account_id": "221082201026", "account_name": "AWS-AUDITOR_CONNECT-PROD"},
    {"account_id": "061039762682", "account_name": "AWS-AUDITOR_CONNECT-TEST"},
    {"account_id": "905418462075", "account_name": "AWS-CaaS_Rancher_Production"},
    {"account_id": "149536492733", "account_name": "AWS-ECRC_CONNECT-DEV"},
    {"account_id": "820242947574", "account_name": "AWS-ECRC_CONNECT-PROD"},
    {"account_id": "221082194031", "account_name": "AWS-FIRE_CONNECT-TEST"},
    {"account_id": "932757390505", "account_name": "AWS-IRSD_BeOn"},
    {"account_id": "686255971863", "account_name": "AWS-ISD-CGO_CSA_IR"},
    {"account_id": "992382632216", "account_name": "AWS-Monitoring"},
    {"account_id": "960881837580", "account_name": "AWS-PubLib-MediaArchive"},
    {"account_id": "730335175640", "account_name": "AWS-PUBLIC_DEFENDER _CONNECT-PROD"},
    {"account_id": "905418230151", "account_name": "AWS-PUBLIC_DEFENDER_CONNECT-DEV"},
    {"account_id": "654654420792", "account_name": "AWS-PUBLIC_DEFENDER_CONNECT-TEST"},
    {"account_id": "728394805904", "account_name": "AWS-PW_DISPATCH_CONNECT"},
    {"account_id": "637423425224", "account_name": "AWS-RRCC_DW_ELECTION-POC"},
    {"account_id": "412116382044", "account_name": "AWS-SECURITY_PaloAltoPOC"},
    {"account_id": "783764586537", "account_name": "AWS-TD_OSS_LPS"},
    {"account_id": "137068222216", "account_name": "AWS-TDEIS-TEST"},
    {"account_id": "340752794809", "account_name": "AWS-TREASURY_TAX"},
    {"account_id": "730335308135", "account_name": "AWS-TREASURY_TAX _CONNECT-PROD"},
    {"account_id": "339712831907", "account_name": "AWS-TREASURY_TAX_CONNECT-DEV"},
    {"account_id": "851725198835", "account_name": "AWS-TREASURY_TAX_CONNECT-TEST"},
    {"account_id": "621476030081", "account_name": "CaaS ECM EKS Project"},
    {"account_id": "942917258976", "account_name": "CaaS-Rancher-Non-prod"},
    {"account_id": "321391860655", "account_name": "CED-ESE"},
    {"account_id": "482153932133", "account_name": "Consumer & Business Affairs"},
    {"account_id": "005595088033", "account_name": "Coroner"},
    {"account_id": "526648353896", "account_name": "County of Los Angeles, DPSS"},
    {"account_id": "069872218693", "account_name": "DCFS"},
    {"account_id": "872017552827", "account_name": "DCFS Dev"},
    {"account_id": "014085571870", "account_name": "DEO AWS"},
    {"account_id": "059659026606", "account_name": "DHS_AWS_Enterprise"},
    {"account_id": "527399475385", "account_name": "DHS_Private_5G_Dev"},
    {"account_id": "562401457670", "account_name": "DHS-VMC"},
    {"account_id": "509807155577", "account_name": "District Attorney"},
    {"account_id": "077973199198", "account_name": "District_Attorney-AWS_Connect"},
    {"account_id": "619375803757", "account_name": "DLT LA County"},
    {"account_id": "472110193540", "account_name": "DPSS"},
    {"account_id": "487836127787", "account_name": "DPSS ITD Network Management"},
    {"account_id": "013637809067", "account_name": "DPSS-AWS-Connect"},
    {"account_id": "351451326486", "account_name": "eGIS_ArcGIS_Enterprise"},
    {"account_id": "914286927211", "account_name": "ENTERPRISE AUDITING"},
    {"account_id": "754405460525", "account_name": "ENTERPRISE INFRASTRUCTURE"},
    {"account_id": "590075511264", "account_name": "ENTERPRISE NETWORKING"},
    {"account_id": "060127551817", "account_name": "ENTERPRISE SECURITY"},
    {"account_id": "487954424959", "account_name": "GIS_Cloud_Platform"},
    {"account_id": "653674545758", "account_name": "Human Resources"},
    {"account_id": "404142134233", "account_name": "IDD GIS Caltrap"},
    {"account_id": "398284229904", "account_name": "IDD Websites"},
    {"account_id": "330217625594", "account_name": "ISAB"},
    {"account_id": "168395994234", "account_name": "ISD GGSD"},
    {"account_id": "023800203545", "account_name": "ISD IDD"},
    {"account_id": "451808593858", "account_name": "ISD IDD Managed"},
    {"account_id": "549344408264", "account_name": "ISD MCD"},
    {"account_id": "242013862987", "account_name": "ISD Openshift"},
    {"account_id": "196049140327", "account_name": "ISD Secure Access Engineering"},
    {"account_id": "600198011871", "account_name": "ISD TD eCloud"},
    {"account_id": "025217829020", "account_name": "ISD Telecom"},
    {"account_id": "598041321384", "account_name": "ISD-CAB"},
    {"account_id": "743524583132", "account_name": "ISD-GGSD-ISDHR"},
    {"account_id": "564310997153", "account_name": "ISD-ITS-CAB-GGSD-Data-Management"},
    {"account_id": "476553995083", "account_name": "ISD-SSB-CSI"},
    {"account_id": "021335304183", "account_name": "ITSS AppStream"},
    {"account_id": "693718126367", "account_name": "ITSS_Share"},
    {"account_id": "211125782991", "account_name": "lac-abc-primary"},
    {"account_id": "318500746392", "account_name": "LACERA"},
    {"account_id": "428780238092", "account_name": "LACERA_Dev"},
    {"account_id": "081468143510", "account_name": "LACJCOD_SUB_AWS"},
    {"account_id": "536874876417", "account_name": "LACounty Diversion"},
    {"account_id": "365643788452", "account_name": "LACountyISD_Workspaces"},
    {"account_id": "192752785889", "account_name": "LAISD - Backup Storage"},
    {"account_id": "964116004563", "account_name": "Library"},
    {"account_id": "514044800693", "account_name": "Log archive"},
    {"account_id": "061499950385", "account_name": "magostinelliWDACS"},
    {"account_id": "726203495796", "account_name": "Mainframe_VTS"},
    {"account_id": "682625837619", "account_name": "Military_and_Veterans_Affairs"},
    {"account_id": "906514578947", "account_name": "Planning"},
    {"account_id": "750294788650", "account_name": "Probation"},
    {"account_id": "283661260993", "account_name": "PUBLIC DEFENDER"},
    {"account_id": "013611718990", "account_name": "Public Defender IT Agency"},
    {"account_id": "743309932854", "account_name": "Public Health"},
    {"account_id": "030708491905", "account_name": "Public Health - Pinpoint"},
    {"account_id": "789082305884", "account_name": "PUBLIC INFRASTRUCTURE SERVICES"},
    {"account_id": "875510801412", "account_name": "PUBLIC SERVICES POC"},
    {"account_id": "559265186679", "account_name": "PUBLIC WORKS"},
    {"account_id": "762576794010", "account_name": "RRCC - AWS Connect"},
    {"account_id": "632732354594", "account_name": "RRCC - AWS Connect Elections"},
    {"account_id": "328705060255", "account_name": "RRCC - LAVOTE ELECTION RESULTS"},
    {"account_id": "742156547861", "account_name": "RRCC_DEV_TEST"},
    {"account_id": "150197995471", "account_name": "RRCC-ACGR"},
    {"account_id": "062006678460", "account_name": "RRCC-AWS-S3"},
    {"account_id": "429686675059", "account_name": "SharedServices"},
    {"account_id": "992557151693", "account_name": "SSB EGIS CAMS"},
    {"account_id": "534978226835", "account_name": "SSB-EGIS"}
]

# --- helper functions for JWT and EasyAuth parsing (same behavior as before, improved) ---
def decode_jwt_no_verify(token: str) -> Dict[str, Any]:
    try:
        parts = token.split('.')
        if len(parts) < 2:
            return {}
        payload_b64 = parts[1]
        padding = '=' * (-len(payload_b64) % 4)
        payload_b64 += padding
        payload_bytes = base64.urlsafe_b64decode(payload_b64.encode('utf-8'))
        payload = json.loads(payload_bytes.decode('utf-8'))
        return payload
    except Exception as e:
        logger.debug("Failed to decode JWT: %s", e)
        return {}

def token_is_arm_audience(token: Optional[str]) -> bool:
    if not token:
        return False
    payload = decode_jwt_no_verify(token)
    aud = payload.get("aud") or payload.get("appid") or ""
    if isinstance(aud, list):
        aud_list = aud
    else:
        aud_list = [aud]
    for a in aud_list:
        if isinstance(a, str) and ("management.azure.com" in a or "management.core.windows.net" in a or a.startswith("https://management") or a == "00000003-0000-0000-c000-000000000000"):
            if "management" in str(a) or "resource" in str(a) or "management.azure" in str(a):
                return True
    return False

def get_token_claims(token: Optional[str]) -> Dict[str, Any]:
    return decode_jwt_no_verify(token) if token else {}

def is_admin(user: Optional[Dict[str, Any]]) -> bool:
    if not user:
        return False
    email = (user.get("email") or user.get("preferred_username") or user.get("upn") or "").lower()
    return email in [admin.lower() for admin in ADMIN_EMAILS]

# New: prefer explicit AAD token header (access or id token)
def get_easyauth_access_token(request: Request) -> Optional[str]:
    # prefer the explicit AAD access token header (EasyAuth)
    return request.headers.get("X-MS-TOKEN-AAD-ACCESS-TOKEN") or request.headers.get("X-MS-TOKEN-AAD-ID-TOKEN")

def get_easyauth_client_principal(request: Request) -> Optional[Dict[str, Any]]:
    raw = request.headers.get("X-MS-CLIENT-PRINCIPAL")
    if not raw:
        return None
    try:
        # Common case: header is base64-encoded JSON
        decoded = base64.b64decode(raw).decode("utf-8")
        return json.loads(decoded)
    except Exception:
        try:
            # Sometimes the header is already JSON
            return json.loads(raw)
        except Exception:
            logger.debug("Could not decode X-MS-CLIENT-PRINCIPAL header")
            return None

def _extract_from_token_claims(claims: Dict[str, Any]) -> Dict[str, Any]:
    # Normal claim names: preferred_username, upn, email, oid
    email = claims.get("preferred_username") or claims.get("upn") or claims.get("email") or claims.get("emails") or None
    oid = claims.get("oid") or claims.get("objectId") or claims.get("sub") or claims.get("http://schemas.microsoft.com/identity/claims/objectidentifier") or None
    # Some tokens put values as lists; normalize
    if isinstance(email, list) and email:
        email = email[0]
    return {"email": email, "oid": oid}

def get_current_user(request: Request) -> Optional[Dict[str, Any]]:
    """
    Robust extraction of current user info:
    - First try X-MS-CLIENT-PRINCIPAL (EasyAuth structured header)
    - If that doesn't include an email/oid, fall back to decoding the AAD id_token or access_token (X-MS-TOKEN-AAD-ID-TOKEN / X-MS-TOKEN-AAD-ACCESS-TOKEN)
    - If neither available, fall back to session.
    """
    # 1) Try client principal (preferred)
    cp = get_easyauth_client_principal(request)
    if cp:
        email = cp.get("userDetails") or None
        oid = None
        # cp may have claims in several shapes
        claims = cp.get("claims") or cp.get("user_claims") or []
        # claims may be list of {typ, val} or dict; handle both
        if isinstance(claims, list):
            for c in claims:
                typ = c.get("typ") or c.get("type") or ""
                val = c.get("val") or c.get("value") or c.get("Value") or c.get("v")
                if not oid and typ and ("oid" in typ or typ.endswith("/oid") or "objectidentifier" in typ):
                    oid = val
                if not email and typ and ("preferred_username" in typ or typ.endswith("/preferred_username") or "upn" in typ or "email" in typ):
                    email = val
        elif isinstance(claims, dict):
            # some clients put claims as dict
            email = email or (claims.get("preferred_username") or claims.get("upn") or claims.get("email"))
            oid = oid or (claims.get("oid") or claims.get("objectId"))
        # If we have at least an oid or email from client principal, return
        if oid or email:
            return {"email": email, "oid": oid}

    # 2) Fallback: decode id_token or access_token header
    token = get_easyauth_access_token(request)
    if token:
        try:
            claims = decode_jwt_no_verify(token)
            extracted = _extract_from_token_claims(claims)
            if extracted.get("email") or extracted.get("oid"):
                return {"email": extracted.get("email"), "oid": extracted.get("oid")}
        except Exception as e:
            logger.debug("Failed to decode AAD token from headers: %s", e)

    # 3) Fallback: session-stored user (existing behavior)
    session_user = request.session.get("user")
    if session_user:
        return session_user

    # No user info available
    return None

# --- Azure SP credential helper ---
def get_azure_credentials_service_principal() -> ClientSecretCredential:
    if not (TENANT_ID and CLIENT_ID and CLIENT_SECRET):
        raise RuntimeError("Azure service principal credentials not set in environment variables.")
    return ClientSecretCredential(tenant_id=TENANT_ID, client_id=CLIENT_ID, client_secret=CLIENT_SECRET)

# --- Caching: TTL caches for SP subscriptions, per-user subscription sets, per-subscription RGs ---
# TTLs chosen small for freshness but big enough to avoid repeated heavy calls
SP_SUBS_CACHE_TTL = int(os.getenv("SP_SUBS_CACHE_TTL", "300"))   # seconds (5 minutes)
USER_SUBS_CACHE_TTL = int(os.getenv("USER_SUBS_CACHE_TTL", "180"))  # seconds (3 minutes)
SUBS_RG_CACHE_TTL = int(os.getenv("SUBS_RG_CACHE_TTL", "120"))  # seconds (2 minutes)

sp_subs_cache = TTLCache(maxsize=1, ttl=SP_SUBS_CACHE_TTL)
user_subs_cache = TTLCache(maxsize=5000, ttl=USER_SUBS_CACHE_TTL)
subs_rg_cache = TTLCache(maxsize=2000, ttl=SUBS_RG_CACHE_TTL)
user_groups_cache = TTLCache(maxsize=5000, ttl=USER_SUBS_CACHE_TTL)

# --- helper to validate OpenSSH public key format ---
SSH_PUBKEY_RE = re.compile(
    r'^(ssh-(rsa|dss|ed25519)|ecdsa-sha2-nistp(256|384|521)) '
    r'[A-Za-z0-9+/]+={0,3}( .*)?$'
)

def is_valid_ssh_pubkey(s: str) -> bool:
    if not s:
        return False
    s = s.strip()
    # must be single-line
    if '\n' in s or '\r' in s:
        return False
    return bool(SSH_PUBKEY_RE.match(s))

# --- SP subscription list (cached) ---
def _list_sp_subscriptions_internal() -> List[Dict[str, str]]:
    creds = get_azure_credentials_service_principal()
    client = SubscriptionClient(creds)
    return [{"id": s.subscription_id, "name": s.display_name} for s in client.subscriptions.list()]

@cached(sp_subs_cache)
def get_azure_subscriptions_sp_cached() -> List[Dict[str, str]]:
    try:
        return _list_sp_subscriptions_internal()
    except Exception as e:
        logger.exception("SP subscription listing failed (cached): %s", e)
        return []

# --- Graph app token & group lookup (cached) ---
def get_graph_app_token() -> Optional[str]:
    if not (TENANT_ID and CLIENT_ID and CLIENT_SECRET):
        logger.error("Graph app token requested but no client creds configured")
        return None
    token_url = f"https://login.microsoftonline.com/{TENANT_ID}/oauth2/v2.0/token"
    data = {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "scope": "https://graph.microsoft.com/.default",
        "grant_type": "client_credentials"
    }
    try:
        r = requests.post(token_url, data=data, timeout=10)
        r.raise_for_status()
        return r.json().get("access_token")
    except Exception as e:
        logger.exception("Failed to obtain Graph app token: %s", e)
        return None

@cached(user_groups_cache)
def get_user_groups_graph_app(user_oid: str) -> List[Dict[str, str]]:
    if not user_oid:
        return []
    token = get_graph_app_token()
    if not token:
        logger.debug("No graph token available for group lookup")
        return []
    url = f"https://graph.microsoft.com/v1.0/users/{user_oid}/memberOf?$select=id,displayName"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code != 200:
            logger.warning("Graph group lookup returned %s: %s", resp.status_code, resp.text)
            return []
        groups = []
        for group in resp.json().get("value", []):
            display_name = group.get("displayName")
            object_id = group.get("id")
            if display_name and object_id:
                groups.append({"name": display_name, "id": object_id})
        return groups
    except Exception as e:
        logger.exception("Error fetching user groups from Graph: %s", e)
        return []

# --- Tenant-level role assignment query to gather subscriptions for a user (single call) ---
# This is the key performance improvement: one call per user, not one call per subscription
def parse_subscription_ids_from_scope(scope: str) -> Optional[str]:
    # parse /subscriptions/<id>/... or nested forms
    try:
        parts = scope.split("/")
        # find "subscriptions" then next element
        for i, p in enumerate(parts):
            if p.lower() == "subscriptions" and i + 1 < len(parts):
                return parts[i + 1]
    except Exception:
        pass
    return None

def _get_user_subscription_ids_from_tenant(user_oid: str) -> Set[str]:
    if not user_oid:
        return set()
    try:
        creds = get_azure_credentials_service_principal()
    except Exception as e:
        logger.exception("Service principal creds not available: %s", e)
        return set()
    try:
        auth_client = AuthorizationManagementClient(creds, TENANT_ID or "")
        # list role assignments across tenant root filtered by principalId
        assignments = auth_client.role_assignments.list_for_scope(scope="/", filter=f"principalId eq '{user_oid}'")
        subs = set()
        for a in assignments:
            sc = getattr(a, "scope", "") or ""
            sid = parse_subscription_ids_from_scope(sc)
            if sid:
                subs.add(sid)
        # Also check group memberships (assignments to groups) - pull group ids and query again
        groups = get_user_groups_graph_app(user_oid)
        for g in groups:
            gid = g.get("id")
            if not gid:
                continue
            assignments = auth_client.role_assignments.list_for_scope(scope="/", filter=f"principalId eq '{gid}'")
            for a in assignments:
                sc = getattr(a, "scope", "") or ""
                sid = parse_subscription_ids_from_scope(sc)
                if sid:
                    subs.add(sid)
        return subs
    except HttpResponseError as hre:
        logger.warning("Authorization API tenant-level call failed: %s", hre)
        return set()
    except Exception as e:
        logger.exception("Error in tenant-level roleAssignments query: %s", e)
        return set()

@cached(user_subs_cache)
def get_user_subscription_ids_cached(user_oid: str) -> Set[str]:
    return _get_user_subscription_ids_from_tenant(user_oid)

# --- SP vs delegated subscription listing functions (delegated kept for completeness) ---
def get_azure_subscriptions_delegated(token: str) -> List[Dict[str, str]]:
    try:
        headers = {"Authorization": f"Bearer {token}"}
        url = "https://management.azure.com/subscriptions?api-version=2022-12-01"
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code == 200:
            return [{"id": s["subscriptionId"], "name": s["displayName"]} for s in resp.json().get("value", [])]
        else:
            logger.warning("Delegated ARM subscription call returned %s: %s", resp.status_code, resp.text)
            return []
    except Exception as e:
        logger.exception("Delegated subscription listing failed: %s", e)
        return []

# --- AWS helper functions (unchanged logic, kept but minimized where possible) ---
def get_aws_accounts_for_user(user: Dict[str, Any]) -> List[Dict[str, Any]]:
    if is_admin(user):
        return ALLOWED_AWS_ACCOUNTS
    user_oid = (user or {}).get("oid")
    if not user_oid:
        logger.debug("Missing user OID for AWS mapping")
        return []
    if not AWS_SSO_INSTANCE_ARN:
        logger.debug("AWS_SSO_INSTANCE_ARN not configured")
        return []
    sso_admin = boto3.client("sso-admin")
    accounts = []
    try:
        resp = sso_admin.list_account_assignments(InstanceArn=AWS_SSO_INSTANCE_ARN, PrincipalType="USER", PrincipalId=user_oid)
        for aa in resp.get("AccountAssignments", []):
            accounts.append({'account_id': aa.get('AccountId'), 'permission_set': aa.get('PermissionSetArn'), 'principal_type': 'USER'})
    except Exception as e:
        logger.exception("SSO USER lookup failed: %s", e)
    groups = get_user_groups_graph_app(user_oid)
    for group in groups:
        try:
            resp = sso_admin.list_account_assignments(InstanceArn=AWS_SSO_INSTANCE_ARN, PrincipalType="GROUP", PrincipalId=group["id"])
            for aa in resp.get("AccountAssignments", []):
                accounts.append({'account_id': aa.get('AccountId'), 'permission_set': aa.get('PermissionSetArn'), 'group': group["name"], 'principal_type': 'GROUP'})
        except Exception as e:
            logger.exception("SSO GROUP lookup failed for %s: %s", group.get("id"), e)
    logger.debug("Resolved AWS accounts for user %s: %s", user_oid, accounts)
    return accounts

def assume_role(account_id: str):
    if account_id == "600198011871":
        return boto3.Session()
    role_arn = f"arn:aws:iam::{account_id}:role/MultiCloudAccessRole"
    sts_client = boto3.client("sts")
    try:
        response = sts_client.assume_role(RoleArn=role_arn, RoleSessionName="multicloud-session")
        creds = response["Credentials"]
        session = boto3.Session(
            aws_access_key_id=creds["AccessKeyId"],
            aws_secret_access_key=creds["SecretAccessKey"],
            aws_session_token=creds["SessionToken"]
        )
        return session
    except Exception as e:
        logger.exception("STS assume_role failed for %s: %s", account_id, e)
        raise HTTPException(status_code=403, detail=f"STS AssumeRole failed for account {account_id}: {str(e)}")

def session_credentials_for_env(session: boto3.Session) -> Dict[str, str]:
    creds = session.get_credentials()
    if creds is None:
        return {}
    frozen = creds.get_frozen_credentials()
    return {
        "AWS_ACCESS_KEY_ID": frozen.access_key or "",
        "AWS_SECRET_ACCESS_KEY": frozen.secret_key or "",
        "AWS_SESSION_TOKEN": frozen.token or ""
    }

# --- helpers to check allowed accounts/subscriptions (fast using caches) ---
def is_account_allowed(request: Request, account_id: str) -> bool:
    user = get_current_user(request)
    if is_admin(user):
        return True
    allowed_accounts = get_aws_accounts_for_user(user)
    return any(acc.get("account_id") == account_id for acc in allowed_accounts)

def is_subscription_allowed(request: Request, subscription_id: str) -> bool:
    user = get_current_user(request)
    if is_admin(user):
        return True
    user_oid = (user or {}).get("oid")
    if not user_oid:
        return False
    subs = get_user_subscription_ids_cached(user_oid)
    return subscription_id in subs

# --- Fast resource group listing with caching per subscription (on-demand endpoint) ---
def _list_resource_groups_for_subscription(subscription_id: str) -> List[Dict[str, Any]]:
    client = ResourceManagementClient(get_azure_credentials_service_principal(), subscription_id)
    groups = list(client.resource_groups.list())
    return [{"id": g.id, "name": g.name, "location": g.location} for g in groups]

@cached(subs_rg_cache)
def get_resource_groups_cached(subscription_id: str) -> List[Dict[str, Any]]:
    try:
        return _list_resource_groups_for_subscription(subscription_id)
    except Exception as e:
        logger.exception("list_resource_groups failed (cached): %s", e)
        return []

# --- Fast parallel RG fetch (utility) - only used if UI asks for multiple subscriptions at once ---
def list_rgs_parallel(subscription_ids: List[str], max_workers: int = 8) -> Dict[str, Any]:
    results = {}
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = {ex.submit(get_resource_groups_cached, sid): sid for sid in subscription_ids}
        for f in as_completed(futures):
            sid = futures[f]
            try:
                results[sid] = f.result()
            except Exception as e:
                results[sid] = {"error": str(e)}
    return results

# --- Terraform helper (unchanged) ---
def update_vms_store(new_vm_config: Dict[str, Any], unique_vm_name: str) -> Dict[str, Any]:
    vms_path = os.path.join(BASE_DIR, "aws_vms.json")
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

def remove_vm_from_store(vm_name: str) -> Dict[str, Any]:
    vms_path = os.path.join(BASE_DIR, "aws_vms.json")
    vms = {}
    if os.path.isfile(vms_path):
        try:
            with open(vms_path, "r") as f:
                vms = json.load(f)
        except Exception:
            vms = {}
    if vm_name in vms:
        del vms[vm_name]
        with open(vms_path, "w") as f:
            json.dump(vms, f, indent=2)
    return vms

def run_terraform(cloud: str, account: str, vpc_id: str, subnet_id: str, security_group: str, vm_name: str, ami_name: str, os_type: str, instance_type: str, key_pair_name: str, vms: Dict[str, Any]):
    module_path = os.path.join(BASE_DIR, f"../terraform/{cloud.lower()}")
    if not os.path.isdir(module_path):
        return JSONResponse(status_code=400, content={"error": f"No module found for cloud: {cloud}"})
    env = os.environ.copy()
    try:
        if account != "600198011871":
            session = assume_role(account)
            creds = session_credentials_for_env(session)
            env.update(creds)
    except HTTPException as he:
        raise he
    except Exception as e:
        logger.exception("Assume role before terraform failed: %s", e)
        return JSONResponse(status_code=500, content={"error": "AssumeRole failed", "detail": str(e)})
    ami_id = AMI_MAP.get(ami_name)
    if not ami_id:
        return JSONResponse(status_code=400, content={"error": f"Invalid AMI name: {ami_name}"})
    env["TF_VAR_account"] = account
    env["TF_VAR_vpc_id"] = vpc_id or ""
    env["TF_VAR_subnet_id"] = subnet_id or ""
    env["TF_VAR_vm_name"] = vm_name
    env["TF_VAR_ami_id"] = ami_id
    env["TF_VAR_os_type"] = os_type or ""
    env["TF_VAR_instance_type"] = instance_type or ""
    env["TF_VAR_key_pair_name"] = key_pair_name or ""
    env["TF_VAR_security_group_ids"] = json.dumps([security_group]) if security_group else json.dumps([])
    env["TF_VAR_region"] = os.getenv("TF_VAR_region", "us-west-2")
    env["TF_VAR_vms"] = json.dumps(vms)
    try:
        logger.info("Running terraform init in %s", module_path)
        subprocess.run([TERRAFORM_BIN, "init"], cwd=module_path, check=True, env=env, capture_output=True, text=True)
        logger.info("Running terraform apply (auto-approve)")
        subprocess.run([TERRAFORM_BIN, "apply", "-auto-approve"], cwd=module_path, check=True, env=env, capture_output=True, text=True)
    except subprocess.CalledProcessError as e:
        error_msg = (e.stderr or e.stdout or str(e)).strip()
        logger.exception("Terraform execution failed: %s", error_msg)
        return JSONResponse(status_code=500, content={"error": "Terraform error", "detail": error_msg, "traceback": traceback.format_exc()})
    except Exception as e:
        logger.exception("Unexpected error running terraform: %s", e)
        return JSONResponse(status_code=500, content={"error": "Internal Server Error", "detail": str(e), "traceback": traceback.format_exc()})
    return {
        "status": "success",
        "cloud": cloud,
        "vm_name": vm_name,
        "account": account,
        "vpc_id": vpc_id,
        "subnet_id": subnet_id,
        "security_group": security_group,
        "os_type": os_type,
        "instance_type": instance_type,
        "key_pair_name": key_pair_name,
    }

# --- FastAPI app and endpoints ---
app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SESSION_SECRET = os.getenv("SESSION_SECRET", "your-very-strong-random-secret-key")
app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET)

# Include GCP router if available
if GCP_AVAILABLE and gcp_router:
    app.include_router(gcp_router, prefix="/api/gcp", tags=["gcp"])
    logger.info("GCP backend routes registered")

# Include Azure AD auth router if available
if AZURE_AD_AUTH_AVAILABLE and azure_ad_router:
    app.include_router(azure_ad_router, prefix="", tags=["azure-ad-auth"])
    logger.info("Azure AD auth routes registered")

# Include GCP WIF router if available
if GCP_WIF_AVAILABLE and gcp_wif_router:
    app.include_router(gcp_wif_router, prefix="/api", tags=["gcp-wif"])
    logger.info("GCP WIF routes registered")

if os.path.isdir(os.path.join(BASE_DIR, "../frontend/static")):
    app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "../frontend/static")), name="static")

@app.get("/", response_class=HTMLResponse)
async def main_page(request: Request):
    if os.path.isfile(FRONTEND_PATH):
        return FileResponse(FRONTEND_PATH)
    return HTMLResponse("<html><body><h1>Multi-Cloud Portal</h1><p>Frontend not found.</p></body></html>")

@app.get("/debug/session")
async def debug_session(request: Request):
    user = get_current_user(request)
    effective_token = get_easyauth_access_token(request)
    token_source = "easyauth_header" if effective_token else None
    return {"user": user, "has_token": bool(effective_token), "token_source": token_source}

@app.get("/debug/token_claims")
def debug_token_claims(request: Request):
    user = get_current_user(request)
    if not user or not is_admin(user):
        raise HTTPException(status_code=403, detail="Forbidden")
    tok = get_easyauth_access_token(request)
    if not tok:
        return {"has_token": False, "note": "No X-MS-TOKEN-AAD-ACCESS-TOKEN header received"}
    try:
        parts = tok.split('.')
        payload_b64 = parts[1] + '=' * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64.encode('utf-8')).decode('utf-8'))
    except Exception as e:
        return {"has_token": True, "error": f"Could not decode token: {e}"}
    return {"has_token": True, "claims": payload}

@app.get("/debug/graph_user_groups")
def debug_graph_user_groups(request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if not is_admin(user):
        raise HTTPException(status_code=403, detail="Forbidden - admin only")
    user_oid = user.get("oid")
    if not user_oid:
        raise HTTPException(status_code=400, detail="No user OID available")
    token = get_graph_app_token()
    if not token:
        raise HTTPException(status_code=500, detail="Could not get Graph app token - check CLIENT_ID/CLIENT_SECRET and admin consent for Graph app permissions")
    url = f"https://graph.microsoft.com/v1.0/users/{user_oid}/memberOf?$select=id,displayName,mail,securityEnabled"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code != 200:
            return JSONResponse(status_code=resp.status_code, content={"error": "Graph returned non-200", "body": resp.text})
        values = resp.json().get("value", [])
        groups = []
        for g in values:
            groups.append({"id": g.get("id"), "displayName": g.get("displayName"), "mail": g.get("mail"), "securityEnabled": g.get("securityEnabled", False), "odataType": g.get("@odata.type", "")})
        return {"user_oid": user_oid, "groups": groups}
    except Exception as e:
        logger.exception("Graph group lookup failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))

class DeployRequest(BaseModel):
    cloud: str
    account: str
    vpc_id: Optional[str] = None
    subnet_id: Optional[str] = None
    security_group: Optional[str] = None
    vm_name: str
    ami_name: Optional[str] = None
    instance_type: Optional[str] = None
    key_pair_name: Optional[str] = None
    os_type: Optional[str] = None

@app.get("/accounts/aws")
async def get_aws_accounts(request: Request):
    user = get_current_user(request)
    if not user:
        return {"accounts": []}
    try:
        if is_admin(user):
            accounts = ALLOWED_AWS_ACCOUNTS
        else:
            raw = get_aws_accounts_for_user(user)
            allowed_map = {a["account_id"]: a["account_name"] for a in ALLOWED_AWS_ACCOUNTS}
            accounts = []
            for r in raw:
                aid = r.get("account_id")
                accounts.append({"account_id": aid, "account_name": allowed_map.get(aid, aid)})
        return {"accounts": accounts}
    except Exception as e:
        logger.exception("Error in get_aws_accounts: %s", e)
        return {"accounts": []}

@app.post("/deploy")
async def deploy_vm_form(
    request: Request,
    cloud: str = Form(...),
    account: str = Form(...),
    vpc_id: str = Form(...),
    subnet_id: str = Form(...),
    security_group: str = Form(...),
    vm_name: str = Form(...),
    ami_name: str = Form(...),
    os_type: str = Form(...),
    instance_type: str = Form(...),
    key_pair_name: str = Form(...),
):
    if not is_account_allowed(request, account):
        raise HTTPException(status_code=403, detail="Not allowed to access this AWS account")
    unique_vm_name = f"{vm_name}-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    new_vm_config = {
        "ami_id": AMI_MAP.get(ami_name),
        "instance_type": instance_type,
        "subnet_id": subnet_id,
        "security_group_ids": [security_group],
        "key_pair_name": key_pair_name,
        "vm_name": unique_vm_name,
        "account": account,
    }
    vms = update_vms_store(new_vm_config, unique_vm_name)
    return run_terraform(cloud, account, vpc_id, subnet_id, security_group, unique_vm_name, ami_name, os_type, instance_type, key_pair_name, vms)

@app.post("/api/deploy")
async def deploy_vm_json(request: Request, req: DeployRequest):
    if not is_account_allowed(request, req.account):
        raise HTTPException(status_code=403, detail="Not allowed to access this AWS account")
    unique_vm_name = f"{req.vm_name}-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    new_vm_config = {
        "ami_id": AMI_MAP.get(req.ami_name),
        "instance_type": req.instance_type,
        "subnet_id": req.subnet_id,
        "security_group_ids": [req.security_group],
        "key_pair_name": req.key_pair_name,
        "vm_name": unique_vm_name,
        "account": req.account,
    }
    vms = update_vms_store(new_vm_config, unique_vm_name)
    return run_terraform(req.cloud, req.account, req.vpc_id, req.subnet_id, req.security_group, unique_vm_name, req.ami_name, req.os_type, req.instance_type, req.key_pair_name, vms)

@app.get("/vpcs/aws")
async def get_aws_vpcs(request: Request, account: str = Query(...)):
    if not is_account_allowed(request, account):
        raise HTTPException(status_code=403, detail="Not allowed to access this AWS account")
    session = assume_role(account)
    ec2 = session.client("ec2")
    try:
        vpcs = ec2.describe_vpcs().get("Vpcs", [])
        return {"vpcs": [{"vpc_id": v.get("VpcId"), "cidr_block": v.get("CidrBlock", "")} for v in vpcs]}
    except ClientError as e:
        logger.exception("EC2 describe_vpcs failed: %s", e)
        raise HTTPException(status_code=500, detail=f"AWS Error: {str(e)}")

@app.get("/subnets/aws")
async def get_aws_subnets(request: Request, vpc_id: str = Query(...), account: str = Query(...)):
    if not is_account_allowed(request, account):
        raise HTTPException(status_code=403, detail="Not allowed to access this AWS account")
    session = assume_role(account)
    ec2 = session.client("ec2")
    try:
        subnets = ec2.describe_subnets(Filters=[{"Name": "vpc-id", "Values": [vpc_id]}]).get("Subnets", [])
        return {"subnets": [{"subnet_id": sn.get("SubnetId"), "cidr_block": sn.get("CidrBlock")} for sn in subnets]}
    except ClientError as e:
        logger.exception("EC2 describe_subnets failed: %s", e)
        raise HTTPException(status_code=500, detail=f"AWS Error: {str(e)}")

@app.get("/security-groups/aws")
async def get_aws_security_groups(request: Request, vpc_id: str = Query(...), account: str = Query(...)):
    if not is_account_allowed(request, account):
        raise HTTPException(status_code=403, detail="Not allowed to access this AWS account")
    session = assume_role(account)
    ec2 = session.client("ec2")
    try:
        groups = ec2.describe_security_groups(Filters=[{"Name": "vpc-id", "Values": [vpc_id]}]).get("SecurityGroups", [])
        return {"security_groups": [{"group_id": sg.get("GroupId"), "group_name": sg.get("GroupName")} for sg in groups]}
    except ClientError as e:
        logger.exception("EC2 describe_security_groups failed: %s", e)
        raise HTTPException(status_code=500, detail=f"AWS Error: {str(e)}")

@app.get("/amis/aws")
async def get_shared_amis(request: Request, account: str = Query(...)):
    if not is_account_allowed(request, account):
        raise HTTPException(status_code=403, detail="Not allowed to access this AWS account")
    session = assume_role(account)
    ec2 = session.client("ec2")
    try:
        images = ec2.describe_images(Owners=["476553995083"]).get("Images", [])
        sorted_images = sorted(images, key=lambda x: x.get("CreationDate", ""), reverse=True)
        return {"amis": [{"ami_id": img.get("ImageId"), "name": img.get("Name", img.get("ImageId"))} for img in sorted_images]}
    except ClientError as e:
        logger.exception("describe_images failed: %s", e)
        raise HTTPException(status_code=500, detail=f"AMI fetch error: {str(e)}")

@app.get("/instance-types/aws")
async def get_aws_instance_types(request: Request, account: str = Query(...)):
    if not is_account_allowed(request, account):
        raise HTTPException(status_code=403, detail="Not allowed to access this AWS account")
    session = assume_role(account)
    ec2 = session.client("ec2")
    try:
        paginator = ec2.get_paginator('describe_instance_types')
        instance_types = []
        for page in paginator.paginate():
            instance_types.extend(page.get('InstanceTypes', []))
        types = sorted([it.get('InstanceType') for it in instance_types if 'InstanceType' in it])
        return {"instance_types": types}
    except ClientError as e:
        logger.exception("describe_instance_types failed: %s", e)
        raise HTTPException(status_code=500, detail=f"AWS Error fetching instance types: {str(e)}")

@app.post("/create-keypair/aws")
async def create_key_pair(request: Request, account: str = Query(...)):
    if not is_account_allowed(request, account):
        raise HTTPException(status_code=403, detail="Not allowed to access this AWS account")
    session = assume_role(account)
    ec2 = session.client("ec2")
    key_name = f"auto-key-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    try:
        key_pair = ec2.create_key_pair(KeyName=key_name)
        return {"key_pair_name": key_name, "message": "Key pair created.", "private_key": key_pair.get('KeyMaterial')}
    except ClientError as e:
        logger.exception("create_key_pair failed: %s", e)
        raise HTTPException(status_code=500, detail=f"Key pair error: {str(e)}")

# --- Subscription listing endpoint (fast) ---
@app.get("/api/azure/subscriptions")
def list_subscriptions(request: Request):
    """
    Fast subscription endpoint:
    - If admin: return all SP subscriptions (cached)
    - Else: use tenant-level roleAssignments query (cached per user) to compute allowed subscription ids,
      then intersect with SP subscription list (cached) and return quickly.
    """
    user = get_current_user(request)
    try:
        sp_subs = get_azure_subscriptions_sp_cached()
        if is_admin(user):
            return sp_subs
        user_oid = (user or {}).get("oid")
        if not user_oid:
            raise HTTPException(status_code=401, detail="Not authenticated")
        allowed_ids = get_user_subscription_ids_cached(user_oid)
        # intersect
        visible = [s for s in sp_subs if s["id"] in allowed_ids]
        return visible
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Exception in /api/azure/subscriptions: %s", e)
        raise HTTPException(status_code=500, detail="Could not list subscriptions")

# --- Resource groups endpoint (on-demand, cached) ---
@app.get("/api/azure/resource-groups")
def list_resource_groups(request: Request, subscription_id: str = Query(...)):
    """
    Fast, cached resource groups listing for a single subscription. Cached per-subscription for short TTL.
    Designed to be called on-demand (when user clicks a subscription) to avoid heavy page-load.
    """
    if not is_subscription_allowed(request, subscription_id):
        raise HTTPException(status_code=403, detail="Not allowed to access this Azure subscription")
    try:
        groups = get_resource_groups_cached(subscription_id)
        return groups
    except Exception as e:
        logger.exception("list_resource_groups failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))

# --- VNETs, NSGs, Subnets, VM sizes, image endpoints (use SP credential; keep caching if required) ---
@app.get("/api/azure/vnets")
def list_vnets(request: Request, subscription_id: str = Query(...)):
    if not is_subscription_allowed(request, subscription_id):
        raise HTTPException(status_code=403, detail="Not allowed to access this Azure subscription")
    try:
        client = NetworkManagementClient(get_azure_credentials_service_principal(), subscription_id)
        vnets = client.virtual_networks.list_all()
        return [
            {"id": vnet.id, "name": vnet.name, "resource_group": vnet.id.split("/")[4] if "/" in vnet.id else None, "location": vnet.location}
            for vnet in vnets
        ]
    except Exception as e:
        logger.exception("list_vnets failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/azure/nsgs")
def list_nsgs(request: Request, subscription_id: str = Query(...), resource_group: str = Query(...)):
    if not is_subscription_allowed(request, subscription_id):
        raise HTTPException(status_code=403, detail="Not allowed to access this Azure subscription")
    try:
        client = NetworkManagementClient(get_azure_credentials_service_principal(), subscription_id)
        nsgs = client.network_security_groups.list(resource_group)
        return [{"id": nsg.id, "name": nsg.name} for nsg in nsgs]
    except Exception as e:
        logger.exception("list_nsgs failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/azure/subnets")
def list_subnets(request: Request, subscription_id: str = Query(...), resource_group: str = Query(...), vnet_name: str = Query(...)):
    if not is_subscription_allowed(request, subscription_id):
        raise HTTPException(status_code=403, detail="Not allowed to access this Azure subscription")
    try:
        client = NetworkManagementClient(get_azure_credentials_service_principal(), subscription_id)
        subnets = client.subnets.list(resource_group, vnet_name)
        return [{"id": s.id, "name": s.name, "address_prefix": getattr(s, "address_prefix", None) or getattr(s, "addressPrefixes", None)} for s in subnets]
    except Exception as e:
        logger.exception("list_subnets failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/azure/vm-sizes")
def list_vm_sizes(request: Request, subscription_id: str = Query(...), location: str = Query(...)):
    if not is_subscription_allowed(request, subscription_id):
        raise HTTPException(status_code=403, detail="Not allowed to access this Azure subscription")
    if not location:
        raise HTTPException(status_code=400, detail="Missing location parameter")
    try:
        compute_client = ComputeManagementClient(get_azure_credentials_service_principal(), subscription_id)
        sizes = compute_client.virtual_machine_sizes.list(location)
        return [{"name": s.name, "numberOfCores": s.number_of_cores, "memoryInMB": s.memory_in_mb} for s in sizes]
    except Exception as e:
        logger.exception("list_vm_sizes failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/azure/image-definitions")
def list_image_definitions():
    return [{"name": img["name"], "label": img["label"], "gallery": AZURE_SHARED_IMAGE_GALLERY, "subscription_id": AZURE_SHARED_IMAGE_SUBSCRIPTION_ID, "resource_group": AZURE_SHARED_IMAGE_RESOURCE_GROUP, "os_type": img["os_type"]} for img in AZURE_SHARED_IMAGES]

@app.get("/api/azure/image-versions")
def list_image_versions(request: Request, subscription_id: str = Query(...), resource_group: str = Query(...), gallery_name: str = Query(...), image_definition_name: str = Query(...)):
    """
    List gallery image versions.
    - If the request targets the configured shared gallery, always use the service principal and the
      configured shared subscription/resource group to list versions (so users who don't have roles
      on the shared subscription can still see image versions).
    - Otherwise enforce per-user subscription access as before.
    """
    try:
        # Determine if this is the shared gallery request (match gallery OR subscription OR resource group)
        use_shared = (
            (subscription_id and subscription_id == AZURE_SHARED_IMAGE_SUBSCRIPTION_ID)
            or (gallery_name and gallery_name == AZURE_SHARED_IMAGE_GALLERY)
            or (resource_group and resource_group == AZURE_SHARED_IMAGE_RESOURCE_GROUP)
        )

        if use_shared:
            target_subscription = AZURE_SHARED_IMAGE_SUBSCRIPTION_ID
            target_resource_group = AZURE_SHARED_IMAGE_RESOURCE_GROUP
            target_gallery = AZURE_SHARED_IMAGE_GALLERY
            logger.debug("Using shared gallery context for image versions: subscription=%s, resource_group=%s, gallery=%s", target_subscription, target_resource_group, target_gallery)
        else:
            # keep RBAC check for non-shared subscriptions
            if not is_subscription_allowed(request, subscription_id):
                logger.warning("User not allowed to access subscription %s", subscription_id)
                raise HTTPException(status_code=403, detail="Not allowed to access this Azure subscription")
            target_subscription = subscription_id
            target_resource_group = resource_group
            target_gallery = gallery_name

        # Use SP credentials (service principal) — SP should have read access to the gallery subscription
        credentials = get_azure_credentials_service_principal()
        compute_client = ComputeManagementClient(credentials, target_subscription)

        # list_by_gallery_image returns a pageable; iterate and collect
        versions_pager = compute_client.gallery_image_versions.list_by_gallery_image(target_resource_group, target_gallery, image_definition_name)
        versions = []
        for v in versions_pager:
            versions.append({"name": getattr(v, "name", None), "location": getattr(v, "location", None)})

        logger.info("Found %d versions for image '%s' (gallery=%s, sub=%s, rg=%s)", len(versions), image_definition_name, target_gallery, target_subscription, target_resource_group)
        return versions
    except HttpResponseError as hre:
        logger.exception("list_image_versions HttpResponseError: %s", hre)
        # Provide helpful detail for debugging; avoid leaking sensitive token data
        detail = f"{getattr(hre, 'message', None) or str(hre)}"
        raise HTTPException(status_code=500, detail=f"Could not list image versions: {detail}")
    except Exception as e:
        logger.exception("list_image_versions failed: %s", e)
        raise HTTPException(status_code=500, detail=f"Could not list image versions: {e}")

@app.post("/api/azure/deploy-vm")
async def deploy_vm_azure(request: Request):
    data = await request.json()
    required_keys = ["subscription_id", "resource_group", "vnet_name", "subnet_id", "nsg_id", "gallery_name", "image_name", "image_version", "vm_size", "location", "vm_name", "admin_username"]
    for key in required_keys:
        if not data.get(key):
            raise HTTPException(status_code=400, detail=f"Missing field: {key}")
    if not is_subscription_allowed(request, data["subscription_id"]):
        raise HTTPException(status_code=403, detail="Not allowed to access this Azure subscription")
    subscription_id = data["subscription_id"]
    credentials = get_azure_credentials_service_principal()
    compute_client = ComputeManagementClient(credentials, subscription_id)
    network_client = NetworkManagementClient(credentials, subscription_id)
    nic_name = f"{data['vm_name']}-nic"
    ip_config = {"name": "ipconfig1", "subnet": {"id": data["subnet_id"]}, "network_security_group": {"id": data["nsg_id"]}}
    nic_params = {"location": data["location"], "ip_configurations": [ip_config], "enable_accelerated_networking": data.get("accelerated_networking", False)}
    try:
        nic_poller = network_client.network_interfaces.begin_create_or_update(data["resource_group"], nic_name, nic_params)
        nic = nic_poller.result()
    except Exception as e:
        logger.exception("NIC creation failed: %s", e)
        raise HTTPException(status_code=500, detail=f"NIC creation failed: {e}")
    image_version = data.get("image_version")
    if not image_version:
        try:
            versions = compute_client.gallery_image_versions.list(data["image_resource_group"], data["gallery_name"], data["image_name"])
            sorted_versions = sorted(versions, key=lambda v: v.name, reverse=True)
            if not sorted_versions:
                raise HTTPException(status_code=404, detail="No image versions found.")
            image_version = sorted_versions[0].name
        except Exception as e:
            logger.exception("Listing image versions failed: %s", e)
            raise HTTPException(status_code=500, detail=f"Could not determine image_version: {e}")
    image_info = next((i for i in AZURE_SHARED_IMAGES if i["name"] == data["image_name"]), None)
    if not image_info:
        raise HTTPException(status_code=404, detail="Image definition not found.")

    # Build os_profile with careful SSH public key handling:
    os_profile = {"computer_name": data["vm_name"], "admin_username": data["admin_username"]}

    if image_info["os_type"] == "Linux":
        # If an ssh public key was provided, validate and use it (disable password auth).
        # If no ssh public key provided, fallback to password auth (admin_password must be provided).
        raw_pubkey = data.get("ssh_public_key") or ""
        raw_pubkey = raw_pubkey.strip()
        if raw_pubkey:
            # Normalize whitespace/newlines into a single-line OpenSSH public key
            cleaned = " ".join(raw_pubkey.split())
            if not is_valid_ssh_pubkey(cleaned):
                raise HTTPException(status_code=400, detail="Invalid SSH public key format. Provide a valid OpenSSH public key starting with 'ssh-rsa', 'ssh-ed25519' or 'ecdsa-sha2-nistp...'.")
            # Use the ARM expected property name "keyData" for the public key value.
            os_profile["linux_configuration"] = {
                "disable_password_authentication": True,
                "ssh": {
                    "public_keys": [
                        {
                            "path": f"/home/{data['admin_username']}/.ssh/authorized_keys",
                            "keyData": cleaned
                        }
                    ]
                }
            }
        else:
            # No SSH key provided — require an admin_password to enable password auth (disable_password_authentication=False)
            admin_password = data.get("admin_password") or ""
            if not admin_password:
                raise HTTPException(status_code=400, detail="No SSH public key provided for Linux VM and no admin_password supplied. Provide one of them.")
            os_profile["admin_password"] = admin_password
            os_profile["linux_configuration"] = {"disable_password_authentication": False}
    else:
        # Windows / other images: admin_password required
        os_profile["admin_password"] = data.get("admin_password", "")

    vm_params = {
        "location": data["location"],
        "zones": [data["availability_zone"]] if data.get("availability_zone") else None,
        "hardware_profile": {"vm_size": data["vm_size"]},
        "storage_profile": {"image_reference": {"id": f"/subscriptions/{data['image_subscription_id']}/resourceGroups/{data['image_resource_group']}/providers/Microsoft.Compute/galleries/{data['gallery_name']}/images/{data['image_name']}/versions/{image_version}"}},
        "os_profile": os_profile,
        "network_profile": {"network_interfaces": [{"id": nic.id}]}
    }
    try:
        vm_create = compute_client.virtual_machines.begin_create_or_update(data["resource_group"], data["vm_name"], vm_params)
        vm_result = vm_create.result()
        return {"status": "success", "vm_id": vm_result.id}
    except Exception as e:
        logger.exception("VM creation failed: %s", e)
        raise HTTPException(status_code=500, detail=f"VM creation failed: {e}")

@app.get("/healthz")
def healthz():
    return {"status": "ok", "time": datetime.now(timezone.utc).isoformat()}

# --- Debug endpoints to inspect caches & SP subscription visibility (temporary; remove in prod) ---
@app.get("/debug/sp_subs")
def debug_sp_subs():
    """
    Returns what the service principal currently sees (cached).
    Useful to verify the SP has subscription visibility independent of user RBAC.
    """
    subs = get_azure_subscriptions_sp_cached()
    return {"count": len(subs), "subs": subs}

@app.post("/debug/clear_caches")
def debug_clear_caches():
    """
    Clear in-memory caches (SP subs, user->subs, resource-groups).
    Use when you changed role assignments or rotated secrets to force fresh queries.
    """
    try:
        sp_subs_cache.clear()
        user_subs_cache.clear()
        subs_rg_cache.clear()
        user_groups_cache.clear()
        logger.info("Cleared internal caches via /debug/clear_caches")
        return {"cleared": True}
    except Exception as e:
        logger.exception("Failed to clear caches: %s", e)
        return {"cleared": False, "error": str(e)}

# Run with uvicorn pointing to this module: uvicorn backend.unified_main:app --host 0.0.0.0 --port 8000
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.unified_main:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")), reload=True)
