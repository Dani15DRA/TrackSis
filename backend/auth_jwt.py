import json, time, requests, jwt
from functools import wraps
from flask import request, jsonify
from models.usuario import Usuario

TENANT_ID = "b4a40545-7779-4b38-aff7-1f1738f80840"
AUDIENCE  = "api://2ad2d203-e67f-4f77-9609-54863e2fb53e"

# Acepta ambos issuers 
ALLOWED_ISSUERS = {
    f"https://login.microsoftonline.com/{TENANT_ID}/v2.0",
    f"https://sts.windows.net/{TENANT_ID}/"
}

# Cache simple de JWKS
_JWKS = None
_JWKS_EXP = 0

def _get_jwks():
    global _JWKS, _JWKS_EXP
    now = int(time.time())
    if _JWKS and now < _JWKS_EXP:
        return _JWKS
    url = f"https://login.microsoftonline.com/{TENANT_ID}/discovery/v2.0/keys"
    _JWKS = requests.get(url, timeout=10).json()
    _JWKS_EXP = now + 60*60  # 1 hora
    return _JWKS

def verify_jwt_required(roles_any: list[str] | None = None):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            auth = request.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                return jsonify({"error": "Token required"}), 401
            token = auth[7:]

            # Encuentra la llave por kid
            try:
                headers = jwt.get_unverified_header(token)
                kid = headers.get("kid")
                jwks = _get_jwks()
                key = None
                for k in jwks["keys"]:
                    if k["kid"] == kid:
                        key = jwt.algorithms.RSAAlgorithm.from_jwk(json.dumps(k))
                        break
                if not key:
                    return jsonify({"error": "Invalid token key"}), 401
            except Exception as e:
                return jsonify({"error": f"Header parse error: {str(e)}"}), 401

            # Decodifica sin forzar issuer (lo validamos manualmente)
            try:
                claims = jwt.decode(
                    token,
                    key=key,
                    algorithms=["RS256"],
                    audience=AUDIENCE,
                    options={
                        "require": ["exp", "aud", "iss"],
                        "verify_signature": True,
                        "verify_aud": True,
                        "verify_iss": False  # lo verificamos a mano
                    }
                )
            except jwt.PyJWTError as e:
                return jsonify({"error": f"Token invalid: {str(e)}"}), 401

                    # Verificar issuer soportado (esto ya lo tienes)
            iss = claims.get("iss")
            if iss not in ALLOWED_ISSUERS:
                return jsonify({"error": "Token invalid: Invalid issuer", "iss": iss}), 401

            # Construir identidad y roles de aplicación 

            # Correo corporativo que viene en el token de Entra ID
            upn = claims.get("upn") or claims.get("preferred_username") or claims.get("email")

            # Consultar roles de aplicación desde la BD
            app_roles = Usuario.get_roles_by_correo(upn)

            # Guardamos info del usuario para el resto de la request
            request.user = {
                "oid": claims.get("oid"),
                "upn": upn,
                "name": claims.get("name"),
                # Muy importante: aquí van los roles de TU BD
                "roles": app_roles
            }

            # Autorización por roles (usando roles de BD) 
            if roles_any:
                user_roles = set(request.user["roles"] or [])

                if user_roles.isdisjoint(set(roles_any)):
                    return jsonify({
                        "error": "Insufficient permissions",
                        "required": roles_any,
                        "roles": list(user_roles)
                    }), 403

            # Si todo ok, se ejecuta la vista
            return f(*args, **kwargs)

        return wrapper
    return decorator
