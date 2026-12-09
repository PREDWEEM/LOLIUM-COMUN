# LOLIUM-COMUN

Módulo común de las 8 apps de *Lolium multiflorum* de PREDWEEM (Bordenave, Lartigau, Tres Arroyos, Azul, Olavarría,
Balcarce, Pergamino y San Pedro). Reúne el código que antes se copiaba a mano en cada app:

| Módulo | Contenido |
|---|---|
| `lolium_comun.alerta_lolmu` | Alerta validada de grandes flujos (≥ 5 % de la campaña en 7 días) por niveles de información, flujos tardíos (1/05–30/06), recorridas de julio a septiembre y riesgo para el residual a la siembra (ventana de −10 a +45 días, niveles en pl/m², con la densidad del sitio o la infestación del lote informada: baja ≈ 200, media ≈ 1.000, alta ≈ 4.000 pl/m² por campaña) |
| `lolium_comun.visualizacion_alerta_lolmu` | Tarjetas, recuadros, gráficos y reporte Excel de la alerta en Streamlit |
| `lolium_comun.acceso_predweem` | Control de acceso (ingreso con Google y usuarios aprobados) |

Lo propio de cada sitio **no** está acá: cada app conserva su `alerta_lolmu_params.json` (calendario, coeficientes,
historia local, tabla del residual) y su clima.

## Cómo lo usa cada app

1. `requirements.txt` fija la versión, por commit (con la versión como comentario) o por etiqueta:

   ```
   lolium-comun @ git+https://github.com/PREDWEEM/LOLIUM-COMUN@<commit>  # v1.0.0
   lolium-comun @ git+https://github.com/PREDWEEM/LOLIUM-COMUN@v1.1.0
   ```

2. Los archivos `alerta_lolmu.py`, `visualizacion_alerta_lolmu.py` y `acceso_predweem.py` de la app son **puentes**
   (copias de `puentes/`): indican dónde están los parámetros de la app (variable de entorno `LOLIUM_ALERTA_PARAMS`) y hacen
   que `import alerta_lolmu` devuelva el módulo común. El resto del código de la app no cambia, incluido el
   `importlib.reload` que evita usar una versión vieja en memoria.

## Cómo hacer un cambio

1. Cambiar el código en `src/lolium_comun/`, agregar o ajustar pruebas en `tests/` y correr `pytest`.
2. Subir la versión en `pyproject.toml` y en `src/lolium_comun/__init__.py` y fusionar en `main`. Opcional: crear la
   etiqueta o *release* `v1.1.0` en GitHub (Releases → Draft a new release).
3. Con las apps clonadas al lado de este repositorio: `python scripts/actualizar_apps.py v1.1.0` (si hay etiqueta) o
   `python scripts/actualizar_apps.py <commit> v1.1.0`; revisar y abrir un PR en cada app. Al fusionarlo, Streamlit Cloud
   reinstala el paquete con la versión nueva.

Cada app queda fijada a una versión: un cambio en `main` no llega a las apps hasta que se actualiza su `requirements.txt`,
así se puede probar en una app antes de pasarlo a las demás.

## Pruebas

`pytest` corre con los parámetros y el clima 2026 de Bordenave (`tests/datos/`). Verifica que la alerta dé exactamente los
mismos valores que el código de las apps antes de pasar al paquete, los niveles del residual, la lectura de parámetros
(incluida la recarga del módulo) y que una app con los puentes use el paquete. GitHub Actions las corre en cada PR.

## Mis lotes (datos del usuario)

`lolium_comun.lotes` agrega arriba del formulario de la alerta el recuadro «📁 Mis lotes». Con la cuenta de la web PREDWEEM
(Firebase Authentication, email y contraseña), cada usuario guarda por lote, localidad y campaña la fecha de primeras
plántulas, la siembra prevista, la infestación y los conteos, y los recupera en la próxima visita.

- **Ingreso:** al abrir la app desde la web con la sesión iniciada, el enlace trae el token de la sesión (parámetro `t`,
  vale una hora; lo agrega `acceso-guardia.js` de LOLIUM-WEB) y la app lo quita de la dirección. Si se entra directo, se
  ingresa en el recuadro con el mismo email y contraseña.
- **Datos:** Cloud Firestore del proyecto `predweem-2db5d`, en `usuarios/{uid}/lotes/{lote}`, con el token del propio
  usuario. La app no necesita claves secretas.
- **Configuración en Firebase (una vez):** Firestore Database → *Create database* (modo producción, región
  `southamerica-east1`) → *Rules*:

  ```
  rules_version = '2';
  service cloud.firestore {
    match /databases/{database}/documents {
      match /usuarios/{uid}/lotes/{lote} {
        allow read, write: if request.auth != null && request.auth.uid == uid;
      }
    }
  }
  ```

  Sin la base creada, el recuadro muestra un error al listar los lotes y la alerta sigue funcionando igual.

