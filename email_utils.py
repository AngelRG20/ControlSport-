from flask_mail import Message

def send_email(mail, subject, recipients, text_body, html_body):
    """Función genérica para enviar un correo electrónico"""
    try:
        msg = Message(subject, recipients=recipients)
        msg.body = text_body
        msg.html = html_body
        mail.send(msg)
        return True
    except Exception as e:
        print(f"Error al enviar correo: {e}")
        return False

def send_registration_email(mail, user_email, user_name):
    """Envía un correo de bienvenida al registrarse"""
    html_body = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
    </head>
    <body style="font-family: Arial, sans-serif; background-color: #f4f4f4; margin: 0; padding: 20px;">
        <div style="max-width: 600px; margin: 0 auto; background-color: #ffffff; border-radius: 10px; padding: 30px; box-shadow: 0 2px 10px rgba(0,0,0,0.1);">
            <div style="text-align: center; margin-bottom: 30px;">
                <h1 style="color: #6a0dad; margin: 10px 0;">¡Bienvenido a ControlSport!</h1>
            </div>
            <p style="color: #333; font-size: 16px; line-height: 1.5;">Hola <strong>{user_name}</strong>,</p>
            <p style="color: #333; font-size: 16px; line-height: 1.5;">Tu registro ha sido exitoso. Ahora puedes iniciar sesión y comenzar a usar la plataforma.</p>
            <div style="text-align: center; margin: 30px 0;">
                <a href="http://localhost:5000/login" style="background-color: #8a2be2; color: white; padding: 12px 30px; text-decoration: none; border-radius: 5px; font-weight: bold;">Iniciar Sesión</a>
            </div>
            <hr style="border: none; border-top: 1px solid #eee; margin: 20px 0;">
            <p style="color: #999; font-size: 12px; text-align: center;">© 2024 ControlSport - Tu plataforma deportiva</p>
        </div>
    </body>
    </html>
    """
    text_body = f"¡Bienvenido a ControlSport, {user_name}! Tu registro ha sido exitoso. Puedes iniciar sesión en: http://localhost:5000/login"
    
    return send_email(mail, "¡Bienvenido a ControlSport!", [user_email], text_body, html_body)

def send_password_reset_email(mail, user_email, token):
    """Envía un correo para restablecer la contraseña"""
    reset_url = f"http://localhost:5000/reset_password/{token}"
    
    html_body = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
    </head>
    <body style="font-family: Arial, sans-serif; background-color: #f4f4f4; margin: 0; padding: 20px;">
        <div style="max-width: 600px; margin: 0 auto; background-color: #ffffff; border-radius: 10px; padding: 30px; box-shadow: 0 2px 10px rgba(0,0,0,0.1);">
            <div style="text-align: center; margin-bottom: 30px;">
                <h1 style="color: #6a0dad; margin: 10px 0;">Restablecer Contraseña</h1>
            </div>
            <p style="color: #333; font-size: 16px; line-height: 1.5;">Recibimos una solicitud para restablecer tu contraseña.</p>
            <p style="color: #333; font-size: 16px; line-height: 1.5;">Haz clic en el siguiente botón para crear una nueva contraseña:</p>
            <div style="text-align: center; margin: 30px 0;">
                <a href="{reset_url}" style="background-color: #8a2be2; color: white; padding: 12px 30px; text-decoration: none; border-radius: 5px; font-weight: bold;">Restablecer Contraseña</a>
            </div>
            <p style="color: #666; font-size: 14px;">Si no solicitaste esto, ignora este mensaje.</p>
            <hr style="border: none; border-top: 1px solid #eee; margin: 20px 0;">
            <p style="color: #999; font-size: 12px; text-align: center;">Este enlace expirará en 1 hora.</p>
        </div>
    </body>
    </html>
    """
    text_body = f"Para restablecer tu contraseña, visita: {reset_url}"
    
    return send_email(mail, "Restablece tu contraseña de ControlSport", [user_email], text_body, html_body)