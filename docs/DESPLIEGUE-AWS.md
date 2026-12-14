# Despliegue de la aplicación web en AWS (EC2 t3.small)

Pone la app (`app/`) en un servidor propio con HTTPS y contraseña, en `app.vetvision.com.ar`. La landing
(`vetvision.com.ar`) sigue en Vercel y no se toca.

```
Internet ──► Caddy (80/443, HTTPS automático + contraseña) ──► app (FastAPI + ONNX Runtime, puerto 8000 interno)
                                                                  ├─ models/  (solo lectura, fuera de git)
                                                                  └─ /datos   (SQLite + imágenes, volumen persistente)
```

Archivos: `Dockerfile`, `requirements-app.txt`, `deploy/docker-compose.yml`, `deploy/Caddyfile`,
`deploy/.env.example`, `deploy/subir_modelos.sh`, `deploy/terraform/`.

## Qué se midió y qué no

- Medido (2026-12-12, imagen construida y probada en local): carga de una imagen en 0,5 s, comparativa de los modelos
  en 2,5 s, mapa de calor en 0,6 s; memoria tras esas pruebas, unos **520 MB** con los 6 modelos cargados. Una t3.small
  (2 GB) sobra; el servidor agrega 2 GB de swap por si acaso.
- Medido: sin credenciales Caddy responde 401 en `/` y en `/api`; con credenciales correctas, 200.
- **No medido:** el tiempo de inferencia en la CPU de la t3.small (las cifras de arriba son de mi PC, no de AWS), ni el
  costo real mensual (revisá la calculadora de precios de AWS para `sa-east-1`).
- **Probado (2026-12-13):** los pasos de este manual se ejecutaron una vez. `terraform apply` creó la instancia EC2
  t3.small y la aplicación quedó levantada con Docker y Caddy (HTTPS y contraseña); el servidor cargó los 6 modelos.
  La región usada fue `us-east-2` (Ohio), no `sa-east-1`, porque la cuenta de AWS no permite EC2 en São Paulo: hay que
  pasar `-var region=us-east-2` o cambiar el valor por defecto. Es un despliegue de demostración, sin datos de pacientes.
- **Todavía no probado:** una predicción de punta a punta en el servidor (solo se verificó la carga de los modelos).

## Antes de empezar

1. **Cuenta de AWS lista.** La alerta de presupuesto la crea Terraform.
2. **No uses la cuenta raíz.** Creá un usuario IAM con permisos de administrador, generale una clave de acceso y
   configurala en tu máquina con `aws configure` (región `sa-east-1`). Las claves las ponés vos; no las pegues en
   ningún archivo del repo ni en el chat.
3. **Terraform** instalado (`winget install Hashicorp.Terraform`) y **AWS CLI** (`winget install Amazon.AWSCLI`).
4. **Una clave SSH** para entrar al servidor (PowerShell):
   ```powershell
   ssh-keygen -t ed25519 -f $HOME\.ssh\vetvision
   ```
5. **Tu IP pública** (por ejemplo, buscá "cuál es mi IP"). Solo esa IP podrá entrar por SSH.
6. Las ramas con el `Dockerfile` deben estar **subidas al repo** (`git push`), porque el servidor las clona.

## 1. Crear el servidor con Terraform

```powershell
cd deploy\terraform
terraform init
terraform plan  -var "ssh_cidr=TU.IP.PUBLICA/32" -var "email_alertas=tu@correo"
terraform apply -var "ssh_cidr=TU.IP.PUBLICA/32" -var "email_alertas=tu@correo"
```

Crea: una EC2 t3.small con Ubuntu 24.04, disco de 30 GB cifrado, IP fija (Elastic IP), un firewall que abre 80 y 443 al
mundo y el 22 solo a tu IP, y una **alerta de presupuesto** por correo (80 % del gasto del mes o pronóstico de pasarlo;
25 USD por defecto, se cambia con `-var presupuesto_usd=10`). La alerta avisa, no apaga nada. Al terminar muestra `ip_publica` y el comando `ssh`.

