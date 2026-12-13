# NEXO Cloud

Aplicación web privada con backend Python (Flask), PostgreSQL y una interfaz responsive de estilo glass. Está pensada para desplegarse en un servidor cloud y abrirse desde cualquier dispositivo.

## Qué incluye

- Inicio de sesión con credenciales definidas por el administrador.
- Base de datos PostgreSQL persistente (no guarda los datos principales en el navegador).
- Panel de estadísticas y lista de contactos.
- Añadir usuarios manualmente o importar hasta 500 perfiles por CSV.
- Origen del contacto: comentario en un Reel propio, importación CSV, recomendación o alta manual.
- Estados editables: pendiente, perfil revisado, ya lo sigues, te sigue de vuelta u omitido.
- Acceso al perfil de Instagram para que el seguimiento se haga manualmente.
- Exportación CSV.
- Dockerfile listo para un proveedor de hosting que admita contenedores.

## Lo que no hace

NEXO no inicia sesión en Instagram, no pide contraseñas ni cookies, no extrae comentarios de Reels de terceros, no hace scraping y no sigue cuentas automáticamente. Los datos de usuarios se cargan manualmente o mediante un CSV que tengas derecho a utilizar. El origen “Comentario en mi Reel” sirve para clasificar esos contactos; no implica extracción automática.

La API oficial de Instagram está enfocada en cuentas profesionales y permite administrar medios y comentarios de contenido gestionado por la propia cuenta, sujeto a permisos de Meta. No proporciona una operación general para seguir perfiles arbitrarios. Consulta la documentación de Meta antes de implementar una integración OAuth: https://www.postman.com/meta/instagram/documentation/6yqw8pt/instagram-api

## Despliegue cloud

Este proyecto es código listo para desplegar, no está publicado todavía en una URL pública. Para ponerlo online se necesita una cuenta de hosting y una base PostgreSQL. No compartas contraseñas de Instagram ni tokens privados.

1. Crea un servicio PostgreSQL en tu proveedor cloud y copia su URL interna de conexión. Asegúrate de que el proveedor permite conexiones desde el servicio web.
2. Crea un servicio web a partir de este repositorio/ZIP usando el `Dockerfile` incluido.
3. Añade estas variables de entorno en el panel del proveedor:
   - `DATABASE_URL`: URL de PostgreSQL.
   - `SECRET_KEY`: valor aleatorio largo (mínimo 32 caracteres).
   - `APP_USERNAME`: usuario administrador que elijas.
   - `APP_PASSWORD_HASH`: hash generado como se explica abajo.
   - `APP_ENV`: `production`.
4. Expón el puerto indicado en la variable `PORT` (el contenedor escucha en ese puerto).
5. Abre la URL del servicio y entra con el usuario y contraseña que configuraste.

### Generar hash de contraseña

En un terminal Python, ejecuta:

```bash
python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('PON_AQUI_TU_CONTRASENA'))"
```

Copia el resultado en `APP_PASSWORD_HASH`. No pongas la contraseña directamente en el código ni la compartas en chats.

### Generar SECRET_KEY

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### Variables de entorno

Puedes usar `.env.example` como referencia. No subas el archivo `.env` real a Git ni lo incluyas en un ZIP público.

## Formato CSV

El archivo debe ser UTF-8 e incluir una columna `username` (también se aceptan `usuario`, `user`, `instagram`, `perfil` o `url`). Puedes colocar un `@usuario` o una URL de perfil por fila.

Ejemplo:

```csv
username
@cuenta_uno
https://www.instagram.com/cuenta_dos/
cuenta_tres
```

## Desarrollo local opcional

El uso previsto es cloud. Para pruebas de desarrollo necesitas Python 3.12+, PostgreSQL y las variables anteriores. Después ejecuta `pip install -r requirements.txt` y `python app.py`.

## Seguridad y límites

- Utiliza HTTPS en el servicio publicado.
- Mantén la base de datos privada y usa contraseñas únicas.
- Configura copias de seguridad en el proveedor de PostgreSQL.
- Nunca introduzcas credenciales de Instagram en NEXO.
- La lista es un gestor manual de contactos, no una herramienta de automatización de acciones en Instagram.
