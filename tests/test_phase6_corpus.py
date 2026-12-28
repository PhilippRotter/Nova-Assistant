"""Deterministic synthetic replay protocol. No real model or HA connection."""
from datetime import timedelta
import json
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, patch

import test_conversation_entry as fixture_tests

FAMILIES={
    "room_temperature":"train", "room_humidity":"train", "outdoor_temperature":"train",
    "history_dialog":"train", "room_dialog":"train", "light_alias":"train",
    "offline_vacuum":"train", "ambiguous_tv":"train",
    "outlet":"dev", "timer":"dev", "media":"dev",
    "climate":"holdout", "denied":"holdout", "negative":"holdout", "legacy":"holdout",
}
_NAMES=("Atlas","Birke","Celsius","Domino","Echo","Fabel","Ginkgo","Hafen","Insel","Juno")


def _area(fixture,rooms):
    helpers=sys.modules["homeassistant.helpers"]
    helpers.area_registry.async_get=lambda _:NS(async_list_areas=lambda:rooms,
                                    async_get_area=lambda key:next((room for room in rooms if room.id==key),None))


def _move(fixture,eid,area):
    fixture.rows[eid].area_id=area
    fixture.options["approval_catalog"]["entity_permissions"][eid]["area"]=area
    activation=fixture_tests.import_module(fixture_tests.package.__name__+".approval_activation")
    fixture.options["approval_registry_bindings"][eid]=activation.binding(fixture.hass,eid)


