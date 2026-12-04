
from functools import wraps

from flask import (
    session,
    g,
    redirect,
    url_for,
    flash,
    request,
    abort,
)

from app.models import User
from app.extensions import db


def load_logged_in_user():
    user_id = session.get("user_id")

    if user_id is None:
        g.user = None
    else:
        g.user = db.session.get(User, user_id)

        if g.user is None:
            session.clear()


def inject_user():
    return {"current_user": getattr(g, "user", None)}


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if getattr(g, "user", None) is None:
            flash("Please log in to access that page.", "warning")
            return redirect(
                url_for("auth.login", next=request.path)
            )

        return view(*args, **kwargs)

    return wrapped_view


def admin_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if getattr(g, "user", None) is None:
            flash("Please log in to access that page.", "warning")
            return redirect(
                url_for("auth.login", next=request.path)
            )

        if g.user.role != "admin":
            abort(403)

        return view(*args, **kwargs)

    return wrapped_view

