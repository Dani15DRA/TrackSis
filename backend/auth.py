# auth.py - Versión con mejor debugging
import jwt
import requests
from functools import wraps
from flask import request, jsonify, current_app
from config import Config
import logging

# Configurar logging de seguridad
security_logger = logging.getLogger('security')

class SecurityManager:
    def __init__(self):
        self.role_mapping = {
            'admin': ['admin', 'supervisor'],
            'user': ['user', 'viewer'],
            'approver': ['approver', 'manager']
        }
    
    def verify_token(self, f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            token = request.headers.get('Authorization')
            if not token:
                security_logger.warning(f'Intento de acceso sin token: {request.remote_addr}')
                return jsonify({'error': 'Token required'}), 401
            
            try:
                # Remover 'Bearer ' del token
                if token.startswith('Bearer '):
                    token = token[7:]
                
                # Verificar token con Microsoft Graph
                headers = {'Authorization': f'Bearer {token}'}
                response = requests.get(
                    'https://graph.microsoft.com/v1.0/me', 
                    headers=headers,
                    timeout=10
                )
                
                if response.status_code != 200:
                    security_logger.warning(f'Token inválido desde IP: {request.remote_addr}')
                    return jsonify({'error': 'Invalid token'}), 401
                
                user_info = response.json()
                request.user = user_info
                
                # Log de acceso exitoso
                security_logger.info(f'Usuario {user_info.get("userPrincipalName")} accedió a {request.path}')
                
            except requests.Timeout:
                security_logger.error('Timeout en verificación de token')
                return jsonify({'error': 'Token verification timeout'}), 503
            except Exception as e:
                security_logger.error(f'Error en verificación de token: {str(e)}')
                return jsonify({'error': 'Token verification failed'}), 401
                
            return f(*args, **kwargs)
        return decorated_function

    def get_user_roles(self, access_token):
        """Obtener roles del usuario desde Azure AD - Versión con fallback"""
        try:
            headers = {'Authorization': f'Bearer {access_token}'}
            
            # Obtener información del usuario
            user_response = requests.get('https://graph.microsoft.com/v1.0/me', headers=headers, timeout=10)
            if user_response.status_code == 200:
                user_info = user_response.json()
                user_email = user_info.get('userPrincipalName', '')
                
                # DEBUG: Log para ver qué usuario está accediendo
                print(f"🔍 DEBUG: Obteniendo roles para usuario: {user_email}")
            
            # Intentar obtener grupos del usuario
            url = 'https://graph.microsoft.com/v1.0/me/memberOf'
            response = requests.get(url, headers=headers, timeout=10)
            
            roles = ['user']  # Rol por defecto
            
            if response.status_code == 200:
                groups = response.json().get('value', [])
                
                # DEBUG: Log todos los grupos del usuario
                group_names = [g.get('displayName', '') for g in groups]
                print(f"🔍 DEBUG: Grupos encontrados para {user_email}: {group_names}")
                
                # Mapear grupos de Azure AD a roles de aplicación
                for group in groups:
                    group_name = group.get('displayName', '').lower()
                    
                    # Mapeo de grupos a roles
                    if any(admin_word in group_name for admin_word in ['admin', 'administrator']):
                        roles.append('admin')
                    elif any(approver_word in group_name for approver_word in ['approver', 'manager', 'supervisor']):
                        roles.append('approver')
                    elif any(user_word in group_name for user_word in ['user', 'viewer', 'empleado']):
                        roles.append('user')
                
                # Remover duplicados
                roles = list(set(roles))
                
                # DEBUG: Log roles asignados
                print(f"🔍 DEBUG: Roles asignados para {user_email}: {roles}")
                
            else:
                print(f"⚠️  WARNING: No se pudieron obtener grupos. Status: {response.status_code}")
                # Si no se pueden obtener grupos, asignar 'user' por defecto
                roles = ['user']
                
        except Exception as e:
            print(f"❌ ERROR obteniendo roles: {str(e)}")
            # En caso de error, asignar 'user' por defecto
            roles = ['user']
        
        return roles

    def require_role(self, required_role):
        """Decorator para requerir un rol específico"""
        def decorator(f):
            @wraps(f)
            def decorated_function(*args, **kwargs):
                token = request.headers.get('Authorization', '').replace('Bearer ', '')
                user_roles = self.get_user_roles(token)
                
                # DEBUG: Log para troubleshooting
                user_email = getattr(request, 'user', {}).get('userPrincipalName', 'Unknown')
                print(f"🔍 DEBUG: Verificando rol - Usuario: {user_email}, Roles: {user_roles}, Requerido: {required_role}")
                
                if required_role not in user_roles:
                    print(f"🚫 ACCESO DENEGADO: Usuario {user_email} no tiene rol {required_role}. Roles actuales: {user_roles}")
                    return jsonify({'error': 'Insufficient permissions'}), 403
                
                print(f"✅ ACCESO PERMITIDO: Usuario {user_email} tiene rol {required_role}")
                return f(*args, **kwargs)
            return decorated_function
        return decorator

    def require_roles(self, required_roles):
        """Decorator para requerir múltiples roles (al menos uno)"""
        def decorator(f):
            @wraps(f)
            def decorated_function(*args, **kwargs):
                token = request.headers.get('Authorization', '').replace('Bearer ', '')
                user_roles = self.get_user_roles(token)
                
                # Verificar si el usuario tiene al menos uno de los roles requeridos
                has_required_role = any(role in user_roles for role in required_roles)
                
                # DEBUG: Log para troubleshooting
                user_email = getattr(request, 'user', {}).get('userPrincipalName', 'Unknown')
                print(f"🔍 DEBUG: Verificando roles - Usuario: {user_email}, Roles: {user_roles}, Requeridos: {required_roles}, Resultado: {has_required_role}")
                
                if not has_required_role:
                    print(f"🚫 ACCESO DENEGADO: Usuario {user_email} no tiene ninguno de los roles {required_roles}. Roles actuales: {user_roles}")
                    return jsonify({'error': 'Insufficient permissions'}), 403
                
                print(f"✅ ACCESO PERMITIDO: Usuario {user_email} tiene al menos uno de los roles {required_roles}")
                return f(*args, **kwargs)
            return decorated_function
        return decorator

# Instancia global del manager de seguridad
security = SecurityManager()

# Funciones de compatibilidad para importaciones existentes
verify_token = security.verify_token
require_role = security.require_role
get_user_roles = security.get_user_roles