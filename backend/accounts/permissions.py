from accounts.models import RoleAssignment

def has_campus_role(user, campus_id, role):
    if not user.is_authenticated or not user.is_active:
        return False
    return RoleAssignment.objects.filter(
        user_id=user.pk, campus_id=campus_id, campus__active=True, role=role
    ).exists()
