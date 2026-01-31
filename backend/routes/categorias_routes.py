from flask import Blueprint, jsonify
from models.categoria import CategoriaMaterial
from auth_jwt import verify_jwt_required

categoria_bp = Blueprint('categoria', __name__)

@categoria_bp.route('/api/categoria', methods=['GET'])
@verify_jwt_required()
def get_categorias():
    try:
        categorias = CategoriaMaterial.get_all()
        return jsonify({
            'categorias': [{
                'COD_CAT_MATERIAL': c.COD_CAT_MATERIAL,
                'DES_CAT_MATERIAL': c.DES_CAT_MATERIAL,
                'TIPO_CAT_MATERIAL': c.TIPO_CAT_MATERIAL
            } for c in categorias]
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@categoria_bp.route('/api/categoria-prov', methods=['GET'])
@verify_jwt_required()
def get_categorias_prov():
    try:
        categorias_prov = CategoriaMaterial.get_by_cod_prov()
        return jsonify({
            'categorias_prov': [{
                'COD_CAT_MATERIAL': c.COD_CAT_MATERIAL,
                'COD_PROV': c.COD_PROV
            } for c in categorias_prov]
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500