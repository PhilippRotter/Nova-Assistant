"""Authenticated, bounded Frigate metadata access. No HA or model dependencies."""
import re
from urllib.parse import urlsplit


def auth_ready(options):
    """Only TLS-verified endpoints and a dedicated, nonempty login are usable."""
    user=options.get("frigate_username","")
    password=options.get("frigate_password","")
    try:
        base=urlsplit(options.get("frigate_url",""))
        return bool(base.scheme=="https" and base.hostname and base.port!=5000
                    and not (base.username or base.password or base.query or base.fragment)
                    and isinstance(user,str) and re.fullmatch(r"[A-Za-z0-9._]{1,128}",user)
                    and user.lower() not in {"admin","anonymous"}
                    and isinstance(password,str) and 1<=len(password)<=1024)
    except (TypeError,ValueError):
        return False


def public_options(options):
    """Panel options omit private login and Telegram recipient configuration."""
    return {**{k:v for k,v in options.items() if k not in {"frigate_username","frigate_password","shopping_telegram"}},
            "frigate_auth_configured":auth_ready(options)}


def merge_login(old, changes):
    """Keep an existing password only for the exact same endpoint and username."""
    merged={**old,**changes}
    if not merged.get("frigate_url") or not merged.get("frigate_username"):
        merged["frigate_password"]=""
    elif not changes.get("frigate_password"):
        same=all(merged.get(k)==old.get(k) for k in ("frigate_url","frigate_username"))
        merged["frigate_password"]=old.get("frigate_password","") if same else ""
    return merged


def dedicated_login_options(old, changes):
    """Update only Frigate login fields; no model, prompt or catalog mutation."""
    fields={"frigate_url","frigate_username","frigate_password"}
    if set(changes)-fields:
        raise ValueError("Invalid Frigate login fields")
    merged=merge_login(old,changes)
    if not merged.get("frigate_url") and not merged.get("frigate_username"):
        merged["frigate_password"]=""
        return merged
    if not auth_ready(merged):
        raise ValueError("Invalid Frigate login")
    return merged


def profile_allows(profile,username,camera):
    if not isinstance(profile,dict):
        return False
    role=profile.get("role")
    cameras=profile.get("allowed_cameras")
    return (profile.get("username")==username and isinstance(role,str)
            and bool(role) and role.lower() not in {"admin","anonymous"}
            and isinstance(cameras,list) and camera in cameras)


class FrigateAuthError(ValueError):
    """Fixed diagnostic codes only; no response body or credential data."""


def status_error(status,stage):
    if 300<=status<400:
        return FrigateAuthError("Frigate redirect refused")
    if status==429:
        return FrigateAuthError("Frigate rate limited")
    if status in {401,403}:
        return FrigateAuthError("Frigate login refused" if stage=="login" else "Frigate scope refused")
    return FrigateAuthError({"login":"Frigate login endpoint unavailable","profile":"Frigate profile unavailable","events":"Frigate events unavailable"}[stage])


async def authenticated_events(session,options,camera,params):
    """Log in, verify the actual remote role/camera, and GET only event metadata.
    
    The caller provides a dedicated session with no cookie jar. A token is used
    only in this request, not stored, not shared with the LLM, and not logged.
    Never follow redirects or disable TLS verification.
    """
    if not auth_ready(options):
        raise FrigateAuthError("Frigate authentication or event request failed")
    base=options["frigate_url"].rstrip("/")
    username=options["frigate_username"]
    async with session.post(base+"/api/login",json={"user":username,"password":options["frigate_password"]},
                            allow_redirects=False) as response:
        if response.status!=200:
            raise status_error(response.status,"login")
        cookie=response.cookies.get("frigate_token")
        token=cookie.value if cookie is not None else ""
        if not re.fullmatch(r"[A-Za-z0-9._~-]{1,8192}",token):
            raise FrigateAuthError("Frigate login token missing")
    headers={"Authorization":"Bearer "+token}
    async with session.get(base+"/api/profile",headers=headers,allow_redirects=False) as response:
        if response.status!=200:
            raise status_error(response.status,"profile")
        if not profile_allows(await response.json(),username,camera):
            raise FrigateAuthError("Frigate scope refused")
    async with session.get(base+"/api/events",headers=headers,params=params,allow_redirects=False) as response:
        if response.status!=200:
            raise status_error(response.status,"events")
        return await response.json()