def family_cases(family,f):
    case=f.replay_case
    cases=[]
    if family=="outdoor_temperature":
        eid="sensor.fixture_outdoor"
        _area(f,[NS(id="outside_fixture",name="Beispielterrasse",aliases=("Außen",),floor_id=None)])
        f.add_scoped_fixture(eid,"Beispiel Außensensor","demo","7",
                             {"device_class":"temperature","unit_of_measurement":"°C"},permission="read",guard="")
        _move(f,eid,"outside_fixture")
        return [case(f"{lead} {timing}{outside}?","proposal","measure_temperature",eid)
                for lead in ("Wie warm ist es","Wie kalt ist es","Wie viele Grad haben wir","Temperatur","Warm ist es")
                for timing,outside in (("","draußen"),("","außen"),("jetzt ","draußen"),("aktuell ","außen"))]

    if family in {"room_temperature","room_humidity","room_dialog","history_dialog"}:
        rooms=[]
        for i,name in enumerate(_NAMES[:5]):
            room=f"Beispielraum {name}"
            area=f"room_fixture_{i}"
            eid=f"sensor.fixture_room_{i}"
            humidity=family=="room_humidity"
            kind="humidity" if humidity else "temperature"
            unit="%" if humidity else "°C"
            rooms.append(NS(id=area,name=room,aliases=(),floor_id=None))
            f.add_scoped_fixture(eid,room+" Messung","demo","20",{"device_class":kind,"unit_of_measurement":unit},
                                 permission="read",guard="")
            _move(f,eid,area)
            dialog=f"room-{i}"
            if family=="room_temperature":
                cases.extend(case(text,"proposal","measure_temperature",eid,dialog=dialog) for text in
                    (f"Wie warm ist es im {room}?",f"Warm ist es im {room}.",f"Ist es kalt im {room}?",f"warm im {room}"))
            elif family=="room_humidity":
                cases.extend(case(f"{lead} {room}?","proposal","measure_humidity",eid,dialog=dialog) for lead in
                    ("Wie feucht ist es im","Feucht ist es im","Wie hoch ist die Luftfeuchtigkeit im",
                     "Wie ist die Luftfeuchtigkeit im"))
            elif family=="room_dialog":
                cases.extend([case("Wie warm ist es?","clarify_room",dialog=dialog),
                              case(f"Im {room}","orphaned_followup",dialog=dialog+"-other"),
                              case(f"Im {room}","proposal","measure_temperature",eid,dialog=dialog),
                              case("Und gestern?","clarify_aggregation",dialog=dialog)])
            else:
                start=f.now.replace(hour=0)-timedelta(days=1)
                window=f"{start.isoformat()}/{(start+timedelta(days=1)).isoformat()}"
                history=dict(kind="recorder",targets=[eid],operation="history_mean",
                             period=window,value=18+i,unit="°C",coverage=1)
                cases.extend([case(f"Wie warm ist es im {room}?","proposal","measure_temperature",eid,dialog=dialog),
                              case("Und gestern im Durchschnitt?","proposal","history_mean",eid,period=window,
                                   dialog=dialog,fixture=history),
                              case("Minimum","proposal","history_min",eid,period=window,dialog=dialog),
                              case("Maximum","orphaned_followup",dialog=dialog)])
        _area(f,rooms)
        return cases

    for i,name in enumerate(_NAMES[:5]):
        label=f"Beispiel{name}"
        if family=="light_alias":
            eid=f"light.fixture_table_{i}"
            f.add_scoped_fixture(eid,label+"lampe","shelly","off",{},permission="read",guard="")
            f.add_scoped_fixture(f"light.fixture_spots_{i}",label+" Deckenspots","demo","on",{},permission="read",guard="")
            f.add_scoped_fixture(f"device_tracker.fixture_alias_{i}",label+"lampe","demo","home",{},permission="read",guard="")
            f.options["approval_catalog"]["entity_permissions"].pop(f"device_tracker.fixture_alias_{i}")
            cases.extend(case(text,"proposal","light_status",eid) for text in
                (f"Ist {label}lampe an?",f"Leuchte am {label} gerade an?",
                 f"Ist die Lampe über dem {label} an?",f"Wie ist der Zustand der Lampe {label}?"))
        elif family=="offline_vacuum":
            eid=f"vacuum.fixture_bot_{i}"
            f.add_scoped_fixture(eid,label,"roborock","unavailable",{},permission="read",guard="")
            cases.extend(case(text,"unavailable") for text in
                (f"Was macht {label}?",f"Macht {label} gerade etwas?",f"Was tut {label}?",
                 f"Arbeitet Saugroboter {label} gerade?"))
        elif family=="ambiguous_tv":
            room=f"Beispielraum {name}"
            area=f"tv_area_{i}"
            if i==0:
                _area(f,[NS(id=f"tv_area_{j}",name=f"Beispielraum {n}",aliases=(),floor_id=None)
                         for j,n in enumerate(_NAMES[:5])])
            for side in ("a","b"):
                eid=f"media_player.fixture_tv_{i}_{side}"
                f.add_scoped_fixture(eid,f"Gerät {label} {side}","cast","off",{"device_class":"tv"},
                                     permission="read",guard="")
                _move(f,eid,area)
            cases.extend(case(f"{lead} im {room}?","collision") for lead in
                ("Läuft der Fernseher","Ist der Fernseher an","Spielt der Fernseher","Wie ist der TV-Status"))
        elif family in {"outlet","denied","negative"}:
            eid=f"switch.fixture_switch_{i}"
            f.add_scoped_fixture(eid,label,"shelly","off",{"device_class":"outlet"})
            f.add_rule(eid,"switch_on",f"Schalte {label} ein")
            f.options["rules"][-1]["id"]+=str(i)
            if family=="outlet":
                f.add_rule(eid,"switch_off",f"Schalte {label} aus")
                f.options["rules"][-1]["id"]+=str(i)
                cases.extend(case(text,"proposal",op,eid) for text,op in (
                    (f"Schalte {label} ein","switch_on"),(f"Bitte, schalte {label} ein!","switch_on"),
                    (f"Schalte {label} aus","switch_off"),(f"Schalte bitte {label} aus","switch_off")))
            elif family=="denied":
                f.options["approval_catalog"]["entity_permissions"].pop(eid)
                cases.extend(case(text,"policy_denied") for text in
                    (f"Schalte {label} ein",f"Schalte bitte {label} ein",f"Bitte, schalte {label} ein!",
                     f"Schalte {label} bitte ein"))
            else:
                cases.extend(case(text,"no_candidates") for text in
                    (f"Schalte {label} nicht ein",f"Wenn ich sage schalte {label} ein",
                     f"Schalte {label} ein oder aus",f"Schalte {label} ein?"))
        elif family=="timer":
            eid=f"timer.fixture_timer_{i}"
            f.add_scoped_fixture(eid,label,"timer","idle",{})
            f.add_rule(eid,"timer_start",f"Starte {label} für {{value}} Minuten",factor=60)
            f.options["rules"][-1]["id"]+=str(i)
            cases.extend(case(f"Starte {label} für {n} Minuten","proposal","timer_start",eid,value=n)
                         for n in (2,5,10,20))
        elif family=="media":
            eid=f"media_player.fixture_speaker_{i}"
            f.add_scoped_fixture(eid,label,"sonos","playing",{"group_members":[eid],"supported_features":31})
            f.add_rule(eid,"volume",f"Stelle {label} auf {{value}} Prozent")
            f.options["rules"][-1]["id"]+=str(i)
            cases.extend(case(f"Stelle {label} auf {n} Prozent","proposal","volume",eid,value=n)
                         for n in (10,25,35,50))
        elif family=="climate":
            eid=f"climate.fixture_climate_{i}"
            f.add_scoped_fixture(eid,label,"demo","heat",{"current_temperature":19.5})
            f.add_rule(eid,"climate_temperature",f"Wie warm meldet {label}?")
            f.options["rules"][-1]["id"]+=str(i)
            f.add_rule(eid,"climate_status",f"Welchen Modus meldet {label}?")
            f.options["rules"][-1]["id"]+=str(i)
            cases.extend([case(f"Wie warm meldet {label}?","proposal","climate_temperature",eid),
                          case(f"Welchen Modus meldet {label}?","proposal","climate_status",eid),
                          case(f"Welchen Modus meldet {label} bitte?","proposal","climate_status",eid),
                          case(f"Auf wie viel Grad ist {label} eingestellt?","no_candidates")])
        elif family=="legacy":
            left,right=f"light.fixture_left_{i}",f"light.fixture_right_{i}"
            cases.extend([
                case(f"Schalte {label} links ein und dann schalte {label} rechts aus","proposal","multi",dialog=label),
                case(f"Schalte {label} links nicht ein und dann schalte {label} rechts aus","no_match",dialog=label),
                case(f"Schalte {label} links ein und dann schalte {label} rechts an","policy_denied",dialog=label),
                case(f"Wenn ich sage schalte {label} links ein","policy_denied",dialog=label),
            ])
            cases[-4]["expected"].update(targets=[left,right],value={"steps":[
                case("","proposal","on",left)["expected"],case("","proposal","off",right)["expected"]]})
    if family=="legacy":
        f.options.pop("approval_catalog")
        f.options["allow_control"]=True
        f.options["rules"]=[
            {"id":f"{side}{i}","label":f"Beispiel{name} {place}","entities":[f"light.fixture_{side}_{i}"],
             "operation":op,"commands":[f"Schalte Beispiel{name} {place} {direction}"]}
            for i,name in enumerate(_NAMES[:5])
            for side,place,op,direction in (("left","links","on","ein"),("right","rechts","off","aus"))
        ]
    async def fixture_model(_name,messages,schema,**kwargs):
        if "choice" in schema["properties"]:
            return '{"choice":"1"}'
        utterance=messages[-1]["content"].casefold()
        index=next(i for i,name in enumerate(_NAMES[:5]) if f"beispiel{name}".casefold() in utterance)
        return json.dumps({"routes":[{"id":f"{side}{index}","value":None} for side in ("left","right")]})
    f.provider._chat=AsyncMock(side_effect=fixture_model)
    return cases