> `terraform apply` es lo que empieza a generar costos. `terraform destroy` borra todo y los frena.
> El archivo `terraform.tfstate` que se crea queda en tu máquina: **no lo subas a git** (ya está en `.gitignore`).

## 2. Apuntar el subdominio

En el panel donde se administra el DNS de `vetvision.com.ar` agregá **un solo registro**:

| Tipo | Nombre | Valor |
|---|---|---|
| A | `app` | la `ip_publica` que mostró Terraform |

No modifiques los registros que ya usa Vercel para la landing. Puede tardar unos minutos en propagarse.

## 3. Preparar el servidor

La primera vez, esperá 2 o 3 minutos a que termine la instalación inicial (`ls /var/log/vetvision-listo` debe existir).

```powershell
ssh -i $HOME\.ssh\vetvision ubuntu@IP_PUBLICA
```

Ya dentro del servidor:

```bash
git clone https://github.com/Lucas8276/VetVision.git
cd VetVision/deploy
cp .env.example .env
docker run --rm caddy:2 caddy hash-password --plaintext 'LA-CLAVE-QUE-ELIJAS'   # copiá el hash que imprime
nano .env     # poné el hash entre comillas simples, el usuario y, por ahora, VETVISION_DOMINIO=:80
```

## 4. Subir los modelos

Los modelos no están en git. Desde **tu PC** (Git Bash, en la raíz del repo):

```bash
bash deploy/subir_modelos.sh IP_PUBLICA ~/.ssh/vetvision
```

Sube solo los `.onnx` y sus `.onnx.data` que usa la aplicación (unos 150 MB en total).

## 5. Levantar y probar

En el servidor:

```bash
cd ~/VetVision/deploy
docker compose up -d --build
docker compose ps
```

Primero probá por IP (sin HTTPS): `http://IP_PUBLICA/` debe pedir usuario y contraseña. **Con `:80` la contraseña
viaja sin cifrar**: usalo solo para esta prueba y con una clave que no uses en ningún otro lado.

Cuando el DNS ya resuelva `app.vetvision.com.ar`, cambiá en `.env` a `VETVISION_DOMINIO=app.vetvision.com.ar` y:

```bash
docker compose up -d
```

Caddy pide solo el certificado de Let's Encrypt (necesita los puertos 80 y 443 abiertos y el DNS correcto).

## Operación

| Tarea | Comando (en `~/VetVision/deploy`) |
|---|---|
| Ver estado | `docker compose ps` |
| Ver registros | `docker compose logs -f app` |
| Actualizar el código | `git pull && docker compose up -d --build` |
| Actualizar modelos | volver a correr `subir_modelos.sh` y `docker compose restart app` |
| Copia de la base y las imágenes | `docker run --rm -v vetvision_datos:/d -v $PWD:/b alpine tar czf /b/datos.tgz -C /d .` |
| Parar todo | `docker compose down` (los datos se conservan en el volumen) |
| Borrar el servidor y frenar costos | en tu PC, `cd deploy\terraform` y `terraform destroy -var "ssh_cidr=..." -var "email_alertas=..."` |

## Qué falta antes de usarla con datos reales

- La contraseña protege el **acceso**; no reemplaza la anonimización ni el consentimiento. Con datos anonimizados la
  exposición baja, pero conviene tratar el servidor igual que a los datos.
- Es **una sola contraseña compartida**: no hay usuarios, ni registro de quién hizo qué. Sirve para una demo o la defensa,
  no para uso clínico.
- Los estudios que se cargan quedan en el volumen del servidor. Decidí quién puede cargar imágenes y cada cuánto se borran.
- Pendiente: precargar estudios de ejemplo desde el dataset anonimizado (no hace falta el dataset completo en el servidor).
- La aplicación sigue mostrando el descargo "Borrador de apoyo": no es un diagnóstico.
