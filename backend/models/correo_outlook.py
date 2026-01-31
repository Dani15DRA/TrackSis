import win32com.client as win32
import os
from datetime import datetime
import pandas as pd
from database.connection import get_db_connection
from config import Config
import tempfile

class CorreoServiceOutlook:
    
    @staticmethod
    def get_proveedores_pendientes():
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT DISTINCT 
                p.COD_PROV,
                MAX(p.DES_PROV) as DES_PROV,
                MAX(p.EMAIL) as EMAIL,
                COUNT(oc.OC) as cant_oc_pendientes,
                SUM(ISNULL(oc.VALOR_X_INGRESAR, 0)) as monto_pendiente
            FROM GLB_PROVEEDOR p
            INNER JOIN PENDIENTE_ENTREGA_PROV oc ON p.COD_PROV = oc.COD_PROV
            WHERE ISNULL(oc.VALOR_X_INGRESAR, 0) <> 0 AND oc.TIPO_CONFIRMACION <> 'D'
            GROUP BY p.COD_PROV
            ORDER BY p.COD_PROV
        ''')
        
        proveedores = []
        for row in cursor.fetchall():
            proveedores.append({
                'cod_prov': row[0],
                'des_prov': row[1],
                'email': row[2],
                'cant_oc_pendientes': row[3],
                'monto_pendiente': float(row[4]) if row[4] else 0
            })
        
        cursor.close()
        conn.close()
        return proveedores
    
    @staticmethod
    def get_info_proveedor(cod_prov):
        """Obtener información específica de un proveedor"""
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT COD_PROV, DES_PROV, EMAIL 
            FROM GLB_PROVEEDOR 
            WHERE COD_PROV = ?
        ''', cod_prov)
        
        row = cursor.fetchone()
        cursor.close()
        conn.close()
        
        if row:
            return {
                'COD_PROV': row[0],
                'DES_PROV': row[1],
                'EMAIL': row[2]
            }
        return None

    @staticmethod
    def obtener_correos_analistas(cod_prov):
        """Obtener correos de analistas relacionados con el proveedor"""
        conn = get_db_connection()
        
        query = '''
        SELECT DISTINCT 
            B.NOMBRE_ANALISTA as analista,
            B.CORREO as correo
        FROM PENDIENTE_ENTREGA_PROV A
        INNER JOIN ANALISTAS B ON A.GRUPO_COMPRA = B.CODIGO
        WHERE COD_PROV = ?
            AND CORREO IS NOT NULL
            AND CORREO <> ''
        '''
        
        df_analistas = pd.read_sql_query(query, conn, params=[cod_prov])
        conn.close()
        
        correos_analistas = set()
        for _, row in df_analistas.iterrows():
            if pd.notna(row['correo']):
                correos_analistas.add(row['correo'])
        
        # Agregar correos fijos como en tu RPA
        correos_fijos = ['daniela.angulo@sider.com.pe']
        correos_analistas.update(correos_fijos)
        
        return ';'.join(correos_analistas) if correos_analistas else ''

    @staticmethod
    def generar_html_personalizado(proveedor_nombre, datos_html):
        """Generar HTML personalizado similar a tu RPA"""
        html_template = """
        <html>
        <body>
            <p>Estimados Sres. <span class="proveedor">{proveedor}</span>:</p>
            
            <p>Nos dirigimos a ustedes para reforzar la importancia del uso del portal Ariba Network 
            para la gestión y confirmación de Pedidos de Compra, plataforma que se encuentra operativa 
            desde el 15 de enero de 2025 y cuya utilización es obligatoria para todas las transacciones 
            comerciales con SIDERPERU - Gerdau.</p>
            
            <p>Adjunto a este mensaje encontrarán el listado de Pedidos de compra pendientes de entrega, 
            para los cuales solicitamos las siguientes acciones:</p>
            
            <ul>
                <li><strong>Pedidos de compra pendientes de confirmación:</strong> Solicitamos que confirme 
                dichos pedidos e indique la mejor posible fecha estimada de expedición en Ariba Network.</li>
                
                <li><strong>Pedidos de compra vencidos:</strong> Verificar y/o actualizar fecha estimada 
                de expedición en Ariba Network. Recordar que estos retrasos afectan vuestra calificación 
                en la evaluación semestral de proveedores. Comunicar la situación de retrasos mayores a 
                10 días calendario a los analistas de compra ya que esto puede ocasionar problemas a 
                nuestra operación.</li>
            </ul>

            {tabla_html}
            
            <p>Para cualquier consulta o asistencia adicional, no duden en ponerse en contacto con 
            su analista de compra o nuestro equipo de soporte:</p>
            
            <ul>
                <li>Daniela Angulo: daniela.angulo@sider.com.pe, +51 982 639 534</li>
            </ul>
            
            <p style="font-size: 11pt;">Saludos cordiales,</p>
            <p style="font-size: 12pt; font-family: 'Times New Roman', serif; color: #003a70;">
                <strong>SUMINISTROS GENERALES SIDERPERÚ</strong>
            </p>
            <p style="font-size: 11pt; color: black;">
                <strong>Suministros, Importaciones y Operaciones Portuarias</strong>
            </p>
        </body>
        </html>
        """
        
        # Generar tabla HTML desde los datos
        if datos_html and not datos_html.empty:
            tabla_html = datos_html.to_html(index=False, classes='dataframe')
            tabla_html = tabla_html.replace('<table border="1" class="dataframe">', '<table>')
            tabla_html = tabla_html.replace('<tr style="text-align: right;">', '<tr>')
        else:
            tabla_html = "<p>No hay órdenes pendientes para mostrar.</p>"
        
        return html_template.format(proveedor=proveedor_nombre, tabla_html=tabla_html)

    @staticmethod
    def generar_excel_outlook(cod_prov, proveedor_nombre):
        import xlsxwriter
        
        conn = get_db_connection()
        
        query = '''
            SELECT 
                OC as "Doc.compr.",
                OC_POS as "Pos.",
                CONVERT(VARCHAR, FECHA_ENTREGA, 103) as "Fe.entrega",
                OC_DES as "Material",
                COD_PROV as "Codigo Proveedor",
                DES_PROV as "Proveedor",
                CAST(CANTIDAD_X_INGRESAR as DECIMAL(15,2)) as "Por entrg.",
                UNIDAD_MEDIDA as "UMP",
                -1*(DATEDIFF(DAY, FECHA_ENTREGA, GETDATE())) as "Dias para Vencer",
                CASE
                    WHEN DATEDIFF(DAY, FECHA_ENTREGA, GETDATE()) > 0 THEN 'VENCIDO'
                    ELSE 'NO VENCIDO' END as "Estado",
                CASE 
                    WHEN FECHA_ESTIMADA_EXPEDICION IS NULL THEN 'PENDIENTE CONFIRMACION'
                    WHEN DATEDIFF(DAY, FECHA_ENTREGA, GETDATE()) > 0 THEN 'VENCIDO'
                    ELSE 'EN TIEMPO'
                END AS "Estado Confirmación",
                FECHA_ESTIMADA_EXPEDICION as "Fecha Estimada Exp.",
                A.GRUPO_COMPRA as "Grupo Compra",
                B.NOMBRE_ANALISTA as "Nombre Analista ",
                B.CELULAR as "Teléfono",
                B.CORREO as "Correo"
            FROM PENDIENTE_ENTREGA_PROV A
            JOIN ANALISTAS B ON A.GRUPO_cOMPRA = B.CODIGO
            WHERE COD_PROV = ?
                AND ISNULL(VALOR_X_INGRESAR, 0) <> 0
            ORDER BY FECHA_OC DESC
        '''
        
        df = pd.read_sql_query(query, conn, params=[cod_prov])
        conn.close()
        
        # Crear archivo temporal
        temp_dir = tempfile.gettempdir()
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f'ordenes_pendientes_{cod_prov}_{timestamp}.xlsx'
        file_path = os.path.join(temp_dir, filename)
        
        # Crear workbook
        workbook = xlsxwriter.Workbook(file_path)
        worksheet = workbook.add_worksheet(name='Data')
        
        # Formatos (idénticos a tu RPA)
        formato_encabezado = workbook.add_format({
            'bold': 1, 
            'font_size': 9    
        })

        formato_titulo = workbook.add_format({
            'bold': 1,
            'border_color': 'black',
            'align': 'center',
            'valign': 'vcenter',
            'font_size': 16,
            'text_wrap': True
        })
        
        formato_titulo2 = workbook.add_format({
            'bold': 1,
            'border_color': 'black',
            'align': 'center',
            'valign': 'vcenter',
            'font_size': 12,
            'text_wrap': True
        })

        formato_cabecera = workbook.add_format({
            'bold': 1,
            'border': 1,
            'align': 'center',
            'valign': 'vcenter',
            'fg_color': '#004080',
            'font_color': 'white',
            'text_wrap': True
        })

        formato_celdas = workbook.add_format({
            'bold': 0,
            'border': 1,
            'align': 'center',
            'valign': 'vcenter',
            'font_color': 'black',
            'text_wrap': True
        })

        formato_celdas2 = workbook.add_format({
            'bold': 0,
            'border': 1,
            'align': 'center',
            'valign': 'vcenter',
            'font_color': 'red',
            'text_wrap': True
        }) 

        formato_dates = workbook.add_format({
            'bold': 0,
            'border': 1,
            'align': 'center',
            'valign': 'vcenter',
            'num_format': 'dd/mm/yyyy',
            'font_color': 'black',
            'text_wrap': True
        })

        # Escribir encabezados (igual a tu RPA)
        worksheet.write("B1", "SIDERPERU", formato_encabezado)
        worksheet.write("B3", "Elaborado por Almacén MRO", formato_encabezado)
        worksheet.write("B2", "Fecha y Hora del Proceso : {}".format(
            datetime.now().strftime("%d/%m/%Y %H:%M:%S")), formato_encabezado)

        # Escribir datos
        data = [df.columns.tolist()] + df.values.tolist()

        for row_num, row_data in enumerate(data):
            for col_num, col_data in enumerate(row_data):
                if row_num == 0:
                    worksheet.write(row_num + 7, col_num + 1, col_data, formato_cabecera)
                else:
                    if col_num == 2:  # Columna de fecha
                        if pd.notna(col_data):
                            worksheet.write(row_num + 7, col_num + 1, col_data, formato_dates)
                        else:
                            worksheet.write(row_num + 7, col_num + 1, "", formato_celdas)
                    elif col_num == 8 and col_data < 0:  # Días para vencer
                        worksheet.write(row_num + 7, col_num + 1, col_data, formato_celdas2)
                    else:
                        worksheet.write(row_num + 7, col_num + 1, col_data, formato_celdas)

        # Ajustar tamaños de columnas (igual a tu RPA)
        worksheet.set_column('B:B', 15)
        worksheet.set_column('C:C', 10)
        worksheet.set_column('D:D', 15)
        worksheet.set_column('E:E', 40)
        worksheet.set_column('F:F', 15)
        worksheet.set_column('G:G', 25)
        worksheet.set_column('H:H', 10)
        worksheet.set_column('I:I', 10)
        worksheet.set_column('J:J', 15)
        worksheet.set_column('K:K', 15)
        worksheet.set_column('L:M', 20)
        worksheet.set_column('N:N', 10)
        worksheet.set_column('O:O', 20)
        worksheet.set_column('P:P', 15)
        worksheet.set_column('Q:Q', 20)


        # Ajustar alturas de filas
        for row_number in range(7, len(data) + 7 + 1):
            worksheet.set_row(row_number, 40)

        # Títulos
        worksheet.merge_range('B5:M5', 'Órdenes de compra pendientes de entrega', formato_titulo)
        worksheet.merge_range('B6:M6', 'Proveedor: {}'.format(proveedor_nombre), formato_titulo2)

        worksheet.hide_gridlines(2)
        workbook.close()
        
        return file_path

    @staticmethod
    def enviar_correo_outlook(cod_prov, asunto=None, mensaje=None, adjuntos=[], es_prueba=False, incluir_analistas=True):
        """Enviar correo usando Outlook desktop (como tu RPA)"""
        try:
            # Obtener datos del proveedor
            proveedor_info = CorreoServiceOutlook.get_info_proveedor(cod_prov)
            if not proveedor_info:
                raise Exception('Proveedor no encontrado')
            
            # Obtener correos de analistas
            copia = ""
            if incluir_analistas:
                copia = CorreoServiceOutlook.obtener_correos_analistas(cod_prov)
            
            # Determinar destinatarios
            if es_prueba:
                destino = Config.EMAIL_TEST  # En prueba, enviar a ti mismo
                if copia:
                    copia = Config.EMAIL_TEST  # En prueba, CC también a ti mismo
            else:
                destino = proveedor_info['EMAIL']
            
            # Configurar enNombre (como en tu RPA)
            enNombre = 'daniela.angulo@sider.com.pe'  # Puedes cambiarlo según necesites
            
            # Si es prueba, modificar el asunto
            if es_prueba:
                asunto = f"[PRUEBA] {asunto}"
            
            # Crear archivo HTML temporal
            temp_dir = tempfile.gettempdir()
            html_file = os.path.join(temp_dir, f'correo_{cod_prov}_{datetime.now().strftime("%H%M%S")}.html')
            
            with open(html_file, 'w', encoding='utf-8') as f:
                f.write(mensaje)
            
            # Enviar correo usando Outlook (como tu RPA)
            outlook = win32.Dispatch('outlook.application')
            mail = outlook.CreateItem(0)
            mail.To = destino
            if copia:
                mail.CC = copia
            
            mail.SentOnBehalfOfName = enNombre
            mail.Subject = asunto

            # Leer HTML del archivo temporal
            with open(html_file, 'r', encoding='utf-8') as f:
                html_content = f.read()
            
            mail.HTMLBody = html_content

            # Agregar adjuntos
            for adjunto in adjuntos:
                if os.path.exists(adjunto):
                    mail.Attachments.Add(adjunto)
            
            # Enviar correo
            mail.Send()
            
            # Limpiar archivos temporales
            try:
                os.remove(html_file)
            except:
                pass
            
            # Registrar envío
            CorreoServiceOutlook.registrar_envio(cod_prov, es_prueba)
            
            return {
                'enviado': True,
                'proveedor': proveedor_info['DES_PROV'],
                'email': proveedor_info['EMAIL'],
                'copia_analistas': copia,
                'modo': 'prueba' if es_prueba else 'producción',
                'fecha': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }
            
        except Exception as e:
            raise Exception(f'Error enviando correo con Outlook: {str(e)}')
    
    @staticmethod
    def registrar_envio(cod_prov, es_prueba):
        """Registrar el envío del correo en la base de datos"""
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='RPA_HISTORICO_CORREOS' AND xtype='U')
            CREATE TABLE RPA_HISTORICO_CORREOS (
                ID INT IDENTITY(1,1) PRIMARY KEY,
                COD_PROV NVARCHAR(50),
                FECHA_ENVIO DATETIME DEFAULT GETDATE(),
                MODO NVARCHAR(20),
                ESTADO NVARCHAR(20)
            )
        ''')
        
        cursor.execute('''
            INSERT INTO RPA_HISTORICO_CORREOS (COD_PROV, MODO, ESTADO) 
            VALUES (?, ?, 'ENVIADO')
        ''', cod_prov, 'PRUEBA' if es_prueba else 'PRODUCCION')
        
        conn.commit()
        cursor.close()
        conn.close()
    @staticmethod
    def dataframe_pendientes(cod_prov):
        conn = get_db_connection()
        query = '''
            SELECT 
                OC as "Doc.compr.",
                OC_POS as "Pos.",
                CONVERT(VARCHAR, FECHA_OC, 103) as "Fe.entrega",
                OC_DES as "Material",
                CAST(CANTIDAD_X_INGRESAR as DECIMAL(15,2)) as "Por entrg.",
                UNIDAD_MEDIDA as "UMP",
                DATEDIFF(DAY, FECHA_ENTREGA, GETDATE()) as "Dias_vencidos",
                CASE 
                    WHEN FECHA_ESTIMADA_EXPEDICION IS NULL THEN 'PENDIENTE CONFIRMACION'
                    WHEN DATEDIFF(DAY, FECHA_ENTREGA, GETDATE()) > 0 THEN 'VENCIDO'
                    ELSE 'EN TIEMPO'
                END AS "Status"
            FROM PENDIENTE_ENTREGA_PROV 
            WHERE COD_PROV = ?
                AND ISNULL(VALOR_X_INGRESAR, 0) <> 0
            ORDER BY FECHA_OC DESC
        '''
        df = pd.read_sql_query(query, conn, params=[cod_prov])
        conn.close()
        return df

    @staticmethod
    def vars_para_template(cod_prov):
        df = CorreoServiceOutlook.dataframe_pendientes(cod_prov)
        fecha_actual = datetime.now().strftime('%d/%m/%Y')
        cantidad_oc = len(df.index) if df is not None else 0
        if df is not None and not df.empty:
            tabla_html = df.to_html(index=False)
            tabla_html = tabla_html.replace('<table border="1" class="dataframe">', '<table>')
            tabla_html = tabla_html.replace('<tr style="text-align: right;">', '<tr>')
        else:
            tabla_html = "<p>No hay órdenes pendientes para mostrar.</p>"
        return {
            'fecha_actual': fecha_actual,
            'cantidad_oc': cantidad_oc,
            'tabla_html': tabla_html
        }

    @staticmethod
    def render_with_vars(texto, mapping):
        """Reemplaza {var} y también {{var}} para tolerar ambas sintaxis."""
        if not texto:
            return ''
        import re
        # Si quieres soportar más variables, añádelas al patrón y al mapping
        pattern = re.compile(r'\{\{?(?P<key>nombre_proveedor|fecha_actual|cantidad_oc|tabla_html)\}?\}')
        def repl(m):
            key = m.group('key')
            return str(mapping.get(key, m.group(0)))
        return pattern.sub(repl, texto)
