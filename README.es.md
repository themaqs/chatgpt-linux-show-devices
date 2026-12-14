# ChatGPT Linux: controlar otros dispositivos

[English](README.md) · [简体中文](README.zh-CN.md) · [فارسی](README.fa.md) · [Русский](README.ru.md) · Español

Un parche reversible que muestra **Settings → Connections → Control other devices** en instalaciones compatibles de ChatGPT para Linux. Basta con clonar el repositorio y ejecutarlo; no requiere un paquete auxiliar ni dependencias adicionales de Python.

> **Actualización — 2026-12-14:** En nuestro sistema **Manjaro Linux (rolling, x86_64)**, **ChatGPT 26.1212.21740** muestra **Control other devices** sin este parche de interfaz. Las sumas SHA-256 de ambos archivos de la aplicación coinciden con el paquete instalado. **No apliques el parche si la pestaña ya está visible.** Esta observación corresponde a esta versión y sistema; la autorización y el acceso al TPM siguen siendo cuestiones independientes.

> **Estado: mantenimiento limitado.** No se prevén nuevas funciones. El repositorio sigue disponible para versiones antiguas afectadas y tareas de recuperación; el mantenimiento se limita a correcciones críticas y documentación.

![Comparación ilustrada: la pestaña oculta antes del parche y visible después](docs/assets/before-after.png)

## Cómo funciona

El lanzador localiza la aplicación y comprueba su identidad, la estructura de JavaScript, los permisos y la integridad SHA-256. Solo modifica las condiciones conocidas de visibilidad en `app.asar`, conservando tamaños y desplazamientos. Tras guardar y verificar una copia original, sustituye el archivo de forma atómica. Las instalaciones incompatibles quedan intactas.

No modifica el inicio de sesión, la MFA, el emparejamiento ni los permisos del servidor.

## Compatibilidad probada

En **Manjaro Linux (rolling, x86_64)** con ChatGPT **26.1120.50957** (paquete `26.1120.50957-1`) se han verificado la detección, el parche, la restauración, la autorización y una conexión remota. El proyecto original probó **26.1027.30824** en un sistema de la familia Debian/Ubuntu, sin registrar la versión exacta del sistema operativo. Consulta el [alcance de las pruebas](docs/implementation.md#validation-scope). Las demás instalaciones se comprueban por su estructura; no se presupone su compatibilidad.

Las 48 pruebas también pasaron en contenedores Debian 13, Fedora 44 y Arch Linux. Comprueban las herramientas y archivos sintéticos, no la aplicación gráfica, el TPM real ni la persistencia tras reiniciar.

Observación del **2026-11-30**: la pestaña estaba oculta en la versión Linux sin modificar que se probó (`26.1120.50957`). La existencia del código y una conexión exitosa tras el parche no demuestran soporte oficial ni explican la decisión de despliegue.

## Ejecución

Requisitos: Linux, Python **3.10+**, una instalación compatible que permita escritura y permisos de administrador para los cambios. Usa tu usuario habitual; el lanzador solicitará `sudo` cuando sea necesario.

```sh
git clone https://github.com/themaqs/chatgpt-linux-show-devices.git
cd chatgpt-linux-show-devices
python3 run.py --check
python3 run.py
```

Cierra ChatGPT completamente antes de aplicar o revertir el parche. Después, abre la aplicación y sigue su proceso normal de autorización.

Para una ubicación personalizada o varias instalaciones, indica el archivo:

```sh
python3 run.py --source /absolute/path/to/resources/app.asar
```

Después de cada actualización de ChatGPT, comprueba si la pestaña ya está disponible de forma nativa. Si lo está, deja de usar este parche. Si no, cierra la aplicación y ejecuta `python3 run.py --check`, seguido de `python3 run.py`: la actualización puede sustituir el archivo modificado. Este método no instala mecanismos de actualización automática. Nunca fuerces un formato incompatible.

No se admiten imágenes de solo lectura ni estructuras desconocidas. La compatibilidad depende de la instalación, no solo de la distribución.

## Copias de seguridad y recuperación

Las copias y los datos de recuperación se guardan en `/var/lib/chatgpt-show-other-devices/`, con directorios separados para rutas personalizadas. Se conserva el original actual y un original anterior.

Con ChatGPT cerrado, desde el directorio del repositorio:

```sh
python3 run.py --restore
```

Si la aplicación no abre, restaura directamente desde el terminal, sin iniciarla:

```sh
sudo python3 -I src/repair.py --restore
```

Para instalaciones personalizadas, usa el mismo `--source`. La restauración exige un archivo que coincida con el parche y una copia verificada; no sobrescribe una versión nueva distinta. Conserva el repositorio y las copias hasta terminar las pruebas.

## Acceso opcional al TPM

Si la autorización falla porque el usuario no puede abrir `/dev/tpmrm0`, el lanzador puede ofrecer una regla `udev` reversible para ese usuario. Requiere las herramientas `acl` y `udevadm` **254+**. El permiso se concede a los procesos del usuario, no solo a ChatGPT, y necesita consentimiento separado. La opción `--yes` solo aprueba el parche de la interfaz.

Revocar el acceso al TPM por separado:

```sh
sudo python3 -I scripts/tpm_user_access.py --user "$(id -un)" --restore
```

## Más información

[Autorización](docs/authorization-troubleshooting.md) · [Implementación](docs/implementation.md) · [Contribuciones](CONTRIBUTING.md) · [Seguridad](SECURITY.md)

Los archivos originales de empaquetado Debian siguen en `packaging/debian/`.

## Licencia

[MIT](LICENSE). Proyecto no oficial, sin afiliación ni aprobación de OpenAI. No se distribuyen archivos de la aplicación original ni datos de cuentas.

Gracias a [DiYulin](https://github.com/DiYulin/chatgpt-linux-show-devices) por la implementación original y el diseño reversible del parche.
