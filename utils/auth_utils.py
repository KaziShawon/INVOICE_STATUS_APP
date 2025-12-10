"""
Azure App Service Easy Auth utilities for Streamlit.
Based on Microsoft documentation:
- https://learn.microsoft.com/en-us/azure/app-service/configure-authentication-user-identities
- https://learn.microsoft.com/en-us/azure/app-service/configure-authentication-oauth-tokens

Requires: Token Store enabled in Azure App Service Authentication settings
Python: 3.11.9
Streamlit: >= 1.41.1
"""

import streamlit as st
import requests
import os
from typing import Optional, Dict


def _is_local_dev() -> bool:
    """Detect local development environment."""
    try:
        host = st.context.headers.get("Host", "localhost")
        return "localhost" in host or "127.0.0.1" in host
    except:
        return True


def _get_base_url() -> str:
    """Construct base URL from request headers."""
    try:
        host = st.context.headers.get("Host")
        if host:
            scheme = "https" if "azurewebsites.net" in host else "http"
            return f"{scheme}://{host}"
    except:
        pass
    return "http://localhost:8501"


def get_authenticated_user_email() -> Optional[str]:
    """
    Get authenticated user email from Azure Easy Auth.
    
    Uses /.auth/me endpoint as documented in:
    https://learn.microsoft.com/en-us/azure/app-service/configure-authentication-user-identities
    
    Returns:
        User email string or None if not authenticated
    """
    # Local development mock
    if _is_local_dev() or os.getenv("DEV_MODE") == "true":
        return "dev.user@example.com"
    
    try:
        # Call /.auth/me endpoint with session cookies
        base_url = _get_base_url()
        headers = {}
        
        # Forward authentication cookies from current session
        cookie = st.context.headers.get("Cookie")
        if cookie:
            headers["Cookie"] = cookie
        
        response = requests.get(
            f"{base_url}/.auth/me",
            headers=headers,
            timeout=5
        )
        
        if response.status_code != 200:
            return None
        
        # Parse response - returns list with one dict
        data = response.json()
        if not isinstance(data, list) or len(data) == 0:
            return None
        
        user_data = data[0]
        
        # Extract email from user_claims array
        user_claims = user_data.get("user_claims", [])
        for claim in user_claims:
            claim_type = claim.get("typ", "").lower()
            # Check common email claim types
            if any(key in claim_type for key in [
                "email",
                "upn", 
                "preferred_username",
                "emailaddress"
            ]):
                return claim.get("val")
        
        # Fallback to user_id field
        return user_data.get("user_id")
        
    except requests.exceptions.RequestException:
        return None
    except (ValueError, KeyError):
        return None


def get_user_details() -> Dict[str, any]:
    """
    Get detailed user information from /.auth/me endpoint.
    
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
        base_url = _get_base_url()
        headers = {}
        
        cookie = st.context.headers.get("Cookie")
        if cookie:
            headers["Cookie"] = cookie
        
        response = requests.get(
            f"{base_url}/.auth/me",
            headers=headers,
            timeout=5
        )
        
        if response.status_code != 200:
            return result
        
        data = response.json()
        if not isinstance(data, list) or len(data) == 0:
            return result
        
        user_data = data[0]
        result["provider"] = user_data.get("provider_name")
        
        # Parse claims
        user_claims = user_data.get("user_claims", [])
        claims_dict = {c["typ"]: c["val"] for c in user_claims}
        result["all_claims"] = claims_dict
        
        # Extract email
        for key in ["email", "emails", "preferred_username"]:
            if key in claims_dict:
                result["email"] = claims_dict[key]
                break
        
        # Extract name
        result["name"] = claims_dict.get("name")
        
        # Extract user ID (oid = object identifier in Azure AD)
        result["user_id"] = claims_dict.get("oid") or claims_dict.get("sub")
        
        return result
        
    except Exception:
        return result


def is_authenticated() -> bool:
    """Check if user is authenticated."""
    return get_authenticated_user_email() is not None