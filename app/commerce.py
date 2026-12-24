"""Single mutation boundary for HTTP, MCP and Genie. Never trusts model-supplied prices."""
import time, math, secrets, os, uuid
from typing import Literal
from pydantic import BaseModel, Field
from .db import tx, j, read, lock_user
from .security import norm_allergen, canonical_city, ALLERGENS
Diet=Literal["veg","jain","eggetarian","nonveg"]
class RuleError(Exception):
    def __init__(self,code,message):self.code=code;self.message=message;super().__init__(message)
def fail(code,msg):raise RuleError(code,msg)
class Constraints(BaseModel):
    max_total:int|None=Field(None,ge=1,le=100000)
    max_eta_minutes:int|None=Field(None,ge=1,le=240)
    diet:Diet|None=None
    excluded_allergens:list[str]=Field(default_factory=list,max_length=20)
    min_spice:int|None=Field(None,ge=0,le=5)
    max_spice:int|None=Field(None,ge=0,le=5)
class Filter(BaseModel):
    city:str|None=None
    cuisine:str|None=None
    query:str|None=None
    dish_query:str|None=None
    diet:Diet|None=None
    veg:bool|None=None
    max_price:int|None=Field(None,ge=1,le=100000)
    min_rating:float|None=Field(None,ge=0,le=5)
    max_eta_minutes:int|None=Field(None,ge=1,le=240)
    excluded_allergens:list[str]=Field(default_factory=list,max_length=20)
    min_spice:int|None=Field(None,ge=0,le=5)
    max_spice:int|None=Field(None,ge=0,le=5)
    open_only:bool=True
    limit:int=Field(20,ge=1,le=120)
    restaurant_id:str|None=None
DIETS={"veg":{"veg"},"jain":{"veg"},"eggetarian":{"veg","egg"},"nonveg":{"veg","egg","nonveg"}}
def user(db,uid,lock=False):
    row=lock_user(db,uid) if lock else db.one("SELECT * FROM users WHERE id=?",(uid,))
    if not row:fail("UNAUTHENTICATED","Please sign in.")
    return read(row["profile"])
def get_profile(uid):
    with tx() as db:return user(db,uid)
def update_profile(uid,p):
    with tx(True) as db:
        user(db,uid,True)
        db.execute("UPDATE users SET profile=? WHERE id=?",(j(p),uid))
        db.execute("UPDATE carts SET version=version+1 WHERE user_id=?",(uid,))
        return p
def get_row(db,table,id):
    row=db.one("SELECT payload FROM "+table+" WHERE id=?",(id,))
    if not row:fail("NOT_FOUND",f"{table[:-1].title()} not found.")
    return read(row["payload"])
def distance(p,r):
    a,b,c,d=map(math.radians,[p["lat"],p["lng"],r["lat"],r["lng"]])
    h=math.sin((c-a)/2)**2+math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
    return 6371*2*math.asin(min(1,math.sqrt(h)))
def eta(p,r,dish):return int(dish["prep_minutes"])+math.ceil(distance(p,r)/22*60)+2
def allergens(v):
    a=set(norm_allergen(x) for x in v)
    if a-set(ALLERGENS):fail("UNKNOWN_ALLERGEN","Unsupported allergen; please clarify.")
    return a
def safe(p,d,c):
    kind=d.get("veg_type")
    for diet in filter(None,[p["diet"],c.get("diet")]):
        if kind not in DIETS[diet] or (diet=="jain" and not d.get("jain_friendly")):fail("DIET_CONFLICT","Dish conflicts with dietary requirements.")
    a=allergens(p["allergens"]+c.get("excluded_allergens",[]))
    if not isinstance(d.get("allergens"),list):fail("UNKNOWN_ALLERGEN_DATA","Dish has unknown allergen metadata.")
    overlap=a & allergens(d["allergens"])
    if overlap:fail("ALLERGEN_CONFLICT","Dish contains listed allergen(s): "+", ".join(sorted(overlap)))
    if c.get("min_spice") is not None and d["spice_level"]<c["min_spice"]:fail("SPICE_CONFLICT","Dish is not spicy enough.")
    if c.get("max_spice") is not None and d["spice_level"]>c["max_spice"]:fail("SPICE_CONFLICT","Dish is too spicy.")
def public_r(r):
    # Never return untrusted descriptions to the model; factual structured fields only.
    return {k:v for k,v in r.items() if k!="description"}
