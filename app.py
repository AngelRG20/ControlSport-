from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
import uuid
from datetime import datetime
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import io
import base64
from DataBase.database import execute_query
from flask_mail import Mail, Message
from itsdangerous import URLSafeTimedSerializer
from DataBase.config import Config
from email_utils import send_registration_email, send_password_reset_email

app = Flask(__name__)

app.config['SECRET_KEY'] = Config.SECRET_KEY
app.config['MAIL_SERVER'] = Config.MAIL_SERVER
app.config['MAIL_PORT'] = Config.MAIL_PORT
app.config['MAIL_USE_TLS'] = Config.MAIL_USE_TLS
app.config['MAIL_USE_SSL'] = Config.MAIL_USE_SSL
app.config['MAIL_USERNAME'] = Config.MAIL_USERNAME
app.config['MAIL_PASSWORD'] = Config.MAIL_PASSWORD
app.config['MAIL_DEFAULT_SENDER'] = Config.MAIL_DEFAULT_SENDER

mail = Mail(app)
s = URLSafeTimedSerializer(app.config['SECRET_KEY'])
# ==================== FUNCIONES AUXILIARES CON MYSQL ====================

def generar_codigo_curso(nombre):
    prefijo = nombre[:3].upper()
    numero = str(uuid.uuid4().int)[:4]
    return f"{prefijo}-{numero}"

def buscar_usuario_por_email(email):
    query = "SELECT * FROM usuarios WHERE correo = %s"
    return execute_query(query, (email,), fetch_one=True)

def buscar_usuario_por_id(user_id):
    query = "SELECT * FROM usuarios WHERE id_usuario = %s"
    return execute_query(query, (user_id,), fetch_one=True)

def buscar_cursos_entrenador(entrenador_id):
    query = "SELECT * FROM cursos WHERE id_entrenador = %s AND activo = TRUE ORDER BY fecha_creacion DESC"
    return execute_query(query, (entrenador_id,), fetch_all=True) or []

def buscar_cursos_alumno(alumno_id):
    query = """
        SELECT c.*, i.progreso, i.id_inscripcion
        FROM inscripciones i
        JOIN cursos c ON i.id_curso = c.id_curso
        WHERE i.id_alumno = %s AND i.estado = 'activa'
    """
    return execute_query(query, (alumno_id,), fetch_all=True) or []

def buscar_cursos_padre(padre_id):
    # Obtener hijos del padre
    query_hijos = """
        SELECT u.* FROM usuarios u
        JOIN relacion_padre_hijo r ON u.id_usuario = r.id_hijo
        WHERE r.id_padre = %s
    """
    hijos = execute_query(query_hijos, (padre_id,), fetch_all=True) or []
    
    cursos_del_padre = []
    for hijo in hijos:
        cursos_hijo = buscar_cursos_alumno(hijo['id_usuario'])
        for curso in cursos_hijo:
            # Verificar si el padre ya está inscrito como oyente
            query_padre_inscrito = """
                SELECT * FROM inscripciones_padres 
                WHERE id_padre = %s AND id_curso = %s AND estado = 'activa'
            """
            padre_inscrito = execute_query(query_padre_inscrito, (padre_id, curso['id_curso']), fetch_one=True)
            
            curso['hijo_nombre'] = hijo['nombre']
            curso['hijo_id'] = hijo['id_usuario']
            curso['padre_inscrito'] = padre_inscrito is not None
            cursos_del_padre.append(curso)
    
    return cursos_del_padre

def buscar_curso_por_codigo(codigo):
    query = "SELECT * FROM cursos WHERE codigo = %s"
    return execute_query(query, (codigo,), fetch_one=True)

def buscar_curso_por_id(id_curso):
    query = "SELECT * FROM cursos WHERE id_curso = %s"
    return execute_query(query, (id_curso,), fetch_one=True)

def obtener_mensajes_chat(usuario1_id, usuario2_id, curso_id=None):
    query = """
        SELECT * FROM mensajes 
        WHERE ((id_remitente = %s AND id_destinatario = %s) 
            OR (id_remitente = %s AND id_destinatario = %s))
    """
    params = [usuario1_id, usuario2_id, usuario2_id, usuario1_id]
    
    if curso_id:
        query += " AND id_curso = %s"
        params.append(curso_id)
    
    query += " ORDER BY fecha_envio ASC"
    
    return execute_query(query, tuple(params), fetch_all=True) or []


# ==================== RUTAS DE AUTENTICACIÓN ====================

@app.route("/")
def index():
    return render_template("login.html")

