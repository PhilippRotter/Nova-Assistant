"""Synthetic tests: no live endpoints or credentials."""
import pathlib
import sys
import types
import unittest

package=types.ModuleType("nova_frigate_auth_test")
package.__path__=[str(pathlib.Path(__file__).parents[1]/"custom_components/nova_assistant")]
sys.modules[package.__name__]=package
from nova_frigate_auth_test.frigate_auth import auth_ready, merge_login, public_options, authenticated_events, dedicated_login_options
from nova_frigate_auth_test.module_state import read_attribute_problem
from nova_frigate_auth_test.data_quality import convert, QualityError

OPTIONS={"frigate_url":"https://frigate.example.test","frigate_username":"nova_reader","frigate_password":"synthetic-only"}
PROFILE={"username":"nova_reader","role":"viewer","allowed_cameras":["front"]}
PARAMS={"camera":"front","label":"person","limit":10,"include_thumbnails":0}

class FakeResponse:
    def __init__(self,status=200,body=None,cookie=None):
        self.status=status
        self.body=body
        self.cookies={"frigate_token":types.SimpleNamespace(value=cookie)} if cookie else {}
    async def __aenter__(self):
        return self
    async def __aexit__(self,*args):
        return False
    async def json(self):
        return self.body

class FakeSession:
    def __init__(self,profile=PROFILE,login=200,cookie="fake.jwt.token",event_status=200):
        self.calls=[]
        self.profile=profile
        self.login=login
        self.cookie=cookie
        self.event_status=event_status
    def post(self,url,**kwargs):
        self.calls.append(("POST",url,kwargs))
        return FakeResponse(self.login,cookie=self.cookie)
    def get(self,url,**kwargs):
        self.calls.append(("GET",url,kwargs))
        return FakeResponse(body=self.profile) if url.endswith("/profile") else FakeResponse(self.event_status,[])

class AuthTests(unittest.IsolatedAsyncioTestCase):
    def test_auth_options(self):
        self.assertTrue(auth_ready(OPTIONS))
        for patch in ({"frigate_url":"http://frigate.example.test"},{"frigate_url":"https://frigate.example.test:5000"},{"frigate_url":"https://user:password@frigate.example.test"},{"frigate_url":"https://frigate.example.test?key=1"},{"frigate_username":"admin"},{"frigate_password":""}):
            self.assertFalse(auth_ready({**OPTIONS,**patch}))
        public=public_options(OPTIONS)
        self.assertTrue(public["frigate_auth_configured"])
        self.assertNotIn("frigate_password",public)
        self.assertNotIn("frigate_username",public)
        self.assertEqual(merge_login(OPTIONS,{"frigate_password":""})["frigate_password"],OPTIONS["frigate_password"])
        for patch in ({"frigate_url":"https://other.example.test"},{"frigate_username":"other"},{"frigate_username":""}):
            self.assertEqual(merge_login(OPTIONS,patch)["frigate_password"],"")
        self.assertEqual(merge_login(OPTIONS,{"frigate_password":"new"})["frigate_password"],"new")

    def test_dedicated_login_does_not_change_other_options(self):
        old={**OPTIONS,"rules":[{"id":"test"}],"allow_control":False,"router_model":"unavailable"}
        changed=dedicated_login_options(old,{"frigate_url":"https://other.example.test","frigate_username":"reader","frigate_password":"test-only"})
        self.assertTrue(auth_ready(changed))
        self.assertEqual(changed["rules"],old["rules"])
        self.assertEqual(changed["router_model"],old["router_model"])
        self.assertEqual(changed["allow_control"],old["allow_control"])
        self.assertEqual(dedicated_login_options(old,{"frigate_password":""}),old)
        self.assertEqual(dedicated_login_options(old,{"frigate_url":"","frigate_username":""})["frigate_password"],"")
        for patch in ({"frigate_url":"https://other.example.test"},{"frigate_username":"admin"},{"frigate_url":"http://other.example.test","frigate_password":"test"},{"allow_control":True},{"frigate_username":""}):
            with self.assertRaises(ValueError):
                dedicated_login_options(old,patch)

    async def test_authenticated_request(self):
        s=FakeSession()
        self.assertEqual(await authenticated_events(s,OPTIONS,"front",PARAMS),[])
        self.assertEqual([x[0] for x in s.calls],["POST","GET","GET"])
        self.assertTrue(all(x[2]["allow_redirects"] is False for x in s.calls))
        self.assertEqual(s.calls[2][2]["params"],PARAMS)
        self.assertEqual(s.calls[2][2]["headers"],{"Authorization":"Bearer fake.jwt.token"})

    async def test_no_events_after_failed_identity_or_scope(self):
        for profile in ({**PROFILE,"role":"admin"},{**PROFILE,"username":"other"},{**PROFILE,"allowed_cameras":["back"]},None):
            s=FakeSession(profile=profile)
            with self.assertRaises(ValueError):
                await authenticated_events(s,OPTIONS,"front",PARAMS)
            self.assertEqual(len(s.calls),2)
        for kwargs in ({"login":401},{"login":302},{"cookie":None},{"cookie":"bad token"}):
            s=FakeSession(**kwargs)
            with self.assertRaises(ValueError):
                await authenticated_events(s,OPTIONS,"front",PARAMS)
            self.assertEqual(len(s.calls),1)
        s=FakeSession()
        with self.assertRaises(ValueError):
            await authenticated_events(s,{**OPTIONS,"frigate_url":"http://frigate.example.test"},"front",PARAMS)
        self.assertEqual(s.calls,[])

    async def test_fixed_error_codes_no_secret_or_body(self):
        for kwargs,reason in (
            ({"login":401},"Frigate login refused"),
            ({"login":302},"Frigate redirect refused"),
            ({"login":429},"Frigate rate limited"),
            ({"login":404},"Frigate login endpoint unavailable"),
            ({"cookie":None},"Frigate login token missing"),
            ({"profile":{**PROFILE,"allowed_cameras":["back"]}},"Frigate scope refused"),
            ({"event_status":500},"Frigate events unavailable"),
        ):
            with self.assertRaisesRegex(ValueError,"^"+reason+"$"):
                await authenticated_events(FakeSession(**kwargs),OPTIONS,"front",PARAMS)

    async def test_event_failure_not_empty_success(self):
        s=FakeSession(event_status=403)
        with self.assertRaises(ValueError):
            await authenticated_events(s,OPTIONS,"front",PARAMS)

    def test_brightness_and_volume(self):
        self.assertEqual(read_attribute_problem("light","brightness","off",128),"Light is off")
        self.assertEqual(read_attribute_problem("light","brightness","on",None),"Unavailable attribute")
        for value in (True,-1,256,float("nan"),"128"):
            self.assertEqual(read_attribute_problem("light","brightness","on",value),"Invalid brightness value")
        self.assertIsNone(read_attribute_problem("light","brightness","on",128))
        self.assertEqual(convert("1.2","m³","L"),1200)
        self.assertEqual(convert(500,"mL","L"),.5)
        with self.assertRaises(QualityError):
            convert(1,"kWh","L")
