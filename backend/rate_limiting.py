# rate_limiting.py
from flask import request, jsonify
import time
from functools import wraps
from collections import defaultdict

class RateLimiter:
    def __init__(self):
        self.requests = defaultdict(list)
    
    def limit(self, max_requests=100, window_seconds=900):
        def decorator(f):
            @wraps(f)
            def decorated_function(*args, **kwargs):
                # Usar IP o user ID como clave
                identifier = request.remote_addr
                if hasattr(request, 'user'):
                    identifier = request.user.get('id', identifier)
                
                now = time.time()
                window_start = now - window_seconds
                
                # Limpiar requests antiguos
                self.requests[identifier] = [
                    req_time for req_time in self.requests[identifier] 
                    if req_time > window_start
                ]
                
                # Verificar límite
                if len(self.requests[identifier]) >= max_requests:
                    return jsonify({
                        'error': 'Too many requests',
                        'retry_after': int(window_seconds - (now - self.requests[identifier][0]))
                    }), 429
                
                # Registrar request
                self.requests[identifier].append(now)
                
                return f(*args, **kwargs)
            return decorated_function
        return decorator

rate_limiter = RateLimiter()