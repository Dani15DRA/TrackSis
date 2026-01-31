from flask import Blueprint, request, jsonify
from auth_jwt import verify_jwt_required

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/api/auth/me', methods=['GET'])
@verify_jwt_required()
def get_current_user():
    """
    Devuelve la identidad del usuario autenticado y sus roles de aplicación
    (admin, analista, usuario).
    """
    user_info = getattr(request, 'user', {}) or {}

    return jsonify({
        "email": user_info.get("upn"),
        "name": user_info.get("name"),
        "roles": user_info.get("roles", [])
    })
