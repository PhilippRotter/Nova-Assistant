"""End-to-end integration test in a disposable official HA image.

No access to a user's HA, real Ollama, hardware, tokens or external networks.
"""
import asyncio
import json
import pathlib
import shutil
import sys
import tempfile
import time
from aiohttp import web, ClientSession, ClientTimeout

BASE="http://127.0.0.1:8123"
MODEL="nova-ci"
CALLS=[]

async def tags(request):
    print("Mock Ollama tags received",flush=True)
    return web.json_response({"models":[{"name":MODEL}]})

async def chat(request):
    body=await request.json()
    CALLS.append(body)
    assert body["model"]==MODEL and body["stream"] is False
    text=body["messages"][-1]["content"]
    if "intent" in body.get("format",{}).get("properties",{}):
        kind=body["format"]["properties"]["intent"]["enum"][0]
        return web.json_response({"message":{"role":"assistant","content":json.dumps({"intent":kind})},"done":True})
    if "choice" in body.get("format",{}).get("properties",{}):
        return web.json_response({"message":{"role":"assistant","content":json.dumps({"choice":"1"})},"done":True,"eval_count":8,"eval_duration":50000000})
    if "operation" in body.get("format",{}).get("properties",{}):
        props=body["format"]["properties"]
        allowed=props["operation"]["enum"]
        op=next((x for x in ("on","brightness","color","effect","combined") if x in allowed),"unknown")
        output={"operation":op}
        if "brightness" in props:
            output.update(brightness=40,setting="color",value="rot",transition=0)
        elif "value" in props:
            output.update(value={"brightness":"40","color":"blau","effect":"breathe"}.get(op,""),transition=0)
        return web.json_response({"message":{"role":"assistant","content":json.dumps(output)},"done":True,
                                  "eval_count":8,"eval_duration":50000000})
    rid={"bad response":"invalid_id","turn the test lamp on":"light_on","turn test light off":"light_off","what happened at the test camera":"camera_events"}.get(text,"power")
    return web.json_response({"message":{"role":"assistant","content":json.dumps({"routes":[{"id":rid,"value":None}]})},"done":True})

async def events(request):
    assert request.query["camera"]=="ci_camera"
    assert request.query["include_thumbnails"]=="0"
    assert request.query["label"]=="person"
    return web.json_response([
        {"camera":"ci_camera","label":"person","start_time":time.time()-30,"sub_label":"PRIVATE_SYNTHETIC"},
        {"camera":"other_camera","label":"person","start_time":time.time()-10,"sub_label":"OTHER_SYNTHETIC"}
    ])

async def wait_ready(session,process):
    for _ in range(120):
        if process.returncode is not None:
            raise RuntimeError("HA exited before becoming ready")
        try:
            async with session.get(BASE+"/api/onboarding") as response:
                if response.status==200 and isinstance(await response.json(),list):
                    return
        except Exception:
            pass
        await asyncio.sleep(1)
    raise RuntimeError("HA onboarding readiness timed out")

