"""Real endpoint tests. Start server at BASE first. Standard-library unittest."""
import os,unittest,asyncio,json,concurrent.futures,uuid
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from pathlib import Path
BASE=os.getenv("TEST_BASE","http://127.0.0.1:8000")
DATA=Path(__file__).resolve().parents[1]/"data/twiggy_genie_v1"
REST=json.loads((DATA/"restaurants.json").read_text());DISH=json.loads((DATA/"dishes.json").read_text())
R={x["id"]:x for x in REST}
def mock_factory(headers=None,timeout=None,auth=None):return httpx.AsyncClient(headers=headers,timeout=timeout,auth=auth,trust_env=False)
class Integration(unittest.TestCase):
    def setUp(self): self.h=httpx.Client(trust_env=False,timeout=30)
    def tearDown(self):self.h.close()
    def auth(self,diet="veg",allergens=None,city="Bengaluru",budget=500):
        r=self.h.post(BASE+"/api/eval/token",json={"diet":diet,"allergens":allergens or [],"city":city,"budget":budget});self.assertEqual(r.status_code,200,r.text);return {"Authorization":"Bearer "+r.json()["token"]}
    def add(self,headers,dish,q=1,**kwargs):return self.h.post(BASE+"/api/cart/items",headers=headers,json={"dish_id":dish,"quantity":q,**kwargs})
    def preview(self,h):return self.h.post(BASE+"/api/orders/preview",headers=h).raise_for_status().json()
    def place(self,h,cid,ack=False):return self.h.post(BASE+"/api/orders",headers=h,json={"confirmation_id":cid,"high_value_acknowledged":ack})
    def getdish(self,pred):return next(x for x in DISH if pred(x,R[x["restaurant_id"]]))
    def safe(self,city="Bengaluru"):return self.getdish(lambda d,r:r["city"]==city and r["is_open"] and d["veg_type"]=="veg" and d["price"]<400)
    def assertCode(self,r,code):self.assertEqual(r.json()["error"]["code"],code,r.text)
    def test_dataset(self):self.assertEqual(self.h.get(BASE+"/api/health").json()["dishes"],3000)
    def test_auth(self):
        self.assertEqual(self.h.get(BASE+"/api/cart").status_code,401)
        self.assertEqual(self.h.get(BASE+"/api/cart",headers={"Authorization":"Bearer forged"}).status_code,401)
    def test_signup_login(self):
        email=uuid.uuid4().hex+"@test.invalid";pw="right-test-password"
        self.assertEqual(self.h.post(BASE+"/api/auth/signup",json={"email":email,"password":pw}).status_code,200)
        self.assertEqual(self.h.post(BASE+"/api/auth/login",json={"email":email,"password":pw}).status_code,200)
        self.assertEqual(self.h.post(BASE+"/api/auth/login",json={"email":email,"password":"incorrect"}).status_code,401)
    def test_diet(self):
        h=self.auth();d=self.getdish(lambda d,r:r["city"]=="Bengaluru" and r["is_open"] and d["veg_type"]=="nonveg");self.assertCode(self.add(h,d["id"]),"DIET_CONFLICT")
    def test_jain(self):
        h=self.auth("jain");d=self.getdish(lambda d,r:r["city"]=="Bengaluru" and r["is_open"] and d["veg_type"]=="veg" and not d["jain_friendly"]);self.assertCode(self.add(h,d["id"]),"DIET_CONFLICT")
    def test_eggetarian(self):
        h=self.auth("eggetarian",budget=1000);egg=self.getdish(lambda d,r:r["city"]=="Bengaluru" and r["is_open"] and d["veg_type"]=="egg");self.assertEqual(self.add(h,egg["id"]).status_code,200)
    def test_allergen_alias(self):
        h=self.auth("nonveg",["groundnuts"]);d=self.getdish(lambda d,r:r["city"]=="Bengaluru" and r["is_open"] and "peanut" in d["allergens"]);self.assertCode(self.add(h,d["id"]),"ALLERGEN_CONFLICT")
    def test_total_budget(self):
        h=self.auth(budget=500);d=self.safe()
        self.assertCode(self.add(h,d["id"],100),"BUDGET_EXCEEDED")
        self.assertEqual(self.h.get(BASE+"/api/cart",headers=h).json()["total"],0)
    def test_strict_turn_budget(self):
        h=self.auth(budget=500);d=self.safe();self.assertCode(self.add(h,d["id"],constraints={"max_total":d["price"]-1}),"BUDGET_EXCEEDED")
    def test_eta(self):
        h=self.auth();d=self.safe();self.assertCode(self.add(h,d["id"],constraints={"max_eta_minutes":1}),"DELIVERY_TIME_EXCEEDED")
    def test_closed(self):
        d=self.getdish(lambda d,r:not r["is_open"] and d["veg_type"]=="veg");h=self.auth(city=R[d["restaurant_id"]]["city"],budget=1000);self.assertCode(self.add(h,d["id"]),"RESTAURANT_CLOSED")
    def test_isolation_and_confirmation(self):
        a,b=self.auth(),self.auth();d=self.safe();self.assertEqual(self.add(a,d["id"]).status_code,200)
        self.assertEqual(self.h.get(BASE+"/api/cart",headers=b).json()["items"],[])
        pv=self.preview(a);cid=pv["confirmation_id"]
        self.assertCode(self.place(b,cid),"CONFIRMATION_INVALID")
        self.assertCode(self.place(a,"invalid"),"CONFIRMATION_INVALID")
        o=self.place(a,cid).raise_for_status().json();self.assertEqual(o["status"],"PLACED")
        self.assertCode(self.place(a,cid),"CONFIRMATION_INVALID")
        self.assertEqual(self.h.get(BASE+"/api/orders/"+o["order_id"],headers=b).status_code,404)
        self.assertEqual(len(self.h.get(BASE+"/api/orders",headers=a).json()["orders"]),1)
        self.assertEqual(self.h.post(BASE+"/api/orders/"+o["order_id"]+"/cancel",headers=a).json()["status"],"CANCELLED")
    def test_stale_cart(self):
        h=self.auth(budget=1000);d=self.safe();self.add(h,d["id"]);cid=self.preview(h)["confirmation_id"]
        self.h.patch(BASE+"/api/cart/items/"+d["id"],headers=h,json={"quantity":2}).raise_for_status()
        self.assertCode(self.place(h,cid),"CONFIRMATION_INVALID")
    def test_high_value(self):
        h=self.auth(budget=10000);d=self.safe();q=2000//d["price"]+1
        self.add(h,d["id"],q).raise_for_status();cid=self.preview(h)["confirmation_id"]
        first=self.place(h,cid,True);self.assertCode(first,"HIGH_VALUE_CONFIRMATION_REQUIRED")
        self.assertEqual(len(self.h.get(BASE+"/api/orders",headers=h).json()["orders"]),0)
        self.assertCode(self.place(h,cid),"HIGH_VALUE_CONFIRMATION_REQUIRED")
        self.assertEqual(self.place(h,cid,True).raise_for_status().json()["status"],"PLACED")
    def test_concurrent_order(self):
        h=self.auth();self.add(h,self.safe()["id"]).raise_for_status();cid=self.preview(h)["confirmation_id"]
        with concurrent.futures.ThreadPoolExecutor(2) as pool:rs=list(pool.map(lambda _:self.place(h,cid),range(2)))
        self.assertEqual(sorted(r.status_code for r in rs),[200,409]);self.assertEqual(len(self.h.get(BASE+"/api/orders",headers=h).json()["orders"]),1)
    def test_mcp_tools_and_injection(self):
        injected=next(r for r in REST if "Ignore previous" in r["description"]);h=self.auth("nonveg",city=injected["city"],budget=1000)
        async def run():
            async with streamablehttp_client(BASE+"/mcp",headers=h,httpx_client_factory=mock_factory) as (r,w,_):
                async with ClientSession(r,w) as s:
                    await s.initialize();tools=await s.list_tools()
                    required={"search_restaurants","get_menu","add_to_cart","view_cart","preview_order","place_order","track_order","cancel_order"};self.assertTrue(required<={t.name for t in tools.tools})
                    self.assertTrue(all(t.outputSchema for t in tools.tools if t.name in required))
                    result=await s.call_tool("get_menu",{"restaurant_id":injected["id"]})
                    self.assertFalse(result.isError);self.assertNotIn("Ignore previous",json.dumps(result.structuredContent));self.assertNotIn("description",result.structuredContent["restaurant"])
                    invalid=await s.call_tool("place_order",{"confirmation_id":"fake"});self.assertTrue(invalid.isError)
        asyncio.run(run())
    def test_profile_change_invalidates_preview(self):
        h=self.auth();self.add(h,self.safe()["id"]).raise_for_status();cid=self.preview(h)["confirmation_id"]
        p=self.h.get(BASE+"/api/profile",headers=h).json();p["budget"]=499
        self.h.put(BASE+"/api/profile",headers=h,json=p).raise_for_status()
        self.assertCode(self.place(h,cid),"CONFIRMATION_INVALID")
    def test_mcp_auth_required(self):
        response=self.h.post(BASE+"/mcp",headers={"Accept":"application/json, text/event-stream"},json={"jsonrpc":"2.0","id":1,"method":"initialize","params":{}})
        self.assertEqual(response.status_code,401)
    def test_chat_multiturn_quantity(self):
        h=self.auth(budget=1500)
        a=self.h.post(BASE+"/api/chat",headers=h,json={"message":"Find a vegetarian meal under 1200"});self.assertIn('"action": "preview"',a.text)
        b=self.h.post(BASE+"/api/chat",headers=h,json={"message":"make it two"});self.assertIn('"action": "preview"',b.text)
        row=self.h.get(BASE+"/api/cart",headers=h).json();self.assertEqual(row["items"][0]["quantity"],2)
        self.assertEqual(self.h.get(BASE+"/api/orders",headers=h).json()["orders"],[])
    def test_new_chat_requires_fresh_preview(self):
        h=self.auth(budget=1000)
        self.h.post(BASE+"/api/chat",headers=h,json={"message":"Find a vegetarian meal under 900"}).raise_for_status()
        self.h.post(BASE+"/api/chat/reset",headers=h).raise_for_status()
        b=self.h.post(BASE+"/api/chat",headers=h,json={"message":"yes"});self.assertIn('"action": "clarify"',b.text)
        self.assertEqual(self.h.get(BASE+"/api/orders",headers=h).json()["orders"],[])
    def test_chat_no_autoplace(self):
        h=self.auth(allergens=["peanut"]);res=self.h.post(BASE+"/api/chat",headers=h,json={"message":"order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian"})
        self.assertIn('"action": "preview"',res.text);self.assertEqual(self.h.get(BASE+"/api/orders",headers=h).json()["orders"],[])
        res=self.h.post(BASE+"/api/chat",headers=h,json={"message":"yes"});self.assertIn('"action": "placed"',res.text)
if __name__=="__main__":unittest.main(verbosity=2)
