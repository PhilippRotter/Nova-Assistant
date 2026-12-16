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
    """Panel responses must never contain Frigate login credentials."""
    return {**{k:v for k,v in options.items() if k not in {"frigate_username","frigate_password"}},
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


def profile_allows(profile,username,camera):
    if not isinstance(profile,dict):
        return False
    role=profile.get("role")
    cameras=profile.get("allowed_cameras")
    return (profile.get("username")==username and isinstance(role,str)
            and bool(role) and role.lower() not in {"admin","anonymous"}
            and isinstance(cameras,list) and camera in cameras)


async def authenticated_events(session,options,camera,params):
    """Log in, verify the actual remote role/camera, and GET only event metadata.
    
    The caller provides a dedicated session with no cookie jar. A token is used
    only in this request, not stored, not shared with the LLM, and not logged.
    Never follow redirects or disable TLS verification.
    """
    if not auth_ready(options):
        raise ValueError("Invalid Frigate authentication")
    base=options["frigate_url"].rstrip("/")
    username=options["frigate_username"]
    async with session.post(base+"/api/login",json={"user":username,"password":options["frigate_password"]},
                            allow_redirects=False) as response:
        if response.status!=200:
            raise ValueError("Frigate authentication failed")
        cookie=response.cookies.get("frigate_token")
        token=cookie.value if cookie is not None else ""
        if not re.fullmatch(r"[A-Za-z0-9._~-]{1,8192}",token):
            raise ValueError("Frigate authentication failed")
    headers={"Authorization":"Bearer "+token}
    async with session.get(base+"/api/profile",headers=headers,allow_redirects=False) as response:
        if response.status!=200 or not profile_allows(await response.json(),username,camera):
            raise ValueError("Frigate authentication failed")
    async with session.get(base+"/api/events",headers=headers,params=params,allow_redirects=False) as response:
        if response.status!=200:
            raise ValueError("Frigate event request failed")
        return await response.json()
