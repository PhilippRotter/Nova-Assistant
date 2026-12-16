"""Optional read-only Frigate event metadata, never images or identifying sublabels."""
import asyncio
from datetime import datetime, timezone, timedelta
from aiohttp import DummyCookieJar
from homeassistant.helpers.aiohttp_client import async_get_clientsession, async_create_clientsession
from homeassistant.util import dt as dt_util
from .core import Invalid, finite, validate_url
from .frigate_scope import filtered_metadata
from .frigate_auth import auth_ready, authenticated_events

async def query_events(hass,rule,options,language):
    base=validate_url(options["frigate_url"])
    now=dt_util.now()
    start=now.astimezone(timezone.utc)-timedelta(days=1)
    end=now
    if rule.period in {"today","yesterday"}:
        start=now.replace(hour=0,minute=0,second=0,microsecond=0)-timedelta(days=rule.period=="yesterday")
        end=min(now,start+timedelta(days=1))
    params={"camera":rule.camera_name,"after":start.timestamp(),"before":end.timestamp(),"limit":10,"include_thumbnails":0}
    if rule.event_label:
        params["label"]=rule.event_label
    async with asyncio.timeout(min(options["timeout"],10)):
        if auth_ready(options):
            # Do not place Frigate authentication cookies in HA's shared session.
            try:
                async with async_create_clientsession(hass,auto_cleanup=False,cookie_jar=DummyCookieJar()) as session:
                    raw=await authenticated_events(session,options,rule.camera_name,params)
            except ValueError as err:
                raise Invalid("Frigate authentication or event request failed") from err
        elif rule.module:
            raise Invalid("Frigate authentication or event request failed")
        else:
            # Backward compatibility only for legacy, unscoped installations.
            session=async_get_clientsession(hass)
            async with session.get(base+"/api/events",params=params,allow_redirects=False) as response:
                if response.status!=200:
                    raise Invalid("Invalid Frigate event response")
                raw=await response.json()
    if not isinstance(raw,list):
        raise Invalid("Invalid Frigate event response")
    events=[]
    for event in raw[:10]:
        if not isinstance(event,dict) or event.get("camera")!=rule.camera_name or (rule.event_label and event.get("label")!=rule.event_label):
            continue
        try:
            stamp=finite(event.get("start_time"))
            if not start.timestamp()<=stamp<=end.timestamp():
                continue
            label=event.get("label","")
            if not isinstance(label,str) or not label or len(label)>40:
                continue
            events.append((stamp,label))
        except Invalid:
            continue
    if rule.module:
        try:
            events=filtered_metadata(raw,rule.camera_name,rule.event_label,start.timestamp(),end.timestamp())
        except ValueError as err:
            raise Invalid("Invalid Frigate event response") from err
    de=language.startswith("de")
    if not events:
        return rule.label+": "+("Keine passenden gespeicherten Ereignisse im Zeitraum." if de else "No matching stored events in the period.")
    stamp,label=max(events,key=lambda e:e[0])
    labels={"person":"Person","car":"Fahrzeug","dog":"Hund","cat":"Katze","bicycle":"Fahrrad","motorcycle":"Motorrad","truck":"Lkw","bus":"Bus"}
    if de:
        label=labels.get(label,label)
    date=dt_util.as_local(datetime.fromtimestamp(stamp,timezone.utc)).strftime("%d.%m. %H:%M")
    return rule.label+": "+(f"Letztes gespeichertes passendes Ereignis: {label}, {date} Uhr. {len(events)} Treffer in der begrenzten Abfrage." if de else f"Latest matching stored event: {label}, {date}. {len(events)} results in the limited query.")
