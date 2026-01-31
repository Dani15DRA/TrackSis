# ml/train_eta_mejorado.py
import os
import pandas as pd
import numpy as np
import joblib
from datetime import datetime

from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, median_absolute_error
from sklearn.ensemble import GradientBoostingRegressor

from database.sa_engine import get_sqlalchemy_engine

def entrenar_modelo_mejorado():
    engine = get_sqlalchemy_engine()

    print("=== ENTRENANDO MODELO MEJORADO CON MB51 ===")
    print(f"Inicio: {datetime.now()}")
    
    # Verificar que tenemos datos
    try:
        sample_count = pd.read_sql(
            "SELECT COUNT(*) as total FROM dbo.V_ML_OC_TRAIN_MEJORADA", 
            engine
        ).iloc[0]['total']
        
        print(f"Registros disponibles en vista de entrenamiento: {sample_count}")
        
        if sample_count < 50:
            print(f"ADVERTENCIA: Solo {sample_count} registros para entrenar. Continuando...")
        elif sample_count < 10:
            print("ERROR: Muy pocos datos para entrenar. Verifica las vistas.")
            return False
    except Exception as e:
        print(f"Error verificando datos: {e}")
        return False
    
    # ===== 1) Cargar dataset de entrenamiento MEJORADO
    try:
        df = pd.read_sql("SELECT * FROM dbo.V_ML_OC_TRAIN_MEJORADA", engine)
        print(f"Dataset cargado: {len(df)} registros")
        
        if len(df) == 0:
            print("ERROR: No hay datos en la vista de entrenamiento")
            return False
            
        print(f"Órdenes con entrega real: {df['FECHA_ENTREGA_REAL'].notna().sum()}")
    except Exception as e:
        print(f"Error cargando datos: {e}")
        return False

    # Etiqueta obligatoria - ahora basada en MB51
    df = df.dropna(subset=["DIAS_ENTREGA_REAL"]).copy()
    
    if len(df) == 0:
        print("ERROR: No hay registros con DIAS_ENTREGA_REAL válidos")
        return False

    target = "DIAS_ENTREGA_REAL"
    print(f"Registros con target válido: {len(df)}")

    # ===== 2) Features MEJORADOS - SOLO CON DATOS
    numeric = [
        "CANTIDAD", "PRECIO_UNITARIO", "MONTO_TOTAL", "LEAD_TIME_MAT",
        "CANTIDAD_INGRESADA", "NUM_INGRESOS",
        "HIST_PROMEDIO_DIAS_ENTREGA", "HIST_DESVIACION_DIAS_ENTREGA", "HIST_TOTAL_ENTREGAS"
    ]

    categorical = [
        "ORIGEN", "CONTRATO_SPOT", "GRUPO_COMPRA", "COD_AREA", "COD_PROV", "PAIS",
        "INCOTERM", "MONEDA", "COD_MATERIAL", "COD_CAT_MATERIAL", "GRUPO_COMPRA_MAT"
    ]

    # ===== 3) Señales temporales - SOLO LAS QUE TIENEN DATOS
    def days(df, a, b):
        a = pd.to_datetime(df[a], errors="coerce")
        b = pd.to_datetime(df[b], errors="coerce")
        diff = (b - a).dt.days
        return diff

    df["D_APROB_A_OC"] = days(df, "FECHA_CESTA_APROBACION", "FECHA_OC")
    df["D_OC_A_ETD_CONF"] = days(df, "FECHA_OC", "FECHA_ETD_CONF")

    numeric += ["D_APROB_A_OC", "D_OC_A_ETD_CONF"]

    # Tipos numéricos
    for c in numeric:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    # ===== 4) Feature engineering adicional
    df["RATIO_INGRESO"] = df["CANTIDAD_INGRESADA"] / df["CANTIDAD"]
    df["RATIO_INGRESO"] = df["RATIO_INGRESO"].replace([np.inf, -np.inf], np.nan).fillna(0)
    numeric.append("RATIO_INGRESO")

    df["DELTA_LEAD_TIME"] = df["HIST_PROMEDIO_DIAS_ENTREGA"] - df["LEAD_TIME_MAT"]
    df["DELTA_LEAD_TIME"] = df["DELTA_LEAD_TIME"].fillna(0)
    numeric.append("DELTA_LEAD_TIME")

    # ===== 5) Verificar que tenemos todas las columnas necesarias
    missing_cols = [col for col in numeric + categorical if col not in df.columns]
    if missing_cols:
        print(f"ADVERTENCIA: Columnas faltantes: {missing_cols}")
        # Remover columnas faltantes
        numeric = [col for col in numeric if col in df.columns]
        categorical = [col for col in categorical if col in df.columns]

    print(f"Features numéricos: {len(numeric)}")
    print(f"Features categóricos: {len(categorical)}")

    # ===== 6) Split temporal MEJORADO
    if len(df) > 1:
        df = df.sort_values("FECHA_OC")
        cut = max(1, int(len(df) * 0.8))
        train_df = df.iloc[:cut].copy()
        test_df = df.iloc[cut:].copy()
    else:
        # Si hay muy pocos datos, usar todo para entrenamiento
        train_df = df.copy()
        test_df = df.iloc[0:0].copy()  # DataFrame vacío

    print(f"Train: {len(train_df)}, Test: {len(test_df)}")

    if len(train_df) == 0:
        print("ERROR: No hay datos para entrenamiento")
        return False

    X_train = train_df[numeric + categorical]
    y_train = train_df[target].values
    X_test = test_df[numeric + categorical] if len(test_df) > 0 else None
    y_test = test_df[target].values if len(test_df) > 0 else None

    # ===== 7) Preprocesamiento MEJORADO
    try:
        ohe = OneHotEncoder(handle_unknown="ignore", min_frequency=10, sparse_output=False)
    except TypeError:
        try:
            ohe = OneHotEncoder(handle_unknown="ignore", sparse=False)
        except:
            ohe = OneHotEncoder(handle_unknown="ignore")

    num_pipe = Pipeline(steps=[
        ("imputer", SimpleImputer(strategy="median"))
    ])

    cat_pipe = Pipeline(steps=[
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("ohe", ohe)
    ])

    pre = ColumnTransformer(transformers=[
        ("num", num_pipe, numeric),
        ("cat", cat_pipe, categorical)
    ])

    # Ajustar parámetros según cantidad de datos
    n_estimators = min(500, max(50, len(train_df) // 10))
    min_samples_split = min(20, max(2, len(train_df) // 100))
    min_samples_leaf = min(10, max(1, len(train_df) // 200))

    print(f"Parámetros del modelo: n_estimators={n_estimators}, min_samples_split={min_samples_split}")

    def make_q_model(alpha: float):
        return Pipeline(steps=[
            ("pre", pre),
            ("gbr", GradientBoostingRegressor(
                loss="quantile",
                alpha=alpha,
                n_estimators=n_estimators,
                max_depth=4,
                learning_rate=0.05,
                min_samples_split=min_samples_split,
                min_samples_leaf=min_samples_leaf,
                random_state=42
            ))
        ])

    models = {
        "p10": make_q_model(0.10),
        "p50": make_q_model(0.50),
        "p90": make_q_model(0.90)
    }

    print("Entrenando modelos...")
    for name, model in models.items():
        print(f"Entrenando {name}...")
        try:
            model.fit(X_train, y_train)
            print(f"✅ {name} entrenado exitosamente")
        except Exception as e:
            print(f"❌ Error entrenando {name}: {e}")
            return False

    # ===== 8) Evaluación MEJORADA
    if len(test_df) > 0:
        pred_p50 = models["p50"].predict(X_test)
        mae = mean_absolute_error(y_test, pred_p50)
        medae = median_absolute_error(y_test, pred_p50)

        print(f"\n=== RESULTADOS MEJORADOS ===")
        print(f"Test MAE: {mae:.2f} días")
        print(f"Test Median AE: {medae:.2f} días")
        print(f"Test samples: {len(y_test)}")

        # Métricas adicionales
        try:
            within_p10_p90 = np.mean(
                (y_test >= models["p10"].predict(X_test)) & 
                (y_test <= models["p90"].predict(X_test))
            )
            print(f"Dentro del rango P10-P90: {within_p10_p90:.1%}")
        except:
            print("No se pudo calcular rango P10-P90")
    else:
        print("⚠️  No hay datos de test para evaluación")

    # ===== 9) Análisis de feature importance - CORREGIDO
    try:
        model_p50 = models["p50"]
        
        # Obtener importancias directamente del GBR
        importances = model_p50.named_steps['gbr'].feature_importances_
        
        # Para nombres de features, usar solo las numéricas (las categóricas están codificadas)
        feature_names = numeric + ['encoded_cat_features']
        
        # Asegurar que las longitudes coincidan
        min_len = min(len(importances), len(feature_names))
        importances = importances[:min_len]
        feature_names = feature_names[:min_len]
        
        feature_imp_df = pd.DataFrame({
            'feature': feature_names,
            'importance': importances
        }).sort_values('importance', ascending=False)

        print("\nTop 10 features más importantes:")
        print(feature_imp_df.head(10))
        
    except Exception as e:
        print(f"\n⚠️  No se pudo calcular feature importance: {e}")

    # ===== 10) Guardar artefactos MEJORADOS
    os.makedirs("ml_artifacts", exist_ok=True)
    try:
        for k, m in models.items():
            joblib.dump(m, f"ml_artifacts/eta_{k}_mejorado.joblib")
            print(f"✅ Modelo {k} guardado")

        joblib.dump(pre, "ml_artifacts/preprocessor.joblib")
        print("✅ Preprocessor guardado")

        # Guardar metadata del entrenamiento
        metadata = {
            'fecha_entrenamiento': datetime.now().isoformat(),
            'registros_entrenamiento': len(train_df),
            'registros_test': len(test_df) if len(test_df) > 0 else 0,
            'features_numericos': numeric,
            'features_categoricos': categorical,
            'target': target
        }
        joblib.dump(metadata, "ml_artifacts/metadata_entrenamiento.joblib")
        print("✅ Metadata guardada")
        
    except Exception as e:
        print(f"❌ Error guardando artefactos: {e}")
        return False

    # ===== 11) Baseline comparativo (solo si hay test)
    if len(test_df) > 0:
        try:
            baseline_prov = train_df.groupby("COD_PROV")[target].median().rename("prov_med")
            test_b = test_df.join(baseline_prov, on="COD_PROV")
            test_b["pred_bl"] = test_b["prov_med"].fillna(train_df[target].median())
            mae_bl = mean_absolute_error(y_test, test_b["pred_bl"])

            baseline_mat = train_df.groupby("COD_MATERIAL")[target].median().rename("mat_med")
            test_b2 = test_df.join(baseline_mat, on="COD_MATERIAL")
            test_b2["pred_bl_mat"] = test_b2["mat_med"].fillna(train_df[target].median())
            mae_bl_mat = mean_absolute_error(y_test, test_b2["pred_bl_mat"])

            print(f"\n=== BASELINES ===")
            print(f"Baseline (mediana por proveedor) MAE: {mae_bl:.2f} días")
            print(f"Baseline (mediana por material) MAE: {mae_bl_mat:.2f} días")
            
            if len(test_df) > 0:
                print(f"Mejora vs baseline proveedor: {(mae_bl - mae)/mae_bl*100:.1f}%")
                print(f"Mejora vs baseline material: {(mae_bl_mat - mae)/mae_bl_mat*100:.1f}%")
        except Exception as e:
            print(f"⚠️  No se pudieron calcular baselines: {e}")
    
    print(f"\nFin: {datetime.now()}")
    return True

if __name__ == "__main__":
    print("Iniciando entrenamiento del modelo mejorado...")
    success = entrenar_modelo_mejorado()
    if success:
        print("\n🎉 ¡Modelo mejorado entrenado y guardado exitosamente!")
        print("📍 Modelos guardados en: ml_artifacts/")
        print("📊 Para verificar: http://localhost:5000/api/health/ml")
    else:
        print("❌ Error en el entrenamiento del modelo")