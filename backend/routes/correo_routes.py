from flask import Blueprint, request, jsonify
from models.correo_outlook import CorreoServiceOutlook  
import os
from database.connection import get_db_connection
from datetime import datetime
import pandas as pd
from auth_jwt import verify_jwt_required

correo_bp = Blueprint('correo', __name__)
@correo_bp.route('/api/correo/proveedores-pendientes', methods=['GET'])
@verify_jwt_required(roles_any=['admin','analista'])
def get_proveedores_pendientes():
    try:
        proveedores = CorreoServiceOutlook.get_proveedores_pendientes()
        return jsonify({
            'proveedores': proveedores,
            'total': len(proveedores)
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@correo_bp.route('/api/correo/generar-excel/<cod_prov>', methods=['GET'])
@verify_jwt_required(roles_any=['admin','analista'])
def generar_excel(cod_prov):
    try:
        proveedor_info = CorreoServiceOutlook.get_info_proveedor(cod_prov)
        if not proveedor_info:
            return jsonify({'error': 'Proveedor no encontrado'}), 404
            
        file_path = CorreoServiceOutlook.generar_excel_outlook(cod_prov, proveedor_info['DES_PROV'])
        
        return jsonify({
            'message': 'Excel generado exitosamente',
            'archivo': os.path.basename(file_path),
            'ruta': file_path,
            'proveedor': proveedor_info['DES_PROV']
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@correo_bp.route('/api/correo/enviar', methods=['POST'])
@verify_jwt_required(roles_any=['admin','analista'])
def enviar_correo():
    """Enviar correo a proveedor individual usando Outlook"""
    try:
        data = request.get_json()
        
        resultado = CorreoServiceOutlook.enviar_correo_outlook(  # Usar Outlook
            cod_prov=data['cod_prov'],
            asunto=data.get('asunto'),
            mensaje=data.get('mensaje'),
            adjuntos=data.get('adjuntos', []),
            es_prueba=data.get('es_prueba', False),
            incluir_analistas=data.get('incluir_analistas', True)
        )
        
        return jsonify({
            'message': 'Correo enviado exitosamente con Outlook',
            'resultado': resultado
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@correo_bp.route('/api/correo/envio-masivo', methods=['POST'])
@verify_jwt_required(roles_any=['admin','analista'])
def envio_masivo():
    """Envío masivo de correos a proveedores usando Outlook"""
    try:
        data = request.get_json()
        proveedores_seleccionados = data.get('proveedores_seleccionados', [])
        enviar_a_todos = data.get('enviar_a_todos', False)
        config = data.get('config', {})
        
        # Determinar a qué proveedores enviar
        if enviar_a_todos:
            proveedores_data = CorreoServiceOutlook.get_proveedores_pendientes()
            proveedores = [p['cod_prov'] for p in proveedores_data]
        else:
            proveedores = proveedores_seleccionados
        
        if not proveedores:
            return jsonify({'error': 'No hay proveedores seleccionados'}), 400
        
        # Ejecutar RPA para cada proveedor
        resultados = []
        proveedores_sin_correo = []
        
        for cod_prov in proveedores:
            try:
                proveedor_info = CorreoServiceOutlook.get_info_proveedor(cod_prov)
                if not proveedor_info or not proveedor_info.get('EMAIL'):
                    proveedores_sin_correo.append(cod_prov)
                    continue

                adjuntos = []
                if config.get('incluir_excel', True):
                    file_path = CorreoServiceOutlook.generar_excel_outlook(cod_prov, proveedor_info['DES_PROV'])
                    adjuntos.append(file_path)

                # asunto (con variables) ===
                asunto_base = config.get('asunto', 'Seguimiento de Pedidos de Compra – Uso obligatorio de Ariba Network')
                asunto_personalizado = (asunto_base
                    .replace('{nombre_proveedor}', proveedor_info['DES_PROV'])
                )

                # === mensaje (usar lo que viene del front si así lo piden) ===
                usar_html_personalizado = bool(config.get('usar_html_personalizado', False))
                usar_html_personalizado = bool(config.get('usar_html_personalizado', False))
                if usar_html_personalizado:
                    raw_mensaje = config.get('mensaje', '') or ''
                    vars_extra = CorreoServiceOutlook.vars_para_template(cod_prov)
                    vars_extra['nombre_proveedor'] = proveedor_info['DES_PROV']
                    mensaje_personalizado = CorreoServiceOutlook.render_with_vars(raw_mensaje, vars_extra)
                else:
                    df = CorreoServiceOutlook.dataframe_pendientes(cod_prov)
                    mensaje_personalizado = CorreoServiceOutlook.generar_html_personalizado(
                        proveedor_info['DES_PROV'], df
                    )
                # Enviar
                resultado = CorreoServiceOutlook.enviar_correo_outlook(
                    cod_prov=cod_prov,
                    asunto=asunto_personalizado,
                    mensaje=mensaje_personalizado,
                    adjuntos=adjuntos,
                    es_prueba=config.get('modo_prueba', False),
                    incluir_analistas=config.get('incluir_analistas', True)
                )
                resultados.append(resultado)
                
            except Exception as e:
                resultados.append({
                    'enviado': False,
                    'error': str(e),
                    'proveedor': cod_prov
                })
        
        return jsonify({
            'message': 'RPA de envío masivo completado (Outlook)',
            'proveedores_procesados': len(proveedores),
            'proveedores_sin_correo': proveedores_sin_correo,
            'resultados': resultados
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@correo_bp.route('/api/correo/plantilla-personalizada', methods=['POST'])
@verify_jwt_required(roles_any=['admin','analista'])
def guardar_plantilla_personalizada():
    """Guardar plantilla personalizada del usuario en base de datos"""
    conn = None
    cursor = None
    try:
        data = request.get_json(force=True) or {}

        # Identifica usuario desde el token MS Graph (set por verify_token)
        usuario = (
            (getattr(request, "user", {}) or {}).get("mail")
            or (getattr(request, "user", {}) or {}).get("userPrincipalName")
            or "admin"
        )

        conn = get_db_connection()
        cursor = conn.cursor()

        # Crea tabla si no existe
        cursor.execute('''
            IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='PLANTILLAS_CORREO' AND xtype='U')
            CREATE TABLE PLANTILLAS_CORREO (
                ID INT IDENTITY(1,1) PRIMARY KEY,
                NOMBRE NVARCHAR(255),
                ASUNTO NVARCHAR(500),
                MENSAJE NVARCHAR(MAX),
                FECHA_CREACION DATETIME DEFAULT GETDATE(),
                USUARIO NVARCHAR(100)
            )
        ''')

        # Inserta y recupera ID
        cursor.execute('''
            INSERT INTO PLANTILLAS_CORREO (NOMBRE, ASUNTO, MENSAJE, USUARIO)
            OUTPUT INSERTED.ID
            VALUES (?, ?, ?, ?)
        ''', (
            str(data.get('nombre') or 'Plantilla Personalizada'),
            str(data.get('asunto') or ''),
            str(data.get('mensaje') or ''),
            str(usuario)
        ))
        new_id = cursor.fetchone()[0]
        conn.commit()

        return jsonify({
            'message': 'Plantilla personalizada guardada exitosamente',
            'id': new_id
        }), 201

    except Exception as e:
        # Log para ver el error exacto en consola
        try:
            current_app.logger.exception("Error guardando plantilla personalizada")
        except Exception:
            pass
        return jsonify({'error': str(e)}), 500

    finally:
        try:
            if cursor: cursor.close()
            if conn: conn.close()
        except Exception:
            pass
        
@correo_bp.route('/api/correo/plantilla', methods=['GET'])
@verify_jwt_required(roles_any=['admin','analista'])
def get_plantilla_personalizada():
    """Devuelve la última plantilla del usuario (o una por id/nombre)"""
    conn = None
    cursor = None
    try:
        plantilla_id = request.args.get('id', type=int)
        nombre = request.args.get('nombre')  # opcional

        usuario = (
            (getattr(request, "user", {}) or {}).get("mail")
            or (getattr(request, "user", {}) or {}).get("userPrincipalName")
            or "admin"
        )

        conn = get_db_connection()
        cursor = conn.cursor()

        if plantilla_id:
            cursor.execute('''
                SELECT TOP 1 ID, NOMBRE, ASUNTO, MENSAJE, FECHA_CREACION, USUARIO
                FROM PLANTILLAS_CORREO
                WHERE ID = ? AND USUARIO = ?
            ''', (plantilla_id, usuario))
        elif nombre:
            cursor.execute('''
                SELECT TOP 1 ID, NOMBRE, ASUNTO, MENSAJE, FECHA_CREACION, USUARIO
                FROM PLANTILLAS_CORREO
                WHERE USUARIO = ? AND NOMBRE = ?
                ORDER BY FECHA_CREACION DESC
            ''', (usuario, nombre))
        else:
            cursor.execute('''
                SELECT TOP 1 ID, NOMBRE, ASUNTO, MENSAJE, FECHA_CREACION, USUARIO
                FROM PLANTILLAS_CORREO
                WHERE USUARIO = ?
                ORDER BY FECHA_CREACION DESC
            ''', (usuario,))

        row = cursor.fetchone()

        if not row:
            return jsonify({'plantilla': None})

        return jsonify({
            'plantilla': {
                'id': row[0],
                'nombre': row[1],
                'asunto': row[2],
                'mensaje': row[3],
                'fecha_creacion': row[4].strftime('%Y-%m-%d %H:%M:%S') if row[4] else None,
                'usuario': row[5]
            }
        })
    except Exception as e:
        try: current_app.logger.exception("Error obteniendo plantilla")
        except: pass
        return jsonify({'error': str(e)}), 500
    finally:
        try:
            if cursor: cursor.close()
            if conn: conn.close()
        except: pass