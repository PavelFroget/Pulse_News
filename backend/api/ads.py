import json
import logging
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import RedirectResponse

from backend.app.config import settings
from backend.config.ads import BILLBOARD_ID_PATTERN

router = APIRouter(prefix="/ads", tags=["Реклама"])
logger = logging.getLogger("pulsenews.ads")
ClickParam = Annotated[str, Query(min_length=1, max_length=64, pattern=BILLBOARD_ID_PATTERN)]
OptionalClickParam = Annotated[str | None, Query(min_length=1, max_length=64, pattern=BILLBOARD_ID_PATTERN)]


@router.get("/click", response_class=RedirectResponse, status_code=302)
def follow_ad(
    request: Request,
    billboard_id: ClickParam,
    placement: OptionalClickParam = None,
    campaign: OptionalClickParam = None,
):
    """Регистрирует клик и перенаправляет на настроенную для вывески заглушку."""
    keys = set(request.query_params)
    if keys - {"billboard_id", "placement", "campaign"} or any(
        len(request.query_params.getlist(key)) != 1 for key in keys
    ):
        raise HTTPException(400, "Неизвестные или повторяющиеся параметры перехода")

    target = settings.AD_REDIRECT_TARGETS.get(billboard_id)
    if target is None:
        raise HTTPException(404, "Рекламная вывеска не найдена")

    url = str(target)
    logger.info("ad_click %s", json.dumps({
        "billboard_id": billboard_id,
        "target_url": url,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }))
    return RedirectResponse(url, status_code=302, headers={
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
    })
