import pandas as pd
from database.connection import get_db_connection
import os
from datetime import datetime

def generar_excel_proveedores(cod_prov):
    """Generar archivo Excel con órdenes pendientes del proveedor"""
    
    # Obtener datos de la base de datos
    conn = get_db_connection()
    
    query = '''
        SELECT 
            OC as "Orden de Compra",
            OC_POS as "Item",
            CONVERT(VARCHAR, FECHA_OC, 103) as "Fecha OC",
            OC_DES as "Material",
            CONVERT(VARCHAR, FECHA_ENTREGA, 103) as "Fecha Contratada",
            CASE 
                WHEN DATEDIFF(DAY, FECHA_ENTREGA, GETDATE()) > 0 THEN 'VENCIDO'
                ELSE 'NO VENCIDO'
            END AS "Estado", 
            CAST(CANTIDAD_X_INGRESAR as DECIMAL(15,2)) as "Cantidad",
            CAST(MONTO_TOTAL_USD as DECIMAL(15,2)) as "Monto Total USD",
            CAST(VALOR_X_INGRESAR as DECIMAL(15,2)) as "Valor Pendiente USD",
            CONVERT(VARCHAR, FECHA_ESTIMADA_EXPEDICION, 103) as "Fecha Estimada Entrega",
            CASE 
                WHEN FECHA_ESTIMADA_EXPEDICION IS NULL THEN 'NO CONFIRMADO'
                ELSE 'CONFIRMADO'
            END AS "Estado Confirmacion",
            GRUPO_COMPRA as "Grupo Compra",
            CASE 
                WHEN TIPO_OC LIKE '%ZAR%' THEN 'ARIBA'
                ELSE 'ANTIGUO SISTEMA'
            END AS Tipo
        FROM PENDIENTE_ENTREGA_PROV 
        WHERE COD_PROV = ? 
            AND ISNULL(VALOR_X_INGRESAR, 0) <> 0
        ORDER BY FECHA_OC DESC
    '''
    
    df = pd.read_sql_query(query, conn, params=[cod_prov])
    conn.close()
    
    # Crear directorio de archivos temporales si no existe
    uploads_dir = 'uploads/excel'
    if not os.path.exists(uploads_dir):
        os.makedirs(uploads_dir)
    
    # Generar nombre de archivo
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f'ordenes_pendientes_{cod_prov}_{timestamp}.xlsx'
    file_path = os.path.join(uploads_dir, filename)
    
    # Guardar Excel
    with pd.ExcelWriter(file_path, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Ordenes Pendientes', index=False)
        
        # Ajustar formato de columnas
        worksheet = writer.sheets['Ordenes Pendientes']
        for column in worksheet.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = (max_length + 2)
            worksheet.column_dimensions[column_letter].width = adjusted_width
    
    return file_path