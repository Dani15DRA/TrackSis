# routes/cestas_routes.py
from flask import Blueprint, request, jsonify
from database.connection import get_db_connection
from auth_jwt import verify_jwt_required

import pandas as pd
from datetime import timedelta
from database.sa_engine import get_sqlalchemy_engine

# Importaciones corregidas del sistema de ML mejorado
from ml.model_loader_mejorado import get_models_mejorados, models_mejorados_ready
from ml.predict_mejorado import predecir_eta_unificado

engine = get_sqlalchemy_engine()
cestas_bp = Blueprint('cestas', __name__)

# Cache local de modelos (lazy)
ETA_P10 = ETA_P50 = ETA_P90 = None
def ensure_models():
    global ETA_P10, ETA_P50, ETA_P90
    if ETA_P50 is None:
        try:
            ETA_P10, ETA_P50, ETA_P90, _ = get_models_mejorados()
            print(" Modelos de ML cargados en cache")
        except Exception as e:
            print(f" Error cargando modelos: {e}")
            raise

ALLOWED_SORT_BY = {
    'fecha_creacion': 'V.FECHA_CESTA_CREACION',
    'fecha_aprobacion': 'V.FECHA_CESTA_APROBACION',
    'cesta': 'V.CESTA'
}
ALLOWED_SORT_DIR = {'asc': 'ASC', 'desc': 'DESC'}

def clamp(n, a, b):
    return max(a, min(n, b))

def date_iso_or_none(d):
    if not d:
        return None
    s = d.strftime('%Y-%m-%d') if hasattr(d, 'strftime') else str(d)
    if s.startswith('1900-01-01') or s in ('0001-01-01', '1900-01-00'):
        return None
    return s

@cestas_bp.route('/api/cestas/estados', methods=['GET'])
@verify_jwt_required()
def listar_estados():
    try:
        conn = get_db_connection(); cur = conn.cursor()
        cur.execute("""
            SELECT V.ESTADO, COUNT(*) AS total
            FROM dbo.VW_CABECERA_CESTA_CON_ESTADO V
            GROUP BY V.ESTADO
            ORDER BY total DESC, V.ESTADO ASC
        """)
        rows = cur.fetchall()
        return jsonify({"estados": [{"estado": r[0], "total": int(r[1])} for r in rows if r[0]]})
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        try: cur.close(); conn.close()
        except: pass

