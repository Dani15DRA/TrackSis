# logging_config.py
import logging
import os
from datetime import datetime

def setup_security_logging():
    # Crear directorio de logs si no existe
    if not os.path.exists('logs'):
        os.makedirs('logs')
    
    # Configurar logger de seguridad
    security_logger = logging.getLogger('security')
    security_logger.setLevel(logging.INFO)
    
    # File handler para logs de seguridad
    log_file = f'logs/security_{datetime.now().strftime("%Y%m")}.log'
    file_handler = logging.FileHandler(log_file)
    file_handler.setLevel(logging.INFO)
    
    # Formato del log
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    file_handler.setFormatter(formatter)
    
    security_logger.addHandler(file_handler)
    
    return security_logger