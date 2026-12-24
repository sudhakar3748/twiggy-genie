"""Official MCP SDK; stateless Streamable HTTP and scoped bearer tokens."""
import os
from urllib.parse import urlsplit
from typing import Any
from pydantic import BaseModel, Field
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.transport_security import TransportSecuritySettings
from .security import identity
from . import commerce as c

BASE=os.getenv("PUBLIC_BASE_URL") or os.getenv("RENDER_EXTERNAL_URL") or "http://localhost:8000"
HOST=urlsplit(BASE).netloc
class Verifier:
    async def verify_token(self,token):
        uid=identity(token)
        if uid:return AccessToken(token=token,client_id=uid,subject=uid,scopes=["commerce"])
mcp=FastMCP("Twiggy Commerce",instructions="Search factual menu data, respect dietary and allergy constraints, preview and obtain explicit user approval before placing orders. For > ₹2000 obtain a second confirmation.",stateless_http=True,json_response=True,token_verifier=Verifier(),auth=AuthSettings(issuer_url=BASE,resource_server_url=BASE+"/mcp",required_scopes=["commerce"]),transport_security=TransportSecuritySettings(allowed_hosts=list(set(["localhost:*","127.0.0.1:*",HOST])),allowed_origins=[BASE]))
def uid():
    t=get_access_token()
    if not t or not t.subject:raise ToolError("UNAUTHENTICATED")
    return t.subject
class Dish(BaseModel):
    id:str; restaurant_id:str; name:str; veg_type:str; jain_friendly:bool; spice_level:int; allergens:list[str]; price:int; prep_minutes:int; rating:float; restaurant_name:str; cuisine:str; eta_minutes:int; distance_km:float
class Restaurant(BaseModel):
    id:str; name:str; city:str; cuisine:str; rating:float; is_open:bool; lat:float; lng:float; open_hours:str; price_band:int
class SearchRestaurant(Restaurant):
    match_count:int; min_price:int; eta_minutes:int; matching_dishes:list[Dish]
class SearchResult(BaseModel):
    restaurants:list[SearchRestaurant]; total:int; city:str
class MenuResult(BaseModel):
    restaurant:Restaurant; dishes:list[Dish]; total:int
class CartItem(Dish):
    dish_id:str; quantity:int; line_total:int
class Cart(BaseModel):
    items:list[CartItem]; restaurant_id:str|None; subtotal:int; fees:int; total:int; currency:str; eta_minutes:int; budget:int; version:int; constraints:dict[str,Any]; city:str; address:str; lat:float; lng:float; profile_diet:str; profile_allergens:list[str]; errors:list[dict[str,str]]
class Preview(BaseModel):
    confirmation_id:str; expires_at:float; cart:Cart; total:int; requires_extra_confirmation:bool
class Event(BaseModel):
    status:str; at:float
class Order(BaseModel):
    order_id:str; status:str; cart:Cart; timeline:list[Event]; created_at:float; simulated:bool
class ExtraConfirmation(BaseModel):
    ok:bool; error:dict[str,str]; confirmation_id:str
def run(fn,*args,**kwargs):
    try:return fn(uid(),*args,**kwargs)
    except c.RuleError as e:raise ToolError(f"{e.code}: {e.message}") from None
@mcp.tool()
def search_restaurants(city:str|None=None,cuisine:str|None=None,query:str|None=None,dish_query:str|None=None,diet:c.Diet|None=None,veg:bool|None=None,max_price:int|None=None,min_rating:float|None=None,max_eta_minutes:int|None=None,excluded_allergens:list[str]|None=None,min_spice:int|None=None,max_spice:int|None=None,open_only:bool=True,limit:int=20,restaurant_id:str|None=None)->SearchResult:
    """Find restaurants with matching available dishes. Price is rupees; ETA is minutes. Profile safety restrictions always apply. Query matches restaurant, cuisine and dish names."""
    f=c.Filter(**{k:v for k,v in locals().items() if v is not None})
    return SearchResult.model_validate(run(c.search_restaurants,f))
@mcp.tool()
def get_menu(restaurant_id:str,max_price:int|None=None,diet:c.Diet|None=None,veg:bool|None=None,excluded_allergens:list[str]|None=None,max_eta_minutes:int|None=None,min_spice:int|None=None,max_spice:int|None=None,query:str|None=None,min_rating:float|None=None,limit:int=50)->MenuResult:
    """Return compatible dishes for a restaurant ID, preserving exact dataset IDs."""
    f=c.Filter(**{k:v for k,v in locals().items() if k!="restaurant_id" and v is not None},open_only=False)
    return MenuResult.model_validate(run(c.get_menu,restaurant_id,f))
@mcp.tool()
def add_to_cart(dish_id:str,quantity:int=1,constraints:c.Constraints|None=None)->Cart:
    """Add dish quantity. Pass stricter explicit user budget, ETA, allergen and diet constraints; the server checks the entire cart."""
    return Cart.model_validate(run(c.mutate,dish_id,quantity,"add",constraints))
@mcp.tool()
def update_cart_item(dish_id:str,quantity:int)->Cart:
    """Set an existing cart item's quantity; zero removes. Invalidates any preview."""
    return Cart.model_validate(run(c.mutate,dish_id,quantity,"set"))
@mcp.tool()
def swap_cart_item(old_dish_id:str,new_dish_id:str,quantity:int=1,constraints:c.Constraints|None=None)->Cart:
    """Atomically replace an existing cart dish; fails without losing the original if replacement is invalid."""
    return Cart.model_validate(run(c.mutate,new_dish_id,quantity,"swap",constraints,old_dish_id))
@mcp.tool()
def clear_cart()->Cart:
    """Clear the cart only when the user requests it. Invalidates preview."""
    return Cart.model_validate(run(c.mutate,"",0,"clear"))
@mcp.tool()
def view_cart()->Cart:
    """View current cart totals, ETA, constraints and validation errors."""
    return Cart.model_validate(run(c.view_cart))
@mcp.tool()
def preview_order(constraints:c.Constraints|None=None)->Preview:
    """Validate the cart and return an expiring one-time confirmation ID. Show the preview to the user; wait for explicit yes."""
    return Preview.model_validate(run(c.preview,constraints))
@mcp.tool()
def place_order(confirmation_id:str,high_value_acknowledged:bool=False)->Order|ExtraConfirmation:
    """Place only after explicit approval of the current preview. A high-value order requires the server's second-confirmation response followed by a separate user yes."""
    r=run(c.place,confirmation_id,high_value_acknowledged)
    return ExtraConfirmation.model_validate(r) if "error" in r else Order.model_validate(r)
@mcp.tool()
def track_order(order_id:str)->Order:
    """Track a previously placed order belonging to the authenticated user."""
    return Order.model_validate(run(c.track,order_id))
@mcp.tool()
def cancel_order(order_id:str)->Order:
    """Cancel own order only while placed or accepted."""
    return Order.model_validate(run(c.cancel,order_id))
mcp_app=mcp.streamable_http_app()