def public_d(p,r,d):
    return {**d,"restaurant_name":r["name"],"cuisine":r["cuisine"],"eta_minutes":eta(p,r,d),"distance_km":round(distance(p,r),1)}
def matches(q,s):
    return not q or all(t in s.lower() for t in q.lower().split())
def search_items(db,p,f,restaurant=None):
    if f.city:
        try:city=canonical_city(f.city)
        except ValueError:fail("INVALID_CITY","Unsupported city.")
    else:city=p["city"]
    if city!=p["city"]:fail("CITY_CONFLICT","Update your delivery city before ordering there.")
    if restaurant is not None and restaurant["city"]!=city:fail("CITY_CONFLICT","Restaurant is outside your delivery city.")
    rows=[{"payload":j(restaurant)}] if restaurant else db.all("SELECT payload FROM restaurants WHERE city=?",(city,))
    c={"diet":f.diet or ("veg" if f.veg is True else None),"excluded_allergens":f.excluded_allergens,"min_spice":f.min_spice,"max_spice":f.max_spice}
    allergens(f.excluded_allergens)
    out=[]
    for row in rows:
        r=read(row["payload"])
        if f.restaurant_id and r["id"]!=f.restaurant_id:continue
        if f.open_only and not r["is_open"]:continue
        if f.cuisine and not matches(f.cuisine,r["cuisine"]):continue
        if f.min_rating is not None and r["rating"]<f.min_rating:continue
        dishes=[]
        for rowd in db.all("SELECT payload FROM dishes WHERE restaurant_id=?",(r["id"],)):
            d=read(rowd["payload"])
            if not matches(f.query,r["name"]+" "+r["cuisine"]+" "+d["name"]) or not matches(f.dish_query,d["name"]):continue
            if f.veg is False and d["veg_type"]=="veg":continue
            try:safe(p,d,c)
            except RuleError:continue
            if d["price"]>min(p["budget"],f.max_price if f.max_price is not None else p["budget"]):continue
            item=public_d(p,r,d)
            if f.max_eta_minutes is not None and item["eta_minutes"]>f.max_eta_minutes:continue
            dishes.append(item)
        dishes.sort(key=lambda d:(-d["rating"],d["eta_minutes"],d["price"],d["id"]))
        if dishes:out.append((r,dishes))
    return sorted(out,key=lambda x:(-x[0]["rating"],min(d["eta_minutes"] for d in x[1]),x[0]["id"]))
def search_restaurants(uid,f):
    with tx() as db:
        p=user(db,uid);out=search_items(db,p,f)
        return {"restaurants":[{**public_r(r),"match_count":len(ds),"min_price":min(d["price"] for d in ds),"eta_minutes":min(d["eta_minutes"] for d in ds),"matching_dishes":ds[:3]} for r,ds in out[:f.limit]],"total":len(out),"city":p["city"]}
def get_menu(uid,restaurant_id,f):
    with tx() as db:
        p=user(db,uid);r=get_row(db,"restaurants",restaurant_id)
        out=search_items(db,p,f,r);ds=out[0][1] if out else []
        return {"restaurant":public_r(r),"dishes":ds[:f.limit],"total":len(ds)}
def cart_row(db,uid):
    r=db.one("SELECT * FROM carts WHERE user_id=?",(uid,))
    if not r:fail("NOT_FOUND","Cart not found.")
    return dict(r)
def cart_snapshot(db,uid,row=None,p=None,validate=True):
    p=p or user(db,uid);row=row or cart_row(db,uid)
    c=read(row["constraints_json"]);items=read(row["items"]);result=[];total=0;max_eta=0;rid=None;errors=[]
    for x in items:
        d=get_row(db,"dishes",x["dish_id"]);r=get_row(db,"restaurants",d["restaurant_id"])
        rid=rid or r["id"]
        try:
            if rid!=r["id"]:fail("MULTIPLE_RESTAURANTS","Use one restaurant per cart.")
            if not r["is_open"]:fail("RESTAURANT_CLOSED","Restaurant is closed.")
            if p["city"]!=r["city"]:fail("CITY_CONFLICT","Restaurant is outside your delivery city.")
            safe(p,d,c)
        except RuleError as e:
            if validate:raise
            errors.append({"code":e.code,"message":e.message})
        line=d["price"]*x["quantity"];total+=line
        item=public_d(p,r,d);max_eta=max(max_eta,item["eta_minutes"])
        result.append({**item,"dish_id":d["id"],"quantity":x["quantity"],"line_total":line})
    budget=min(p["budget"],c.get("max_total") or p["budget"])
    for condition,code,msg in [(total>budget,"BUDGET_EXCEEDED",f"Cart ₹{total} exceeds allowed budget ₹{budget}."),(c.get("max_eta_minutes") is not None and max_eta>(c.get("max_eta_minutes") or 0),"DELIVERY_TIME_EXCEEDED","Cart exceeds delivery-time constraint.")]:
        if condition:
            if validate:fail(code,msg)
            errors.append({"code":code,"message":msg})
    return {"items":result,"restaurant_id":rid,"subtotal":total,"fees":0,"total":total,"currency":"INR","eta_minutes":max_eta,"budget":budget,"version":row["version"],"constraints":c,"city":p["city"],"address":p["address"] or f"{p['city']} (demo city-center delivery location)","lat":p["lat"],"lng":p["lng"],"profile_diet":p["diet"],"profile_allergens":p["allergens"],"errors":errors}
