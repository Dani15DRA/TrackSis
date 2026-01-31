from flask import Blueprint, request, jsonify
import os
from werkzeug.utils import secure_filename
from utils.excel_processor import procesar_excel_proveedores
from auth_jwt import verify_jwt_required

carga_bp = Blueprint('carga', __name__)

# Configuración para uploads
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'xlsx', 'xls'}

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@carga_bp.route('/api/carga/proveedores-sap', methods=['POST'])
@verify_jwt_required()
def cargar_proveedores_sap():
    try:
        # Verificar si se envió un archivo
        if 'file' not in request.files:
            return jsonify({'error': 'No se envió ningún archivo'}), 400
        
        file = request.files['file']
        
        if file.filename == '':
            return jsonify({'error': 'Nombre de archivo vacío'}), 400
        
        if file and allowed_file(file.filename):
            # Crear directorio de uploads si no existe
            if not os.path.exists(UPLOAD_FOLDER):
                os.makedirs(UPLOAD_FOLDER)
            
            # Guardar archivo
            filename = secure_filename(file.filename)
            file_path = os.path.join(UPLOAD_FOLDER, filename)
            file.save(file_path)
            
            try:
                # Procesar el archivo
                resultado = procesar_excel_proveedores(file_path)
                
                # Limpiar archivo temporal
                try:
                    os.remove(file_path)
                except:
                    pass
                
                return jsonify({
                    'message': 'Carga completada exitosamente',
                    'resultado': resultado
                })
                
            except Exception as e:
                # Limpiar archivo en caso de error
                try:
                    os.remove(file_path)
                except:
                    pass
                
                return jsonify({'error': f'Error procesando archivo: {str(e)}'}), 500
        
        return jsonify({'error': 'Tipo de archivo no permitido'}), 400
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500