async def shopping_auth_e2e(session, req, owner_token, agent):
    """Exercise the production shopping migration through real HA user sessions."""
    from contextlib import asynccontextmanager
    from itertools import count

    @asynccontextmanager
    async def connect(access_token):
        async with session.ws_connect(BASE+"/api/websocket") as socket:
            assert (await socket.receive_json())["type"]=="auth_required"
            await socket.send_json({"type":"auth","access_token":access_token})
            assert (await socket.receive_json())["type"]=="auth_ok"
            ids=count(1)

            async def command(kind, **data):
                mid=next(ids)
                await socket.send_json({"id":mid,"type":kind,**data})
                result=await socket.receive_json(timeout=20)
                assert result.get("id")==mid and result.get("success"),result
                return result["result"]

            async def assist(text, conversation_id=None, *, expected_error=None):
                mid=next(ids)
                await socket.send_json({"id":mid,"type":"assist_pipeline/run","pipeline":pipeline_id,
                                        "start_stage":"intent","end_stage":"intent",
                                        "input":{"text":text},"conversation_id":conversation_id})
                response=None
                async with asyncio.timeout(20):
                    while True:
                        message=await socket.receive_json()
                        assert message.get("id")==mid,message
                        if message["type"]=="result":
                            assert message["success"],message
                            continue
                        event=message["event"]
                        if event["type"]=="intent-start":
                            assert event["data"]["engine"]==agent,event
                        elif event["type"]=="intent-end":
                            response=event["data"]["intent_output"]
                        elif event["type"]=="error":
                            assert expected_error is not None and event["data"]["code"]==expected_error,event
                            assert response is None,event
                            return
                        elif event["type"]=="run-end":
                            assert expected_error is None and response is not None,event
                            return response

            yield command,assist

    async def create_member(command, name):
        user=(await command("config/auth/create",name=name,group_ids=["system-users"]))["user"]
        assert user["is_active"] and user["group_ids"]==["system-users"],user
        username="nova_ci_"+name.lower()
        password="ci-only-shopping-password"
        await command("config/auth_provider/homeassistant/create",user_id=user["id"],
                      username=username,password=password)
        client=BASE+"/"
        flow=await req("POST","/auth/login_flow",json={"client_id":client,
                       "redirect_uri":client,"handler":["homeassistant",None]})
        login=await req("POST","/auth/login_flow/"+flow["flow_id"],
                        json={"client_id":client,"username":username,"password":password})
        assert login["type"]=="create_entry"
        token=await req("POST","/auth/token",data={"grant_type":"authorization_code",
                        "client_id":client,"code":login["result"]})
        return user["id"],token["access_token"]

    def speech(response):
        return response["response"]["speech"]["plain"]["speech"]

    headers={"Authorization":"Bearer "+owner_token}
    flow=await req("POST","/api/config/config_entries/flow",headers=headers,json={"handler":"shopping_list"})
    if flow["type"]=="form":
        flow=await req("POST","/api/config/config_entries/flow/"+flow["flow_id"],headers=headers,json={})
    assert flow["type"]=="create_entry",flow
    lists=[]
    for _ in range(20):
        states=await req("GET","/api/states",headers=headers)
        lists=[state["entity_id"] for state in states if state["entity_id"].startswith("todo.")]
        if lists:
            break
        await asyncio.sleep(1)
    assert len(lists)==1,lists
    target=lists[0]

    async def snapshot():
        response=await req("POST","/api/services/todo/get_items?return_response",headers=headers,
                           json={"entity_id":target})
        return {row["summary"].casefold(): (row["uid"],row["status"])
                for row in response["service_response"][target]["items"]}

    async with connect(owner_token) as (admin,admin_assist):
        owner=await admin("auth/current_user")
        assert owner["is_admin"],owner
        # Onboarding uses English, while the production-style commands and list name are German.
        await admin("config/entity_registry/update",entity_id=target,name="Einkaufsliste")
        member_id,member_token=await create_member(admin,"Member")
        outsider_id,outsider_token=await create_member(admin,"Outsider")

        pipeline=await admin("assist_pipeline/pipeline/create",name="Nova CI Shopping",language="de",
                             conversation_engine=agent,conversation_language="de",prefer_local_intents=False,
                             stt_engine=None,stt_language=None,tts_engine=None,tts_language=None,tts_voice=None,
                             wake_word_entity=None,wake_word_id=None)
        pipeline_id=pipeline["id"]
        subjects=[owner["id"],member_id]
        rules=[{"id":"ci_shopping_read","operation":"list","label":"Einkaufsliste",
                "entities":[target],"fast_aliases":["Was steht auf der Einkaufsliste?"]}]
        for operation,command in (
            ("shopping_add","Setze {text} auf die Einkaufsliste"),
            ("shopping_complete","Hak {text} auf der Einkaufsliste ab"),
            ("shopping_remove","Streiche {text} von der Einkaufsliste"),
        ):
            rules.append({"id":"ci_"+operation,"operation":operation,"label":"Einkaufsliste",
                          "entities":[target],"users":subjects,"commands":[command]})
        before=await admin("nova_assistant/get")
        await admin("nova_assistant/save",rules=rules,expected_rules_sha256=before["rules_sha256"])

        draft={"schema":"nova.phase3.approval_draft.v1","status":"draft_not_active","default_permission":"none",
               "entity_permissions":{target:{"area":"ci_kitchen","permission":"control",
                                             "implementation_guard":"CI reviewed shopping list rule scope"}}}
        stored=await admin("nova_assistant/approval_draft_get")
        review=await admin("nova_assistant/approval_preview",catalog=draft)
        draft_saved=await admin("nova_assistant/approval_draft_save",catalog=draft,
                                expected_revision=stored["revision"],expected_sha256=review["sha256"])
        current=await admin("nova_assistant/approval_active_get")
        active=await admin("nova_assistant/approval_activate",revision=draft_saved["revision"],
                           sha256=review["sha256"],registry_sha256=review["registry_sha256"],
                           expected_active=current["sha256"],confirm="ACTIVATE_READ_ONLY")
        assert active["status"]=="active_read_only",active
        pre_migration=await admin("nova_assistant/get")

        async with connect(member_token) as (member,member_assist), connect(outsider_token) as (outsider,outsider_assist):
            member_user=await member("auth/current_user")
            outsider_user=await outsider("auth/current_user")
            assert member_user["id"]==member_id and not member_user["is_admin"]
            assert outsider_user["id"]==outsider_id and not outsider_user["is_admin"]

            calls_start=len(CALLS)
            phrase="Setze mir bitte eine Probebirne auf die Einkaufs Liste."
            assert await snapshot()=={}
            # A native list can already contain completed labels longer than Nova's input limits.
            long_summary = "Synthetischer erledigter Artikel für Assist. " * 4
            long_summary = long_summary.strip()
            assert len(long_summary) > 160
            await req("POST","/api/services/todo/add_item",headers=headers,
                      json={"entity_id":target,"item":long_summary})
            key = long_summary.casefold()
            native_seed = await snapshot()
            assert set(native_seed)=={key} and native_seed[key][1]=="needs_action",native_seed
            uid = native_seed[key][0]
            await req("POST","/api/services/todo/update_item",headers=headers,
                      json={"entity_id":target,"item":uid,"status":"completed"})
            baseline = {key:(uid,"completed")}
            assert await snapshot()==baseline
            denied=await member_assist(phrase)
            assert "nicht eindeutig, freigegeben oder verfügbar" in speech(denied),denied
            assert await snapshot()==baseline

            preview=await admin("nova_assistant/shopping_activate",entity_id=target)
            assert preview["status"]=="reviewed",preview
            applied=await admin("nova_assistant/shopping_activate",entity_id=target,
                                expected_review=preview["review_sha256"],confirm="ACTIVATE_EXISTING_SHOPPING_LIST")
            assert applied["status"]=="activated" and applied["active_sha256"]==preview["planned_active_sha256"],applied
            current=await admin("nova_assistant/approval_active_get")
            assert current["status"]=="active_device_commands" and current["sha256"]==applied["active_sha256"],current
            post_migration=await admin("nova_assistant/get")
            options=post_migration["options"]
            assert not options["allow_control"] and not options["allow_routines"]
            assert post_migration["rules_sha256"]==pre_migration["rules_sha256"]
            assert options["approval_registry_bindings"]==pre_migration["options"]["approval_registry_bindings"]
            grants=options["approval_catalog"]["entity_permissions"]
            assert set(grants)=={target} and grants[target]["implementation_guard"]=="nova_device_commands_v1",grants

            denied=await outsider_assist(phrase)
            assert "nicht eindeutig, freigegeben oder verfügbar" in speech(denied),denied
            assert await snapshot()==baseline
            added=await member_assist(phrase)
            assert "hinzugefügt" in speech(added),added
            initial=await snapshot()
            assert set(initial)=={key,"probebirne"} and initial[key]==baseline[key] and initial["probebirne"][1]=="needs_action",initial
            read=await member("conversation/process",agent_id=agent,language="de",
                              text="Zeig mir die Einkaufsliste.")
            assert "probebirne" in speech(read).casefold(),read
            lookup=await member("conversation/process",agent_id=agent,language="de",
                                text="Steht Probebirne schon auf der Liste?")
            assert "probebirne" in speech(lookup) and "noch offen" in speech(lookup),lookup
            count=await member("conversation/process",agent_id=agent,language="de",
                               text="Wie viele Artikel stehen auf der Einkaufsliste?")
            assert "Ein Eintrag ist noch offen" in speech(count),count
            assert await snapshot()==initial
            asked=await member_assist("Hake auf der Einkaufsliste Probebirne ab.")
            assert "Möchtest du wirklich" in speech(asked) and "probebirne" in speech(asked),asked
            assert await snapshot()==initial
            completed=await member_assist("Ja, mach das",asked["conversation_id"])
            assert "probebirne" in speech(completed) and "wurde abgehakt" in speech(completed),completed
            repeated=await member_assist("Ja",asked["conversation_id"])
            assert "keine offene" in speech(repeated),repeated
            done=await snapshot()
            assert done=={**baseline,"probebirne":(initial["probebirne"][0],"completed")},done

            added=await admin_assist("Setze eine Testpflaume auf die Einkaufsliste.")
            assert "hinzugefügt" in speech(added),added
            before_delete=await snapshot()
            assert set(before_delete)=={key,"probebirne","testpflaume"} and before_delete[key]==baseline[key] and before_delete["testpflaume"][1]=="needs_action"
            denied=await outsider_assist("Streiche Testpflaume von der Einkaufsliste.")
            assert "nicht eindeutig, freigegeben oder verfügbar" in speech(denied),denied
            pending=await member_assist("Streiche eine Testpflaume von der Einkaufsliste.")
            assert speech(pending).startswith("Soll ich"),pending
            assert await snapshot()==before_delete
            dialog=pending["conversation_id"]
            await outsider_assist("Ja",dialog,expected_error="intent-unauthorized")
            assert await snapshot()==before_delete
            confirmed=await member_assist("Ja",dialog)
            assert "entfernt" in speech(confirmed),confirmed
            assert await snapshot()==done
            repeated=await member_assist("Ja",dialog)
            assert "keine offene" in speech(repeated),repeated
            assert await snapshot()==done
            no_export=await member_assist("Schick mir die Einkaufsliste.")
            assert "kein eindeutiger freigegebener Telegram-Empfänger" in speech(no_export),no_export
            assert await snapshot()==done
            spelling=await member_assist("Auf die Einkaufsliste bitte Maisgrieß schreiben.")
            assert "maisgrieß" in speech(spelling) and "hinzugefügt" in speech(spelling),spelling
            spelled=await snapshot()
            assert set(spelled)==set(done)|{"maisgriess"},spelled
            stored=(await req("POST","/api/services/todo/get_items?return_response",headers=headers,
                              json={"entity_id":target}))["service_response"][target]["items"]
            assert any(row["summary"]=="maisgrieß" and row["status"]=="needs_action" for row in stored),stored
            assert len(CALLS)==calls_start
    print("PASS: authenticated HA Assist shopping migration, CRUD, scoped denial and one-time confirmation")


