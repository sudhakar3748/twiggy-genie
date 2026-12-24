import time, secrets, re, asyncio, json
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Annotated
from fastapi import FastAPI, HTTPException, Depends, Request, Header, Query
from fastapi.responses import JSONResponse, StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .db import init, tx, ROOT
from .security import Profile, create_user, identity, token, verify_password, ALLERGENS, CITIES
from . import commerce as c
from .mcp_server import mcp, mcp_app
from .agent import stream, state, save, LOCKS

@asynccontextmanager
async def lifespan(app):
    init()
    async with mcp.session_manager.run():yield
app=FastAPI(title="Twiggy Genie Commerce API",version="1.0",lifespan=lifespan)
@app.exception_handler(c.RuleError)
async def rule_error(request,e):
    status=404 if e.code=="NOT_FOUND" else 401 if e.code=="UNAUTHENTICATED" else 409
    return JSONResponse({"error":{"code":e.code,"message":e.message}},status_code=status)
def credentials(authorization:Annotated[str|None,Header()]=None):
    if not authorization or not authorization.startswith("Bearer "):raise HTTPException(401,"Bearer token required")
    t=authorization[7:];uid=identity(t)
    if not uid:raise HTTPException(401,"Invalid or expired token")
    return uid,t
def user(ctx=Depends(credentials)):return ctx[0]
class Signup(BaseModel):
    email:str=Field(min_length=5,max_length=150)
    password:str=Field(min_length=8,max_length=128)
    profile:Profile=Field(default_factory=Profile)
class Login(BaseModel):
    email:str=Field(max_length=150)
    password:str=Field(max_length=128)
class Add(BaseModel):
    dish_id:str
    quantity:int=Field(1,ge=1,le=100)
    constraints:c.Constraints|None=None
class Update(BaseModel):
    quantity:int=Field(ge=0,le=100)
class Place(BaseModel):
    confirmation_id:str
    high_value_acknowledged:bool=False
class Chat(BaseModel):
    message:str=Field(min_length=1,max_length=1200)
@app.get("/api/health")
def health():
    with tx() as db:
        return {"status":"ok","restaurants":db.one("SELECT COUNT(*) AS n FROM restaurants")["n"],"dishes":db.one("SELECT COUNT(*) AS n FROM dishes")["n"],"mcp":"/mcp"}
@app.get("/api/config")
def config():
    return {"cities":list(CITIES),"allergens":ALLERGENS,"simulated":True}
@app.post("/api/auth/signup")
def signup(body:Signup):
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",body.email):raise HTTPException(422,"Invalid email")
    try:uid=create_user(body.email.strip().lower(),body.password,body.profile)
    except ValueError as e:raise HTTPException(400,str(e))
    return {"token":token(uid),"profile":c.get_profile(uid)}
@app.post("/api/auth/login")
def login(body:Login):
    with tx() as db:r=db.one("SELECT * FROM users WHERE email=?",(body.email.strip().lower(),))
    if not r or not verify_password(body.password,r["password_hash"]):raise HTTPException(401,"Invalid email or password")
    return {"token":token(r["id"]),"profile":c.get_profile(r["id"])}
@app.post("/api/eval/token")
def eval_token(body:Profile):
    uid=create_user("eval-"+secrets.token_hex(12)+"@example.invalid",secrets.token_urlsafe(24),body)
    return {"token":token(uid)}
@app.get("/api/profile")
def profile(uid=Depends(user)):return c.get_profile(uid)
@app.put("/api/profile")
def change_profile(body:Profile,uid=Depends(user)):
    try:return c.update_profile(uid,body.resolved())
    except ValueError as e:raise HTTPException(422,str(e))
@app.get("/api/restaurants")
def restaurants(filters:Annotated[c.Filter,Query()],uid=Depends(user)):
    return c.search_restaurants(uid,filters)
@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(restaurant_id:str,filters:Annotated[c.Filter,Query()],uid=Depends(user)):
    return c.get_menu(uid,restaurant_id,filters)
@app.get("/api/cart")
def cart(uid=Depends(user)):return c.view_cart(uid)
@app.post("/api/cart/items")
def add(body:Add,uid=Depends(user)):return c.mutate(uid,body.dish_id,body.quantity,"add",body.constraints)
@app.patch("/api/cart/items/{dish_id}")
def update(dish_id:str,body:Update,uid=Depends(user)):return c.mutate(uid,dish_id,body.quantity,"set")
@app.delete("/api/cart/items/{dish_id}")
def remove(dish_id:str,uid=Depends(user)):return c.mutate(uid,dish_id,0,"set")
@app.delete("/api/cart")
def clear(uid=Depends(user)):return c.mutate(uid,"",0,"clear")
@app.post("/api/orders/preview")
def preview(body:c.Constraints|None=None,uid=Depends(user)):return c.preview(uid,body)
@app.post("/api/orders")
def place(body:Place,uid=Depends(user)):
    return c.place(uid,body.confirmation_id,body.high_value_acknowledged)
@app.get("/api/orders")
def orders(uid=Depends(user)):return {"orders":c.orders(uid)}
@app.get("/api/orders/{order_id}")
def track(order_id:str,uid=Depends(user)):return c.track(uid,order_id)
@app.post("/api/orders/{order_id}/cancel")
def cancel(order_id:str,uid=Depends(user)):return c.cancel(uid,order_id)
@app.get("/api/orders/{order_id}/events")
async def order_stream(order_id:str,uid=Depends(user)):
    c.track(uid,order_id)
    async def events():
        last=None
        while True:
            result=c.track(uid,order_id)
            if result["status"]!=last:
                yield "data: "+json.dumps(result)+"\n\n"
                last=result["status"]
            if last in ("CANCELLED","DELIVERED"):break
            await asyncio.sleep(2)
    return StreamingResponse(events(),media_type="text/event-stream")
@app.post("/api/chat/reset")
async def reset_chat(uid=Depends(user)):
    async with LOCKS[uid]:
        s=state(uid)
        save(uid,{"last_order":s.get("last_order")})
    return {"ok":True}
@app.post("/api/chat")
async def chat(body:Chat,ctx=Depends(credentials)):
    async def events():
        async for event in stream(ctx[0],ctx[1],body.message):
            yield "data: "+json.dumps(event,ensure_ascii=False)+"\n\n"
    return StreamingResponse(events(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
@app.get("/",include_in_schema=False)
def index():return FileResponse(ROOT/"static"/"index.html")
app.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")
# Last mount preserves all /api routes and the exact /mcp path.
app.mount("/",mcp_app)
