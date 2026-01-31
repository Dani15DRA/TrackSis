# app.py
from flask import Flask, jsonify
from flask_cors import CORS
import logging, os

from logging_config import setup_security_logging
from routes.auth_routes import auth_bp
from routes.proveedores_routes import proveedores_bp
from routes.proveedores_sap_routes import proveedores_sap_bp
from routes.carga_routes import carga_bp
from routes.categorias_routes import categoria_bp
from routes.correo_routes import correo_bp
from routes.cestas_routes import cestas_bp
from routes.dashboard_routes import dashboard_bp
from routes.usuarios_routes import usuarios_bp
from routes.indicadores_routes import indicadores_bp

from ml.model_loader_mejorado import models_mejorados_ready, ART_DIR 

app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": ["http://localhost:4200"]}}, supports_credentials=True)

logging.basicConfig(level=logging.INFO)
security_logger = setup_security_logging()

app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
app.config['JSON_SORT_KEYS'] = False

app.register_blueprint(auth_bp)
app.register_blueprint(proveedores_bp)
app.register_blueprint(proveedores_sap_bp)
app.register_blueprint(carga_bp)
app.register_blueprint(categoria_bp)
app.register_blueprint(correo_bp)
app.register_blueprint(cestas_bp)
app.register_blueprint(dashboard_bp)  
app.register_blueprint(usuarios_bp) 
app.register_blueprint(indicadores_bp)

@app.after_request
def after_request(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Cross-Origin-Opener-Policy'] = 'same-origin-allow-popups'
    return response

@app.route('/api/health', methods=['GET'])
def health():
    return jsonify({'status': 'OK'})

@app.route('/api/health/ml', methods=['GET'])
def health_ml():
    return jsonify({'models_ready': models_mejorados_ready(), 'artifacts_dir': ART_DIR})

if __name__ == '__main__':
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    app.run(debug=True, host='0.0.0.0', port=5000)