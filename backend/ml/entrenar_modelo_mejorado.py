# ml/entrenar_modelo_mejorado.py
from train_eta_mejorado import entrenar_modelo_mejorado

if __name__ == "__main__":
    success = entrenar_modelo_mejorado()
    if success:
        print("✅ Modelo mejorado entrenado y guardado exitosamente")
    else:
        print("❌ Error en el entrenamiento del modelo")