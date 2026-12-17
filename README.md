# Plantillas de QeterPanel

Catálogo de aplicaciones de un clic para [QeterPanel](https://github.com/josesfeir/qeterpanel): n8n, WordPress, Supabase, Ghost, Plausible y más de 800 otras. El panel lee este repositorio directo desde GitHub, así que cada plantilla que se agrega aquí aparece sola en todos los paneles.

## Cómo está armada una plantilla

Cada plantilla es una carpeta dentro de `blueprints/` con cuatro archivos:

| Archivo | Para qué sirve |
|---|---|
| `docker-compose.yml` | Los servicios que se levantan |
| `template.toml` | Dominios, variables de entorno y archivos que se crean al instalar |
| `meta.json` | Nombre, descripción, versión, logo, enlaces y etiquetas |
| el logo | La imagen que se ve en el catálogo (svg o png) |

El `meta.json` de la raíz **no se edita a mano**: se genera a partir de los de cada carpeta.

## Agregar una plantilla

1. Crea `blueprints/<id>/` (por ejemplo `blueprints/uptime-kuma/`).
2. Escribe el `docker-compose.yml`:

   ```yaml
   services:
     uptime-kuma:
       image: louislam/uptime-kuma:1.23.16
       restart: unless-stopped
       expose:
         - 3001
       volumes:
         - kuma-data:/app/data
   volumes:
     kuma-data: {}
   ```

3. Escribe el `template.toml`:

   ```toml
   [variables]
   main_domain = "${domain}"

   [config]
   [[config.domains]]
   serviceName = "uptime-kuma"
   port = 3001
   host = "${main_domain}"
   ```

4. Escribe `blueprints/<id>/meta.json`:

   ```json
   {
     "id": "uptime-kuma",
     "name": "Uptime Kuma",
     "version": "1.23.16",
     "description": "Monitor de disponibilidad para tus sitios y servicios.",
     "logo": "uptime-kuma.svg",
     "links": {
       "github": "https://github.com/louislam/uptime-kuma",
       "website": "https://uptime.kuma.pet/",
       "docs": "https://github.com/louislam/uptime-kuma/wiki"
     },
     "tags": ["monitoring"]
   }
   ```

5. Agrega el logo a la carpeta.
6. Regenera el catálogo y comprueba que todo está bien:

   ```bash
   node build-scripts/generate-meta.js --output meta.json
   node build-scripts/generate-meta.js --check
   ```

7. Sube los cambios en un pull request.

## Reglas para el `docker-compose.yml`

- Usa `expose` en vez de `ports`: el panel publica el servicio por su dominio, no por un puerto del servidor.
- No uses `container_name`.
- No declares redes propias: cada plantilla ya corre en su red aislada.
- Fija la versión de la imagen (`:1.23.16`, no `:latest`).
- El `serviceName` del `template.toml` tiene que ser el mismo nombre del servicio en el compose.

## El `template.toml` en detalle

Tiene dos partes:

- **`[variables]`** (opcional): valores que reutilizas en el resto del archivo. Se usan con `${nombre}`.
- **`[config]`**:
  - `[[config.domains]]`: `serviceName`, `port` y `host` obligatorios; `path` opcional.
  - `env`: lista de variables de entorno, por ejemplo `["DB_PASSWORD=${db_password}"]`.
  - `[[config.mounts]]`: archivos que se crean al instalar, con `filePath` y `content`.

```toml
[variables]
main_domain = "${domain}"
db_password = "${password:32}"

[config]
env = [
  "APP_URL=https://${main_domain}",
  "DB_PASSWORD=${db_password}",
]

[[config.domains]]
serviceName = "app"
port = 8080
host = "${main_domain}"

[[config.mounts]]
filePath = "/config/settings.json"
content = """
{ "debug": false }
"""
```

### Generadores disponibles

Se pueden usar dentro de `${...}` sin declararlos antes:

| Generador | Qué produce |
|---|---|
| `domain` | Un dominio aleatorio para la app |
| `password` / `password:32` | Una contraseña aleatoria (largo opcional) |
| `hash` / `hash:32` | Un hash aleatorio |
| `base64` / `base64:32` | Bytes aleatorios en base64 (el número son bytes, no caracteres) |
| `uuid` | Un UUID |
| `randomPort` | Un puerto libre al azar |
| `email` / `username` | Un correo o usuario aleatorio |
| `timestamp`, `timestamps`, `timestampms` | La fecha actual en milisegundos o segundos; acepta una fecha fija, ej. `timestamps:2030-01-01T00:00:00Z` |
| `jwt:secreto` / `jwt:secreto:payload` | Un JWT firmado con la variable `secreto`, con un payload opcional tomado de otra variable |

## Probar una plantilla

1. Levanta el catálogo en tu computador:

   ```bash
   cd app
   pnpm install
   pnpm run dev
   ```

2. Abre http://localhost:5173, busca tu plantilla y copia su configuración en base64.
3. En QeterPanel crea un servicio Compose, entra a la sección avanzada, busca **Importar**, pega el valor y despliega.

## Origen y licencia

Este catálogo parte de las plantillas de [Dokploy](https://github.com/Dokploy/templates) (licencia MIT), más 127 convertidas desde [Coolify](https://github.com/coollabsio/coolify) (licencia Apache 2.0, marcadas al inicio de sus archivos). Ver [LICENSE](LICENSE).
