from .start import router as start_router
from .menu import router as menu_router
from .admin import router as admin_router
from .casino import router as casino_router
from .rewards import router as rewards_router
from .inventory import router as inventory_router
from .police import router as police_router
from .pvp import router as pvp_router
from .map import router as map_router
from .shops import router as shops_router
from .jobs import router as jobs_router
from .market import router as market_router
from .trades import router as trades_router
from .players import router as players_router

__all__ = [
    "start_router",
    "menu_router",
    "admin_router",
    "casino_router",
    "rewards_router",
    "inventory_router",
    "police_router",
    "pvp_router",
    "map_router",
    "shops_router",
    "jobs_router",
    "market_router",
    "trades_router",
    "players_router",
]
