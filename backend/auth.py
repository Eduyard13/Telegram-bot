import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl, urlsplit

def verified_user(data, token, *, now=None):
    if not token or not data or len(data) > 16_384:
        return None
    try:
        pairs = parse_qsl(data, keep_blank_values=True, strict_parsing=True, max_num_fields=32)
        fields = dict(pairs)
        if len(pairs) != len(fields):
            return None
        signature = fields.pop("hash")
        check = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
        secret = hmac.digest(b"WebAppData", token.encode(), hashlib.sha256)
        expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            return None
        age = (time.time() if now is None else now) - int(fields["auth_date"])
        if not -30 <= age <= 86_400:
            return None
        user = json.loads(fields["user"])
        if type(user["id"]) is not int or not 0 < user["id"] < 2**52:
            return None
        photo = user.get("photo_url", "")
        if not isinstance(photo, str) or urlsplit(photo).scheme != "https":
            photo = ""
        return {"id": user["id"], "name": str(user["first_name"])[:128], "photo": photo}
    except (ValueError, KeyError, TypeError):
        return None
