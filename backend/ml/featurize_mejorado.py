# ml/featurize_mejorado.py
import pandas as pd
import numpy as np
from sqlalchemy import text

def build_features_mejorado(engine, cesta: str, pos: str) -> pd.DataFrame:
    """
    Construye features para predicción - versión robusta
    """
    try:
        # Intentar primero con vista de OC
        query_oc = """
        SELECT TOP 1 *
        FROM dbo.V_ML_OC_PRED_INPUT_MEJORADA
        WHERE CESTA = :cesta AND CESTA_POS = :pos
        """
        df = pd.read_sql(text(query_oc), engine, params={"cesta": cesta, "pos": pos})
        
        if df.empty:
            # Si no hay OC, intentar con vista sin OC
            query_sin_oc = """
            SELECT TOP 1 *
            FROM dbo.V_ML_OC_PRED_SIN_OC
            WHERE CESTA = :cesta AND CESTA_POS = :pos
            """
            df = pd.read_sql(text(query_sin_oc), engine, params={"cesta": cesta, "pos": pos})
            
        if df.empty:
            return pd.DataFrame()
            
    except Exception as e:
        print(f"Error en build_features_mejorado: {e}")
        return pd.DataFrame()

    # Construir features comunes
    df = _construir_features_comunes(df)
    
    # Features esperados por el modelo
    numeric = [
        "CANTIDAD", "PRECIO_UNITARIO", "MONTO_TOTAL", "LEAD_TIME_MAT",
        "CANTIDAD_INGRESADA", "NUM_INGRESOS",
        "HIST_PROMEDIO_DIAS_ENTREGA", "HIST_DESVIACION_DIAS_ENTREGA", "HIST_TOTAL_ENTREGAS",
        "D_APROB_A_OC", "D_OC_A_ETD_CONF", "RATIO_INGRESO", "DELTA_LEAD_TIME"
    ]
    
    categorical = [
        "ORIGEN", "CONTRATO_SPOT", "GRUPO_COMPRA", "COD_AREA",
        "COD_PROV", "PAIS", "INCOTERM", "MONEDA", "COD_MATERIAL",
        "COD_CAT_MATERIAL", "GRUPO_COMPRA_MAT"
    ]

    # Asegurar que todas las columnas existan
    for col in numeric + categorical:
        if col not in df.columns:
            if col in numeric:
                df[col] = 0
            else:
                df[col] = "DESCONOCIDO"

    # Tipos numéricos
    for c in numeric:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)

    return df[numeric + categorical + ["FECHA_OC"]]

def _construir_features_comunes(df: pd.DataFrame) -> pd.DataFrame:
    """Construye features comunes para ambos casos (con/sin OC)"""
    df = df.copy()
    
    # Señales temporales
    def days(a, b):
        a_val = pd.to_datetime(df[a], errors="coerce").iloc[0] if a in df.columns else pd.NaT
        b_val = pd.to_datetime(df[b], errors="coerce").iloc[0] if b in df.columns else pd.NaT
        if pd.isna(a_val) or pd.isna(b_val):
            return 0
        return (b_val - a_val).days

    # Solo calcular si las columnas existen
    if 'FECHA_CESTA_APROBACION' in df.columns and 'FECHA_OC' in df.columns:
        df["D_APROB_A_OC"] = days("FECHA_CESTA_APROBACION", "FECHA_OC")
    else:
        df["D_APROB_A_OC"] = 0
        
    if 'FECHA_OC' in df.columns and 'FECHA_ETD_CONF' in df.columns:
        df["D_OC_A_ETD_CONF"] = days("FECHA_OC", "FECHA_ETD_CONF")
    else:
        df["D_OC_A_ETD_CONF"] = 0

    # Features adicionales
    if 'CANTIDAD_INGRESADA' in df.columns and 'CANTIDAD' in df.columns:
        df["RATIO_INGRESO"] = df["CANTIDAD_INGRESADA"] / df["CANTIDAD"]
        df["RATIO_INGRESO"] = df["RATIO_INGRESO"].replace([np.inf, -np.inf], np.nan).fillna(0)
    else:
        df["RATIO_INGRESO"] = 0

    if 'HIST_PROMEDIO_DIAS_ENTREGA' in df.columns and 'LEAD_TIME_MAT' in df.columns:
        df["DELTA_LEAD_TIME"] = df["HIST_PROMEDIO_DIAS_ENTREGA"] - df["LEAD_TIME_MAT"]
        df["DELTA_LEAD_TIME"] = df["DELTA_LEAD_TIME"].fillna(0)
    else:
        df["DELTA_LEAD_TIME"] = 0

    return df