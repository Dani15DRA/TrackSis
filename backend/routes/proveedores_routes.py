from flask import Blueprint, request, jsonify
from auth_jwt import verify_jwt_required
from models.proveedor import Proveedor, ContactoProveedor, ContactoCargo

proveedores_bp = Blueprint('proveedores', __name__, url_prefix='/api')

# ===== Proveedores =====
@proveedores_bp.get('/proveedores')
@verify_jwt_required(roles_any=['admin','analista'])
def get_proveedores():
    data = []
    for p in Proveedor.get_all():
        data.append({
            'prov_cod': p.prov_cod,
            'prov_ruc': p.prov_ruc,
            'prov_nombre': p.prov_nombre,
            'prov_des': p.prov_des,
            'prov_web': p.prov_web,
            'prov_celular': p.prov_celular,
            'prov_correo': p.prov_correo,
            'prov_direccion': p.prov_direccion,
            'prov_estado': p.prov_estado,
            'fecha_creacion': p.fecha_creacion.isoformat() if p.fecha_creacion else None,
            'fecha_actualizacion': p.fecha_actualizacion.isoformat() if p.fecha_actualizacion else None
        })
    return jsonify({'proveedores': data})

@proveedores_bp.get('/proveedores/<prov_cod>')
@verify_jwt_required(roles_any=['admin','analista'])
def get_proveedor(prov_cod):
    p = Proveedor.get_by_cod(prov_cod)
    if not p:
        return jsonify({'error': 'Proveedor no encontrado'}), 404
    return jsonify({
        'prov_cod': p.prov_cod,
        'prov_ruc': p.prov_ruc,
        'prov_nombre': p.prov_nombre,
        'prov_des': p.prov_des,
        'prov_web': p.prov_web,
        'prov_celular': p.prov_celular,
        'prov_correo': p.prov_correo,
        'prov_direccion': p.prov_direccion,
        'prov_estado': p.prov_estado,
        'fecha_creacion': p.fecha_creacion.isoformat() if p.fecha_creacion else None,
        'fecha_actualizacion': p.fecha_actualizacion.isoformat() if p.fecha_actualizacion else None
    })

@proveedores_bp.post('/proveedores')
@verify_jwt_required(roles_any=['admin','analista'])
def create_or_update_proveedor():
    data = request.get_json() or {}
    prov = Proveedor(
        prov_cod=data.get('prov_cod'),
        prov_ruc=data.get('prov_ruc'),
        prov_nombre=data.get('prov_nombre'),
        prov_des=data.get('prov_des'),
        prov_web=data.get('prov_web'),
        prov_celular=data.get('prov_celular'),
        prov_correo=data.get('prov_correo'),
        prov_direccion=data.get('prov_direccion'),
        prov_estado=data.get('prov_estado', 1),
    )
    prov.save()
    return jsonify({'message': 'Proveedor guardado', 'prov_cod': prov.prov_cod}), 201

@proveedores_bp.put('/proveedores/<prov_cod>')
@verify_jwt_required(roles_any=['admin','analista'])
def update_proveedor(prov_cod):
    data = request.get_json() or {}
    prov = Proveedor.get_by_cod(prov_cod)
    if not prov:
        return jsonify({'error': 'Proveedor no encontrado'}), 404
    for k in ['prov_ruc','prov_nombre','prov_des','prov_web','prov_celular','prov_correo','prov_direccion','prov_estado']:
        if k in data: setattr(prov, k, data[k])
    prov.save()
    return jsonify({'message': 'Proveedor actualizado'})

@proveedores_bp.delete('/proveedores/<prov_cod>')
@verify_jwt_required(roles_any=['admin'])
def delete_proveedor(prov_cod):
    prov = Proveedor.get_by_cod(prov_cod)
    if not prov:
        return jsonify({'error': 'Proveedor no encontrado'}), 404
    prov.delete()
    return jsonify({'message': 'Proveedor eliminado'})

# ===== Contactos =====
@proveedores_bp.get('/proveedores/<prov_cod>/contactos')
@verify_jwt_required(roles_any=['admin','analista'])
def get_contactos_proveedor(prov_cod):
    cs = ContactoProveedor.get_by_proveedor(prov_cod)
    return jsonify({'contactos': [{
        'cont_id': c.cont_id,
        'cont_num_doc': c.cont_num_doc,
        'cont_nombre': c.cont_nombre,
        'cont_correo': c.cont_correo,
        'cont_celular': c.cont_celular,
        'cargo_id': c.cargo_id,
        'cargo_nombre': c.cargo_nombre,
        'cont_estado': c.cont_estado,
        'prov_cod': c.prov_cod
    } for c in cs]})

@proveedores_bp.post('/proveedores/<prov_cod>/contactos')
@verify_jwt_required(roles_any=['admin','analista'])
def create_contacto(prov_cod):
    data = request.get_json() or {}
    c = ContactoProveedor(
        cont_num_doc=data.get('cont_num_doc'),
        cont_nombre=data.get('cont_nombre'),
        cont_correo=data.get('cont_correo'),
        cont_celular=data.get('cont_celular'),
        cargo_id=data.get('cargo_id'),
        cont_estado=data.get('cont_estado', 1),
        prov_cod=prov_cod
    )
    c.save()
    return jsonify({'message':'Contacto creado','cont_id': c.cont_id}), 201

@proveedores_bp.put('/contactos/<int:cont_id>')
@verify_jwt_required(roles_any=['admin','analista'])
def update_contacto(cont_id):
    data = request.get_json() or {}
    c = ContactoProveedor.get_by_id(cont_id)
    if not c:
        return jsonify({'error':'Contacto no encontrado'}), 404
    for k in ['cont_num_doc','cont_nombre','cont_correo','cont_celular','cargo_id','cont_estado']:
        if k in data: setattr(c, k, data[k])
    c.save()
    return jsonify({'message':'Contacto actualizado'})

@proveedores_bp.delete('/contactos/<int:cont_id>')
@verify_jwt_required(roles_any=['admin'])
def delete_contacto(cont_id):
    c = ContactoProveedor.get_by_id(cont_id)
    if not c:
        return jsonify({'error':'Contacto no encontrado'}), 404
    c.delete()
    return jsonify({'message':'Contacto eliminado'})

@proveedores_bp.get('/contactos/cargos')
@verify_jwt_required(roles_any=['admin','analista'])
def get_contactos_cargos():
    cargos = ContactoCargo.get_all()
    return jsonify({'cargos': [{'cargo_id': c.cargo_id, 'cargo_nombre': c.cargo_nombre} for c in cargos]})
