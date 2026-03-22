"""
Helpers para templates Jinja2: flash messages, render helper.
"""
from typing import Any

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.config import BASE_DIR

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def flash(request: Request, message: str, category: str = "info") -> None:
    """
    Agrega un mensaje flash a la sesión.
    category: success | danger | warning | info
    """
    if "flashes" not in request.session:
        request.session["flashes"] = []
    request.session["flashes"].append({"category": category, "message": message})


def render(
    request: Request,
    template_name: str,
    context: dict[str, Any] | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    """
    Renderiza un template inyectando automáticamente los flash messages
    y la información de sesión.
    """
    flashes = request.session.pop("flashes", [])
    ctx: dict[str, Any] = {
        "request": request,
        "flashes": flashes,
        "app_name": "PDF Mail Processor",
    }
    if context:
        ctx.update(context)
    return templates.TemplateResponse(template_name, ctx, status_code=status_code)
