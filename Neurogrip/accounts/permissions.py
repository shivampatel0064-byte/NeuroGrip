from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import UserPassesTestMixin
from django.core.exceptions import PermissionDenied


def role_required(*roles):
    """Function-view decorator: login required AND user.role must be in roles."""

    def decorator(view):
        @login_required
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.user.role not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapped

    return decorator


class RoleRequiredMixin(UserPassesTestMixin):
    """Class-based-view equivalent. Set allowed_roles = [...]."""

    allowed_roles = []

    def test_func(self):
        u = self.request.user
        return u.is_authenticated and u.role in self.allowed_roles
