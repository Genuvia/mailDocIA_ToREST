from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

from app.auth import login, logout, is_authenticated
from app.utils.template_utils import flash, render

router = APIRouter()


@router.get("/login")
def login_page(request: Request):
    if is_authenticated(request):
        return RedirectResponse(url="/", status_code=302)
    return render(request, "login.html")


@router.post("/login")
def login_submit(request: Request, password: str = Form(...)):
    if login(request, password):
        return RedirectResponse(url="/", status_code=302)
    flash(request, "Contraseña incorrecta.", "danger")
    return render(request, "login.html", status_code=401)


@router.get("/logout")
def logout_route(request: Request):
    logout(request)
    flash(request, "Sesión cerrada.", "info")
    return RedirectResponse(url="/login", status_code=302)
