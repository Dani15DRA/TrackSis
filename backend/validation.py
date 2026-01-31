# validation.py
from functools import wraps
from flask import request, jsonify
import re

def validate_input(schema=None):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            errors = []
            
            # Validaciones básicas para todos los endpoints
            if request.method in ['POST', 'PUT']:
                data = request.get_json() or {}
                
                # Prevenir inyección SQL básica
                sql_keywords = ['SELECT', 'INSERT', 'DELETE', 'UPDATE', 'DROP', 'UNION']
                for key, value in data.items():
                    if isinstance(value, str):
                        if any(keyword in value.upper() for keyword in sql_keywords):
                            errors.append(f'Caracteres no permitidos en campo {key}')
                
                # Validar emails si existen
                if 'email' in data and data['email']:
                    email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
                    if not re.match(email_regex, data['email']):
                        errors.append('Formato de email inválido')
            
            if errors:
                return jsonify({'errors': errors}), 400
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator