from flask import Blueprint, jsonify
from auth_jwt import verify_jwt_required
from models.proveedor_sap import ProveedorSAP

proveedores_sap_bp = Blueprint('proveedores_sap', __name__, url_prefix='/api/proveedores-sap')

@proveedores_sap_bp.get('')
@verify_jwt_required(roles_any=['admin','analista'])
def get_proveedores_sap():
    proveedores = ProveedorSAP.get_all()
    return jsonify({
        'proveedores': [{
            'cod_prov': p.cod_prov,
            'des_prov': p.des_prov,
            'pais': p.pais,
            'incoterm': p.incoterm,
            'email': p.email,
            'direccion': p.direccion,
            'condicion_pago': p.condicion_pago,
            'fecha_creacion': p.fecha_creacion.strftime('%Y-%m-%d %H:%M:%S') if p.fecha_creacion else None,
            'usuario_creacion': p.usuario_creacion,
            'esquema': p.esquema,
            'ciudad': p.ciudad,
            'moneda': p.moneda,
            'telefono1': p.telefono1,
            'peticion_borrado': p.peticion_borrado,
            'bloq_contable': p.bloq_contable,
            'bloq_org_compra': p.bloq_org_compra,
            'bloq_borrado': p.bloq_borrado,
            'bloq_pago': p.bloq_pago,
            'bloqueado': p.bloqueado,
            'monto_total_usd': float(p.monto_total_usd) if p.monto_total_usd else None,
            'cant_oc': p.cant_oc,
            'cant_oc_pendiente': p.cant_oc_pendiente,
            'prov_origen': p.prov_origen
        } for p in proveedores]
    })

@proveedores_sap_bp.get('/<cod_prov>')
@verify_jwt_required(roles_any=['admin','analista'])
def get_proveedor_sap(cod_prov):
    p = ProveedorSAP.get_by_cod_prov(cod_prov)
    if not p:
        return jsonify({'error': 'Proveedor no encontrado'}), 404
    return jsonify({
        'cod_prov': p.cod_prov,
        'des_prov': p.des_prov,
        'pais': p.pais,
        'incoterm': p.incoterm,
        'email': p.email,
        'direccion': p.direccion,
        'condicion_pago': p.condicion_pago,
        'fecha_creacion': p.fecha_creacion.strftime('%Y-%m-%d %H:%M:%S') if p.fecha_creacion else None,
        'usuario_creacion': p.usuario_creacion,
        'esquema': p.esquema,
        'ciudad': p.ciudad,
        'moneda': p.moneda,
        'telefono1': p.telefono1,
        'peticion_borrado': p.peticion_borrado,
        'bloq_contable': p.bloq_contable,
        'bloq_org_compra': p.bloq_org_compra,
        'bloq_borrado': p.bloq_borrado,
        'bloq_pago': p.bloq_pago,
        'bloqueado': p.bloqueado,
        'monto_total_usd': float(p.monto_total_usd) if p.monto_total_usd else None,
        'cant_oc': p.cant_oc,
        'cant_oc_pendiente': p.cant_oc_pendiente,
        'prov_origen': p.prov_origen
    })