## Informe de la semana y WhatsApp

`lolium_comun.informe` agrega al final de la alerta el recuadro «📤 Informe de la semana», con lo mismo que el Excel:
- **PDF de una página:** localidad, lote (si hay uno elegido en «Mis lotes»), semana, nivel y probabilidad, «Qué hacer
  esta semana», gráfico de la probabilidad semanal en la campaña y los datos de la alerta (`fpdf2`).
- **Compartir por WhatsApp:** abre WhatsApp (app o web) con el resumen escrito (nivel, probabilidad, qué hacer y enlace a
  la app), para elegir el contacto o, si se escribe un número, directo a ese chat (`https://wa.me/…`). WhatsApp no deja
  adjuntar archivos desde un enlace: el PDF se descarga y se adjunta en el chat.

## Control de los datos de clima

`lolium_comun.calidad_clima` revisa el clima que usa la alerta y lo muestra arriba de los resultados («🌦️ Clima: …»):
hasta qué fecha llegan los datos, si son de estación o estimados (sitios sin estación: ERA5, pronósticos archivados) y
cuántos días de pronóstico hay. Clasifica cada día como observado, provisorio (modelo hasta que llega el dato de la
estación), estimado, pronóstico o faltante, y avisa en amarillo cuando en los 30 días previos a la emisión:
- faltan días o hay temperaturas o lluvias vacías;
- la estación no informa y hay 7 días o más con datos provisorios;
- durante la campaña (1/01–1/10), el último dato tiene más de 3 días de atraso.

El estado del clima y el aviso pasan al Excel, al informe en PDF y al mensaje de WhatsApp. El monitoreo para el
administrador (aviso por GitHub cuando un sitio se atrasa) está en LOLIUM-WEB.

## Visibilidad

Streamlit Cloud instala el paquete con `pip` desde GitHub, así que este repositorio tiene que ser **público** mientras las
apps lo usen de esta forma. Si se privatiza, hay que dar acceso a pip con un token (por ejemplo,
`git+https://<token>@github.com/...` cargado desde los secretos de Streamlit) o volver a copiar los archivos en cada app.

## Propiedad intelectual

Ver `COPYRIGHT.md`. Copyright © 2026 Guillermo R. Chantre / PREDWEEM. Todos los derechos reservados.

## Versiones

