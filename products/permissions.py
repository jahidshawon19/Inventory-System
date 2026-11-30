from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


OPERATOR_GROUP = "Inventory Operators"


def is_inventory_admin(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser)


def is_inventory_operator(user):
    return user.is_authenticated and user.groups.filter(name=OPERATOR_GROUP).exists()


def admin_required(view_func):
    @login_required
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if not is_inventory_admin(request.user):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return wrapped


def operator_or_admin_required(view_func):
    @login_required
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if not (is_inventory_admin(request.user) or is_inventory_operator(request.user)):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return wrapped
