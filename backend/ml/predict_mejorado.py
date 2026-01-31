# ml/predict_mejorado.py
import pandas as pd
import numpy as np
from sqlalchemy import text
from .model_loader_mejorado import get_models_mejorados

def predecir_eta_unificado(engine, cesta: str, pos: str):
    """
    Predice ETA para una cesta, ya sea con OC generada o sin OC
    """
    try:
        print(f"🔍 Buscando datos para {cesta}-{pos}...")
        
        # Primero intentar con vista de predicción (con OC)
        query_oc = """
        SELECT TOP 1 * 
        FROM dbo.V_ML_OC_PRED_INPUT_MEJORADA 
        WHERE CESTA = :cesta AND CESTA_POS = :pos
        """
        df_oc = pd.read_sql(text(query_oc), engine, params={"cesta": cesta, "pos": pos})
        
        if not df_oc.empty and df_oc.iloc[0]['FECHA_OC'] is not None:
            # Caso 1: Tiene OC generada
            print(f"✅ Prediciendo con datos de OC para {cesta}-{pos}")
            return _predecir_con_oc(df_oc)
        else:
            # Caso 2: Sin OC generada - usar vista de cestas
            print(f"🔄 Prediciendo sin OC para {cesta}-{pos}")
            return _predecir_sin_oc(engine, cesta, pos)
            
    except Exception as e:
        raise Exception(f"Error en predicción unificada: {str(e)}")

def _predecir_con_oc(df: pd.DataFrame):
    """Predicción cuando ya existe OC"""
    if df.empty:
        raise Exception("No se encontraron datos para la cesta/pos con OC")
    
    # Construir features para OC
    df_features = _construir_features_oc(df)
    return _hacer_prediccion(df_features)

def _predecir_sin_oc(engine, cesta: str, pos: str):
    """Predicción cuando no existe OC (solo cesta)"""
    query = """
    SELECT TOP 1 * 
    FROM dbo.V_ML_OC_PRED_SIN_OC 
    WHERE CESTA = :cesta AND CESTA_POS = :pos
    """
    df = pd.read_sql(text(query), engine, params={"cesta": cesta, "pos": pos})
    
    if df.empty:
        raise Exception("No se encontró la cesta especificada")
    
    # Construir features para cesta sin OC
    df_features = _construir_features_sin_oc(df)
    return _hacer_prediccion(df_features)

def _construir_features_oc(df: pd.DataFrame) -> pd.DataFrame:
    """Construye features para cestas con OC"""
    df = df.copy()
    
    # Señales temporales
    def days(a, b):
        a = pd.to_datetime(df[a], errors="coerce").iloc[0]
        b = pd.to_datetime(df[b], errors="coerce").iloc[0]
        if pd.isna(a) or pd.isna(b):
            return 0
        return (b - a).days

    df["D_APROB_A_OC"] = days("FECHA_CESTA_APROBACION", "FECHA_OC")
    df["D_OC_A_ETD_CONF"] = days("FECHA_OC", "FECHA_ETD_CONF")
    
    # Features adicionales
    df["RATIO_INGRESO"] = df["CANTIDAD_INGRESADA"] / df["CANTIDAD"]
    df["RATIO_INGRESO"] = df["RATIO_INGRESO"].replace([np.inf, -np.inf], np.nan).fillna(0)
    
    df["DELTA_LEAD_TIME"] = df["HIST_PROMEDIO_DIAS_ENTREGA"] - df["LEAD_TIME_MAT"]
    df["DELTA_LEAD_TIME"] = df["DELTA_LEAD_TIME"].fillna(0)
    
    return df

def _construir_features_sin_oc(df: pd.DataFrame) -> pd.DataFrame:
    """Construye features para cestas sin OC"""
    df = df.copy()
    
    # Para cestas sin OC, calcular DELTA_LEAD_TIME
    df["DELTA_LEAD_TIME"] = df["HIST_PROMEDIO_DIAS_ENTREGA"] - df["LEAD_TIME_MAT"]
    df["DELTA_LEAD_TIME"] = df["DELTA_LEAD_TIME"].fillna(0)
    
    # RATIO_INGRESO es 0 porque no se ha ingresado nada
    df["RATIO_INGRESO"] = 0
    
    # Las señales temporales D_APROB_A_OC y D_OC_A_ETD_CONF ya vienen de la vista
    return df

def _hacer_prediccion(df: pd.DataFrame):
    """Ejecuta la predicción con el modelo"""
    # Features esperados por el modelo (deben coincidir con el entrenamiento)
    numeric = [
        "CANTIDAD", "PRECIO_UNITARIO", "MONTO_TOTAL", "LEAD_TIME_MAT",
        "CANTIDAD_INGRESADA", "NUM_INGRESOS",
        "HIST_PROMEDIO_DIAS_ENTREGA", "HIST_DESVIACION_DIAS_ENTREGA", "HIST_TOTAL_ENTREGAS",
        "D_APROB_A_OC", "D_OC_A_ETD_CONF", "RATIO_INGRESO", "DELTA_LEAD_TIME"
    ]
    
    categorical = [
        "ORIGEN", "CONTRATO_SPOT", "GRUPO_COMPRA", "COD_AREA", "COD_PROV", "PAIS",
        "INCOTERM", "MONEDA", "COD_MATERIAL", "COD_CAT_MATERIAL", "GRUPO_COMPRA_MAT"
    ]
    
    # Verificar que tenemos todas las columnas necesarias
    missing_numeric = [col for col in numeric if col not in df.columns]
    missing_categorical = [col for col in categorical if col not in df.columns]
    
    if missing_numeric or missing_categorical:
        print(f"⚠️  Columnas faltantes: numéricas={missing_numeric}, categóricas={missing_categorical}")
        # Completar las faltantes con valores por defecto
        for col in missing_numeric:
            df[col] = 0
        for col in missing_categorical:
            df[col] = "DESCONOCIDO"
    
    # Asegurar tipos numéricos
    for col in numeric:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    
    X_pred = df[numeric + categorical]
    
    # Cargar modelos y predecir
    model_p10, model_p50, model_p90, preprocessor = get_models_mejorados()
    
    try:
        p10 = max(0, float(model_p10.predict(X_pred)[0]))
        p50 = max(0, float(model_p50.predict(X_pred)[0]))
        p90 = max(0, float(model_p90.predict(X_pred)[0]))
    except Exception as e:
        print(f"❌ Error en predicción: {e}")
        # Valores por defecto si falla la predicción
        p10, p50, p90 = 30, 45, 60
    
    fecha_oc = df.iloc[0]['FECHA_OC']
    
    resultado = {
        "dias_predichos": {
            "p10": round(p10, 1),
            "p50": round(p50, 1), 
            "p90": round(p90, 1)
        },
        "fecha_oc": fecha_oc.strftime('%Y-%m-%d') if pd.notna(fecha_oc) else None,
    }
    
    # Calcular fechas estimadas solo si tenemos fecha_oc
    if pd.notna(fecha_oc):
        from datetime import timedelta
        resultado["fechas_estimadas"] = {
            "p10": (fecha_oc + timedelta(days=p10)).strftime('%Y-%m-%d'),
            "p50": (fecha_oc + timedelta(days=p50)).strftime('%Y-%m-%d'),
            "p90": (fecha_oc + timedelta(days=p90)).strftime('%Y-%m-%d')
        }
    else:
        resultado["fechas_estimadas"] = None
    
    return resultado