def view_cart(uid):
    with tx() as db:return cart_snapshot(db,uid,validate=False)
def merge_constraints(old,new):
    c=dict(old)
    for k,v in new.items():
        if v is None:continue
        if k=="excluded_allergens":c[k]=sorted(allergens(c.get(k,[])+v))
        elif k in ("max_total","max_eta_minutes","max_spice"):c[k]=min(c.get(k,v),v)
        elif k=="min_spice":c[k]=max(c.get(k,v),v)
        elif k=="diet":
            prev=c.get(k)
            # Never relax already active diet constraints.
            ranking={"nonveg":0,"eggetarian":1,"veg":2,"jain":3}
            c[k]=v if not prev or ranking[v]>=ranking[prev] else prev
    return c
def mutate(uid,dish_id,quantity,mode="add",constraints=None,replace_id=None):
    with tx(True) as db:
        p=user(db,uid,True);row=cart_row(db,uid)
        items=read(row["items"]);c=read(row["constraints_json"])
        if mode=="clear":items=[];c={}
        else:
            if quantity<0 or quantity>100 or (mode in ("add","swap") and quantity==0):fail("INVALID_QUANTITY","Quantity must be between 1 and 100 for additions.")
            # All request constraints can only narrow the existing cart.
            if constraints:
                proposed=constraints.model_dump(exclude_none=True)
                # Spice is a reversible taste preference, unlike allergy/diet.
                # A swap may explicitly change it, then all remaining items are revalidated.
                if mode=="swap" and ("min_spice" in proposed or "max_spice" in proposed):
                    c.pop("min_spice",None);c.pop("max_spice",None)
                c=merge_constraints(c,proposed)
            mapping={x["dish_id"]:x["quantity"] for x in items}
            if mode=="swap":
                if replace_id not in mapping:fail("NOT_FOUND","Item to swap not found.")
                mapping.pop(replace_id)
                mapping[dish_id]=mapping.get(dish_id,0)+quantity
            elif mode=="add":mapping[dish_id]=mapping.get(dish_id,0)+quantity
            elif mode=="set":
                if dish_id not in mapping:fail("NOT_FOUND","Cart item not found.")
                mapping[dish_id]=quantity
            else:fail("INVALID_OPERATION","Unknown cart operation.")
            if any(q>100 for q in mapping.values()):fail("INVALID_QUANTITY","Maximum 100 per dish.")
            items=[{"dish_id":k,"quantity":v} for k,v in mapping.items() if v>0]
            if not items:c={}
        candidate={**row,"version":row["version"]+1,"items":j(items),"constraints_json":j(c)}
        # Permit removal even if remaining items are invalid; no new purchase risk.
        removing=mode=="clear" or (mode=="set" and quantity <= next((x["quantity"] for x in read(row["items"]) if x["dish_id"]==dish_id),0))
        snap=cart_snapshot(db,uid,candidate,p,validate=not removing)
        db.execute("UPDATE carts SET version=?,items=?,constraints_json=? WHERE user_id=?",(candidate["version"],candidate["items"],candidate["constraints_json"],uid))
        return snap
