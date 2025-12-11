import streamlit as st
import base64
import json
import os
from typing import Optional, Dict


def _is_local_dev() -> bool:
    """Detect local development environment."""
    try:
        host = st.context.headers.get("Host", "localhost")
        return "localhost" in host or "127.0.0.1" in host
    except:
        return True


def get_authenticated_user_email() -> Optional[str]:
    """
    Get authenticated user email from Azure Easy Auth headers.
    
    Method: Read X-MS-CLIENT-PRINCIPAL header (injected by Azure Easy Auth)
    Reference: https://learn.microsoft.com/en-us/azure/app-service/configure-authentication-user-identities
    
    Returns:
        User email string or None if not authenticated
    """
    # Local development mock
    if _is_local_dev() or os.getenv("DEV_MODE") == "true":
        return "dev.user@example.com"
    
    try:
        # Method 1: Simple header (fastest)
        user_email = st.context.headers.get("X-MS-CLIENT-PRINCIPAL-NAME")
        if user_email:
            return user_email
        
        # Method 2: Parse full principal header (base64 encoded JSON)
        principal_header = st.context.headers.get("X-MS-CLIENT-PRINCIPAL")
        if not principal_header:
            return None
        
        # Decode base64 and parse JSON
        decoded_bytes = base64.b64decode(principal_header)
        principal_data = json.loads(decoded_bytes.decode('utf-8'))
        
        # Extract email from claims array
        claims = principal_data.get('claims', [])
        for claim in claims:
            claim_type = claim.get('typ', '').lower()
            if any(key in claim_type for key in ['email', 'upn', 'preferred_username', 'emailaddress']):
                return claim.get('val')
        
        return None
        
    except Exception as e:
        st.error(f"Authentication error: {e}")
        return None


def get_user_details() -> Dict[str, any]:
    """
    Get detailed user information from Azure Easy Auth headers.
    
    Returns:
        Dictionary with user_id, email, name, provider, all_claims
    """
    result = {
        "user_id": None,
        "email": None,
        "name": None,
        "provider": None,
        "all_claims": {}
    }
    
    # Local development mock
    if _is_local_dev() or os.getenv("DEV_MODE") == "true":
        result.update({
            "user_id": "dev-user-123",
            "email": "dev.user@example.com",
            "name": "Dev User",
            "provider": "aad"
        })
        return result
    
    try:
        # Get basic info from simple headers
        result['email'] = st.context.headers.get("X-MS-CLIENT-PRINCIPAL-NAME")
        result['user_id'] = st.context.headers.get("X-MS-CLIENT-PRINCIPAL-ID")
        result['provider'] = st.context.headers.get("X-MS-CLIENT-PRINCIPAL-IDP")
        
        # Parse detailed principal header
        principal_header = st.context.headers.get("X-MS-CLIENT-PRINCIPAL")
        if principal_header:
            decoded_bytes = base64.b64decode(principal_header)
            principal_data = json.loads(decoded_bytes.decode('utf-8'))
            
            result['provider'] = principal_data.get('auth_typ', result['provider'])
            
            # Extract all claims
            claims = principal_data.get('claims', [])
            claims_dict = {claim['typ']: claim['val'] for claim in claims}
            result['all_claims'] = claims_dict
            
            # Extract email if not already set
            if not result['email']:
                for key in ['email', 'emails', 'preferred_username']:
                    if key in claims_dict:
                        result['email'] = claims_dict[key]
                        break
            
            # Extract name
            result['name'] = claims_dict.get('name')
            
            # Extract user ID (oid = Azure AD object identifier)
            if not result['user_id']:
                result['user_id'] = claims_dict.get('oid') or claims_dict.get('sub')
        
        return result
        
    except Exception as e:
        st.error(f"Error parsing user details: {e}")
        return result


def is_authenticated() -> bool:
    """Check if user is authenticated."""
    return get_authenticated_user_email() is not None