async def main():
    # Verify the actual HA colour conversion used by the XY pilot in the
    # disposable HA image, independent of the unit-test mock.
    import types
    package=types.ModuleType("nova_ci_light_pilot")
    package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
    sys.modules[package.__name__]=package
    from nova_ci_light_pilot.light_pilot import xy_target
    from nova_ci_light_pilot.light_curves import translated
    from homeassistant.util.color import value_to_brightness
    assert translated(((1,0),(40,0),(100,100)),20)==0
    assert translated(((1,1),(40,20),(100,100)),100)==255
    assert abs(translated(((1,1),(40,20),(100,100)),40)-value_to_brightness((1,100),20))<=2
    red,green,blue=(xy_target(c) for c in ("rot","grün","blau"))
    assert red[0]>green[0]>blue[0] and green[1]>red[1]>blue[1],(red,green,blue)
    app=web.Application()
    app.router.add_get("/api/tags",tags)
    app.router.add_post("/api/chat",chat)
    app.router.add_get("/api/events",events)
    runner=web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner,"127.0.0.1",11434).start()
    try:
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory)
            (root/"configuration.yaml").write_text("""frontend:
config:
api:
conversation:
assist_pipeline:
recorder:
http:
  server_host: 127.0.0.1
timer:
  nova_ci_timer:
    name: Nova CI Timer
input_boolean:
  nova_ci_light:
    initial: false
template:
  - sensor:
      - name: Nova CI Room Temperature
        unique_id: nova_ci_room_temperature
        device_class: temperature
        unit_of_measurement: "°C"
        state: "21.4"
      - name: Nova CI Room Humidity
        unique_id: nova_ci_room_humidity
        device_class: humidity
        unit_of_measurement: "%"
        state: "54.2"
      - name: Nova CI Other Temperature
        unique_id: nova_ci_other_temperature
        device_class: temperature
        unit_of_measurement: "°C"
        state: "22.3"
  - light:
      - name: Nova CI Light
        unique_id: nova_ci_light
        state: "{{ is_state('input_boolean.nova_ci_light', 'on') }}"
        turn_on:
          - action: input_boolean.turn_on
            target:
              entity_id: input_boolean.nova_ci_light
        turn_off:
          - action: input_boolean.turn_off
            target:
              entity_id: input_boolean.nova_ci_light
""",encoding="utf-8")
            shutil.copytree(pathlib.Path(__file__).parents[1]/"custom_components",root/"custom_components")
            log=root/"startup.log"
            with log.open("wb") as stream:
                process=await asyncio.create_subprocess_exec(sys.executable,"-m","homeassistant","--config",directory,"--skip-pip",stdout=stream,stderr=stream)
                try:
                    async with ClientSession(timeout=ClientTimeout(total=30)) as session:
                        await wait_ready(session,process)
                        async def req(method,path,**kwargs):
                            async with session.request(method,BASE+path,**kwargs) as response:
                                data=await response.json()
                                if response.status>=400:
                                    raise AssertionError(f"{path}: HTTP {response.status}: {str(data)[:500]}")
                                return data
                        async with session.get("http://127.0.0.1:11434/api/tags") as response:
                            assert (await response.json())["models"][0]["name"]==MODEL
                        owner=await req("POST","/api/onboarding/users",json={"name":"CI Owner","username":"nova_ci","password":"ci-only-password-12345","language":"en","client_id":BASE+"/"})
                        token=await req("POST","/auth/token",data={"grant_type":"authorization_code","code":owner["auth_code"],"client_id":BASE+"/"})
                        headers={"Authorization":"Bearer "+token["access_token"]}
                        await req("POST","/api/states/sensor.nova_test_power",headers=headers,json={"state":"123.4","attributes":{"unit_of_measurement":"W","device_class":"power","friendly_name":"CI power"}})
                        await req("POST","/api/states/sensor.nova_test_backup",headers=headers,json={"state":"0.1234","attributes":{"unit_of_measurement":"kW","device_class":"power","friendly_name":"CI backup"}})
                        flow=await req("POST","/api/config/config_entries/flow",headers=headers,json={"handler":"nova_assistant"})
                        assert flow["type"]=="form",flow
                        discovered=await req("POST","/api/config/config_entries/flow/"+flow["flow_id"],headers=headers,json={"url":"http://127.0.0.1:11434"})
                        assert discovered["type"]=="form" and discovered["step_id"]=="models",discovered
                        assert any(x["name"]=="router_model" and MODEL in str(x) for x in discovered["data_schema"]),discovered
                        result=await req("POST","/api/config/config_entries/flow/"+flow["flow_id"],headers=headers,json={"router_model":MODEL,"knowledge_model":MODEL,"context":4096,"keep_alive":-1,"timeout":20,"max_routes":3,"history":0,"allow_knowledge":False,"allow_control":False,"exposure":"nova"})
                        assert result["type"]=="create_entry",result
                        entry_id=result["result"]["entry_id"]
                        agent=None
                        for _ in range(30):
                            states=await req("GET","/api/states",headers=headers)
                            agent=next((x["entity_id"] for x in states if x["entity_id"].startswith("conversation.nova_assistant")),None)
                            if agent:
                                break
                            await asyncio.sleep(1)
                        assert agent,"Conversation entity not loaded"
                        version=json.loads((root/"custom_components/nova_assistant/manifest.json").read_text())["version"]
                        async with session.get(BASE+f"/nova_assistant/panel-{version}.js",headers=headers) as response:
                            assert response.status==200,response.status
                            assert "Systemübersicht" in await response.text()
                        async with session.get(BASE+"/nova_assistant/panel.js",headers=headers) as response:
                            assert response.status==404,response.status
                        await req("POST","/api/states/camera.nova_ci_camera",headers=headers,json={"state":"idle","attributes":{"friendly_name":"CI camera"}})
                        for _ in range(20):
                            states=await req("GET","/api/states",headers=headers)
                            light=next((x["entity_id"] for x in states if x["entity_id"].startswith("light.nova_ci_light")),None)
                            if light: break
                            await asyncio.sleep(1)
                        assert light,"Template test light not loaded"
                        async with session.ws_connect(BASE+"/api/websocket") as ws:
                            assert (await ws.receive_json())["type"]=="auth_required"
                            await ws.send_json({"type":"auth","access_token":token["access_token"]})
                            assert (await ws.receive_json())["type"]=="auth_ok"
                            await ws.send_json({"id":1,"type":"nova_assistant/get"})
                            result=await ws.receive_json()
                            assert result["success"],result
                            assert any(x["id"]=="sensor.nova_test_power" for x in result["result"]["entities"])
                            rules=[{"id":"power","label":"Power","aliases":["What is our power?"],"operation":"read","entities":["sensor.nova_test_power"],"decimals":1,"history_phrases":[{"phrase":"What was the test power {period}","aggregation":"mean"}],"history_topics":[["test power"]],"quality":{"unit":"W","minimum":0,"maximum":20000,"tolerance":100,"sources":[{"entity_id":"sensor.nova_test_power","max_age":3600,"kind":"measured","clock":"reported"},{"entity_id":"sensor.nova_test_backup","max_age":3600,"kind":"measured","clock":"reported"}]}},
                                   {"id":"pv_test","label":"PV","operation":"read","entities":["sensor.nova_test_power"],"fast_aliases":["PV now"],"decimals":1,"quality":{"unit":"W","minimum":0,"maximum":20000,"tolerance":100,"pv_missing_zero":True,"sources":[{"entity_id":"sensor.nova_test_power","max_age":3600,"kind":"measured","clock":"reported"}]}},
                                   {"id":"light_on","label":"Test light on","operation":"on","entities":[light],"commands":["turn test light on"]},
                                   {"id":"light_off","label":"Test light off","operation":"off","entities":[light],"commands":["turn test light off"]},
                                   {"id":"camera_events","label":"Test camera","operation":"frigate_events","entities":["camera.nova_ci_camera"],"camera_name":"ci_camera","event_label":"person","period":"last24h"}]
                            await ws.send_json({"id":2,"type":"nova_assistant/save","rules":rules})
                            result=await ws.receive_json()
                            assert result["success"],result
                            await ws.send_json({"id":3,"type":"nova_assistant/test","text":"What is our power?","prompt_profile":"qwen_de_v1"})
                            result=await ws.receive_json()
                            assert result["success"] and result["result"]["plan"]==[["power",None]],result
                            assert result["result"]["metrics"]["prompt_profile"]=="qwen_de_v1"
                            assert "Klassifizierer" in CALLS[-1]["messages"][0]["content"]
                            command_id=100
                            async def command(kind,**data):
                                nonlocal command_id
                                command_id+=1
                                await ws.send_json({"id":command_id,"type":"nova_assistant/"+kind,**data})
                                return await ws.receive_json()
                            rejected_shopping=await command("shopping_activate",entity_id=light)
                            assert not rejected_shopping["success"],rejected_shopping
                            assert rejected_shopping["error"]["code"]=="shopping_activation_rejected",rejected_shopping
                            unchanged=await command("approval_active_get")
                            assert unchanged["result"]["status"]=="legacy",unchanged
                            current_rules=await command("get")
                            padded_rules=rules+[
                                {"id":f"capacity_{index}","label":f"CI capacity {index}","operation":"read",
                                 "entities":["sensor.nova_test_power"],"enabled":False}
                                for index in range(63-len(rules))
                            ]
                            expanded=await command("save",rules=padded_rules,
                                expected_rules_sha256=current_rules["result"]["rules_sha256"])
                            assert expanded["success"],expanded
                            expanded_readback=await command("get")
                            assert expanded_readback["result"]["options"]["rules"]==padded_rules,expanded_readback
                            assert (await command("save",rules=rules,
                                expected_rules_sha256=expanded["result"]["rules_sha256"]))["success"]
                            draft={"schema":"nova.phase3.approval_draft.v1","status":"draft_not_active","default_permission":"none",
                                   "entity_permissions":{light:{"area":"test_area","permission":"control"}}}
                            empty=await command("approval_draft_get")
                            assert empty["success"] and empty["result"]=={"revision":None,"catalog":None},empty
                            n_calls=len(CALLS)
                            preview=await command("approval_preview",catalog=draft)
                            assert preview["success"] and preview["result"]["control"]==1,preview
                            assert any(g["route"]=="power" for g in preview["result"]["migration_gaps"]),preview
                            assert not (await command("approval_draft_save",catalog=draft,expected_revision=None,expected_sha256="0"*64))["success"]
                            saved_draft=await command("approval_draft_save",catalog=draft,expected_revision=None,expected_sha256=preview["result"]["sha256"])
                            assert saved_draft["success"] and saved_draft["result"]["catalog"]==draft,saved_draft
                            assert len(CALLS)==n_calls,"Draft operation invoked model"
                            assert not (await command("approval_draft_save",catalog=draft,expected_revision=None,expected_sha256=preview["result"]["sha256"]))["success"]
                            persisted=await command("approval_draft_get")
                            assert persisted["result"]==saved_draft["result"],persisted
                            current=await command("get")
                            assert current["success"] and "approval_catalog" not in current["result"]["options"],current
                            assert not current["result"]["options"]["allow_control"]
                            assert current["result"]["options"]["rules"]==rules
                            assert not (await command("approval_preview",catalog={**draft,"status":"active"}))["success"]
                            # Real HA registry metadata, not model text, identifies the target.
                            async def raw_command(kind,**data):
                                nonlocal command_id
                                command_id+=1
                                await ws.send_json({"id":command_id,"type":kind,**data})
                                return await ws.receive_json()
                            area=await raw_command("config/area_registry/create",name="CI Room")
                            assert area["success"],area
                            area_id=area["result"]["area_id"]
                            target="sensor.nova_ci_room_temperature"
                            other="sensor.nova_ci_other_temperature"
                            assigned=await raw_command("config/entity_registry/update",entity_id=target,area_id=area_id)
                            assert assigned["success"],assigned
                            humidity="sensor.nova_ci_room_humidity"
                            assigned=await raw_command("config/entity_registry/update",entity_id=humidity,area_id=area_id)
                            assert assigned["success"],assigned
                            timer="timer.nova_ci_timer"
                            dynamic_draft={**draft,"entity_permissions":{**draft["entity_permissions"],
                                target:{"area":area_id,"permission":"read"},humidity:{"area":area_id,"permission":"read"},
                                timer:{"area":"module:daily","permission":"control",
                                       "implementation_guard":"nova_device_commands_v1"}}}
                            dynamic_preview=await command("approval_preview",catalog=dynamic_draft)
                            assert dynamic_preview["success"],dynamic_preview
                            stored_dynamic=await command("approval_draft_save",catalog=dynamic_draft,expected_revision=saved_draft["result"]["revision"],expected_sha256=dynamic_preview["result"]["sha256"])
                            assert stored_dynamic["success"],stored_dynamic
                            query=await command("dynamic_preview",text="How warm is it in CI Room?")
                            assert query["success"] and query["result"]=={"status":"resolved","simulation":True,"entity_id":target,"measurement":"temperature"},query
                            assigned=await raw_command("config/entity_registry/update",entity_id=other,area_id=area_id)
                            assert assigned["success"],assigned
                            ambiguous=await command("dynamic_preview",text="How warm is it in CI Room?")
                            assert ambiguous["success"] and ambiguous["result"]["status"]=="unresolved",ambiguous
                            assert len(CALLS)==n_calls
                            library=await command("profiles")
                            assert library["success"] and library["result"]["active"]=="legacy",library
                            saved=await command("profile_save",slug="ci_trial",name="CI trial",instructions="CI instructions v1",expected_revision=0)
                            assert saved["success"],saved
                            first=saved["result"]["saved"]
                            assert saved["result"]["active"]=="legacy"
                            newer=await command("profile_save",slug="ci_trial",name="CI trial",instructions="CI instructions v2",expected_revision=1)
                            assert newer["success"],newer
                            second=newer["result"]["saved"]
                            conflict=await command("profile_save",slug="ci_trial",name="CI trial",instructions="Stale",expected_revision=1)
                            assert not conflict["success"],conflict
                            exported=await command("profile_export",profile=first)
                            assert exported["success"],exported
                            imported=await command("profile_import",payload=exported["result"],slug="ci_copy",expected_revision=0)
                            assert imported["success"] and imported["result"]["active"]=="legacy",imported
                            bad=await command("profile_import",payload={**exported["result"],"instructions":"tampered"},slug="ci_copy",expected_revision=1)
                            assert not bad["success"],bad
                            trial=await command("test",text="CI power test",prompt_profile=first)
                            assert trial["success"],trial
                            assert trial["result"]["metrics"]["prompt_sha256"]==exported["result"]["sha256"]
                            assert CALLS[-1]["messages"][0]["content"].startswith("CI instructions v1\n")
                            active=await command("profile_activate",profile=second,expected_active="legacy")
                            assert active["success"] and active["result"]["active"]==second,active
                            live=await req("POST","/api/conversation/process",headers=headers,json={"agent_id":agent,"language":"en","text":"CI actual power test"})
                            assert live["response"]["speech"]["plain"]["speech"]=="Power: 123.4 W.",live
                            assert CALLS[-1]["messages"][0]["content"].startswith("CI instructions v2\n")
                            rollback=await command("profile_activate",profile=first,expected_active=second)
                            assert rollback["success"],rollback
                            reset=await command("profile_activate",profile="legacy",expected_active=first)
                            assert reset["success"],reset
                            assert len(reset["result"]["profiles"])==7
                            async def profile_status(ref,action,library,confirm=""):
                                row=next(p for p in library["profiles"] if p["id"]==ref)
                                return await command("profile_status",profile=ref,action=action,expected_active=library["active"],expected_sha=row["sha256"],expected_archived=row.get("archived",False),expected_protected=row.get("protected",False),confirm_delete=confirm)
                            pinned=await profile_status(first,"protect",reset["result"])
                            assert pinned["success"],pinned
                            rejected=await profile_status(first,"archive",pinned["result"])
                            assert not rejected["success"],rejected
                            archived=await profile_status(second,"archive",pinned["result"])
                            assert archived["success"],archived
                            assert not (await command("test",text="CI power test",prompt_profile=second))["success"]
                            assert not (await profile_status(second,"delete",archived["result"]))["success"]
                            assert (await command("profile_export",profile=second))["success"]
                            restored=await profile_status(second,"restore",archived["result"])
                            assert restored["success"],restored
                            archived=await profile_status(second,"archive",restored["result"])
                            deleted=await profile_status(second,"delete",archived["result"],second)
                            assert deleted["success"] and deleted["result"]["revision_heads"]["ci_trial"]==2,deleted
                            assert all(p["id"]!=second for p in deleted["result"]["profiles"])
                            new=await command("profile_save",slug="ci_trial",name="CI revision after deletion",instructions="CI instructions v3",expected_revision=2)
                            assert new["success"] and new["result"]["saved"]=="custom:ci_trial:3",new
                            print("PASS: live prompt revisions, checksum import, conflict guard, activation and rollback without restart")
                        result=await req("POST","/api/conversation/process",headers=headers,json={"agent_id":agent,"language":"en","text":"What is our power?"})
                        speech=result["response"]["speech"]["plain"]["speech"]
                        assert speech=="Power: 123.4 W.",result
                        assert "123.4" not in json.dumps(CALLS[-1]),"Live sensor value reached classifier"
                        invalid=await req("POST","/api/conversation/process",headers=headers,json={"agent_id":agent,"language":"en","text":"bad response"})
                        assert "123.4" not in json.dumps(invalid),invalid
                        async with session.ws_connect(BASE+"/api/websocket") as ws:
                            await ws.receive_json()
                            await ws.send_json({"type":"auth","access_token":token["access_token"]})
                            assert (await ws.receive_json())["type"]=="auth_ok"
                            await ws.send_json({"id":4,"type":"nova_assistant/get"})
                            result=await ws.receive_json()
                            rows=result["result"]["stats"]
                            assert len(rows)>=2 and rows[-2]["success"] and not rows[-1]["success"],result
                            assert all("utterance" not in r and "reply" not in r for r in rows),result
                            assert rows[-2]["outcome"]=="success" and rows[-1]["outcome"]=="invalid_output",rows[-2:]
                            record_id=rows[-1]["id"]
                            await ws.send_json({"id":40,"type":"nova_assistant/review_diagnostic","record_id":record_id,"verdict":"incorrect","expected_route":"power"})
                            assert (await ws.receive_json())["success"]
                            await ws.send_json({"id":41,"type":"nova_assistant/get"})
                            reviewed=(await ws.receive_json())["result"]
                            assert reviewed["stats"][-1]["review"]=="incorrect" and reviewed["stats"][-1]["expected_route"]=="power",reviewed["stats"][-1]
                            assert reviewed["options"]["rules"]==result["result"]["options"]["rules"],"Feedback must not alter rules"
                            await ws.send_json({"id":42,"type":"nova_assistant/preview_learning","record_id":record_id,"phrase":"CI confirmed new power question?"})
                            preview=await ws.receive_json()
                            assert preview["success"] and preview["result"]["case"]["expected"]==["power"],preview
                            assert preview["result"]["base_sha256"]==reviewed["rules_sha256"]
                            await ws.send_json({"id":43,"type":"nova_assistant/save","rules":preview["result"]["rules"],"expected_rules_sha256":"stale"})
                            assert not (await ws.receive_json())["success"]
                            await ws.send_json({"id":44,"type":"nova_assistant/get"})
                            assert (await ws.receive_json())["result"]["options"]["rules"]==reviewed["options"]["rules"]
                            await ws.send_json({"id":45,"type":"nova_assistant/review_diagnostic","record_id":record_id,"verdict":"incorrect","expected_route":"not_configured"})
                            assert not (await ws.receive_json())["success"]
                            await ws.send_json({"id":46,"type":"nova_assistant/review_diagnostic","record_id":record_id,"verdict":"clear"})
                            assert (await ws.receive_json())["success"]
                            await ws.send_json({"id":47,"type":"nova_assistant/get"})
                            assert "review" not in (await ws.receive_json())["result"]["stats"][-1]
                            await ws.send_json({"id":48,"type":"nova_assistant/clear_diagnostics"})
                            assert (await ws.receive_json())["success"]
                            await ws.send_json({"id":49,"type":"nova_assistant/get"})
                            assert (await ws.receive_json())["result"]["stats"]==[]
                        await req("POST","/api/states/sensor.nova_test_power",headers=headers,json={"state":"unavailable","attributes":{"unit_of_measurement":"W","device_class":"power","friendly_name":"CI power"}})
                        fallback=await req("POST","/api/conversation/process",headers=headers,json={"agent_id":agent,"language":"en","text":"What is our power?"})
                        speech=fallback["response"]["speech"]["plain"]["speech"]
                        assert "123.4 W" in speech and "fallback source" in speech,speech
                        async with session.ws_connect(BASE+"/api/websocket") as ws:
                            await ws.receive_json()
                            await ws.send_json({"type":"auth","access_token":token["access_token"]})
                            assert (await ws.receive_json())["type"]=="auth_ok"
                            await ws.send_json({"id":1,"type":"nova_assistant/get"})
                            quality=(await ws.receive_json())["result"]["stats"][-1]["data_quality"][0]
                            assert quality["status"]=="fallback" and quality["source"]=="sensor.nova_test_backup",quality
                            await ws.send_json({"id":2,"type":"nova_assistant/history_preview","route":"not_configured","start":"2026-01-01T00:00:00+00:00","end":"2026-01-02T00:00:00+00:00","aggregation":"mean"})
                            assert not (await ws.receive_json())["success"]
                        await req("POST","/api/states/sensor.nova_test_power",headers=headers,json={"state":"123.4","attributes":{"unit_of_measurement":"W","device_class":"power","friendly_name":"CI power"}})
                        flow=await req("POST","/api/config/config_entries/options/flow",headers=headers,json={"handler":entry_id})
                        assert flow["type"]=="menu" and "general" in flow["menu_options"],flow
                        flow=await req("POST","/api/config/config_entries/options/flow/"+flow["flow_id"],headers=headers,json={"next_step_id":"general"})
                        assert flow["type"]=="form" and flow["step_id"]=="general",flow
                        options={"url":"http://127.0.0.1:11434","router_model":MODEL,"knowledge_model":MODEL,"context":4096,"keep_alive":-1,"timeout":20,"max_routes":3,"history":0,"allow_knowledge":False,"allow_control":True,"exposure":"nova","rules":rules,"diagnostic_days":7,"diagnostic_text":False,"allow_routines":False,"frigate_url":"http://127.0.0.1:11434","knowledge_agent":"","confirm_semantic_writes":True}
                        result=await req("POST","/api/config/config_entries/options/flow/"+flow["flow_id"],headers=headers,json=options)
                        assert result["type"]=="create_entry",result
                        for _ in range(20):
                            entries=await req("GET","/api/config/config_entries/entry?domain=nova_assistant",headers=headers)
                            if any(e.get("entry_id")==entry_id and e.get("state")=="loaded" for e in entries):
                                break
                            await asyncio.sleep(1)
                        async with session.ws_connect(BASE+"/api/websocket") as ws:
                            await ws.receive_json()
                            await ws.send_json({"type":"auth","access_token":token["access_token"]})
                            assert (await ws.receive_json())["type"]=="auth_ok"
                            await ws.send_json({"id":1,"type":"nova_assistant/profiles"})
                            library=await ws.receive_json()
                            assert library["success"] and any(p["id"]=="custom:ci_trial:1" for p in library["result"]["profiles"]),library
                        async def say(text,conversation_id=None):
                            payload={"agent_id":agent,"language":"en","text":text}
                            if conversation_id:
                                payload["conversation_id"]=conversation_id
                            return await req("POST","/api/conversation/process",headers=headers,json=payload)
                        measured=await say("PV now")
                        assert "123.4 W" in measured["response"]["speech"]["plain"]["speech"],measured
                        assert "assumed" not in measured["response"]["speech"]["plain"]["speech"],measured
                        await req("POST","/api/states/sensor.nova_test_power",headers=headers,json={"state":"unavailable","attributes":{"unit_of_measurement":"W","device_class":"power"}})
                        assumed=await say("PV now")
                        assert "0.0 W" in assumed["response"]["speech"]["plain"]["speech"] and "assumed, not measured" in assumed["response"]["speech"]["plain"]["speech"],assumed
                        await req("POST","/api/states/sensor.nova_test_power",headers=headers,json={"state":"123.4","attributes":{"unit_of_measurement":"W","device_class":"power","friendly_name":"CI power"}})
                        calls=len(CALLS)
                        historical=await say("What was the test power yesterday?")
                        assert len(CALLS)==calls,"Historical request called the model"
                        assert "historical statistics" in historical["response"]["speech"]["plain"]["speech"],historical
                        flexible=await say("Yesterday test power?")
                        assert len(CALLS)==calls,"Flexible historical question called the model"
                        assert "historical statistics" in flexible["response"]["speech"]["plain"]["speech"],flexible
                        async with session.ws_connect(BASE+"/api/websocket") as ws:
                            await ws.receive_json()
                            await ws.send_json({"type":"auth","access_token":token["access_token"]})
                            assert (await ws.receive_json())["type"]=="auth_ok"
                            await ws.send_json({"id":1,"type":"nova_assistant/quality_snapshot"})
                            snapshot=await ws.receive_json()
                            assert snapshot["success"] and snapshot["result"]["rows"],snapshot
                            quality=snapshot["result"]["rows"][0]
                            assert quality["route"]=="power" and quality["status"]=="ok",quality
                            assert quality["sources"][0]["max_age"]==3600,quality
                        assert len(CALLS)==calls,"Quality snapshot called the model"
                        ambiguous=await say("What was the test power tomorrow?")
                        assert len(CALLS)==calls,"Invalid historical period called the model"
                        assert "historical period" in ambiguous["response"]["speech"]["plain"]["speech"],ambiguous
                        async def light_state():
                            return (await req("GET","/api/states/"+light,headers=headers))["state"]
                        assert await light_state()=="off"
                        pending=await say("turn the test lamp on")
                        assert pending["response"]["speech"]["plain"]["speech"].endswith("?"),pending
                        assert await light_state()=="off","Unconfirmed action executed"
                        stranger=await say("yes")
                        assert "no pending" in stranger["response"]["speech"]["plain"]["speech"],stranger
                        assert await light_state()=="off"
                        confirmed=await say("yes",pending["conversation_id"])
                        assert "verified" in confirmed["response"]["speech"]["plain"]["speech"],confirmed
                        assert await light_state()=="on"
                        repeated=await say("yes",pending["conversation_id"])
                        assert "no pending" in repeated["response"]["speech"]["plain"]["speech"],repeated
                        off=await say("turn test light off")
                        assert "verified" in off["response"]["speech"]["plain"]["speech"],off
                        assert await light_state()=="off"
                        camera=await say("what happened at the test camera")
                        speech=camera["response"]["speech"]["plain"]["speech"]
                        assert "1 results" in speech and "person" in speech and "SYNTHETIC" not in speech,camera
                        # Phase 3 activation on disposable HA only, after old controls
                        # and legacy data regression have been exercised.
                        flow=await req("POST","/api/config/config_entries/options/flow",headers=headers,json={"handler":entry_id})
                        assert flow["type"]=="menu" and "general" in flow["menu_options"],flow
                        flow=await req("POST","/api/config/config_entries/options/flow/"+flow["flow_id"],headers=headers,json={"next_step_id":"general"})
                        assert flow["type"]=="form" and flow["step_id"]=="general",flow
                        control_rules=[
                            {"id":"legacy_temp","label":"Legacy test temperature","fast_aliases":["Fixed room temperature"],
                             "entities":[target],"operation":"read","history_phrases":[
                                {"phrase":"What was the fixture room temperature {period}","aggregation":"mean"}]},
                            {"id":"start_timer","label":"Start fixture timer","entities":[timer],"operation":"timer_start",
                             "commands":["Start Nova CI Timer for {value} minutes"],"factor":60},
                            {"id":"pause_timer","label":"Pause fixture timer","entities":[timer],"operation":"timer_pause",
                             "commands":["Pause Nova CI Timer"]},
                            {"id":"resume_timer","label":"Resume fixture timer","entities":[timer],"operation":"timer_resume",
                             "commands":["Resume Nova CI Timer"]},
                            {"id":"remaining_timer","label":"Fixture timer remaining","entities":[timer],"operation":"timer_remaining",
                             "commands":["How much time remains on Nova CI Timer?"]},
                            {"id":"cancel_timer","label":"Cancel fixture timer","entities":[timer],"operation":"timer_cancel",
                             "commands":["Cancel Nova CI Timer"]},
                        ]
                        result=await req("POST","/api/config/config_entries/options/flow/"+flow["flow_id"],headers=headers,
                                         json={**options,"history":1,"allow_control":False,"rules":control_rules})
                        assert result["type"]=="create_entry",result
                        for _ in range(20):
                            entries=await req("GET","/api/config/config_entries/entry?domain=nova_assistant",headers=headers)
                            if any(x.get("entry_id")==entry_id and x.get("state")=="loaded" for x in entries):
                                break
                            await asyncio.sleep(1)
                        async with session.ws_connect(BASE+"/api/websocket") as ws:
                            assert (await ws.receive_json())["type"]=="auth_required"
                            await ws.send_json({"type":"auth","access_token":token["access_token"]})
                            assert (await ws.receive_json())["type"]=="auth_ok"
                            command_id=500
                            async def command(kind,**data):
                                nonlocal command_id
                                command_id+=1
                                await ws.send_json({"id":command_id,"type":kind,**data})
                                return await ws.receive_json()
                            moved=await command("config/entity_registry/update",entity_id=other,area_id=None)
                            assert moved["success"],moved
                            stored=await command("nova_assistant/approval_draft_get")
                            assert stored["success"],stored
                            draft=stored["result"]["catalog"]
                            review=await command("nova_assistant/approval_preview",catalog=draft)
                            assert review["success"] and not review["result"]["migration_gaps"],review
                            activate_args={"revision":stored["result"]["revision"],"sha256":review["result"]["sha256"],
                                           "registry_sha256":review["result"]["registry_sha256"],"expected_active":None,"confirm":"ACTIVATE_READ_ONLY"}
                            bad=await command("nova_assistant/approval_activate",**{**activate_args,"registry_sha256":"0"*64})
                            assert not bad["success"],bad
                            read_only=await command("nova_assistant/approval_activate",**activate_args)
                            assert not read_only["success"],read_only
                            activate_args["confirm"]="ACTIVATE_DEVICE_COMMANDS"
                            active=await command("nova_assistant/approval_activate",**activate_args)
                            assert active["success"] and active["result"]["status"]=="active_device_commands",active
                            n_calls=len(CALLS)

                            async def timer_state():
                                return (await req("GET","/api/states/"+timer,headers=headers))["state"]

                            phrase="Start Nova CI Timer for five minutes"
                            preview=await command("nova_assistant/device_command_preview",text=phrase)
                            assert preview["success"] and preview["result"]["status"]=="confirmation_required",preview
                            assert preview["result"]["value"]==5 and await timer_state()=="idle",preview
                            negative=await command("nova_assistant/device_command_preview",text="Start it for five minutes")
                            assert negative["success"] and negative["result"]["status"]=="unresolved",negative
                            negative=await command("nova_assistant/device_command_preview",text="Start Nova CI Timer for 9000 minutes")
                            assert negative["success"] and negative["result"]["status"]=="rejected",negative
                            asked=await say(phrase)
                            assert asked["response"]["speech"]["plain"]["speech"].endswith("?"),asked
                            assert await timer_state()=="idle"
                            stranger=await say("Yes")
                            assert "no pending" in stranger["response"]["speech"]["plain"]["speech"],stranger
                            assert await timer_state()=="idle"
                            confirmed=await say("Yes",asked["conversation_id"])
                            assert "verified" in confirmed["response"]["speech"]["plain"]["speech"],confirmed
                            assert await timer_state()=="active"
                            replay=await say("Yes",asked["conversation_id"])
                            assert "no pending" in replay["response"]["speech"]["plain"]["speech"],replay
                            conflict=await say(phrase)
                            assert "unavailable" in conflict["response"]["speech"]["plain"]["speech"],conflict
                            remaining="How much time remains on Nova CI Timer?"
                            preview=await command("nova_assistant/device_command_preview",text=remaining)
                            assert preview["success"] and preview["result"]["status"]=="read_only",preview
                            for phrase,expected in (("Pause Nova CI Timer","paused"),("Resume Nova CI Timer","active")):
                                asked=await say(phrase)
                                assert asked["response"]["speech"]["plain"]["speech"].endswith("?"),asked
                                confirmed=await say("Yes",asked["conversation_id"])
                                assert "verified" in confirmed["response"]["speech"]["plain"]["speech"],confirmed
                                assert await timer_state()==expected
                                remaining_response=await say(remaining)
                                assert "sec remaining" in remaining_response["response"]["speech"]["plain"]["speech"],remaining_response
                            cancel=await say("Cancel Nova CI Timer")
                            assert cancel["response"]["speech"]["plain"]["speech"].endswith("?"),cancel
                            cancelled=await say("Yes",cancel["conversation_id"])
                            assert "verified" in cancelled["response"]["speech"]["plain"]["speech"],cancelled
                            assert await timer_state()=="idle" and len(CALLS)==n_calls
                            # The same authenticated conversation entry selects a
                            # bounded read-only proposal for an indirect timer question.
                            indirect=await say("Could you tell me how much time is left on Nova CI Timer?")
                            assert "The timer is idle." in indirect["response"]["speech"]["plain"]["speech"],indirect
                            assert len(CALLS)==n_calls+1 and await timer_state()=="idle"
                            model_call=CALLS[-1]
                            assert model_call["format"]["properties"]["choice"]["enum"]==["unknown","1"],model_call
                            shortlist=json.loads(model_call["messages"][0]["content"].split("Candidates: ",1)[1])
                            assert shortlist["1"]["intent"]=="timer_remaining",shortlist
                            assert "timer.nova_ci_timer" not in json.dumps(model_call),model_call
                            diagnostic=await command("nova_assistant/get")
                            assert diagnostic["success"],diagnostic
                            last=diagnostic["result"]["stats"][-1]
                            assert last["source"]=="hybrid_intent" and "api_seconds" in last,last
                            assert "utterance" not in last and "reply" not in last,last
                            pending_before=await command("nova_assistant/light_pilot_status")
                            bench=await command("nova_assistant/planning_benchmark",cases=[{
                                "text":"Could you tell me how much time is left on Nova CI Timer?",
                                "expected":{"decision":"proposal","operation":"timer_remaining","targets":[timer],
                                            "value":None,"period":None}}])
                            assert bench["success"] and bench["result"]["correct"]==1,bench
                            assert bench["result"]["model_api_calls"]==1 and await timer_state()=="idle",bench
                            pending_after=await command("nova_assistant/light_pilot_status")
                            assert pending_after["success"] and pending_before["result"]==pending_after["result"],pending_after
                            unchanged=await command("nova_assistant/get")
                            assert unchanged["success"] and unchanged["result"]["stats"][-1]==last,unchanged
                            n_calls=len(CALLS)

                            async def assert_unavailable_room_history(response):
                                # Either the disposable recorder has no metadata yet or
                                # it has metadata with zero coverage for yesterday.
                                result=response["response"]
                                speech=result["speech"]["plain"]["speech"]
                                assert speech=="No reliable historical statistics are available for this period.",response
                                data=result.get("data") or {}
                                assert not (data.get("targets") or data.get("success") or data.get("failed")),response
                                diagnostic=await command("nova_assistant/get")
                                assert diagnostic["success"],diagnostic
                                last=diagnostic["result"]["stats"][-1]
                                assert last["source"]=="followup_history" and last["routes"]==["legacy_temp"],last
                                assert last["outcome"]=="data_unavailable" and last["success"] is False,last
                                assert "api_seconds" not in last,last
                                rule=next(r for r in diagnostic["result"]["options"]["rules"] if r["id"]=="legacy_temp")
                                assert rule["entities"]==[target],rule
                                for row in last.get("data_quality",[]):
                                    assert row["route"]=="legacy_temp" and row["status"]=="history_unavailable",row
                                    assert row["coverage"]==0 and row["covered_seconds"]==0,row
                                    assert row["requested_seconds"]>0 and row["missing_hour_count"]>0,row
                                    assert row["sources"]==[{"entity":target,"status":"history_source"}],row

                            fixed=await say("Fixed room temperature")
                            assert "21.4" in fixed["response"]["speech"]["plain"]["speech"],fixed
                            historical_fixed=await say("And yesterday on average?",fixed["conversation_id"])
                            await assert_unavailable_room_history(historical_fixed)
                            assert len(CALLS)==n_calls
                            dynamic=await say("How warm is it in CI Room?")
                            speech=dynamic["response"]["speech"]["plain"]["speech"]
                            assert "21.4 °C" in speech and "HA report time" in speech,dynamic
                            clipped=await say("warm ist es im CI Room")
                            assert "21.4 °C" in clipped["response"]["speech"]["plain"]["speech"],clipped
                            clipped_history=await say("And yesterday on average?",clipped["conversation_id"])
                            await assert_unavailable_room_history(clipped_history)
                            dry_dialog=await command("nova_assistant/planning_benchmark",cases=[
                                {"text":"warm ist es im CI Room","dialog":"fixture",
                                 "expected":{"decision":"proposal","operation":"measure_temperature","targets":[target],
                                             "value":None,"period":None}},
                                {"text":"And yesterday on average?","dialog":"fixture",
                                 "expected":{"decision":"proposal","operation":"history_mean","targets":[target],
                                             "value":None,"period":None}},
                            ])
                            assert dry_dialog["success"] and dry_dialog["result"]["model_api_calls"]==0,dry_dialog
                            prior,following=dry_dialog["result"]["cases"]
                            assert prior["correct"],prior
                            from datetime import datetime
                            start,end=map(datetime.fromisoformat,following["actual"]["period"].split("/"))
                            assert (end-start).total_seconds() in (23*3600,24*3600,25*3600),following
                            expect_history={"decision":"proposal","operation":"history_mean",
                                "targets":[target],"value":None,"period":f"{start.isoformat()}/{end.isoformat()}"}
                            assert following["actual"]==expect_history,following
                            replay=await command("nova_assistant/planning_benchmark",cases=[
                                {"text":"warm ist es im CI Room","dialog":"replay",
                                 "expected":{"decision":"proposal","operation":"measure_temperature","targets":[target],
                                             "value":None,"period":None}},
                                {"text":"And yesterday on average?","dialog":"replay","expected":expect_history,
                                 "fixture":{"kind":"recorder","targets":[target],"operation":"history_mean",
                                            "period":expect_history["period"],"value":19.2,"unit":"°C","coverage":1}},
                                {"text":"And yesterday?","dialog":"replay","expected":expect_history},
                            ])
                            assert replay["success"] and replay["result"]["correct"]==3,replay
                            assert replay["result"]["model_api_calls"]==0,replay
                            assert len(CALLS)==n_calls
                            # Follow-ups use only a successful same-session dynamic
                            # read; do not invoke the router or execute services.
                            session_id=dynamic["conversation_id"]
                            fresh=await say("And the humidity?")
                            assert "no matching unambiguous" in fresh["response"]["speech"]["plain"]["speech"],fresh
                            continued=await say("And the humidity?",session_id)
                            assert "54.2 %" in continued["response"]["speech"]["plain"]["speech"],continued
                            continued=await say("And the temperature?",session_id)
                            assert "21.4 °C" in continued["response"]["speech"]["plain"]["speech"],continued
                            refused=await say("And turn on the light",session_id)
                            assert "no matching unambiguous" in refused["response"]["speech"]["plain"]["speech"],refused
                            assert await light_state()=="off"
                            expired=await say("And the humidity?",session_id)
                            assert "no matching unambiguous" in expired["response"]["speech"]["plain"]["speech"],expired
                            assert len(CALLS)==n_calls
                            clarification=await say("How warm is it?")
                            assert "Which room?" in clarification["response"]["speech"]["plain"]["speech"],clarification
                            orphan=await say("In CI Room")
                            assert "no matching unambiguous" in orphan["response"]["speech"]["plain"]["speech"],orphan
                            clarified=await say("In CI Room",clarification["conversation_id"])
                            assert "21.4 °C" in clarified["response"]["speech"]["plain"]["speech"],clarified
                            period=await say("And yesterday?",clarified["conversation_id"])
                            assert "mean, minimum or maximum" in period["response"]["speech"]["plain"]["speech"],period
                            # Maximum is outside this dedicated mean-only rule.
                            historical_reply=await say("Maximum",period["conversation_id"])
                            await assert_unavailable_room_history(historical_reply)
                            diagnostic=await command("nova_assistant/get")
                            assert diagnostic["success"] and not diagnostic["result"]["stats"][-1].get("data_quality"),diagnostic
                            no_period=await say("Maximum",period["conversation_id"])
                            assert "no matching unambiguous" in no_period["response"]["speech"]["plain"]["speech"],no_period
                            assert len(CALLS)==n_calls
                            semantic=await say("Tell me the temperature in CI Room now")
                            assert "21.4 °C" in semantic["response"]["speech"]["plain"]["speech"],semantic
                            assert len(CALLS)==n_calls+1 and "sensor.nova_ci" not in json.dumps(CALLS[-1]),CALLS[-1]
                            # A real template light must never qualify for the
                            # direct Shelly pilot, even with a control designation.
                            # Semantic mode can change without restarting HA, but
                            # cannot authorize a template light or send a service.
                            sm=await command("nova_assistant/semantic_light_mode",mode="active",expected_mode="shadow",confirm="SET_SEMANTIC_LIGHT_MODE")
                            assert sm["success"] and sm["result"]=={"mode":"active","restart_required":False},sm
                            rejected=await command("nova_assistant/semantic_light_preview",text="Could you turn Nova CI Light on?")
                            assert rejected["success"] and rejected["result"]["source"]=="rejected",rejected
                            sm=await command("nova_assistant/semantic_light_mode",mode="shadow",expected_mode="active",confirm="SET_SEMANTIC_LIGHT_MODE")
                            assert sm["success"],sm
                            assert await light_state()=="off"
                            for variant,budget,fields in (("auto",24,{"operation"}),("full",96,{"operation","value","transition"})):
                                bench=await command("nova_assistant/light_benchmark",case="on",variant=variant)
                                assert bench["success"] and bench["result"]["status"]=="correct",bench
                                assert bench["result"]["metrics"]["eval_count"]==8,bench
                                assert CALLS[-1]["options"]["num_predict"]==budget,CALLS[-1]
                                assert set(CALLS[-1]["format"]["properties"])==fields,CALLS[-1]
                                assert await light_state()=="off"
                            for case,operation in (("brightness_symbol","brightness"),("color_direct","color"),("effect_plural","effect"),("combined","combined"),("combined_kelvin","combined"),("on_settings","on_settings"),("cycle","effect"),("cycle_stop","effect"),("brightness_60","brightness")):
                                bench=await command("nova_assistant/light_benchmark",case=case)
                                assert bench["success"] and bench["result"]["status"]=="correct",bench
                                assert CALLS[-1]["format"]["properties"]["choice"]["enum"]==["unknown","1"],CALLS[-1]
                                assert bench["result"]["observed"]==operation,bench
                                assert "Beispiel Leuchte" not in json.dumps(CALLS[-1]),CALLS[-1]
                                assert await light_state()=="off"
                            assert not (await command("nova_assistant/light_benchmark",case="arbitrary"))["success"]
                            for case in ("read_polite","read_order","read_pressure","context_topic","context_room","context_history","light_percent","light_question","confirmation","negative_read","negative_history","negative_context","negative_target","negative_confirmation"):
                                bench=await command("nova_assistant/language_benchmark",case=case)
                                assert bench["success"] and bench["result"]["status"]==("correct_rejection" if case.startswith("negative_") else "correct"),bench
                                assert await light_state()=="off"
                            assert not (await command("nova_assistant/language_benchmark",case="arbitrary"))["success"]

                            pilot=await command("nova_assistant/light_pilot_status")
                            assert pilot["success"] and pilot["result"]=={"armed":False,"confirmation_pending":False,"running":False},pilot
                            preview=await command("nova_assistant/light_pilot_preview",entity_id=light,operation="on")
                            assert not preview["success"],preview
                            arm=await command("nova_assistant/light_pilot_arm",entity_id=light,operation="on",expected_review="0"*64,confirm="ARM_ONE_LIGHT_ACTION")
                            assert not arm["success"],arm
                            regular=await command("nova_assistant/light_regular_status")
                            assert regular["success"] and not regular["result"]["enabled"],regular
                            assert regular["result"]["targets"]=={},regular
                            inventory=await command("nova_assistant/light_inventory")
                            assert inventory["success"] and not inventory["result"]["enabled"],inventory
                            assert any(u["id"]==inventory["result"]["user_id"] for u in inventory["result"]["users"]),inventory
                            assert all(not row["operations"] for row in inventory["result"]["rows"] if row["entity_id"]==light),inventory
                            wrapper=await command("nova_assistant/light_wrapper_preview",entity_id=light)
                            assert not wrapper["success"] and wrapper["error"]["code"]=="invalid_light_wrapper",wrapper
                            invalid_profile=await command("nova_assistant/light_regular_save",targets={light:["on"]},
                                expected_active=regular["result"]["catalog_sha256"],
                                expected_policy=regular["result"]["policy_sha256"],confirm="SAVE_EXPLICIT_LIGHT_PROFILE")
                            assert not invalid_profile["success"],invalid_profile
                            old_calls=len(CALLS)
                            forbidden=await say("Turn Nova CI Light on")
                            assert "not approved for the single-action pilot" in forbidden["response"]["speech"]["plain"]["speech"],forbidden
                            confirmed=await say("Yes",forbidden["conversation_id"])
                            assert "no pending confirmation" in confirmed["response"]["speech"]["plain"]["speech"].lower(),confirmed
                            assert await light_state()=="off"
                            for op,value,phrase in (("brightness",40,"Set Nova CI Light to 40 percent brightness"),
                                ("kelvin",3000,"Set Nova CI Light to 3000 kelvin"),("color","red","Set Nova CI Light to red"),
                                ("rgb","128,64,0","Set Nova CI Light to RGB 128,64,0"),
                                ("combined","40;kelvin;2700","Set Nova CI Light to 40 percent and 2700 kelvin"),
                                ("rgbw","12,34,56,78","Set Nova CI Light to RGBW 12,34,56,78"),
                                ("brightness_step",10,"Brighten Nova CI Light by 10 percent"),
                                ("effect","bloom","Set Nova CI Light to effect bloom"),
                                ("effect","color loop","Set Nova CI Light to the effect Color Loop"),
                                ("effect","pulsieren","Set Nova CI Light to effect Pulsieren"),
                                ("toggle",None,"Toggle Nova CI Light"),
                                ("flash","short","Flash Nova CI Light short")):
                                denied=await command("nova_assistant/light_pilot_preview",entity_id=light,operation=op,**({"value":value} if value is not None else {}))
                                assert not denied["success"],denied
                                forbidden=await say(phrase)
                                assert "not approved for the single-action pilot" in forbidden["response"]["speech"]["plain"]["speech"],forbidden
                                confirmed=await say("Yes",forbidden["conversation_id"])
                                assert "no pending confirmation" in confirmed["response"]["speech"]["plain"]["speech"].lower(),confirmed
                                assert await light_state()=="off"
                            assert len(CALLS)==old_calls
                            clarification=await say("How warm is it?")
                            cancelled=await say("Cancel",clarification["conversation_id"])
                            assert "Clarification cancelled" in cancelled["response"]["speech"]["plain"]["speech"],cancelled
                            rejected=await command("nova_assistant/approval_activate",**activate_args)
                            assert not rejected["success"],rejected
                            suspended=await command("nova_assistant/approval_suspend",expected_active=active["result"]["sha256"],confirm="SUSPEND_ALL")
                            assert suspended["success"],suspended
                            denied=await say("How warm is it in CI Room?")
                            assert "21.4" not in denied["response"]["speech"]["plain"]["speech"],denied
                            denied=await say("Legacy test temperature")
                            assert "21.4" not in denied["response"]["speech"]["plain"]["speech"],denied
                        # Dedicated credential form is independent of model and rule settings.
                        flow=await req("POST","/api/config/config_entries/options/flow",headers=headers,json={"handler":entry_id})
                        assert flow["type"]=="menu" and "frigate" in flow["menu_options"],flow
                        flow=await req("POST","/api/config/config_entries/options/flow/"+flow["flow_id"],headers=headers,json={"next_step_id":"frigate"})
                        assert flow["type"]=="form" and flow["step_id"]=="frigate",flow
                        assert {field["name"] for field in flow["data_schema"]}=={"frigate_url","frigate_username","frigate_password"},flow
                        result=await req("POST","/api/config/config_entries/options/flow/"+flow["flow_id"],headers=headers,json={"frigate_url":"https://frigate.example.test","frigate_username":"reader","frigate_password":"ci-only"})
                        assert result["type"]=="create_entry",result
                        for _ in range(20):
                            entries=await req("GET","/api/config/config_entries/entry?domain=nova_assistant",headers=headers)
                            if any(x.get("entry_id")==entry_id and x.get("state")=="loaded" for x in entries):
                                break
                            await asyncio.sleep(1)
                        async with session.ws_connect(BASE+"/api/websocket") as ws:
                            assert (await ws.receive_json())["type"]=="auth_required"
                            await ws.send_json({"type":"auth","access_token":token["access_token"]})
                            assert (await ws.receive_json())["type"]=="auth_ok"
                            await ws.send_json({"id":1,"type":"nova_assistant/get"})
                            saved=await ws.receive_json()
                            assert saved["success"],saved
                            o=saved["result"]["options"]
                            assert o["frigate_auth_configured"] and o["frigate_url"]=="https://frigate.example.test"
                            assert "frigate_password" not in o and "frigate_username" not in o
                            assert o["allow_control"] is False and not o["approval_catalog"]["entity_permissions"]
                            assert o["rules"][0]["id"]=="legacy_temp"
                        await shopping_auth_e2e(session,req,token["access_token"],agent)
                        print("PASS: HA setup/options/reload, dedicated Frigate login, real template light confirmation, active registry-bound catalog, semantic/dynamic reads and suspension")
                except Exception:
                    stream.flush()
                    print(log.read_text(errors="replace")[-20000:],file=sys.stderr)
                    raise
                finally:
                    if process.returncode is None:
                        process.terminate()
                        try:
                            await asyncio.wait_for(process.wait(),15)
                        except TimeoutError:
                            process.kill()
                            await process.wait()
    finally:
        await runner.cleanup()

if __name__=="__main__":
    asyncio.run(main())
