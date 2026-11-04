from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import db, i18n

router = APIRouter(tags=["farms"])


class FarmIn(BaseModel):
    name: str
    owner: str = ""
    language: str = "en"
    lat: float | None = None
    lon: float | None = None
    circle_id: int | None = None
    telegram_chat_id: str | None = None


def get_farm(c, farm_id: int) -> dict:
    r = db.rows(c, "SELECT * FROM farms WHERE id=?", (farm_id,))
    if not r:
        raise HTTPException(404, "farm not found")
    return r[0]


@router.get("/farms")
def list_farms():
    with db.conn() as c:
        return db.rows(c, "SELECT f.*, ci.name AS circle_name FROM farms f LEFT JOIN circles ci ON ci.id=f.circle_id ORDER BY f.id")


@router.post("/farms", status_code=201)
def create_farm(f: FarmIn):
    if f.language not in i18n.LANGUAGES:
        raise HTTPException(422, f"language must be one of {list(i18n.LANGUAGES)}")
    with db.conn() as c:
        cur = c.execute("INSERT INTO farms(name,owner,language,lat,lon,circle_id,telegram_chat_id) VALUES (?,?,?,?,?,?,?)",
                        (f.name, f.owner, f.language, f.lat, f.lon, f.circle_id, f.telegram_chat_id))
        return get_farm(c, cur.lastrowid)


@router.get("/circles")
def list_circles():
    with db.conn() as c:
        return db.rows(c, "SELECT ci.*, (SELECT COUNT(*) FROM farms f WHERE f.circle_id=ci.id) AS members FROM circles ci")
