# routes/usuarios_routes.py
from flask import Blueprint, jsonify, request
from auth_jwt import verify_jwt_required
from models.usuario import Usuario

usuarios_bp = Blueprint('usuarios', __name__)

@usuarios_bp.route('/api/usuarios', methods=['GET'])
@verify_jwt_required(roles_any=['admin'])
def listar_usuarios():
    usuarios = Usuario.get_all_with_roles()
    data = [
        {
            "cod_usuario": u.cod_usuario,
            "nombre_usuario": u.nombre_usuario,
            "codigo_sap": u.codigo_sap,
            "correo": u.correo,
            "roles": u.roles or [],
            "cod_area": u.cod_area,
            "des_area": u.des_area,
            "pla_cod": u.pla_cod,
            "pla_des": u.pla_des,
            "ger_cod": u.ger_cod,
            "ger_des": u.ger_des,
        }
        for u in usuarios
    ]
    return jsonify(data)


@usuarios_bp.route('/api/usuarios/<cod_usuario>', methods=['PUT'])
@verify_jwt_required(roles_any=['admin'])
def actualizar_usuario(cod_usuario):
    body = request.get_json(silent=True) or {}
    roles = body.get("roles")
    correo = body.get("correo")

    allowed_roles = {"admin", "analista", "usuario"}

    if roles is not None:
        invalid = [r for r in roles if r not in allowed_roles]
        if invalid:
            return jsonify({
                "error": "Roles inválidos",
                "invalid_roles": invalid,
                "allowed_roles": list(allowed_roles)
            }), 400

    # Actualizar correo si viene en payload
    if correo is not None:
        Usuario.update_correo(cod_usuario, correo)

    # Actualizar roles si vienen en payload
    if roles is not None:
        Usuario.set_roles(cod_usuario, roles)

    return jsonify({
        "message": "Usuario actualizado correctamente",
        "cod_usuario": cod_usuario,
        "correo": correo,
        "roles": roles
    })