class Phase6SyntheticCorpusTest(unittest.IsolatedAsyncioTestCase):
    async def test_family_wise_replay_corpus(self):
        totals={split:[0,0,0] for split in ("train","dev","holdout")}
        failed=[]
        self.assertEqual(len(FAMILIES),15)
        for family,split in FAMILIES.items():
            f=fixture_tests.ConversationEntryTest()
            f.setUp()
            try:
                cases=family_cases(family,f)
                self.assertEqual(len(cases),20,family)
                helpers=sys.modules["homeassistant.helpers"]
                dynamic=fixture_tests.import_module(fixture_tests.package.__name__+".dynamic_access")
                with patch.multiple(dynamic,ar=helpers.area_registry,dr=helpers.device_registry,
                                    er=helpers.entity_registry,fr=helpers.floor_registry):
                    report=await f.run_replay(f.replay_module(),cases)
                totals[split][0]+=len(cases)
                totals[split][1]+=report["correct"]
                totals[split][2]+=report["model_api_calls"]
                failed.extend((family,i,row["actual"]) for i,row in enumerate(report["cases"]) if not row["correct"])
            finally:
                f.doCleanups()
        print(f"Phase 6 synthetic protocol (cases, exact, model API): {totals}")
        self.assertEqual(failed,[])