def preview(uid,constraints=None):
    with tx(True) as db:
        p=user(db,uid,True);row=cart_row(db,uid)
        if constraints:
            c=merge_constraints(read(row["constraints_json"]),constraints.model_dump(exclude_none=True))
            row={**row,"constraints_json":j(c),"version":row["version"]+1}
            db.execute("UPDATE carts SET version=?,constraints_json=? WHERE user_id=?",(row["version"],row["constraints_json"],uid))
        snap=cart_snapshot(db,uid,row,p)
        if not snap["items"]:fail("EMPTY_CART","Add an item before previewing an order.")
        # Supersede earlier previews, including for an identical cart.
        db.execute("UPDATE confirmations SET consumed=1 WHERE user_id=? AND consumed=0",(uid,))
        cid=secrets.token_urlsafe(32);expires=time.time()+300
        db.execute("INSERT INTO confirmations VALUES(?,?,?,?,?,?,?)",(cid,uid,row["version"],j(snap),expires,0,0))
        return {"confirmation_id":cid,"expires_at":expires,"cart":snap,"total":snap["total"],"requires_extra_confirmation":snap["total"]>2000}
def place(uid,cid,high_value_acknowledged=False):
    with tx(True) as db:
        p=user(db,uid,True);row=cart_row(db,uid)
        conf=db.one("SELECT * FROM confirmations WHERE id=? AND user_id=?",(cid,uid))
        if not conf or conf["consumed"]:fail("CONFIRMATION_INVALID","A fresh valid preview is required.")
        if conf["expires"]<time.time():fail("CONFIRMATION_EXPIRED","Your preview expired; preview again.")
        if conf["cart_version"]!=row["version"]:fail("CONFIRMATION_INVALID","Cart or profile changed; preview again.")
        snap=cart_snapshot(db,uid,row,p)
        if snap!=read(conf["snapshot"]):fail("CONFIRMATION_INVALID","Order details changed; preview again.")
        if snap["total"]>2000:
            if not conf["stage"]:
                db.execute("UPDATE confirmations SET stage=1 WHERE id=?",(cid,))
                return {"ok":False,"error":{"code":"HIGH_VALUE_CONFIRMATION_REQUIRED","message":f"Total ₹{snap['total']} exceeds ₹2,000. Obtain an additional explicit confirmation."},"confirmation_id":cid}
            if not high_value_acknowledged:fail("HIGH_VALUE_CONFIRMATION_REQUIRED","Additional explicit confirmation required.")
        if not snap["items"]:fail("EMPTY_CART","Cart is empty.")
        oid="TG-"+uuid.uuid4().hex[:12].upper();created=time.time()
        db.execute("INSERT INTO orders VALUES(?,?,?,?,?)",(oid,uid,created,j(snap),None))
        db.execute("UPDATE confirmations SET consumed=1 WHERE id=?",(cid,))
        db.execute("UPDATE carts SET version=version+1,items='[]',constraints_json='{}' WHERE user_id=?",(uid,))
        return order_view({"id":oid,"created":created,"snapshot":j(snap),"cancelled":None})
STATES=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
def order_view(row):
    step=max(1,int(os.getenv("SIMULATOR_STEP_SECONDS","12")))
    at=row["cancelled"] or time.time();idx=min(4,max(0,int((at-row["created"])/step)))
    timeline=[{"status":s,"at":row["created"]+i*step} for i,s in enumerate(STATES[:idx+1])]
    status=STATES[idx]
    if row["cancelled"]:
        status="CANCELLED";timeline.append({"status":status,"at":row["cancelled"]})
    return {"order_id":row["id"],"status":status,"cart":read(row["snapshot"]),"timeline":timeline,"created_at":row["created"],"simulated":True}
def track(uid,oid):
    with tx() as db:
        r=db.one("SELECT * FROM orders WHERE id=? AND user_id=?",(oid,uid))
        if not r:fail("NOT_FOUND","Order not found.")
        return order_view(r)
def orders(uid):
    with tx() as db:return [order_view(r) for r in db.all("SELECT * FROM orders WHERE user_id=? ORDER BY created DESC",(uid,))]
def cancel(uid,oid):
    with tx(True) as db:
        user(db,uid,True);r=db.one("SELECT * FROM orders WHERE id=? AND user_id=?",(oid,uid))
        if not r:fail("NOT_FOUND","Order not found.")
        o=order_view(r)
        if o["status"] not in ("PLACED","ACCEPTED"):fail("ORDER_NOT_CANCELLABLE","Cancellation is only available before preparation.")
        now=time.time();db.execute("UPDATE orders SET cancelled=? WHERE id=? AND user_id=?",(now,oid,uid))
        return order_view({**dict(r),"cancelled":now})
