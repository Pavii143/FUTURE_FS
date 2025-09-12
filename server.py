from fastapi import FastAPI, APIRouter, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional
import uuid
from datetime import datetime, timezone, timedelta
import razorpay
from passlib.context import CryptContext
import jwt
from pymongo import ASCENDING, TEXT

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# JWT settings
SECRET_KEY = "your-secret-key-here"  # In production, use environment variable
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

security = HTTPBearer()

# Razorpay client (we'll add keys later)
# razorpay_client = razorpay.Client(auth=(os.environ.get('RAZORPAY_KEY_ID', ''), os.environ.get('RAZORPAY_KEY_SECRET', '')))

# Create the main app without a prefix
app = FastAPI(title="Myntra Style Hub API")

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Models
class User(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: EmailStr
    name: str
    phone: Optional[str] = None
    address: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class UserCreate(BaseModel):
    email: EmailStr
    password: str
    name: str
    phone: Optional[str] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class Product(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: str
    price: float
    original_price: Optional[float] = None
    category: str
    brand: str
    image_url: str
    images: List[str] = Field(default_factory=list)
    sizes: List[str] = Field(default_factory=list)
    colors: List[str] = Field(default_factory=list)
    rating: float = 0.0
    reviews_count: int = 0
    in_stock: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class CartItem(BaseModel):
    product_id: str
    quantity: int = 1
    size: Optional[str] = None
    color: Optional[str] = None

class Cart(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    items: List[CartItem] = Field(default_factory=list)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class WishlistItem(BaseModel):
    product_id: str
    added_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Wishlist(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    items: List[WishlistItem] = Field(default_factory=list)

class Order(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    items: List[CartItem]
    total_amount: float
    payment_method: str  # 'razorpay' or 'cod'
    payment_status: str = 'pending'  # 'pending', 'completed', 'failed'
    order_status: str = 'placed'  # 'placed', 'confirmed', 'shipped', 'delivered'
    razorpay_order_id: Optional[str] = None
    razorpay_payment_id: Optional[str] = None
    shipping_address: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

# Helper functions
def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception
    
    user_doc = await db.users.find_one({"id": user_id})
    if user_doc is None:
        raise credentials_exception
    return User(**user_doc)

# Initialize sample data
async def init_sample_data():
    # Check if products already exist
    existing_products = await db.products.count_documents({})
    if existing_products > 0:
        return
    
    sample_products = [
        {
            "id": str(uuid.uuid4()),
            "name": "Classic White Shirt",
            "description": "Premium cotton dress shirt perfect for formal occasions",
            "price": 1299.0,
            "original_price": 1999.0,
            "category": "Shirts",
            "brand": "Fashion Hub",
            "image_url": "https://images.unsplash.com/photo-1602810320073-1230c46d89d4?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NzB8MHwxfHNlYXJjaHwxfHxzaGlydHN8ZW58MHx8fHwxNzU3NjgwODAxfDA&ixlib=rb-4.1.0&q=85",
            "images": [
                "https://images.unsplash.com/photo-1602810320073-1230c46d89d4?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NzB8MHwxfHNlYXJjaHwxfHxzaGlydHN8ZW58MHx8fHwxNzU3NjgwODAxfDA&ixlib=rb-4.1.0&q=85"
            ],
            "sizes": ["S", "M", "L", "XL"],
            "colors": ["White", "Blue", "Black"],
            "rating": 4.5,
            "reviews_count": 128,
            "in_stock": True,
            "created_at": datetime.now(timezone.utc)
        },
        {
            "id": str(uuid.uuid4()),
            "name": "Checkered Blue Shirt",
            "description": "Casual checkered shirt for everyday wear",
            "price": 899.0,
            "original_price": 1299.0,
            "category": "Shirts",
            "brand": "Style Co",
            "image_url": "https://images.unsplash.com/photo-1596755094514-f87e34085b2c?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NzB8MHwxfHNlYXJjaHwyfHxzaGlydHN8ZW58MHx8fHwxNzU3NjgwODAxfDA&ixlib=rb-4.1.0&q=85",
            "images": [
                "https://images.unsplash.com/photo-1596755094514-f87e34085b2c?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NzB8MHwxfHNlYXJjaHwyfHxzaGlydHN8ZW58MHx8fHwxNzU3NjgwODAxfDA&ixlib=rb-4.1.0&q=85"
            ],
            "sizes": ["S", "M", "L", "XL"],
            "colors": ["Blue", "Red", "Green"],
            "rating": 4.2,
            "reviews_count": 89,
            "in_stock": True,
            "created_at": datetime.now(timezone.utc)
        },
        {
            "id": str(uuid.uuid4()),
            "name": "Premium T-Shirt",
            "description": "Comfortable cotton t-shirt for casual wear",
            "price": 599.0,
            "original_price": 799.0,
            "category": "T-Shirts",
            "brand": "Comfort Wear",
            "image_url": "https://images.unsplash.com/photo-1581655353564-df123a1eb820?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NzB8MHwxfHNlYXJjaHwzfHxzaGlydHN8ZW58MHx8fHwxNzU3NjgwODAxfDA&ixlib=rb-4.1.0&q=85",
            "images": [
                "https://images.unsplash.com/photo-1581655353564-df123a1eb820?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NzB8MHwxfHNlYXJjaHwzfHxzaGlydHN8ZW58MHx8fHwxNzU3NjgwODAxfDA&ixlib=rb-4.1.0&q=85"
            ],
            "sizes": ["XS", "S", "M", "L", "XL"],
            "colors": ["White", "Black", "Navy", "Grey"],
            "rating": 4.0,
            "reviews_count": 156,
            "in_stock": True,
            "created_at": datetime.now(timezone.utc)
        },
        {
            "id": str(uuid.uuid4()),
            "name": "Elegant White Dress",
            "description": "Beautiful white dress perfect for special occasions",
            "price": 2299.0,
            "original_price": 2999.0,
            "category": "Dresses",
            "brand": "Elegance",
            "image_url": "https://images.unsplash.com/photo-1631234764568-996fab371596?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NzV8MHwxfHNlYXJjaHwyfHxkcmVzc2VzfGVufDB8fHx8MTc1NzY4MDgwN3ww&ixlib=rb-4.1.0&q=85",
            "images": [
                "https://images.unsplash.com/photo-1631234764568-996fab371596?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NzV8MHwxfHNlYXJjaHwyfHxkcmVzc2VzfGVufDB8fHx8MTc1NzY4MDgwN3ww&ixlib=rb-4.1.0&q=85"
            ],
            "sizes": ["XS", "S", "M", "L"],
            "colors": ["White", "Cream", "Ivory"],
            "rating": 4.7,
            "reviews_count": 92,
            "in_stock": True,
            "created_at": datetime.now(timezone.utc)
        },
        {
            "id": str(uuid.uuid4()),
            "name": "Orange Summer Dress",
            "description": "Vibrant orange dress for summer occasions",
            "price": 1899.0,
            "original_price": 2499.0,
            "category": "Dresses",
            "brand": "Summer Vibes",
            "image_url": "https://images.unsplash.com/photo-1596783074918-c84cb06531ca?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NzV8MHwxfHNlYXJjaHwzfHxkcmVzc2VzfGVufDB8fHx8MTc1NzY4MDgwN3ww&ixlib=rb-4.1.0&q=85",
            "images": [
                "https://images.unsplash.com/photo-1596783074918-c84cb06531ca?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NzV8MHwxfHNlYXJjaHwzfHxkcmVzc2VzfGVufDB8fHx8MTc1NzY4MDgwN3ww&ixlib=rb-4.1.0&q=85"
            ],
            "sizes": ["XS", "S", "M", "L"],
            "colors": ["Orange", "Red", "Yellow"],
            "rating": 4.3,
            "reviews_count": 67,
            "in_stock": True,
            "created_at": datetime.now(timezone.utc)
        },
        {
            "id": str(uuid.uuid4()),
            "name": "Floral Print Dress",
            "description": "Beautiful floral print dress for spring",
            "price": 1699.0,
            "original_price": 2199.0,
            "category": "Dresses",
            "brand": "Floral Fashion",
            "image_url": "https://images.unsplash.com/photo-1622122201714-77da0ca8e5d2?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NzV8MHwxfHNlYXJjaHw0fHxkcmVzc2VzfGVufDB8fHx8MTc1NzY4MDgwN3ww&ixlib=rb-4.1.0&q=85",
            "images": [
                "https://images.unsplash.com/photo-1622122201714-77da0ca8e5d2?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NzV8MHwxfHNlYXJjaHw0fHxkcmVzc2VzfGVufDB8fHx8MTc1NzY4MDgwN3ww&ixlib=rb-4.1.0&q=85"
            ],
            "sizes": ["XS", "S", "M", "L"],
            "colors": ["Multicolor", "Pink", "Blue"],
            "rating": 4.4,
            "reviews_count": 104,
            "in_stock": True,
            "created_at": datetime.now(timezone.utc)
        }
    ]
    
    await db.products.insert_many(sample_products)
    await db.products.create_index([("name", TEXT), ("description", TEXT)])

# Routes
@api_router.get("/")
async def root():
    return {"message": "Myntra Style Hub API"}

# Auth routes
@api_router.post("/auth/register", response_model=dict)
async def register(user: UserCreate):
    # Check if user exists
    existing_user = await db.users.find_one({"email": user.email})
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    hashed_password = get_password_hash(user.password)
    user_doc = {
        "id": str(uuid.uuid4()),
        "email": user.email,
        "name": user.name,
        "phone": user.phone,
        "hashed_password": hashed_password,
        "created_at": datetime.now(timezone.utc)
    }
    
    await db.users.insert_one(user_doc)
    
    # Create access token
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user_doc["id"]}, expires_delta=access_token_expires
    )
    
    return {"access_token": access_token, "token_type": "bearer", "user": {"id": user_doc["id"], "email": user.email, "name": user.name}}

@api_router.post("/auth/login", response_model=dict)
async def login(user: UserLogin):
    user_doc = await db.users.find_one({"email": user.email})
    if not user_doc or not verify_password(user.password, user_doc["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user_doc["id"]}, expires_delta=access_token_expires
    )
    
    return {"access_token": access_token, "token_type": "bearer", "user": {"id": user_doc["id"], "email": user_doc["email"], "name": user_doc["name"]}}

# Product routes
@api_router.get("/products", response_model=List[Product])
async def get_products(category: Optional[str] = None, search: Optional[str] = None, skip: int = 0, limit: int = 20):
    query = {"in_stock": True}
    
    if category:
        query["category"] = category
    
    if search:
        query["$text"] = {"$search": search}
    
    products = await db.products.find(query).skip(skip).limit(limit).to_list(length=None)
    return [Product(**product) for product in products]

@api_router.get("/products/{product_id}", response_model=Product)
async def get_product(product_id: str):
    product = await db.products.find_one({"id": product_id})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return Product(**product)

@api_router.get("/categories")
async def get_categories():
    categories = await db.products.distinct("category")
    return {"categories": categories}

# Cart routes
@api_router.get("/cart", response_model=Cart)
async def get_cart(current_user: User = Depends(get_current_user)):
    cart = await db.carts.find_one({"user_id": current_user.id})
    if not cart:
        cart = {"id": str(uuid.uuid4()), "user_id": current_user.id, "items": [], "updated_at": datetime.now(timezone.utc)}
        await db.carts.insert_one(cart)
    return Cart(**cart)

@api_router.post("/cart/add")
async def add_to_cart(item: CartItem, current_user: User = Depends(get_current_user)):
    cart = await db.carts.find_one({"user_id": current_user.id})
    if not cart:
        cart = {"id": str(uuid.uuid4()), "user_id": current_user.id, "items": [], "updated_at": datetime.now(timezone.utc)}
    
    # Check if item already exists
    existing_item = next((i for i in cart["items"] if i["product_id"] == item.product_id and i.get("size") == item.size and i.get("color") == item.color), None)
    
    if existing_item:
        existing_item["quantity"] += item.quantity
    else:
        cart["items"].append(item.dict())
    
    cart["updated_at"] = datetime.now(timezone.utc)
    await db.carts.replace_one({"user_id": current_user.id}, cart, upsert=True)
    
    return {"message": "Item added to cart"}

@api_router.delete("/cart/remove/{product_id}")
async def remove_from_cart(product_id: str, current_user: User = Depends(get_current_user)):
    cart = await db.carts.find_one({"user_id": current_user.id})
    if cart:
        cart["items"] = [item for item in cart["items"] if item["product_id"] != product_id]
        cart["updated_at"] = datetime.now(timezone.utc)
        await db.carts.replace_one({"user_id": current_user.id}, cart)
    
    return {"message": "Item removed from cart"}

# Wishlist routes
@api_router.get("/wishlist", response_model=Wishlist)
async def get_wishlist(current_user: User = Depends(get_current_user)):
    wishlist = await db.wishlists.find_one({"user_id": current_user.id})
    if not wishlist:
        wishlist = {"id": str(uuid.uuid4()), "user_id": current_user.id, "items": []}
        await db.wishlists.insert_one(wishlist)
    return Wishlist(**wishlist)

@api_router.post("/wishlist/add/{product_id}")
async def add_to_wishlist(product_id: str, current_user: User = Depends(get_current_user)):
    wishlist = await db.wishlists.find_one({"user_id": current_user.id})
    if not wishlist:
        wishlist = {"id": str(uuid.uuid4()), "user_id": current_user.id, "items": []}
    
    # Check if item already exists
    existing_item = next((item for item in wishlist["items"] if item["product_id"] == product_id), None)
    if not existing_item:
        wishlist["items"].append({"product_id": product_id, "added_at": datetime.now(timezone.utc)})
        await db.wishlists.replace_one({"user_id": current_user.id}, wishlist, upsert=True)
        return {"message": "Item added to wishlist"}
    
    return {"message": "Item already in wishlist"}

@api_router.delete("/wishlist/remove/{product_id}")
async def remove_from_wishlist(product_id: str, current_user: User = Depends(get_current_user)):
    wishlist = await db.wishlists.find_one({"user_id": current_user.id})
    if wishlist:
        wishlist["items"] = [item for item in wishlist["items"] if item["product_id"] != product_id]
        await db.wishlists.replace_one({"user_id": current_user.id}, wishlist)
    
    return {"message": "Item removed from wishlist"}

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("startup")
async def startup_event():
    await init_sample_data()
    logger.info("Sample data initialized")

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