@app.route("/login", methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        correo = request.form.get('correo')
        password = request.form.get('password')
        
        usuario = buscar_usuario_por_email(correo)
        
        if usuario and usuario['contrasena'] == password:
            session['user_id'] = usuario['id_usuario']
            session['user_name'] = usuario['nombre']
            session['user_rol'] = usuario['rol']
            session['user_email'] = usuario['correo']
            
            flash(f'¡Bienvenido {usuario["nombre"]}!', 'success')
            
            if usuario['rol'] == 'Entrenador':
                return redirect(url_for('panel_entrenador'))
            elif usuario['rol'] == 'Alumno':
                return redirect(url_for('panel_alumno'))
            elif usuario['rol'] == 'Padre':
                return redirect(url_for('panel_padre'))
        else:
            flash('Usuario o contraseña incorrectos', 'error')
            return redirect(url_for('login'))
    
    return render_template("login.html")

@app.route("/registro")
def registro():
    return render_template("registro.html")

@app.route("/guardar_usuario", methods=['POST'])
def guardar_usuario():
    nombre = request.form.get('nombre')
    correo = request.form.get('correo')
    password = request.form.get('password')
    rol = request.form.get('rol')
    telefono = request.form.get('telefono', '')
    fecha_nacimiento = request.form.get('fecha_nacimiento', None)
    
    if not nombre or not correo or not password or not rol:
        flash("Los campos nombre, correo, contraseña y rol son obligatorios", "error")
        return redirect("/registro")
    
    if buscar_usuario_por_email(correo):
        flash("El correo ya está registrado. Intente con otro.", "error")
        return redirect("/registro")
    
    query = """
        INSERT INTO usuarios (nombre, correo, contrasena, rol, telefono, fecha_nacimiento)
        VALUES (%s, %s, %s, %s, %s, %s)
    """
    resultado = execute_query(query, (nombre, correo, password, rol, telefono, fecha_nacimiento))
    
    if resultado:
        send_registration_email(mail, correo, nombre)
        flash("Registro exitoso. Revisa tu correo para confirmar.", "success")
    else:
        flash("Error al registrar. Intenta nuevamente.", "error")
    
    return redirect("/")

@app.route("/logout")
def logout():
    session.clear()
    flash('Sesión cerrada correctamente', 'success')
    return redirect(url_for('login'))

# ==================== FUNCIONES PARA RECUPERACIÓN DE CONTRASEÑA ====================

def generate_token(email):
    """Genera un token seguro para restablecer contraseña"""
    return s.dumps(email, salt='password-reset')

def confirm_token(token, expiration=3600):
    """Verifica el token y devuelve el email si es válido"""
    try:
        email = s.loads(token, salt='password-reset', max_age=expiration)
        return email
    except:
        return None

# ==================== RECUPERACIÓN DE CONTRASEÑA ====================

@app.route('/reset_password_request', methods=['GET', 'POST'])
def reset_password_request():
    if request.method == 'POST':
        email = request.form.get('email')
        user = buscar_usuario_por_email(email)
        
        if user:
            token = generate_token(email)
            send_password_reset_email(mail, email, token)
            flash('Te hemos enviado un correo con las instrucciones.', 'success')
        else:
            flash('Si el correo está registrado, recibirás instrucciones.', 'success')
        
        return redirect(url_for('login'))
    
    return render_template('reset_password_request.html')

@app.route('/reset_password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    """Página para ingresar nueva contraseña (vía token)"""
    email = confirm_token(token)
    
    if not email:
        flash('El enlace ha expirado o es inválido. Solicita uno nuevo.', 'error')
        return redirect(url_for('reset_password_request'))
    
    if request.method == 'POST':
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        if password != confirm_password:
            flash('Las contraseñas no coinciden.', 'error')
            return redirect(url_for('reset_password', token=token))
        
        if len(password) < 6:
            flash('La contraseña debe tener al menos 6 caracteres.', 'error')
            return redirect(url_for('reset_password', token=token))
        
        # Actualizar contraseña en la base de datos
        query = "UPDATE usuarios SET contrasena = %s WHERE correo = %s"
        resultado = execute_query(query, (password, email))
        
        if resultado is not None:
            flash('Tu contraseña ha sido actualizada. Ahora puedes iniciar sesión.', 'success')
            return redirect(url_for('login'))
        else:
            flash('Error al actualizar la contraseña. Intenta nuevamente.', 'error')
    
    return render_template('reset_password.html', token=token)

# ==================== PANELES POR ROL ====================

@app.route("/panel_entrenador")
def panel_entrenador():
    if 'user_id' not in session:
        flash('Acceso no autorizado', 'error')
        return redirect(url_for('login'))
    
    if session['user_rol'] != 'Entrenador':
        flash('Acceso no autorizado para este rol', 'error')
        return redirect(url_for('login'))
    
    entrenador_id = session['user_id']
    mis_cursos = buscar_cursos_entrenador(entrenador_id)
    
    # Obtener solicitudes pendientes
    query_solicitudes = """
        SELECT s.*, c.nombre as curso_nombre, u.nombre as alumno_nombre
        FROM solicitudes_inscripcion s
        JOIN cursos c ON s.id_curso = c.id_curso
        JOIN usuarios u ON s.id_alumno = u.id_usuario
        WHERE c.id_entrenador = %s AND s.estado = 'pendiente'
        ORDER BY s.fecha_solicitud DESC
    """
    solicitudes_pendientes = execute_query(query_solicitudes, (entrenador_id,), fetch_all=True) or []
    
    return render_template("panel_entrenador.html", 
                         cursos=mis_cursos, 
                         solicitudes=solicitudes_pendientes,
                         usuario=session)

@app.route("/panel_alumno")
def panel_alumno():
    if 'user_id' not in session:
        flash('Acceso no autorizado', 'error')
        return redirect(url_for('login'))
    
    if session['user_rol'] != 'Alumno':
        flash('Acceso no autorizado para este rol', 'error')
        return redirect(url_for('login'))
    
    alumno_id = session['user_id']
    mis_cursos = buscar_cursos_alumno(alumno_id)
    
    return render_template("panel_alumno.html", 
                         cursos=mis_cursos,
                         usuario=session)

@app.route("/inscripcion")
def inscripcion():
    if 'user_id' not in session:
        flash('Acceso no autorizado', 'error')
        return redirect(url_for('login'))
    
    if session['user_rol'] not in ['Alumno', 'Padre']:
        flash('Acceso no autorizado para este rol', 'error')
        return redirect(url_for(f"panel_{session['user_rol'].lower()}"))
    
    return render_template("inscripcion.html", usuario=session)

@app.route("/panel_padre")
def panel_padre():
    if 'user_id' not in session:
        flash('Acceso no autorizado', 'error')
        return redirect(url_for('login'))
    
    if session['user_rol'] != 'Padre':
        flash('Acceso no autorizado para este rol', 'error')
        return redirect(url_for('login'))
    
    padre_id = session['user_id']
    cursos_hijos = buscar_cursos_padre(padre_id)
    
    return render_template("panel_padre.html",
                         cursos=cursos_hijos,
                         usuario=session)


# ==================== GESTIÓN DE CURSOS ====================

@app.route("/crear_curso", methods=['POST'])
def crear_curso():
    if 'user_id' not in session or session['user_rol'] != 'Entrenador':
        return jsonify({'error': 'No autorizado'}), 403
    
    data = request.get_json()
    
    codigo = generar_codigo_curso(data['nombre'])
    
    query = """
        INSERT INTO cursos (codigo, nombre, descripcion, horario, cupo_maximo, categoria, id_entrenador)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
    """
    resultado = execute_query(query, (
        codigo,
        data['nombre'],
        data['descripcion'],
        data['horario'],
        int(data['cupo']),
        data['categoria'],
        session['user_id']
    ))
    
    if resultado:
        return jsonify({
            'success': True,
            'curso': {'codigo': codigo, 'nombre': data['nombre']},
            'mensaje': f'Curso creado con código: {codigo}'
        })
    else:
        return jsonify({'error': 'Error al crear el curso'}), 500

@app.route("/agregar_material", methods=['POST'])
def agregar_material():
    if 'user_id' not in session or session['user_rol'] != 'Entrenador':
        return jsonify({'error': 'No autorizado'}), 403
    
    data = request.get_json()
    curso_id = data['curso_id']
    
    # Verificar que el curso pertenece al entrenador
    curso = buscar_curso_por_id(curso_id)
    if not curso or curso['id_entrenador'] != session['user_id']:
        return jsonify({'error': 'Curso no encontrado'}), 404
    
    query = """
        INSERT INTO materiales (id_curso, titulo, tipo, url, descripcion)
        VALUES (%s, %s, %s, %s, %s)
    """
    resultado = execute_query(query, (
        curso_id,
        data['titulo'],
        data['tipo'],
        data['url'],
        data.get('descripcion', '')
    ))
    
    if resultado:
        return jsonify({'success': True, 'mensaje': 'Material agregado'})
    else:
        return jsonify({'error': 'Error al agregar material'}), 500


# ==================== INSCRIPCIONES ====================

@app.route("/cursos_disponibles")
def cursos_disponibles():
    query = """
        SELECT c.*, 
               (SELECT COUNT(*) FROM inscripciones i WHERE i.id_curso = c.id_curso AND i.estado = 'activa') as inscritos,
               u.nombre as entrenador_nombre
        FROM cursos c
        JOIN usuarios u ON c.id_entrenador = u.id_usuario
        WHERE c.activo = TRUE
        ORDER BY c.fecha_creacion DESC
    """
    cursos = execute_query(query, fetch_all=True) or []
    
    cursos_disponibles = []
    for curso in cursos:
        inscritos = curso.get('inscritos', 0)
        if inscritos < curso['cupo_maximo']:
            curso['disponibles'] = curso['cupo_maximo'] - inscritos
            cursos_disponibles.append(curso)
    
    return jsonify(cursos_disponibles)

@app.route("/solicitar_inscripcion", methods=['POST'])
def solicitar_inscripcion():
    if 'user_id' not in session or session['user_rol'] != 'Alumno':
        return jsonify({'error': 'No autorizado'}), 403
    
    data = request.get_json()
    curso_id = data['curso_id']
    
    # Verificar si ya tiene solicitud pendiente
    query_verificar = """
        SELECT * FROM solicitudes_inscripcion 
        WHERE id_alumno = %s AND id_curso = %s AND estado = 'pendiente'
    """
    existe = execute_query(query_verificar, (session['user_id'], curso_id), fetch_one=True)
    
    if existe:
        return jsonify({'error': 'Ya tienes una solicitud pendiente'}), 400
    
    # Verificar si ya está inscrito
    query_inscrito = """
        SELECT * FROM inscripciones 
        WHERE id_alumno = %s AND id_curso = %s AND estado = 'activa'
    """
    inscrito = execute_query(query_inscrito, (session['user_id'], curso_id), fetch_one=True)
    
    if inscrito:
        return jsonify({'error': 'Ya estás inscrito en este curso'}), 400
    
    query_insert = """
        INSERT INTO solicitudes_inscripcion (id_alumno, id_curso)
        VALUES (%s, %s)
    """
    resultado = execute_query(query_insert, (session['user_id'], curso_id))
    
    if resultado:
        return jsonify({'success': True, 'mensaje': 'Solicitud enviada correctamente'})
    else:
        return jsonify({'error': 'Error al enviar la solicitud'}), 500

@app.route("/inscripcion_padre", methods=['POST'])
def inscripcion_padre():
    if 'user_id' not in session or session['user_rol'] != 'Padre':
        return jsonify({'error': 'No autorizado'}), 403
    
    data = request.get_json()
    curso_id = data['curso_id']
    hijo_id = data.get('hijo_id')
    
    # Verificar si ya está inscrito como oyente
    query_verificar = """
        SELECT * FROM inscripciones_padres 
        WHERE id_padre = %s AND id_curso = %s AND estado = 'activa'
    """
    existe = execute_query(query_verificar, (session['user_id'], curso_id), fetch_one=True)
    
    if existe:
        return jsonify({'error': 'Ya estás inscrito como oyente en este curso'}), 400
    
    query_insert = """
        INSERT INTO inscripciones_padres (id_padre, id_curso, id_hijo)
        VALUES (%s, %s, %s)
    """
    resultado = execute_query(query_insert, (session['user_id'], curso_id, hijo_id))
    
    if resultado:
        return jsonify({'success': True, 'mensaje': 'Inscripción como oyente exitosa'})
    else:
        return jsonify({'error': 'Error al inscribirse'}), 500

@app.route("/responder_solicitud", methods=['POST'])
def responder_solicitud():
    if 'user_id' not in session or session['user_rol'] != 'Entrenador':
        return jsonify({'error': 'No autorizado'}), 403
    
    data = request.get_json()
    solicitud_id = data['solicitud_id']
    accion = data['accion']
    
    if accion == 'aceptar':
        # Obtener la solicitud
        query_solicitud = """
            SELECT s.*, c.cupo_maximo, c.nombre as curso_nombre, c.id_entrenador, c.id_curso
            FROM solicitudes_inscripcion s
            JOIN cursos c ON s.id_curso = c.id_curso
            WHERE s.id_solicitud = %s
        """
        solicitud = execute_query(query_solicitud, (solicitud_id,), fetch_one=True)
        
        if not solicitud:
            return jsonify({'error': 'Solicitud no encontrada'}), 404
        
        # Verificar cupo
        query_inscritos = """
            SELECT COUNT(*) as total FROM inscripciones 
            WHERE id_curso = %s AND estado = 'activa'
        """
        inscritos = execute_query(query_inscritos, (solicitud['id_curso'],), fetch_one=True)
        
        if inscritos['total'] >= solicitud['cupo_maximo']:
            return jsonify({'error': 'El curso ha alcanzado su cupo máximo'}), 400
        
        # Crear inscripción
        query_inscripcion = """
            INSERT INTO inscripciones (id_alumno, id_curso)
            VALUES (%s, %s)
        """
        execute_query(query_inscripcion, (solicitud['id_alumno'], solicitud['id_curso']))
        
        # Actualizar solicitud
        query_update = """
            UPDATE solicitudes_inscripcion 
            SET estado = 'aceptada', fecha_respuesta = NOW()
            WHERE id_solicitud = %s
        """
        execute_query(query_update, (solicitud_id,))
        
        # Crear mensaje de bienvenida
        query_mensaje = """
            INSERT INTO mensajes (id_remitente, id_destinatario, id_curso, mensaje)
            VALUES (%s, %s, %s, %s)
        """
        mensaje_bienvenida = f'¡Bienvenido al curso {solicitud["curso_nombre"]}! Estamos emocionados de tenerte.'
        execute_query(query_mensaje, (session['user_id'], solicitud['id_alumno'], solicitud['id_curso'], mensaje_bienvenida))
        
    else:  # rechazar
        query_update = """
            UPDATE solicitudes_inscripcion 
            SET estado = 'rechazada', fecha_respuesta = NOW()
            WHERE id_solicitud = %s
        """
        execute_query(query_update, (solicitud_id,))
    
    return jsonify({'success': True})


# ==================== SISTEMA DE CHAT ====================

@app.route("/enviar_mensaje", methods=['POST'])
def enviar_mensaje():
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 403
    
    data = request.get_json()
    
    query = """
        INSERT INTO mensajes (id_remitente, id_destinatario, id_curso, mensaje)
        VALUES (%s, %s, %s, %s)
    """
    resultado = execute_query(query, (
        session['user_id'],
        data['destinatario_id'],
        data.get('curso_id'),
        data['mensaje']
    ))
    
    if resultado:
        return jsonify({'success': True})
    else:
        return jsonify({'error': 'Error al enviar mensaje'}), 500

@app.route("/obtener_mensajes")
def obtener_mensajes():
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 403
    
    otro_usuario_id = request.args.get('usuario_id')
    curso_id = request.args.get('curso_id', type=int)
    
    if not otro_usuario_id:
        return jsonify({'error': 'Falta usuario_id'}), 400
    
    mensajes = obtener_mensajes_chat(session['user_id'], otro_usuario_id, curso_id)
    
    # Marcar como leídos
    query_update = """
        UPDATE mensajes 
        SET leido = TRUE, fecha_leido = NOW()
        WHERE id_destinatario = %s AND id_remitente = %s AND leido = FALSE
    """
    execute_query(query_update, (session['user_id'], otro_usuario_id))
    
    return jsonify(mensajes)

@app.route("/mis_chats")
def mis_chats():
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 403
    
    user_id = session['user_id']
    user_rol = session['user_rol']
    
    if user_rol == 'Entrenador':
        query = """
            SELECT DISTINCT 
                u.id_usuario as usuario_id,
                u.nombre as usuario_nombre,
                u.rol as usuario_rol,
                c.id_curso as curso_id,
                c.nombre as curso_nombre,
                (SELECT mensaje FROM mensajes m2 
                 WHERE (m2.id_remitente = %s AND m2.id_destinatario = u.id_usuario)
                    OR (m2.id_remitente = u.id_usuario AND m2.id_destinatario = %s)
                 ORDER BY m2.fecha_envio DESC LIMIT 1) as ultimo_mensaje,
                (SELECT COUNT(*) FROM mensajes 
                 WHERE id_destinatario = %s AND id_remitente = u.id_usuario AND leido = FALSE) as no_leidos
            FROM cursos c
            JOIN inscripciones i ON c.id_curso = i.id_curso
            JOIN usuarios u ON i.id_alumno = u.id_usuario
            WHERE c.id_entrenador = %s AND i.estado = 'activa'
            
            UNION
            
            SELECT DISTINCT 
                u.id_usuario as usuario_id,
                u.nombre as usuario_nombre,
                u.rol as usuario_rol,
                c.id_curso as curso_id,
                c.nombre as curso_nombre,
                (SELECT mensaje FROM mensajes m2 
                 WHERE (m2.id_remitente = %s AND m2.id_destinatario = u.id_usuario)
                    OR (m2.id_remitente = u.id_usuario AND m2.id_destinatario = %s)
                 ORDER BY m2.fecha_envio DESC LIMIT 1) as ultimo_mensaje,
                (SELECT COUNT(*) FROM mensajes 
                 WHERE id_destinatario = %s AND id_remitente = u.id_usuario AND leido = FALSE) as no_leidos
            FROM cursos c
            JOIN inscripciones_padres ip ON c.id_curso = ip.id_curso
            JOIN usuarios u ON ip.id_padre = u.id_usuario
            WHERE c.id_entrenador = %s AND ip.estado = 'activa'
        """
        chats = execute_query(query, (user_id, user_id, user_id, user_id, user_id, user_id, user_id, user_id), fetch_all=True)
    
    elif user_rol == 'Alumno':
        query = """
            SELECT DISTINCT 
                u.id_usuario as usuario_id,
                u.nombre as usuario_nombre,
                u.rol as usuario_rol,
                c.id_curso as curso_id,
                c.nombre as curso_nombre,
                (SELECT mensaje FROM mensajes m2 
                 WHERE (m2.id_remitente = %s AND m2.id_destinatario = u.id_usuario)
                    OR (m2.id_remitente = u.id_usuario AND m2.id_destinatario = %s)
                 ORDER BY m2.fecha_envio DESC LIMIT 1) as ultimo_mensaje,
                (SELECT COUNT(*) FROM mensajes 
                 WHERE id_destinatario = %s AND id_remitente = u.id_usuario AND leido = FALSE) as no_leidos
            FROM inscripciones i
            JOIN cursos c ON i.id_curso = c.id_curso
            JOIN usuarios u ON c.id_entrenador = u.id_usuario
            WHERE i.id_alumno = %s AND i.estado = 'activa'
        """
        chats = execute_query(query, (user_id, user_id, user_id, user_id), fetch_all=True)
    
    else:  # Padre
        query = """
            SELECT DISTINCT 
                u.id_usuario as usuario_id,
                u.nombre as usuario_nombre,
                u.rol as usuario_rol,
                c.id_curso as curso_id,
                c.nombre as curso_nombre,
                (SELECT mensaje FROM mensajes m2 
                 WHERE (m2.id_remitente = %s AND m2.id_destinatario = u.id_usuario)
                    OR (m2.id_remitente = u.id_usuario AND m2.id_destinatario = %s)
                 ORDER BY m2.fecha_envio DESC LIMIT 1) as ultimo_mensaje,
                (SELECT COUNT(*) FROM mensajes 
                 WHERE id_destinatario = %s AND id_remitente = u.id_usuario AND leido = FALSE) as no_leidos
            FROM inscripciones_padres ip
            JOIN cursos c ON ip.id_curso = c.id_curso
            JOIN usuarios u ON c.id_entrenador = u.id_usuario
            WHERE ip.id_padre = %s AND ip.estado = 'activa'
        """
        chats = execute_query(query, (user_id, user_id, user_id, user_id), fetch_all=True)
    
    return jsonify(chats or [])

@app.route("/chat/<int:usuario_id>")
def chat(usuario_id):
    if 'user_id' not in session:
        flash('Acceso no autorizado', 'error')
        return redirect(url_for('login'))
    
    otro_usuario = buscar_usuario_por_id(usuario_id)
    if not otro_usuario:
        flash('Usuario no encontrado', 'error')
        return redirect(url_for(f"panel_{session['user_rol'].lower()}"))
    
    curso_id = request.args.get('curso', type=int)
    curso = buscar_curso_por_id(curso_id) if curso_id else None
    
    return render_template("chat.html",
                         usuario=session,
                         otro_usuario=otro_usuario,
                         curso=curso)


# ==================== ESTADÍSTICAS DEPORTIVAS ====================

@app.route("/estadisticas")
def estadisticas():
    if 'user_id' not in session or session['user_rol'] != 'Entrenador':
        flash('Acceso no autorizado', 'error')
        return redirect(url_for('login'))
    
    entrenador_id = session['user_id']
    mis_cursos = buscar_cursos_entrenador(entrenador_id)
    
    return render_template("estadisticas.html", 
                         cursos=mis_cursos,
                         usuario=session)

@app.route("/api/alumnos_curso/<int:curso_id>")
def api_alumnos_curso(curso_id):
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 403
    
    curso = buscar_curso_por_id(curso_id)
    if not curso or curso['id_entrenador'] != session['user_id']:
        return jsonify({'error': 'No autorizado'}), 403
    
    query = """
        SELECT u.id_usuario as id, u.nombre, u.correo as email
        FROM inscripciones i
        JOIN usuarios u ON i.id_alumno = u.id_usuario
        WHERE i.id_curso = %s AND i.estado = 'activa'
        ORDER BY u.nombre ASC
    """
    alumnos = execute_query(query, (curso_id,), fetch_all=True) or []
    
    return jsonify(alumnos)

@app.route("/api/registrar_imc", methods=['POST'])
def api_registrar_imc():
    if 'user_id' not in session or session['user_rol'] != 'Entrenador':
        return jsonify({'error': 'No autorizado'}), 403
    
    data = request.get_json()
    
    altura = data['altura']
    peso = data['peso']
    
    query = """
        INSERT INTO datos_fisicos (id_alumno, id_curso, altura, peso, fecha_registro, registrado_por)
        VALUES (%s, %s, %s, %s, %s, %s)
    """
    resultado = execute_query(query, (
        data['id_alumno'],
        data['curso_id'],
        altura,
        peso,
        data['fecha'],
        session['user_id']
    ))
    
    if resultado:
        imc = round(peso / (altura * altura), 2)
        return jsonify({'success': True, 'imc': imc})
    else:
        return jsonify({'error': 'Error al registrar'}), 500

@app.route("/api/registrar_asistencia", methods=['POST'])
def api_registrar_asistencia():
    if 'user_id' not in session or session['user_rol'] != 'Entrenador':
        return jsonify({'error': 'No autorizado'}), 403
    
    data = request.get_json()
    
    for asist in data['asistencias']:
        query = """
            INSERT INTO asistencias (id_alumno, id_curso, fecha, presente, observacion, registrado_por)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE presente = VALUES(presente), observacion = VALUES(observacion)
        """
        execute_query(query, (
            asist['id_alumno'],
            data['curso_id'],
            data['fecha'],
            asist['presente'],
            asist.get('observacion', ''),
            session['user_id']
        ))
    
    return jsonify({'success': True})

@app.route("/api/registrar_tiempo", methods=['POST'])
def api_registrar_tiempo():
    if 'user_id' not in session or session['user_rol'] != 'Entrenador':
        return jsonify({'error': 'No autorizado'}), 403
    
    data = request.get_json()
    
    query = """
        INSERT INTO registros_tiempos (id_alumno, id_curso, fecha, tipo_prueba, tiempo_segundos, observacion, registrado_por)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
    """
    resultado = execute_query(query, (
        data['id_alumno'],
        data['curso_id'],
        data['fecha'],
        data['tipo_prueba'],
        data['tiempo_segundos'],
        data.get('observacion', ''),
        session['user_id']
    ))
    
    if resultado:
        return jsonify({'success': True})
    else:
        return jsonify({'error': 'Error al registrar'}), 500

@app.route("/api/registrar_puntaje", methods=['POST'])
def api_registrar_puntaje():
    if 'user_id' not in session or session['user_rol'] != 'Entrenador':
        return jsonify({'error': 'No autorizado'}), 403
    
    data = request.get_json()
    
    query = """
        INSERT INTO registros_puntajes (id_alumno, id_curso, fecha, tipo_deporte, partido, goles_encestos, asistencias, minutos_jugados, observacion, registrado_por)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    resultado = execute_query(query, (
        data['id_alumno'],
        data['curso_id'],
        data['fecha'],
        data['tipo_deporte'],
        data.get('partido', ''),
        data['goles_encestos'],
        data.get('asistencias', 0),
        data.get('minutos_jugados', 0),
        data.get('observacion', ''),
        session['user_id']
    ))
    
    if resultado:
        return jsonify({'success': True})
    else:
        return jsonify({'error': 'Error al registrar'}), 500

@app.route("/api/compartir_estadistica", methods=['POST'])
def api_compartir_estadistica():
    if 'user_id' not in session or session['user_rol'] != 'Entrenador':
        return jsonify({'error': 'No autorizado'}), 403
    
    data = request.get_json()
    curso_id = data['curso_id']
    tipo_estadistica = data['tipo_estadistica']
    
    query = """
        INSERT INTO estadisticas_compartidas (id_curso, tipo_estadistica)
        VALUES (%s, %s)
        ON DUPLICATE KEY UPDATE fecha_compartida = NOW()
    """
    resultado = execute_query(query, (curso_id, tipo_estadistica))
    
    if resultado:
        return jsonify({'success': True})
    else:
        return jsonify({'error': 'Error al compartir'}), 500

@app.route("/api/obtener_grafico")
def api_obtener_grafico():
    if 'user_id' not in session:
        return jsonify({'error': 'No autorizado'}), 403
    
    tipo = request.args.get('tipo')
    curso_id = request.args.get('curso_id', type=int)
    id_alumno = request.args.get('id_alumno')
    
    plt.style.use('seaborn-v0_8-darkgrid')
    
    if tipo == 'IMC':
        if id_alumno:
            query = "SELECT * FROM datos_fisicos WHERE id_curso = %s AND id_alumno = %s ORDER BY fecha_registro ASC"
            datos = execute_query(query, (curso_id, id_alumno), fetch_all=True) or []
        else:
            query = "SELECT * FROM datos_fisicos WHERE id_curso = %s ORDER BY fecha_registro ASC"
            datos = execute_query(query, (curso_id,), fetch_all=True) or []
        
        fig, ax = plt.subplots(figsize=(10, 6))
        
        if id_alumno and datos:
            alumno = buscar_usuario_por_id(id_alumno)
            fechas = [d['fecha_registro'] for d in datos]
            imcs = [float(d['imc']) for d in datos]
            ax.plot(fechas, imcs, marker='o', linewidth=2, markersize=8, color='#8a2be2')
            ax.set_title(f'Evolución IMC - {alumno["nombre"]}')
            ax.set_xlabel('Fecha')
            ax.set_ylabel('IMC')
            ax.axhline(y=18.5, color='green', linestyle='--', label='Bajo peso límite')
            ax.axhline(y=25, color='orange', linestyle='--', label='Normal límite')
            ax.axhline(y=30, color='red', linestyle='--', label='Obesidad límite')
            ax.legend()
            ax.grid(True, alpha=0.3)
            ax.set_ylim(0, 40)
        else:
            ax.text(0.5, 0.5, 'No hay datos suficientes para mostrar el gráfico', 
                   ha='center', va='center', transform=ax.transAxes, fontsize=14, color='#888')
        
    elif tipo == 'Asistencia':
        if id_alumno:
            query = "SELECT * FROM asistencias WHERE id_curso = %s AND id_alumno = %s ORDER BY fecha ASC"
            datos = execute_query(query, (curso_id, id_alumno), fetch_all=True) or []
        else:
            query = "SELECT * FROM asistencias WHERE id_curso = %s ORDER BY fecha ASC"
            datos = execute_query(query, (curso_id,), fetch_all=True) or []
        
        fig, ax = plt.subplots(figsize=(10, 6))
        
        if datos and id_alumno:
            alumno = buscar_usuario_por_id(id_alumno)
            fechas = [d['fecha'].strftime('%Y-%m-%d') if hasattr(d['fecha'], 'strftime') else str(d['fecha']) for d in datos]
            presentes = [1 if d['presente'] else 0 for d in datos]
            colors = ['#28a745' if p else '#dc3545' for p in presentes]
            ax.bar(fechas, presentes, color=colors)
            ax.set_title(f'Asistencia - {alumno["nombre"]}')
            ax.set_ylabel('Asistencia (1=Presente, 0=Ausente)')
            ax.set_ylim(-0.1, 1.1)
            ax.grid(True, alpha=0.3)
        else:
            ax.text(0.5, 0.5, 'Selecciona un alumno para ver su asistencia', 
                   ha='center', va='center', transform=ax.transAxes, fontsize=14, color='#888')
        
    elif tipo == 'Tiempos':
        if id_alumno:
            query = "SELECT * FROM registros_tiempos WHERE id_curso = %s AND id_alumno = %s ORDER BY fecha ASC"
            datos = execute_query(query, (curso_id, id_alumno), fetch_all=True) or []
        else:
            datos = []
        
        fig, ax = plt.subplots(figsize=(10, 6))
        
        if datos and id_alumno:
            alumno = buscar_usuario_por_id(id_alumno)
            pruebas = {}
            for d in datos:
                if d['tipo_prueba'] not in pruebas:
                    pruebas[d['tipo_prueba']] = []
                pruebas[d['tipo_prueba']].append(float(d['tiempo_segundos']))
            
            nombres_pruebas = list(pruebas.keys())
            mejores_tiempos = [min(pruebas[p]) for p in nombres_pruebas]
            
            ax.bar(nombres_pruebas, mejores_tiempos, color='#8a2be2')
            ax.set_title(f'Mejores Tiempos - {alumno["nombre"]}')
            ax.set_ylabel('Tiempo (segundos)')
            ax.grid(True, alpha=0.3)
            
            for bar, val in zip(ax.patches, mejores_tiempos):
                ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.5, 
                       f'{val:.2f}s', ha='center', va='bottom')
        else:
            ax.text(0.5, 0.5, 'No hay registros de tiempos', 
                   ha='center', va='center', transform=ax.transAxes, fontsize=14, color='#888')
        
    elif tipo == 'Puntajes':
        if id_alumno:
            query = "SELECT * FROM registros_puntajes WHERE id_curso = %s AND id_alumno = %s ORDER BY fecha ASC"
            datos = execute_query(query, (curso_id, id_alumno), fetch_all=True) or []
        else:
            datos = []
        
        fig, ax = plt.subplots(figsize=(10, 6))
        
        if datos and id_alumno:
            alumno = buscar_usuario_por_id(id_alumno)
            fechas = [d['fecha'].strftime('%Y-%m-%d') if hasattr(d['fecha'], 'strftime') else str(d['fecha']) for d in datos]
            goles = [d['goles_encestos'] for d in datos]
            
            ax.bar(fechas, goles, color='#ffc107')
            ax.set_title(f'Goles/Encestos - {alumno["nombre"]}')
            ax.set_ylabel('Cantidad')
            ax.grid(True, alpha=0.3)
            
            if goles:
                promedio = sum(goles) / len(goles)
                ax.axhline(y=promedio, color='red', linestyle='--', label=f'Promedio: {promedio:.2f}')
                ax.legend()
        else:
            ax.text(0.5, 0.5, 'No hay registros de puntajes', 
                   ha='center', va='center', transform=ax.transAxes, fontsize=14, color='#888')
    
    buf = io.BytesIO()
    plt.tight_layout()
    plt.savefig(buf, format='png', dpi=100, bbox_inches='tight')
    buf.seek(0)
    imagen_base64 = base64.b64encode(buf.getvalue()).decode('utf-8')
    plt.close()
    
    return jsonify({'imagen': imagen_base64})


if __name__ == "__main__":
    app.run(debug=True, port=5000)