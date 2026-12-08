"""Account settings: real logout, change email, change password and delete account.

Every change needs the current password, so a stolen browser token alone cannot take over
or erase an account."""
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view
from rest_framework.response import Response

User = get_user_model()


def _bad(message, status=400):
    return Response({"detail": message}, status=status)


def _password_ok(request):
    return request.user.check_password(request.data.get("current_password") or "")


@api_view(["POST"])
def logout(request):
    """Revoke the token on the server; clearing it in the browser alone would leave copies working."""
    Token.objects.filter(user=request.user).delete()
    return Response(status=204)


@api_view(["POST"])
def change_email(request):
    email = (request.data.get("email") or "").strip().lower()
    try:
        validate_email(email)
    except ValidationError:
        return _bad("Enter a valid email address.")
    if not _password_ok(request):
        return _bad("Your current password is not correct.")
    if User.objects.filter(username=email).exclude(pk=request.user.pk).exists():
        return _bad("An account with that email already exists.")
    request.user.username = request.user.email = email  # the email is the login name
    request.user.save(update_fields=["username", "email"])
    return Response({"email": email})


@api_view(["POST"])
def change_password(request):
    new = request.data.get("new_password") or ""
    if not _password_ok(request):
        return _bad("Your current password is not correct.")
    try:
        validate_password(new, request.user)
    except ValidationError as exc:
        return _bad(" ".join(exc.messages))
    request.user.set_password(new)
    request.user.save(update_fields=["password"])
    # Sign out every other device: replace the token and hand this browser the new one.
    Token.objects.filter(user=request.user).delete()
    return Response({"token": Token.objects.create(user=request.user).key})


@api_view(["POST"])
def delete_account(request):
    if not _password_ok(request):
        return _bad("Your current password is not correct.")
    user = request.user
    business = getattr(user, "business", None)
    files = []
    if business:
        files += [s.file for s in business.sources.exclude(file="")]
        files += [c.image for campaign in business.campaigns.all() for c in campaign.content.exclude(image="")]
    with transaction.atomic():
        user.delete()  # cascades to the business, documents, posts, results and Instagram token
        # Private uploads are not database rows; remove them once the delete is committed.
        transaction.on_commit(lambda: [f.storage.delete(f.name) for f in files])
    return Response(status=204)