@cestas_bp.route('/api/cestas', methods=['GET'])
@verify_jwt_required()
def listar_cestas():
    try:
        page = int(request.args.get('page', 1))
        per_page = clamp(int(request.args.get('per_page', 30)), 1, 100)
        offset = (page - 1) * per_page

        search = (request.args.get('search') or '').strip()
        estado = (request.args.get('estado') or '').strip()
        codigo_estado = (request.args.get('codigo_estado') or '').strip()

        # NUEVO: filtros de fecha opcionales (YYYY-MM-DD)
        fecha_desde = (request.args.get('fecha_desde') or '').strip()
        fecha_hasta = (request.args.get('fecha_hasta') or '').strip()

        sort_by = request.args.get('sort_by', 'fecha_creacion')
        sort_dir = request.args.get('sort_dir', 'desc').lower()
        sort_col = ALLOWED_SORT_BY.get(sort_by, 'V.FECHA_CESTA_CREACION')
        sort_dir = ALLOWED_SORT_DIR.get(sort_dir, 'DESC')

        with_count = (request.args.get('with_count', 'false').lower() == 'true')

        conn = get_db_connection(); cur = conn.cursor()
        base_sql = """
            FROM dbo.VW_CABECERA_CESTA_CON_ESTADO V
            WHERE 1=1
            {search_condition}
            {estado_condition}
            {codigo_condition}
            {fecha_condition}
        """
        params = []
        search_condition = ""
        estado_condition = ""
        codigo_condition = ""
        fecha_condition = ""  # NUEVO

        if search:
            like = f"%{search}%"
            search_condition = " AND (V.CESTA LIKE ? OR V.NOMBRE_CESTA LIKE ? OR V.SOLPED LIKE ? OR V.ESTADO LIKE ?)"
            params.extend([like, like, like, like])

        if estado:
            estado_condition = " AND V.ESTADO = ?"
            params.append(estado)

        if codigo_estado:
            try:
                codigo_condition = " AND V.CODIGO_ESTADO = ?"
                params.append(int(codigo_estado))
            except:
                pass

        # NUEVO: condición de fecha sobre FECHA_CESTA_CREACION
        # Si se envía fecha_desde y/o fecha_hasta se aplican; si no, no se filtra por fecha en el backend.
        if fecha_desde:
            fecha_condition += " AND V.FECHA_CESTA_CREACION >= ?"
            params.append(fecha_desde)

        if fecha_hasta:
            # Usamos < DATEADD(DAY,1,fecha_hasta) para incluir todo el día
            fecha_condition += " AND V.FECHA_CESTA_CREACION < DATEADD(DAY, 1, ?)"
            params.append(fecha_hasta)

        total_records = None
        if with_count:
            count_sql = f"""
                SELECT COUNT_BIG(*)
                {base_sql.format(
                    search_condition=search_condition,
                    estado_condition=estado_condition,
                    codigo_condition=codigo_condition,
                    fecha_condition=fecha_condition
                )}
            """
            cur.execute(count_sql, params)
            total_records = int(cur.fetchone()[0] or 0)

        fetch_limit = per_page + 1
        sql = f"""
            SELECT
                V.CESTA, V.NOMBRE_CESTA, V.FECHA_CESTA_CREACION, V.FECHA_CESTA_APROBACION,
                V.SOLPED, V.CODIGO_ESTADO, V.ESTADO
            {base_sql.format(
                search_condition=search_condition,
                estado_condition=estado_condition,
                codigo_condition=codigo_condition,
                fecha_condition=fecha_condition
            )}
            ORDER BY {sort_col} {sort_dir}
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """
        cur.execute(sql, params + [offset, fetch_limit])
        rows = cur.fetchall()

        has_next = len(rows) > per_page
        if has_next: rows = rows[:per_page]

        cestas = [{
            "cesta": r[0],
            "nombre_cesta": r[1],
            "fecha_creacion": date_iso_or_none(r[2]),
            "fecha_aprobacion": date_iso_or_none(r[3]),
            "solped": r[4],
            "codigo_estado": r[5],
            "estado": r[6],
        } for r in rows]

        resp = {
            "cestas": cestas,
            "pagination": {
                "page": page, "per_page": per_page,
                "has_prev": page > 1, "has_next": has_next,
                "prev_page": (page - 1) if page > 1 else None,
                "next_page": (page + 1) if has_next else None
            },
            "sorting": {"sort_by": sort_by, "sort_dir": sort_dir.lower()}
        }
        if with_count and total_records is not None:
            resp["pagination"]["total_records"] = total_records
            resp["pagination"]["total_pages"] = (total_records + per_page - 1) // per_page

        return jsonify(resp)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        try: cur.close(); conn.close()
        except: pass


