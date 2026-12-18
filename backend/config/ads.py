from typing import Annotated

from pydantic import AfterValidator, HttpUrl, StringConstraints

BILLBOARD_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"
BillboardId = Annotated[str, StringConstraints(pattern=BILLBOARD_ID_PATTERN)]


def _reject_credentials(url: HttpUrl) -> HttpUrl:
    if url.username is not None or url.password is not None:
        raise ValueError("Рекламный URL не должен содержать учётные данные")
    return url


AdTarget = Annotated[HttpUrl, AfterValidator(_reject_credentials)]
