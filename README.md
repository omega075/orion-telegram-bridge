# Orion Prime Telegram Bridge

Puente privado inicial de Telegram para Orion Prime. Esta version **no** genera respuestas de IA ni consulta Orion MCP, Qdrant o LiteLLM. Solo ofrece `/start`, `/status` y una respuesta informativa a mensajes de texto.

## Requisitos
- Python 3.12+ para ejecucion local, o Docker/Coolify.
- Token de BotFather guardado de forma privada.
- ID de usuario autorizado.

## Instalacion local (PowerShell)
```powershell
cd ruta\al\repositorio
python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
python -m unittest -v test_bot.py
python bot.py
```
En `.env`, reemplaza el marcador `TELEGRAM_BOT_TOKEN` con tu token real. No subas `.env` a GitHub. Para detener el bot: Ctrl+C.

## Coolify (staging primero)
1. Crea un repositorio **privado** con estos archivos y conéctalo como nueva aplicación en Coolify.
2. Selecciona el Dockerfile de la raíz; no configures dominio ni puerto público, pues utiliza long polling.
3. En Environment Variables define `TELEGRAM_BOT_TOKEN` como secreto y `TELEGRAM_ALLOWED_USER_ID` con tu ID.
4. Ejecuta una sola instancia de polling por token. **No ejecutes simultáneamente el bot local y el de Coolify**.
5. Despliega primero en staging, comprueba los logs y prueba `/start` y `/status` desde tu cuenta.
6. Mantén producción y los servicios existentes sin cambios hasta validar.

## Seguridad
- Solo acepta mensajes privados del ID autorizado; otros mensajes se ignoran.
- No imprimas ni compartas el token.
- No almacenes conversaciones ni credenciales en el repositorio.
- Esta fase no implementa autenticacion adicional ni memoria.

## Solucion de problemas
- `ModuleNotFoundError: dotenv`: ejecuta `python -m pip install -r requirements.txt`.
- `Configura TELEGRAM_BOT_TOKEN...`: verifica `.env` o variables de Coolify.
- El bot no responde: confirma que el User ID sea correcto, que el chat sea privado y que solo haya un proceso de polling.
- `Conflict` al consultar updates: detén la otra instancia de polling o revisa si hay un webhook previo.
- Fallan las pruebas: ejecútalas desde la carpeta del proyecto y revisa que `bot.py` y `test_bot.py` estén juntos.

## Próximos pasos
Integrar el motor de Orion y Orion MCP en una fase separada, preservando la separación entre canon y memoria episódica. No implementar ni desplegar esas conexiones en esta versión.
