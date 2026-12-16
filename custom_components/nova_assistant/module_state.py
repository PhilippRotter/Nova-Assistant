"""Conservative German rendering of known scalar states; no model involvement."""
def state_stamp(state, module):
    """Report receipt for module states, preserving legacy timestamp semantics."""
    return (getattr(state, "last_reported", None) if module else None) or state.last_updated

def translated_state(domain, device_class, attribute, value):
    if attribute == "hvac_action":
        return {"heating":"heizt","cooling":"kühlt","idle":"inaktiv","off":"aus","defrosting":"taut ab"}.get(value,value)
    if attribute:
        return value
    if domain == "binary_sensor":
        pairs = {"motion":("Bewegung erkannt","keine Bewegung erkannt"),
                 "occupancy":("belegt","nicht belegt"),
                 "presence":("anwesend","nicht anwesend"),
                 "door":("offen","geschlossen"),"window":("offen","geschlossen"),
                 "connectivity":("verbunden","nicht verbunden"),
                 "running":("läuft","läuft nicht"),"power":("an","aus"),
                 "problem":("Störung erkannt","keine Störung gemeldet")}
        on,off = pairs.get(device_class,("aktiv","inaktiv"))
        return {"on":on,"off":off}.get(value,value)
    if domain in {"light","switch","input_boolean"}:
        return {"on":"ein","off":"aus"}.get(value,value)
    if domain == "media_player":
        return {"playing":"Wiedergabe läuft","paused":"pausiert","idle":"inaktiv","off":"aus","on":"ein","standby":"Standby","buffering":"puffert"}.get(value,value)
    if domain == "sensor" and device_class == "enum":
        return {"unplugged":"nicht angeschlossen","charging":"lädt","connected":"verbunden","disconnected":"getrennt","plugged":"angeschlossen","paused":"pausiert"}.get(value,value)
    return value


def read_attribute_problem(domain,attribute,state,value):
    """Do not present a remembered setting as active light output."""
    if domain=="light" and attribute=="brightness":
        if state=="off":
            return "Light is off"
        if value is not None and (type(value) not in {int,float} or not 0<=value<=255):
            return "Invalid brightness value"
    if value is None or value in ("unknown","unavailable",""):
        return "Unavailable attribute"
    return None
