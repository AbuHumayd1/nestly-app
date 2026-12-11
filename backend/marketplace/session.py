from django.contrib.auth import authenticate, login, logout
from accounts.models import RoleAssignment
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
import json

@never_cache
@csrf_protect
@require_http_methods(["GET","POST","DELETE"])
def session(request):
    if request.method=="GET":
        user = request.user
        authenticated = user.is_authenticated
        return JsonResponse({
            "authenticated": authenticated,
            "csrf": get_token(request),
            "username": user.username if authenticated else None,
            "display_name": (user.first_name.strip() or None) if authenticated else None,
            "roles": list(RoleAssignment.objects.filter(user=user, campus__active=True).order_by("role").values_list("role", flat=True).distinct()) if authenticated and user.is_active else [],
        })
    if request.method=="DELETE":
        logout(request)
        return JsonResponse({"authenticated":False,"csrf":get_token(request)})
    try:
        data=json.loads(request.body)
        username=data["username"]
        password=data["password"]
        if not isinstance(username,str) or not isinstance(password,str) or len(username)>150 or len(password)>1024:
            raise ValueError()
    except (ValueError,KeyError,TypeError):
        return JsonResponse({"detail":"Invalid credentials"},status=400)
    user=authenticate(request,username=username,password=password)
    if user is None:
        return JsonResponse({"detail":"Invalid credentials"},status=401)
    login(request,user)
    return JsonResponse({"authenticated":True,"csrf":get_token(request)})