@cestas_bp.route('/api/cestas/<cesta>', methods=['GET'])
@verify_jwt_required()
def cabecera_cesta(cesta: str):
    try:
        conn = get_db_connection(); cur = conn.cursor()
        sql_hdr = """
            SELECT V.CESTA, V.NOMBRE_CESTA, V.FECHA_CESTA_CREACION, V.FECHA_CESTA_APROBACION,
                   V.SOLPED, V.CODIGO_ESTADO, V.ESTADO
            FROM dbo.VW_CABECERA_CESTA_CON_ESTADO V
            WHERE V.CESTA = ?
        """
        cur.execute(sql_hdr, (cesta,))
        hdr = cur.fetchone()
        if not hdr: return jsonify({"error": "Cesta no encontrada"}), 404

        sql_agg = """
            WITH oc_por_pos AS (
                SELECT C.CESTA, C.CESTA_POS,
                       MAX(CASE WHEN OC.ESTADO_OC <> 'X' THEN 1 ELSE 0 END) AS TIENE_OC_VALIDA,
                       SUM(CASE WHEN OC.ESTADO_OC <> 'X' THEN ISNULL(OC.CANTIDAD_X_INGRESAR,0) ELSE 0 END) AS CANT_X_INGRESAR_SUM
                FROM dbo.CMP_CESTA_COMPRA C
                LEFT JOIN dbo.CMP_ORDEN_COMPRA OC
                  ON OC.CESTA = C.CESTA AND OC.CESTA_POS = C.CESTA_POS AND OC.ESTADO_OC <> 'X'
                WHERE C.CESTA = ?
                GROUP BY C.CESTA, C.CESTA_POS
            )
            SELECT
              SUM(TIENE_OC_VALIDA) AS pos_con_oc,
              SUM(CASE WHEN TIENE_OC_VALIDA = 1 AND CANT_X_INGRESAR_SUM = 0 THEN 1 ELSE 0 END) AS pos_entregadas,
              SUM(CASE WHEN TIENE_OC_VALIDA = 1 AND CANT_X_INGRESAR_SUM > 0 THEN 1 ELSE 0 END) AS pos_pendientes
            FROM oc_por_pos
        """
        cur.execute(sql_agg, (cesta,))
        agg = cur.fetchone()
        return jsonify({
            "cesta": hdr[0],
            "nombre_cesta": hdr[1],
            "fecha_creacion": date_iso_or_none(hdr[2]),
            "fecha_aprobacion": date_iso_or_none(hdr[3]),
            "solped": hdr[4],
            "codigo_estado": hdr[5],
            "estado": hdr[6],
            "resumen_oc": {
                "pos_con_oc": int(agg[0] or 0),
                "pos_entregadas": int(agg[1] or 0),
                "pos_pendientes": int(agg[2] or 0)
            }
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        try: cur.close(); conn.close()
        except: pass

@cestas_bp.route('/api/cestas/<cesta>/items', methods=['GET'])
@verify_jwt_required()
def detalle_cesta(cesta: str):
    try:
        conn = get_db_connection(); cur = conn.cursor()
        sql = """
            SELECT
                A.CESTA, A.CESTA_POS, A.DES_MATERIAL, A.CANTIDAD,
                A.GRUPO_COMPRA + ' - ' + B.NOMBRE_ANALISTA,
                A.ESTADO_CESTA, A.OC, A.OC_ITEM,
                C.COD_PROV + ' - '+ D.DES_PROV,
                C.CANTIDAD_X_INGRESAR, A.FECHA_NECESIDAD
            FROM dbo.CMP_CESTA_COMPRA A
            LEFT JOIN GLB_ANALISTAS B ON A.GRUPO_COMPRA = B.CODIGO
            LEFT JOIN CMP_ORDEN_COMPRA C ON A.OC = C.OC AND A.OC_ITEM = C.OC_POS
            LEFT JOIN GLB_PROVEEDOR D ON C.COD_PROV = D.COD_PROV
            WHERE A.CESTA = ?
            ORDER BY TRY_CONVERT(INT, A.CESTA_POS), A.CESTA_POS
        """
        cur.execute(sql, (cesta,))
        rows = cur.fetchall()
        items = [{
            "cesta": r[0], "cesta_pos": r[1], "des_material": r[2],
            "cantidad": float(r[3]) if r[3] is not None else None,
            "analista": r[4], "estado_cesta": r[5],
            "oc": r[6], "oc_pos": r[7],
            "proveedor": r[8], "cantidad_entregar": r[9],
            "fecha_necesidad": date_iso_or_none(r[10]),
        } for r in rows]
        return jsonify({"items": items, "cesta": cesta})
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        try: cur.close(); conn.close()
        except: pass

@cestas_bp.route('/api/cestas/<cesta>/<item>', methods=['GET'])
@verify_jwt_required()
def get_cestas_tracking(cesta: str, item: str):
    try:
        conn = get_db_connection(); cur = conn.cursor()
        sql_hdr = """
            SELECT
              VCB.CESTA, VCB.CESTA_POS, VCB.DES_MATERIAL, VCB.CANTIDAD,
              VCB.GRUPO_COMPRA, VCB.NOMBRE_ANALISTA, VCB.ESTADO_CESTA,
              VCB.SOLPED, VCB.SOLPED_POS,
              VCB.FECHA_CESTA_CREACION, VCB.FECHA_CESTA_APROBACION, VCB.FECHA_NECESIDAD,
              VCB.OC, VCB.OC_POS, VCB.COD_PROV, VCB.PROVEEDOR_TXT,
              VCB.CANTIDAD_X_INGRESAR, VCB.ORIGEN, VCB.FECHA_OC, VCB.FECHA_ENTREGA,
              VCB.FECHA_CONFIRMACION, VCB.FECHA_ESTIMADA_EXPEDICION, VCB.FECHA_ESTIMADA_ENTREGA,
              TC.CONTRATO_SPOT,
              A.FECHA_PR_AGREGADA_CREACION, A.FECHA_PR_AGREGADA_APROBACION
            FROM dbo.VW_CESTA_POS_BASE VCB
            LEFT JOIN dbo.VW_CESTA_POS_TIPO_COMPRA TC
              ON TC.CESTA = VCB.CESTA AND TC.CESTA_POS = VCB.CESTA_POS
            LEFT JOIN dbo.VW_ARIBA_PR_AGREGADA_LITE A
              ON A.CESTA = VCB.CESTA AND A.CESTA_POS = VCB.CESTA_POS
            WHERE VCB.CESTA=? AND VCB.CESTA_POS=?
        """
        cur.execute(sql_hdr, (cesta, item))
        h = cur.fetchone()
        if not h: return jsonify({"error": "Cesta/posición no encontrada"}), 404

        sql_evt = """
            SELECT EVENTO_COD, EVENTO_TXT, FECHA_EVENTO, FUENTE, DETALLE, ORIGEN, EVENTO_ORD
            FROM dbo.FN_TRACKING_CESTA_POS(?,?)
            ORDER BY FECHA_EVENTO ASC, EVENTO_ORD ASC
        """
        cur.execute(sql_evt, (cesta, item))
        rows = cur.fetchall()

        def datefmt(x): return date_iso_or_none(x)

        header = {
            "cesta": h[0], "cesta_pos": h[1], "des_material": h[2],
            "cantidad": float(h[3]) if h[3] is not None else None,
            "grupo_compra": h[4], "analista": h[5], "estado_cesta": h[6],
            "solped": h[7], "solped_pos": h[8],
            "fecha_cesta_creacion": datefmt(h[9]),
            "fecha_cesta_aprobacion": datefmt(h[10]),
            "fecha_necesidad": datefmt(h[11]),
            "oc": h[12], "oc_pos": h[13],
            "cod_prov": h[14], "proveedor": h[15],
            "cantidad_x_ingresar": float(h[16]) if h[16] is not None else None,
            "origen": h[17],
            "fecha_oc": datefmt(h[18]),
            "fecha_entrega": datefmt(h[19]),
            "fecha_confirmacion": datefmt(h[20]),
            "fecha_estimada_expedicion": datefmt(h[21]),
            "fecha_estimada_entrega": datefmt(h[22]),
            "tipo_compra": h[23],
            "fecha_pr_agregada_creacion": datefmt(h[24]),
            "fecha_pr_agregada_aprobacion": datefmt(h[25]),
        }

        events = [{
            "evento_cod": r[0], "evento_txt": r[1],
            "fecha": datefmt(r[2]), "fuente": r[3],
            "detalle": r[4], "origen": r[5],
            "evento_ord": int(r[6]) if r[6] is not None else 999
        } for r in rows]

        # PREDICCIÓN ETA MEJORADA - Usar sistema unificado
        pred_block = None
        try:
            print(f" Calculando predicción ETA para tracking {cesta}-{item}")
            
            # Verificar disponibilidad de modelos
            if not models_mejorados_ready():
                pred_block = {
                    "error": "Modelos no disponibles",
                    "mensaje": "Ejecute el entrenamiento de modelos primero"
                }
            else:
                # Usar sistema unificado de predicción
                resultado_pred = predecir_eta_unificado(engine, cesta, item)
                
                if resultado_pred and "dias_predichos" in resultado_pred:
                    pred_block = {
                        "dias_estimados": {
                            "p10": resultado_pred["dias_predichos"]["p10"],
                            "p50": resultado_pred["dias_predichos"]["p50"],
                            "p90": resultado_pred["dias_predichos"]["p90"]
                        },
                        "fechas_estimadas": resultado_pred.get("fechas_estimadas"),
                        "fecha_oc": resultado_pred.get("fecha_oc"),
                        "confianza": "Rango percentil P10-P90",
                        "tipo_prediccion": "con_oc" if resultado_pred.get("fecha_oc") else "sin_oc",
                        "modelo": "mejorado_mb51"
                    }
                    print(f" Predicción ETA incluida en tracking para {cesta}-{item}")
                else:
                    pred_block = {
                        "error": "Datos insuficientes",
                        "mensaje": "No se pudieron calcular las predicciones"
                    }
                    
        except Exception as e:
            print(f" Error en predicción ETA para tracking {cesta}-{item}: {e}")
            # No fallar toda la request por error en predicción
            pred_block = {
                "error": "Predicción no disponible",
                "mensaje": str(e)
            }

        estado_finalizado = (len(events) > 0 and events[-1]["evento_cod"] == "FINALIZADO")
        
        return jsonify({
            "success": True,
            "header": {**header, "finalizado": estado_finalizado}, 
            "events": events, 
            "prediccion": pred_block
        })
        
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        try: cur.close(); conn.close()
        except: pass

@cestas_bp.route('/api/cestas/<cesta>/<item>/eta', methods=['GET'])
@verify_jwt_required()
def predecir_eta(cesta: str, item: str):
    """
    Endpoint dedicado para predicción de ETA
    Maneja tanto cestas con OC como sin OC
    """
    try:
        print(f"Solicitando predicción ETA para {cesta}-{item}")
        
        # Verificar disponibilidad de modelos
        if not models_mejorados_ready():
            return jsonify({
                "success": False,
                "error": "Modelos de ML no están disponibles",
                "sugerencia": "Ejecute el entrenamiento con: python -m ml.train_eta_mejorado_corregido",
                "cesta": cesta,
                "item": item
            }), 503

        # Ejecutar predicción unificada
        resultado = predecir_eta_unificado(engine, cesta, item)
        
        # Determinar tipo de predicción
        tipo_prediccion = "con_oc" if resultado.get("fecha_oc") else "sin_oc"
        
        # Formatear respuesta
        respuesta = {
            "success": True,
            "cesta": cesta,
            "item": item,
            "tipo_prediccion": tipo_prediccion,
            "resultado": {
                "dias_estimados": resultado.get("dias_predichos", {}),
                "fechas_estimadas": resultado.get("fechas_estimadas", {}),
                "fecha_oc": resultado.get("fecha_oc")
            },
            "interpretacion": {
                "p10": "10% de probabilidad de entrega antes de esta fecha",
                "p50": "50% de probabilidad de entrega (mediana)",
                "p90": "90% de probabilidad de entrega antes de esta fecha"
            },
            "metadata": {
                "timestamp": pd.Timestamp.now().isoformat(),
                "version_modelo": "mejorado_mb51",
                "unidades": "días calendario"
            }
        }
        
        print(f" Predicción completada para {cesta}-{item}")
        print(f"   - Tipo: {tipo_prediccion}")
        print(f"   - Días P50: {resultado.get('dias_predichos', {}).get('p50', 'N/A')}")
        print(f"   - Fecha OC: {resultado.get('fecha_oc', 'N/A')}")
        
        return jsonify(respuesta)
        
    except Exception as e:
        error_msg = f"Error en predicción ETA para {cesta}-{item}: {str(e)}"
        print(f"{error_msg}")
        
        # Log detallado del error
        import traceback
        print(f" Stack trace: {traceback.format_exc()}")
        
        return jsonify({
            "success": False,
            "error": error_msg,
            "cesta": cesta,
            "item": item,
            "sugerencia": "Verifique que la cesta/ítem existan y tengan datos básicos"
        }), 500

@cestas_bp.route('/api/cestas/<cesta>/<item>/debug', methods=['GET'])
@verify_jwt_required()
def debug_prediccion(cesta: str, item: str):
    """
    Endpoint de debug para inspeccionar datos de predicción
    """
    try:
        print(f" Debug predicción para {cesta}-{item}")
        
        # Verificar modelos
        modelos_listos = models_mejorados_ready()
        
        # Verificar datos en vistas
        debug_info = {
            "modelos": {
                "disponibles": modelos_listos,
                "archivos": []
            },
            "vistas": {},
            "datos": {}
        }
        
        # Verificar archivos de modelos
        import os
        model_files = [
            "ml_artifacts/eta_p10_mejorado.joblib",
            "ml_artifacts/eta_p50_mejorado.joblib", 
            "ml_artifacts/eta_p90_mejorado.joblib",
            "ml_artifacts/preprocessor.joblib"
        ]
        
        for file in model_files:
            debug_info["modelos"]["archivos"].append({
                "archivo": file,
                "existe": os.path.exists(file),
                "tamaño": os.path.getsize(file) if os.path.exists(file) else 0
            })
        
        # Verificar datos en vistas
        try:
            # Vista con OC
            query_oc = "SELECT TOP 1 * FROM dbo.V_ML_OC_PRED_INPUT_MEJORADA WHERE CESTA = ? AND CESTA_POS = ?"
            df_oc = pd.read_sql(query_oc, engine, params=(cesta, item))
            debug_info["vistas"]["con_oc"] = {
                "existe": not df_oc.empty,
                "registros": len(df_oc),
                "fecha_oc": str(df_oc.iloc[0]['FECHA_OC']) if not df_oc.empty and 'FECHA_OC' in df_oc.columns else "N/A"
            }
            
            # Vista sin OC
            query_sin_oc = "SELECT TOP 1 * FROM dbo.V_ML_OC_PRED_SIN_OC WHERE CESTA = ? AND CESTA_POS = ?"
            df_sin_oc = pd.read_sql(query_sin_oc, engine, params=(cesta, item))
            debug_info["vistas"]["sin_oc"] = {
                "existe": not df_sin_oc.empty,
                "registros": len(df_sin_oc)
            }
            
        except Exception as e:
            debug_info["vistas"]["error"] = str(e)
        
        # Intentar predicción si hay modelos
        if modelos_listos:
            try:
                resultado = predecir_eta_unificado(engine, cesta, item)
                debug_info["prediccion"] = {
                    "exitosa": True,
                    "resultado": resultado
                }
            except Exception as e:
                debug_info["prediccion"] = {
                    "exitosa": False,
                    "error": str(e)
                }
        
        return jsonify({
            "success": True,
            "debug": debug_info,
            "cesta": cesta,
            "item": item
        })
        
    except Exception as e:
        return jsonify({
            "success": False,
            "error": f"Error en debug: {str(e)}"
        }), 500