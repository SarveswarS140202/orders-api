from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import time

app = FastAPI()

# -----------------------
# CORS
# -----------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -----------------------
# Constants
# -----------------------

TOTAL_ORDERS = 55
RATE_LIMIT = 18
WINDOW = 10  # seconds

# -----------------------
# In-memory stores
# -----------------------

idempotency_store = {}
next_order_id = 1

rate_limit_store = {}


# -----------------------
# Models
# -----------------------

class OrderRequest(BaseModel):
    item: str = "item"
    quantity: int = 1


# -----------------------
# Rate Limiter
# -----------------------

from fastapi.responses import JSONResponse

def check_rate_limit(client_id: str):
    now = time.time()

    timestamps = rate_limit_store.get(client_id, [])
    timestamps = [t for t in timestamps if now - t < WINDOW]

    if len(timestamps) >= RATE_LIMIT:
        retry_after = max(1, int(WINDOW - (now - timestamps[0])))

        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded"},
            headers={"Retry-After": str(retry_after)}
        )

    timestamps.append(now)
    rate_limit_store[client_id] = timestamps
    return None


# -----------------------
# POST /orders
# -----------------------

@app.post("/orders", status_code=201)
def create_order(
    body: OrderRequest,
    response: Response,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    client_id: str = Header("default", alias="X-Client-Id"),
):
    global next_order_id

    limit = check_rate_limit(client_id)
    if limit:
        return limit

    if idempotency_key in idempotency_store:
        return idempotency_store[idempotency_key]

    order = {
        "id": next_order_id,
        "item": body.item,
        "quantity": body.quantity,
    }

    idempotency_store[idempotency_key] = order

    next_order_id += 1

    return order


# -----------------------
# GET /orders
# -----------------------

@app.get("/orders")
def list_orders(
    limit: int = 10,
    cursor: str | None = None,
    response: Response = None,
    client_id: str = Header("default", alias="X-Client-Id"),
):
    limit = check_rate_limit(client_id)
    if limit:
        return limit

    if cursor is None:
        start = 1
    else:
        start = int(cursor)

    end = min(start + limit - 1, TOTAL_ORDERS)

    items = []

    for i in range(start, end + 1):
        items.append({
            "id": i
        })

    next_cursor = None

    if end < TOTAL_ORDERS:
        next_cursor = str(end + 1)

    return {
        "items": items,
        "next_cursor": next_cursor
    }


# -----------------------
# Root
# -----------------------

@app.get("/")
def home():
    return {
        "status": "running"
    }