| Versión | Cambios |
|---|---|
| 1.3.0 | En el semáforo semanal, la fila «Flujos tardíos» se reemplaza por «Residual (siembra)»: para cada semana del 1/05 al 31/07, el riesgo para el residual si se siembra esa semana (rojo: alto o muy alto, ≥ 20 pl/m²; amarillo: medio, 5–20; verde: bajo, < 5), con la infestación del lote si se indicó. El recuadro de flujos tardíos sigue igual. |
| 1.3.1 | Semáforo del residual: con fecha de siembra cargada, las semanas empiezan ese día, así la celda de la siembra coincide con el recuadro del residual (antes la celda se calculaba con el primer día de una semana fija y podía mostrar otro nivel). El recuadro usa los mismos colores que el semáforo (alto en rojo). |
| 1.3.2 | Recuadro de flujos tardíos en invierno: muestra solo el texto de `tardia.recorrida` (recorrer cada 2 semanas para definir uso de graminicida postemergente); el período de la recorrida en la ayuda y el Excel sale de los parámetros (ahora 1/08–1/10). |
| 1.3.3 | Sin referencias a la calibración en Bordenave en las apps de otras localidades: título de la alerta sin «(modelo calibrado en Bordenave)»; la curva y la ayuda hablan del «calendario de referencia regional». |
| 1.4.0 | Ayuda a la decisión: recuadro «Qué hacer esta semana» arriba de la alerta (y en el Excel); la ventana de 600–800 °Cd pasa a ser la del **graminicida de barbecho** (raigrás de 4 a 6 macollos) en tarjetas, gráfico y Excel; lluvia para activar el residual (registrada y pronosticada en los 7 días desde la siembra, ≥ 10 mm); recuadro de julio (entre el aviso de flujos tardíos y la recorrida): la emergencia de la siembra se controla con el residual. |
| 1.4.1 | Flujos tardíos solo del 1/08 al 1/10 (recorrida cada 2 semanas): se quitan el recuadro de probabilidad de mayo–junio y el de julio, porque ese período lo cubre el riesgo para el residual; también de la ayuda, el resumen y el Excel. |
| 1.5.0 | Nuevo `lolium_comun.pagina` (encabezado, barra lateral, clima del repositorio y descarga en Excel): las apps dejan de ejecutar el motor PREDWEEM (red neuronal y balance hídrico) y muestran solo la alerta. |
| 1.6.0 | Control de ingreso con **registro libre** (`registro_libre = true`): cualquier cuenta de Google entra sin aprobación; opcionalmente cada ingreso se anota en un formulario de Google (`[acceso.registro]`). |
| 1.7.0 | Recuadro «Muestreo hasta el inicio»: «a esta fecha, en el X % de las 31 campañas de la región ya se habían visto las primeras plántulas» (y cuándo se llega al 90 %). Se usa la distribución regional porque una fecha propia por sitio predijo peor (13,9 contra 11,6 días). Se quita la mención al motor PREDWEEM del subtítulo de la alerta. |
| 1.8.0 | Orden cronológico de la temporada: qué hacer esta semana → muestreo hasta el inicio → alerta de grandes flujos y graminicida de barbecho → residual a la siembra → flujos tardíos (agosto–octubre); los puntos de «Qué hacer» siguen el mismo orden. |
| 1.9.0 | El residual se muestra recién con la fecha de siembra prevista cargada (recuadro, fila «Residual» del semáforo y Excel); sin fecha, una línea invita a cargarla. Ya no se muestra la siembra de referencia del 1/06. |
| 1.10.0 | «Muestreo hasta el inicio» con tacómetro: % de las 31 campañas de la región con primeras plántulas ya vistas a la fecha de emisión, con la ventana habitual del inicio (p10–mediana–p90) marcada; al lado, qué hacer (recorrer, lluvias, último conteo en cero). |
| 1.11.0 | Curva acumulada en tiempo térmico con forma Weibull (`scripts/curva_tt_weibull.py` la escribe en el `alerta_lolmu_params.json` de cada app): arranca en 0 % en las primeras plántulas, 50 % a 357 °Cd, sin la cola larga de la media anterior; validada en 38 campañas dejando cada una afuera (error del acumulado 13,7 → 12,8 puntos; banda 10–90 % con 63 % de cobertura contra 43 %). La fracción inicial del calendario anclado a las primeras plántulas (17,97 %, apps de Tres Arroyos, Balcarce y Azul) pasa a ser un valor propio (`fraccion_inicial_primeras`), así esas apps no cambian. |
| 1.12.0 | Residual en siembras desde el 15/06: si hay conteos en los 30 días previos a la siembra, el nivel sale de esas plántulas (`riesgo_residual_reciente`; ≥ 20 pl/m² = alto); el riesgo histórico queda de referencia. En 38 campañas, para siembras de julio la tabla histórica no anticipaba el año (AUC 0,43; detectaba 20 % de los casos con ≥ 20 pl/m² en la ventana) y la emergencia reciente sí (AUC 0,73; 77 % detectados, 62 % de especificidad). Sin conteos recientes, el recuadro pide un conteo 2–4 semanas antes de sembrar. |
| 1.12.1 | Riesgo del residual por emergencia reciente: cada conteo se prorratea según los días de su intervalo que caen en los 30 días previos a la siembra (antes se sumaba entero el conteo con fecha en esa ventana, aunque cubriera semanas anteriores; en Cabildo 2020 un conteo de 22 días inflaba el valor), y los conteos ya hechos tienen que cubrir al menos 14 de esos 30 días (si no, queda el riesgo histórico con el aviso de contar). En 38 campañas, siembras de julio: sensibilidad 75 % y especificidad 62 % (histórico solo: 46 % y 33 %). |
| 1.13.0 | La curva Weibull en tiempo térmico pasa a tener el origen 234 °Cd antes de las primeras plántulas: cuando se ven ya nació el 15 % (antes la curva partía de 0), y 25/50/75/90 % a 89/294/544/800 °Cd. Ajustada con 40 campañas (las 38 más Cabildo y Frapal 2020) ancladas en la fecha en que se ven las primeras plántulas: error del acumulado 14,7 → 13,4 puntos (dejando cada campaña afuera, 14,3 → 13,7); sitios de las apps 12,8 → 10,5; Cabildo y Frapal 30,2 → 22,9. Con el anclaje en el último cero (la app con conteos), igual que antes (13,1–13,5). Se reescribe con `scripts/curva_tt_weibull.py`. |
| 1.14.0 | Inicio estimado cuando se empezó a contar con la emergencia en marcha: si la fecha de primeras plántulas sale de los conteos (o es la precargada) y no hay un conteo en cero antes del primero con plántulas, la alerta toma como inicio el origen de la curva en tiempo térmico (`inicio_estimado`, 234 °Cd antes) y la app lo avisa. En 14 campañas así, las falsas alarmas bajaron de 52 a 37 con el mismo AUC (0,95); 2 de 40 flujos pasaron de *Alerta* a *Atención*. La curva acumulada muestra punteado el tramo anterior a las primeras plántulas: desde el último conteo en cero o, si no lo hay, desde el inicio estimado. La curva y la ventana del graminicida siguen ancladas en la fecha observada. Desactivable con `estimar_inicio=False`. |
| 1.14.1 | Gráfico de la alerta: con fecha de siembra cargada, la ventana de acción del residual (de 10 días antes a 45 días después de sembrar) se marca como franja verde azulada con borde de trazos en las tres filas, con sus fechas y el nivel de riesgo; el eje se extiende hasta el fin de la ventana. Las fechas de la ventana también van al Excel. |
| 1.14.2 | Gráfico de la alerta: la escala de fechas y la alerta semanal empiezan el 1/01 de cada año, inicio de la toma de datos de la campaña (antes, el 1/02 y el 2/02); la emergencia acumulada se dibuja desde el 1/01 y la fecha de emisión se puede elegir desde el 1/01. Validación en enero (30 intervalos de 40 campañas): solo con clima 4–11 %, sin falsas alarmas; los flujos de enero (Bordenave 2012) llegan a 38–62 % con conteos; 1 falsa alarma de 27 con conteos. |
| 1.14.3 | Recuadro «Qué hacer esta semana» destacado: fondo amarillo con borde ámbar y texto oscuro (legible con el tema claro y el oscuro). Las tarjetas del recuadro muestran el valor y el título completos, en varias líneas si no entran (antes se cortaban con «…»). |
| 1.14.4 | Recuadro «Residual a la siembra» destacado: fondo verde azulado (el color de la ventana del residual en el gráfico), borde del mismo tono y texto oscuro (legible con el tema claro y el oscuro). |
| 1.16.0 | «Mis lotes» (`lolium_comun.lotes`): con la cuenta de la web PREDWEEM, cada usuario guarda y recupera por lote la fecha de primeras plántulas, la siembra prevista, la infestación y los conteos (Cloud Firestore, con el token del usuario). Sin sesión, la alerta funciona igual. `__version__` vuelve a coincidir con el paquete (decía 1.14.0). Las versiones 1.14.5 (registro de alertas) y 1.15.0 (acceso combinado) quedaron en PR sin mergear. |
| 1.17.0 | «Informe de la semana» (`lolium_comun.informe`): PDF de una página para descargar (nivel, qué hacer, gráfico semanal y datos de la alerta, con el lote de «Mis lotes» si hay uno elegido) y botón «Compartir por WhatsApp» que abre WhatsApp con el resumen y el enlace a la app. Nueva dependencia: `fpdf2`. |
| 1.18.0 | Control de los datos de clima (`lolium_comun.calidad_clima`): línea «🌦️ Clima» arriba de los resultados con el origen y la fecha de los datos, y aviso cuando faltan días, la estación no informa (datos provisorios) o el clima está atrasado. Pasa al Excel, al PDF y a WhatsApp. |
| 1.19.0 | Aspecto renovado, mismo contenido y mismos gráficos: cabecera verde con el sitio (en lugar del título con coordenadas), tipografía Inter, tarjetas blancas con bordes redondeados para formularios, desplegables, métricas, gráficos y el informe; botones redondeados; gráfico principal con fondo blanco y cartel del residual en dos líneas; ajustes para celular. Cada app suma `.streamlit/config.toml` con el tema de PREDWEEM (verde #1a5f3f en lugar del rojo de Streamlit). Sin barra lateral: no se muestran los parámetros del tiempo térmico ni de la ventana del graminicida (se usan siempre 2, 20 y 30 °C y 600–800 °Cd, `pagina.PARAMETROS_TT`); la sesión del control de acceso va al pie. |
| 1.19.1 | Cabecera en verde #198754 (el de los botones de la web) en lugar de #1a5f3f, que en muchas pantallas se veía marrón; textos de la cabecera en blanco (contraste 4,5:1). El tema de las apps (`.streamlit/config.toml`) usa el mismo verde como color principal. Semáforo de niveles con colores que difieren también en claridad: sin alerta verde #4caf50, atención amarillo claro #fcd34d (líneas y textos en ámbar #b45309), alerta rojo #d32f2f (texto blanco; oscuro sobre verde y amarillo); igual en el semáforo del residual. Antes, naranja y naranja rojizo casi no se distinguían. |
| 1.2.0 | La fecha de siembra prevista se marca en el gráfico con una línea y una flecha con cartel. Se quitan de la app las menciones a «17 campañas» (título de la alerta, curvas y textos). |
| 1.1.0 | Dato opcional «Infestación de raigrás del lote» (baja / media / alta): el riesgo para el residual en pl/m² se calcula con esa densidad en lugar de la del sitio, con recomendaciones acordes (medio: residual opcional; bajo: no hace falta). |
| 1.0.0 | Primera versión: código de las 8 apps al 13/11/2026. |
