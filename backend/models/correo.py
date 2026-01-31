import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from database.connection import get_db_connection
from config import Config
import os
from datetime import datetime
import pandas as pd
import numpy as np

class CorreoService:
    
    @staticmethod
    def get_proveedores_pendientes():
        """Obtener proveedores con órdenes pendientes de confirmación"""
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
        """Obtener correos de analistas relacionados con el proveedor (similar a tu RPA)"""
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
        correos_fijos = ['daniela.angulo@sider.com.pe', 'junemy.escobedo@sider.com.pe', 'heyla.huaman@sider.com.pe']
        correos_analistas.update(correos_fijos)
        
        return ';'.join(correos_analistas) if correos_analistas else ''

    @staticmethod
    def generar_excel_mejorado(cod_prov, proveedor_nombre):
        """Generar Excel con formato similar a tu RPA"""
        conn = get_db_connection()
        
        query = '''
        SELECT 
            OC as "Doc.compr.",
            OC_POS as "Pos.",
            FECHA_OC as "Fe.entrega",
            OC_DES as "Material",
            OC_DES as "Texto breve",
            CANTIDAD_X_INGRESAR as "Por entrg.",
            UNIDAD_MEDIDA as "UMP",
            DES_PROV as "Proveedor/Centro suministrador",
            DATEDIFF(DAY, FECHA_ENTREGA, GETDATE()) as "Dias_vencidos",
            CASE 
                WHEN FECHA_ESTIMADA_EXPEDICION IS NULL THEN 'PENDIENTE CONFIRMACION'
                WHEN DATEDIFF(DAY, FECHA_ENTREGA, GETDATE()) > 0 THEN 'VENCIDO'
                ELSE 'EN TIEMPO'
            END AS "Status",
            CASE 
                WHEN DATEDIFF(DAY, FECHA_ENTREGA, GETDATE()) > 30 THEN 'ALTA'
                WHEN DATEDIFF(DAY, FECHA_ENTREGA, GETDATE()) > 15 THEN 'MEDIA'
                ELSE 'BAJA'
            END AS "RUPTURA",
            GRUPO_COMPRA as "Correo Analista"
        FROM PENDIENTE_ENTREGA_PROV 
        WHERE COD_PROV = ?
            AND ISNULL(VALOR_X_INGRESAR, 0) <> 0
        ORDER BY FECHA_OC DESC
        '''
        
        df = pd.read_sql_query(query, conn, params=[cod_prov])
        conn.close()
        
        # Aplicar formato similar a tu RPA
        if not df.empty:
            df['Proveedor/Centro suministrador'] = df['Proveedor/Centro suministrador'].str.slice(11)
        
        # Crear directorio
        uploads_dir = 'uploads/excel'
        if not os.path.exists(uploads_dir):
            os.makedirs(uploads_dir)
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f'ordenes_pendientes_{cod_prov}_{timestamp}.xlsx'
        file_path = os.path.join(uploads_dir, filename)
        
        # Generar Excel con formato mejorado
        CorreoService.generar_excel_con_formato(df, file_path, proveedor_nombre)
        
        return file_path

    @staticmethod
    def generar_excel_con_formato(df, ruta_archivo, proveedor_nombre):
        """Generar Excel con formato similar a tu RPA usando xlsxwriter"""
        try:
            import xlsxwriter
            
            # Crear workbook
            workbook = xlsxwriter.Workbook(ruta_archivo)
            worksheet = workbook.add_worksheet(name='Data')
            
            # Formatos (similar a tu RPA)
            formato_encabezado = workbook.add_format({
                'bold': 1, 
                'font_size': 9    
            })

            formato_titulo = workbook.add_format({
                'bold': 1,
                'align': 'center',
                'valign': 'vcenter',
                'font_size': 16,
                'text_wrap': True
            })
            
            formato_titulo2 = workbook.add_format({
                'bold': 1,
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
            
            formato_cabecera2 = workbook.add_format({
                'bold': 1,
                'border': 1,
                'align': 'center',
                'valign': 'vcenter',
                'fg_color': '#FF0000',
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

            # Escribir encabezados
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
                        elif col_num == 8 and col_data > 0:  # Días vencidos
                            worksheet.write(row_num + 7, col_num + 1, col_data, formato_celdas2)
                        elif col_num == 9 and col_data == 'VENCIDO':  # Status
                            worksheet.write(row_num + 7, col_num + 1, col_data, formato_celdas2)
                        else:
                            worksheet.write(row_num + 7, col_num + 1, col_data, formato_celdas)

            # Ajustar tamaños de columnas
            worksheet.set_column('B:B', 15)
            worksheet.set_column('C:C', 15)
            worksheet.set_column('D:E', 25)
            worksheet.set_column('F:F', 40)
            worksheet.set_column('G:H', 15)
            worksheet.set_column('I:I', 40)
            worksheet.set_column('J:J', 20)
            worksheet.set_column('K:K', 15)
            worksheet.set_column('L:M', 20)

            # Ajustar alturas de filas
            for row_number in range(7, len(data) + 7 + 1):
                worksheet.set_row(row_number, 40)

            # Títulos
            worksheet.merge_range('B5:M5', 'Órdenes de compra pendientes de entrega', formato_titulo)
            worksheet.merge_range('B6:M6', 'Proveedor: {}'.format(proveedor_nombre), formato_titulo2)

            worksheet.hide_gridlines(2)
            workbook.close()
            
        except ImportError:
            # Fallback a pandas si xlsxwriter no está disponible
            with pd.ExcelWriter(ruta_archivo, engine='openpyxl') as writer:
                df.to_excel(writer, sheet_name='Ordenes Pendientes', index=False)

    @staticmethod
    def generar_html_personalizado(proveedor_nombre, datos_html):
        """Generar HTML personalizado similar a tu RPA"""
        html_template = """
        <html>
        <head>

        </head>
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
            <p style="font-size: 12pt;  serif; color: #003a70;">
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
    def enviar_correo_proveedor(cod_prov, asunto=None, mensaje=None, adjuntos=[], es_prueba=False, incluir_analistas=True):
        """Enviar correo a un proveedor específico con funcionalidades del RPA"""
        try:
            # Obtener datos del proveedor
            proveedor_info = CorreoService.get_info_proveedor(cod_prov)
            if not proveedor_info:
                raise Exception('Proveedor no encontrado')
            
            # Obtener correos de analistas si está configurado
            copia = ""
            if incluir_analistas:
                copia = CorreoService.obtener_correos_analistas(cod_prov)
            
            # Configurar servidor SMTP
            server = smtplib.SMTP(Config.SMTP_SERVER, Config.SMTP_PORT)
            server.starttls()
            server.login(Config.SMTP_USERNAME, Config.SMTP_PASSWORD)
            
            # Crear mensaje
            msg = MIMEMultipart()
            msg['From'] = Config.EMAIL_FROM
            msg['To'] = proveedor_info['EMAIL'] if not es_prueba else Config.EMAIL_TEST
            
            if es_prueba:
                msg['Subject'] = f"[PRUEBA] {asunto}"
                # En modo prueba, enviar copia al email de prueba también
                if copia:
                    msg['CC'] = Config.EMAIL_TEST
            else:
                msg['Subject'] = asunto
                if copia:
                    msg['CC'] = copia
            
            # Agregar cuerpo del mensaje
            msg.attach(MIMEText(mensaje, 'html'))
            
            # Agregar adjuntos
            for adjunto in adjuntos:
                if os.path.exists(adjunto):
                    with open(adjunto, 'rb') as f:
                        part = MIMEApplication(f.read(), Name=os.path.basename(adjunto))
                    part['Content-Disposition'] = f'attachment; filename="{os.path.basename(adjunto)}"'
                    msg.attach(part)
            
            # Enviar correo
            if es_prueba:
                destinatarios = [Config.EMAIL_TEST]
                if copia:
                    destinatarios.append(Config.EMAIL_TEST)
            else:
                destinatarios = [proveedor_info['EMAIL']]
                if copia:
                    destinatarios.extend(copia.split(';'))
            
            server.send_message(msg)
            server.quit()
            
            # Registrar envío en la base de datos
            CorreoService.registrar_envio(cod_prov, es_prueba)
            
            return {
                'enviado': True,
                'proveedor': proveedor_info['DES_PROV'],
                'email': proveedor_info['EMAIL'],
                'copia_analistas': copia,
                'modo': 'prueba' if es_prueba else 'producción',
                'fecha': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }
            
        except Exception as e:
            raise Exception(f'Error enviando correo: {str(e)}')
    
    @staticmethod
    def registrar_envio(cod_prov, es_prueba):
        """Registrar el envío del correo en la base de datos"""
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            IF NOT EXISTS (SELECT * FROM sysobjects WHERE name='HISTORICO_CORREOS' AND xtype='U')
            CREATE TABLE HISTORICO_CORREOS (
                ID INT IDENTITY(1,1) PRIMARY KEY,
                COD_PROV NVARCHAR(50),
                FECHA_ENVIO DATETIME DEFAULT GETDATE(),
                MODO NVARCHAR(20),
                ESTADO NVARCHAR(20),
                DESTINATARIOS NVARCHAR(1000)
            )
        ''')
        
        cursor.execute('''
            INSERT INTO HISTORICO_CORREOS (COD_PROV, MODO, ESTADO) 
            VALUES (?, ?, 'ENVIADO')
        ''', cod_prov, 'PRUEBA' if es_prueba else 'PRODUCCION')
        
        conn.commit()
        cursor.close()
        conn.close()