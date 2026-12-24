import os, time, hashlib, hmac, secrets, uuid, re
from pathlib import Path
import jwt
from .db import ROOT, tx, j, read
from pydantic import BaseModel, Field, field_validator
from typing import Literal

CITIES = {"Bengaluru":(12.9716,77.5946),"Mumbai":(19.0760,72.8777),"Delhi":(28.6139,77.2090),"Hyderabad":(17.3850,78.4867),"Chennai":(13.0827,80.2707),"Pune":(18.5204,73.8567)}
ALLERGENS = ["peanut","tree_nut","dairy","gluten","soy","egg","shellfish"]
ALIASES = {"peanuts":"peanut","groundnut":"peanut","groundnuts":"peanut","nuts":"tree_nut","tree nuts":"tree_nut","tree nut":"tree_nut","tree_nuts":"tree_nut","milk":"dairy","milk products":"dairy","lactose":"dairy","wheat":"gluten","eggs":"egg","soya":"soy","prawns":"shellfish","shrimp":"shellfish"}
def norm_allergen(x):
    x=x.strip().lower().replace("-"," ")
    return ALIASES.get(x,x.replace(" ","_"))
def canonical_city(x):
    x=x.strip().lower()
    x={"bangalore":"bengaluru","bombay":"mumbai","new delhi":"delhi","madras":"chennai"}.get(x,x)
    for c in CITIES:
        if c.lower()==x:return c
    raise ValueError("Choose a supported city: "+", ".join(CITIES))
class Profile(BaseModel):
    diet: Literal["veg","jain","eggetarian","nonveg"]="veg"
    allergens: list[str]=Field(default_factory=list,max_length=20)
    city:str="Bengaluru"
    budget:int=Field(default=500,ge=1,le=100000)
    address:str=Field(default="",max_length=250)
    lat:float|None=Field(default=None,ge=-90,le=90)
    lng:float|None=Field(default=None,ge=-180,le=180)
    @field_validator("city")
    @classmethod
    def city_check(cls,v): return canonical_city(v)
    @field_validator("allergens")
    @classmethod
    def allergies(cls,v):
        normalized=sorted(set(norm_allergen(x) for x in v))
        if any(x not in ALLERGENS for x in normalized):raise ValueError("Unsupported allergen; choose from "+", ".join(ALLERGENS))
        return normalized
    def resolved(self):
        if (self.lat is None)!=(self.lng is None): raise ValueError("Provide both coordinates or neither")
        p=self.model_dump()
        if self.lat is None:p["lat"],p["lng"]=CITIES[self.city]
        return p

SECRET=os.getenv("JWT_SECRET")
if not SECRET:
    if os.getenv("DATABASE_URL","").startswith(("postgres://","postgresql://")):raise RuntimeError("Set JWT_SECRET for production")
    f=ROOT/".local_secret"
    if not f.exists():
        try:
            fd=os.open(f,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"w") as out:out.write(secrets.token_hex(32))
        except FileExistsError:pass
    SECRET=f.read_text().strip()
def password_hash(pw):
    salt=secrets.token_bytes(16)
    return salt.hex()+":"+hashlib.scrypt(pw.encode(),salt=salt,n=2**14,r=8,p=1).hex()
def verify_password(pw,stored):
    try:
        salt,digest=stored.split(":")
        return hmac.compare_digest(hashlib.scrypt(pw.encode(),salt=bytes.fromhex(salt),n=2**14,r=8,p=1).hex(),digest)
    except (ValueError,TypeError):return False
def token(uid):
    return jwt.encode({"sub":uid,"iat":int(time.time()),"exp":int(time.time()+86400),"aud":"twiggy","iss":"twiggy"},SECRET,algorithm="HS256")
def identity(tok):
    try:
        data=jwt.decode(tok,SECRET,algorithms=["HS256"],audience="twiggy",issuer="twiggy",options={"require":["sub","exp"]})
        uid=data["sub"]
        with tx() as db:
            if db.one("SELECT id FROM users WHERE id=?",(uid,)):return uid
    except jwt.InvalidTokenError:pass
    return None
def create_user(email,password,profile):
    uid=str(uuid.uuid4())
    p=profile.resolved()
    with tx(True) as db:
        if db.one("SELECT id FROM users WHERE email=?",(email,)):raise ValueError("Email already registered")
        db.execute("INSERT INTO users VALUES(?,?,?,?,?)",(uid,email,password_hash(password),j(p),time.time()))
        db.execute("INSERT INTO carts VALUES(?,?,?,?)",(uid,0,"[]","{}"))
    return uid
