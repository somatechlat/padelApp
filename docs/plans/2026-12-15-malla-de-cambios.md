# Malla de cambios — Andes Padel (v3)

Fecha: 2026-12-15. Estado: **aprobación pendiente — no se escribe código hasta visto bueno del operador.**
Origen: revisión completa del código (API Django + admin panel + app Flutter) y lluvia de requisitos del operador.

**Dónde:** `API` = Django · `ADM` = panel /adminpanel/ · `APP` = Flutter · `iOS` = publicación.
**Prio:** 🔴 bloqueante · 🟠 alto · 🟡 normal.

---

## A. Nivel y Categoría de pádel

> **Concepto nuevo: CATEGORÍA.** Es **la misma para torneos y ligas** (un solo catálogo,
> administrable). No confundir con `Event.category` del código actual, que en realidad es
> el **TIPO** de evento (`quedada` / `liga` / `academia`…). El modelo renombra ese campo a
> `event_type` y el catálogo compartido pasa a llamarse `Category` (hoy `TournamentCategory`).

| # | Cambio | Detalle | Dónde | Prio |
|---|---|---|---|---|
| A1 | Catálogo de **Categorías** administrable y **compartido por torneos y ligas** | CRUD en admin (nombre, activo/inactivo). Mismo catálogo para ambos tipos | API+ADM | 🟠 |
| A2 | El perfil del usuario en la app muestra su **NIVEL y CATEGORÍA** | `User.skill_level` ya existe; añadir `User.category` (FK al catálogo) | API+APP | 🟠 |
| A3 | Botón en el perfil para **solicitar cambio** de nivel/categoría: el usuario escribe una **razón** y llega al admin | Modelo `ChangeRequest` (usuario, motivo, estado), pantalla en app, fila en admin para aprobar/rechazar + notificación | API+ADM+APP | 🟠 |
| A4 | Al inscribirse en un **TORNEO / LIGA / QUEDADA** validar el **NIVEL del jugador** contra el `required_skill_level` del evento. **COINCIDENCIA ESTRICTA del nivel**: si el nivel del jugador **no coincide** con el exigido por el evento se **NIEGA la inscripción**, tanto si su nivel es **más bajo** (p. ej. nivel 2 en evento de nivel 4) como si es **más alto** (nivel 4 en evento de nivel 2). El admin decide **qué eventos exigen nivel** (campo `required_skill_level`, editable en admin); un evento sin nivel exigido no bloquea. Mensaje de negación: **“No puedes inscribirte en este torneo/liga/queda”** y, dentro del mismo aviso, orientarle: **“Si crees que esto es un error, puedes pedir una modificación de tu nivel y demás en la parte administrativa”**, con un **BOTÓN** que abre la solicitud de cambio (A3). **Nunca auto-upgrade**: solo el admin cambia el nivel/categoría | Backend valida el nivel y devuelve error claro `level_mismatch` cuando **no coincide** (más bajo o más alto). La app muestra el aviso “No puedes inscribirte en este torneo/liga/queda” + “Si crees que es un error, pide una modificación de tu nivel en la parte administrativa” **con botón** “Solicitar cambio de nivel/categoría” (flujo A3). El campo `required_skill_level` del evento (editable en admin) activa la validación | API+APP | 🟠 |
| A5 | Admin users: columnas de datos con **NIVEL y CATEGORÍA** visibles y **editables** como los demás campos (⚠ revierte la petición anterior de “quitar la columna CATEGORÍA”) | `UsersAdminView` + plantilla | ADM | 🟡 |
| A6 | **Enrollment (registro de cuenta) en la app: pedir CATEGORÍA y NIVEL** | El nivel ya se pide hoy (`/auth/skill-levels/`); añadir el selector de **categoría** del catálogo compartido (A1) en `register_screen.dart` + `RegisterView` — **ambos OBLIGATORIOS** (no se registra sin elegir nivel y categoría); el perfil (A2) muestra lo elegido al registrarse | APP+API | 🟠 |

## B. Torneos, ligas, eventos y quedadas

| # | Cambio | Detalle | Dónde | Prio |
|---|---|---|---|---|
| B1 | Al crear evento se distingue **TORNEO / LIGA / QUEDADA / NOTICIA** | Selector de tipo explícito en el formulario | ADM+API | 🟠 |
| **B1b** | **Al crear un TORNEO o una LIGA se permite seleccionar CATEGORÍAS** (las del catálogo compartido de A1). En torneos el selector de categorías **debe aparecer siempre** | Multi-select de categorías en el formulario de creación/edición de torneo y de liga. La liga usa **el mismo catálogo** que los torneos. Si hay categorías seleccionadas, la inscripción exige elegir una (B2) | ADM+API | 🟠 |
| B2 | Al inscribirse (“me apunto”) **obligar a elegir categoría** (misma para torneos y ligas) | El selector del diálogo en la app solo se oculta si el evento no tiene categorías; si las tiene, es obligatorio | APP+API | 🟠 |
| B3 | Slider de home: **un solo slider con TODO** — quedadas, torneos, ligas, eventos **y noticias**, cada card independiente (hoy solo quedadas: `GET /events/?category=quedada`) ✔ decidido: noticias en el mismo slider | Todo se carga desde la administración y rota en el mismo slider; cada item abre su detalle | APP | 🔴 |
| B4 | Que no se muestre “Cancha 2” (ubicación basura) en las cards | Ocultar/normalizar `location` | APP | 🟡 |
| B5 | Mostrar **cupos restantes** en las cards del slider | `attendee_count` / `capacity` | APP | 🟠 |
| B6 | Agotado → etiqueta **SOLD OUT 48 h** y luego retirar (automático al vencer, o manual desde el dashboard) | Estado `sold_out` + retiro | API+ADM+APP | 🟡 |
| B7 | Opción **despublicar del slider** por evento | Campo `in_slider` + toggle en admin | API+ADM | 🟡 |
| B8 | Clic en el slider abre **el detalle del evento** (no otra cosa) | Navegación a detalle | APP | 🟠 |
| B9 | Quedadas con **imagen**; en las cards y al elegir el evento mostrar **la hora**; admin con hora completa de inicio/fin | `start_at`/`end_at` con hora; imagen en `OpenMatch` | ADM+APP | 🟡 |
| B10 | **Emojis** en todos los títulos y descripciones (eventos, torneos, ligas, noticias y cualquier campo de texto): **icono de emoji al final del campo** que abre un selector e inserta el emoji | Además: verificar que nada recorta/escapa emojis (codificación + render) | ADM+APP | 🟡 |
| B11 | **NOTICIA: pantalla y campos correctos** (hoy solo TÍTULO + CONTENIDO) — especificación exacta en **§ B11** abajo | Modelo + formulario admin + tarjeta/detalle en app | ADM+API+APP | 🟠 |
| B12 | **Precio de inscripción del torneo por persona** (y cobro) | Campo `price_per_person`, cobro con transferencia/efectivo, visible en la app | API+ADM+APP | 🟠 |
| B13 | En la tarjeta del torneo/liga, **DEBAJO de “jugadores”**, mostrar el **NIVEL y la CATEGORÍA** que exige el evento (hoy falta) | `required_skill_level_name` + `categories` ya existen en `EventSerializer`; pintarlos en `events_screen.dart` | APP | 🟠 |
| B14 | Al estar inscrito, el botón cambia a **“YA NO ME APUNTO”** y al pulsarlo **cancela la inscripción** | Estado `joined` → llamada de baja en `TournamentRegistration` / `EventRegistration` | APP+API | 🟠 |

## § B11 — Pantalla de NOTICIA: cómo debe quedar

**Hoy:** modal con solo TÍTULO + CONTENIDO, publica **inmediatamente** siempre; modelo `NewsPost`
sin imagen/resumen/enlace; app muestra título + cuerpo + **solo fecha**, sin imagen y sin detalle.

**Admin — modal “Publicar / Editar Noticia” (campos exactos):**

1. **TÍTULO** (obligatorio) — con icono de emoji al final (B10)
2. **RESUMEN** (texto corto para la card) — con icono de emoji
3. **CONTENIDO / DESCRIPCIÓN** (textarea largo) — con icono de emoji
4. **IMAGEN** (obligatoria) con **medidas recomendadas visibles** (p. ej. 1200×630 px, JPG/PNG, máx. 5 MB) y previsualización
5. **FECHA Y HORA DE PUBLICACIÓN** (datetime, o “publicar ahora”)
6. **ESTADO**: Borrador / Publicado (hoy no existe borrador real)
7. **MOSTRAR EN EL SLIDER** ☐ (enlaza con B7)
8. **ENLACE OPCIONAL** (URL externa o a detalle)
9. Lista de noticias: estado, **fecha y hora**, editar, despublicar del slider, eliminar

**Modelo `NewsPost`:** añadir `image`, `summary`, `link_url`, `in_slider`; `published_at` con hora
controlada; respetar `status` (crear como borrador sin publicar). Rellenar idiomas sin duplicados
confusos (`title`/`title_es` hoy reciben lo mismo).

**App:** card (en pestaña Noticias y en el slider) con **imagen, título, resumen y fecha+hora**;
al tocar abre el **detalle de la noticia** (imagen, título, cuerpo completo, fecha y hora) — hoy no hay detalle.

## C. Reservas y calendario

| # | Cambio | Detalle | Dónde | Prio |
|---|---|---|---|---|
| C1 | Que **todas** las reservas (app, manual, teléfono) aparezcan en el calendario + revisar navegación del flujo de reserva | Auditoría + pruebas | API+ADM | 🔴 |
| C2 | Botón **ACADEMIA** al lado (o debajo) del botón “Bloquear” en la grilla del calendario | Abre un formulario con: **días de la semana (checkbox/combo: Lun–Dom)**, **rango de horas** (inicio/fin), cancha, y **“¿solo esta vez o se repite?”**. El bloqueo “Academia” aparece cada semana en los días marcados y se puede quitar desde ahí. Si el hueco ya tiene reserva: **avisa y no toca la reserva** | ADM+API | 🟠 |
| C3 | Bloqueos **por rangos** de horas y días | Multi-día + franja (comparte mecanismo con C2) | ADM+API | 🟠 |
| C4 | Al bloquear: **“¿solo este horario o se repite?”** → recurrente semanal con selección de días | Recurrencia persistida (modelo de regla: días + franja + hasta cuándo) | API+ADM | 🟠 |
| C5 | Calendario con vistas **mes / semana / año** | Hoy solo vista de día (`?date=`) | ADM | 🟠 |
| C6 | Modal **Crear Reserva Manual**: checkbox **“CLIENTE NO REGISTRADO”** que revela **3 campos: NOMBRE COMPLETO, TELÉFONO, CORREO** (y oculta el select de clientes) | `apps/adminpanel/templates/adminpanel/calendar.html` (`#modal-booking`) + `CalendarView._action_create_booking` | ADM | 🔴 |
| C6b | Al confirmar, **enviar la confirmación de la reserva por correo al correo del no registrado**, aunque no tenga cuenta (**decidido: siempre al correo indicado**) | Misma plantilla de reservas (logo, club, cancha, hora, jugadores, precio) + política de cancelación (F7). Los administradores reciben su aviso de venta igual por F3/F4 | API | 🔴 |
| C6c | Si el correo ya existe → asociar a esa cuenta y **avisar en el modal** | Cuenta ligera (rol cliente): **sin contraseña conocida, sin verificar, no puede iniciar sesión** hasta verificarse — no relaja ningún permiso y la página sigue funcionando | ADM+API | 🟠 |
| C7 | Checkbox en el modal: reserva por **WHATSAPP** ☐ / **LLAMADA** ☐ — **pueden marcarse uno o los dos** | Campo `Booking.channel` = `app \| whatsapp \| llamada \| mostrador` (multimarca para whatsapp/llamada); el dashboard cuenta cada marca | ADM+API | 🟠 |
| C8 | Validaciones del guest (nombre ≥2, teléfono obligatorio, correo válido); combo de horas con **solo horarios disponibles** reales. **Duraciones: los valores NO cambian (solo las que ya existen)** pero vienen de C11 ✔ decidido | Hoy el modal lista horas fijas y todos los usuarios | ADM | 🔴 |
| C11 | **Duraciones de reserva configurables en el ADMIN y cargadas por la app desde la API** (una sola fuente de verdad) | Hoy están **desincronizadas y hardcodeadas**: app = 90/120 (`kBookingDurations`) y admin = 60/90/120. La lista vive en Ajustes del admin; el modal manual y el wizard de la app la usan igual | ADM+API+APP | 🟠 |
| C10 | Dashboard: contador de reservas por **App / WhatsApp / Llamada / Mostrador** (hoy ya existen las cards `channel_counts`) + **usuarios distintos** que reservaron por cada canal | `ReportService.bookings_by_channel` + nuevo conteo de usuarios por canal en `dashboard.html` | ADM | 🟡 |
| C12 | **Registro de reservas (calendario): columna/badge CLARO de CANAL** (App / WhatsApp / Llamada / Mostrador) en cada reserva — hoy solo un texto de 9px casi invisible | `calendar.html`: badge de canal igual que “PAGADO”, visible en cada fila de reserva | ADM | 🟠 |
| C13 | **Desglose del cobro en el flujo de reserva ilegible / se corta** en el campo: el detalle de por qué cuesta eso la reserva (segmentos por franja) se recorta. **Texto más pequeño**, sin cortes (wrap completo), formato compacto por línea | `booking_wizard_screen.dart`: resumen del desglose con tipografía menor y ajuste de línea — sin `ellipsis`/`overflow` que corte | APP | 🟠 |

## D. Usuarios, roles y sesión

| # | Cambio | Detalle | Dónde | Prio |
|---|---|---|---|---|
| D1 | Sesión larga + checkbox **RECORDARME** en login ✔ decidido: con “recordarme” la sesión **NUNCA caduca hasta que el usuario haga LOGOUT**; sin la marca = comportamiento actual (7 días) | Hoy JWT: acceso 15 min / refresh 7 días. Implementación: refresh token sin caducidad (o muy largo) con “recordarme”, revocado al hacer logout | API+APP | 🟠 |
| D2 | = A5 (columnas **NIVEL y CATEGORÍA** visibles/editables en usuarios) | | ADM | 🟡 |

## E. Pagos y precios

| # | Cambio | Detalle | Dónde | Prio |
|---|---|---|---|---|
| E1 | **Precio correcto** — caso del operador: “$8/hora × 4 personas × 1 hora = 32, calcula 30”. **Diagnóstico a fondo en § E1**: el cálculo debe salir SIEMPRE de la configuración del admin **por franja y por día** según el panfleto del club | Cobrar cada segmento según su franja (multi-banda), sin saltos a precios inventados, con desglose visible en app y admin | API | 🔴 |
| E2 | Suite de pruebas con el **panfleto real** como fixture | Lun–Vie 06–08:30 $6 · 09–16:30 $5 · 17–22:30 $8 · Sáb/Dom 17–22:30 $6 (por persona/hora). Caso obligatorio: **4 × 1 h banda $8 = 32 exacto**; multi-banda, huecos, bordes de franja, 90/120 min, jugadores 1–8 | API (tests) | 🔴 |
| E3 | Estado “capturado” que se lea **PAGADO** | Etiqueta en admin y app | ADM+APP | 🟡 |

## § E1 — Revisión a fondo del cálculo (por qué “32” sale “30”)

**Cadena real verificada en código** (`apps/pricing/services.py`, `apps/bookings/services.py`,
`apps/bookings/serializers.py`, `mobile/lib/features/booking/`):

1. `TariffService.compute = tarifa_persona/hora × jugadores × horas` (`horas = duración/60`).
2. La franja se elige **solo por la hora de inicio** (`start_time ≤ inicio < end_time`): una reserva que cruza dos franjas se cobra **toda** a la franja de inicio → multi-banda mal cobrada.
3. **Huecos del panfleto** (08:30–09:00 y 16:30–17:00) y horas sin regla → **caen al `price_base` de la cancha** (precio heredado, dividido ÷4 en la migración 0005) → salen números “raros”.
4. `players` heredado = **4** cuando la app publicada (build 13) no lo envía (`serializers.py`).
5. La app solo ofrece **90/120 min** (default 90) y la reserva manual del admin 60/90/120 → “1 hora” solo se puede reservar hoy desde el admin.

**Los dos mecanismos que producen exactamente 30** (matemática cerrada: 30 ÷ 4 jugadores = 7,5 = tarifa×horas):

- **(A) Franja incorrecta + duración default**: banda $5 × 4 jugadores × 90 min (1,5 h) = **30**. El usuario cree “1 hora a $8” pero la app reservó 90 min en franja $5.
- **(B) Salto al precio base**: reserva de 60 min que empieza en hueco (08:45, 16:45) o fuera de franja → `price_base` heredado 7,50 × 4 × 1 h = **30** en vez de 32.

**Corrección (todo el precio sale de la configuración del ADMIN, por franja y por día, según el panfleto):**

1. Cobrar **cada segmento de 30 min con la franja que le corresponde** (multi-banda → suma de segmentos).
2. Franja definida por **día (Lun–Dom / entre semana / finde) + rango horario** en `PriceRule`, tal como el panfleto: Lun–Vie 06–08:30 $6 · 09–16:30 $5 · 17–22:30 $8 · Sáb/Dom 17–22:30 $6 (persona/hora).
3. **Nada de precios inventados**: si un hueco no está cubierto por ninguna franja, se usa la tarifa configurada por el admin para esa cancha (visible en Ajustes, etiquetada como tarifa base por persona/hora) y así aparece **en el desglose**; el panfleto debe poder cubrirse entero sin huecos.
4. **Desglose visible** en app, admin y correos: franjas usadas, tarifa de cada una, jugadores, horas, total.
5. Compatibilidad: peticiones sin `players` siguen tarifándose como 4 (build 13) pero el desglose lo indica.

**Prueba de aceptación:** 4 jugadores × 1 h en franja $8 (entre semana, 17:00–22:30) → **32.00 exacto** en app iOS, Android y admin.

## F. Notificaciones, push y correos

| # | Cambio | Detalle | Dónde | Prio |
|---|---|---|---|---|
| F1 | Push visible en el **teléfono** (notificación del sistema), no solo dentro de la app | El envío FCM ya lleva `notification=`; revisar permisos/registro APNS y presentación en foreground | APP | 🔴 |
| F2 | **Borrar notificaciones** | No existe endpoint DELETE en `/api/notifications/` ni borrado en la app → crear ambos y sincronizar | API+APP | 🟠 |
| F3 | Avisar por **CORREO ELECTRÓNICO** a **SUPERADMIN y administradores** de cada venta/reserva realizada (app, manual, no registrado) | Hoy existe aviso **push** a admins (`notify_admins`), pero **no hay app de administración** → cambiar a correo | API | 🟠 |
| F4 | **Quitar el push a administradores** (no hay app admin) y dejar **correo por cada reserva** a los roles elegidos. El push sigue solo para el cliente en la app | | API | 🟠 |
| F9 | **Configurable en SETTINGS** (admin): **casillas por rol** para recibir aviso de ventas por correo, con **superadmin y dueño marcados por defecto** ✔ decidido | Nueva opción en `/adminpanel/settings/` (Ajustes): superadmin ☑, dueño ☑ (gerente/recepcionista opcional, sin marcar) | ADM+API | 🟠 |
| F5 | **Textos de los correos** (marca, saludo Ambato, datos del club) **editables desde SETTINGS** por el administrador, con los textos actuales como valores por defecto | Nueva sección en `/adminpanel/settings/` (Ajustes) para editar el cuerpo de cada correo; hoy están hardcodeados en `apps/notifications/services.py` + `apps/users/emails.py` | ADM+API | 🟠 |
| F6 | Detalle técnico de F5: plantillas guardadas en BD como **fuente de verdad (SIN fallback silencioso)** — la fila editada ES el contenido; los defaults del código solo **siembran** (`manage.py seed_email_templates` / botón “Restaurar textos”), i18n es/en ✔ implementado | | API | 🟡 |
| F7 | El correo de reserva incluye la **política de cancelación** configurada en el admin | `CancellationPolicy` vigente | API | 🟠 |
| F8 | Al reservar: **aceptar políticas de cancelación** (checkbox obligatorio + registro de aceptación) | | APP+API | 🟠 |
| F10 | **CANCELACIONES por correo + notificación**: toda cancelación (del usuario en la app, del admin en el calendario, o automática) avisa **AL USUARIO** por email + push + in-app **y A LOS ADMINS por email** (hoy el admin NO se entera de las cancelaciones) | `BookingService.cancel` añade `notify_admins_task` con nueva plantilla `admin_booking_cancelled` (editable en Ajustes, mismo sistema F5); `booking_cancelled` al usuario ya incluye email | API | 🔴 |
| F11 | **Reserva de invitado (WhatsApp/teléfono, sin cuenta) → confirmación por correo al indicado** con **el mismo texto y estados que las demás reservas** (pago en cancha o transferencia), sin credenciales | Ya codificado vía `BookingService.confirm` (C6b): `notify_task("booking_confirmed")` → email al `user.email` del guest aunque esté sin verificar. **Verificar en producción** + dejar constancia | API | 🟠 |

## G. App — Home y perfil

| # | Cambio | Detalle | Dónde | Prio |
|---|---|---|---|---|
| G1 | El botón del saludo (“Hola, …”) es **el mismo** botón **RESERVAR AHORA** → abre el wizard. **Además se RESTAURA el botón grande “RESERVA AHORA” al final del home** (se borró sin pedirlo en `bf4ece3`): **ambos conviven — NUNCA eliminar el hero NI el botón grande** | `home_screen.dart` + `reserve_button.dart` (restaurado) | APP | 🟡 |
| G2 | **DEBAJO del botón grande “RESERVA AHORA”**: slider **“FOTOS DEL CLUB”** (ver § J — reutilizando banners, sin título, visor a pantalla completa) | Orden final home: hero → slider unificado → club info → **RESERVA AHORA** → **Fotos del Club** | APP+ADM | 🟠 |

## H. Panel y reportes

| # | Cambio | Detalle | Dónde | Prio |
|---|---|---|---|---|
| H1 | **Cumpleaños en `/adminpanel/users/`**: sobre la tabla (roles y usuarios), **dos cards CSS** con el estilo actual del panel: (1) **“Cumpleaños de ESTE MES”** — muestra los días (p. ej. 4, 10…) y el total de personas; (2) **“Cumpleaños del PRÓXIMO MES”**. **Al hacer clic** en cada card se **filtra la tabla de abajo** mostrando solo esos usuarios; el filtro se limpia al volver a tocar la card. El **botón Exportar** (como el “Exportar Reporte CSV 📥” de reportes) debe **exportar la lista filtrada** (cumpleaños del mes / próximo mes) | `User.birth_date`; filtro por mes en `UsersAdminView` + cards y acciones en la plantilla `users.html` | ADM | 🟡 |
| H2 | Ocultar en admin **descripción y tipo de cancha** (solo admin) | | ADM | 🟡 |
| H3 | Reportes: **horas de alquiler por cancha**, canchas **frías/calientes**, topes **máximos/mínimos** por franja horaria | Nuevos agregados + vista | API+ADM | 🟠 |

## I. PRINCIPIO GLOBAL — NADA HARDCODEADO EN LA APP

> **Regla:** nada en la app puede estar hardcodeado. **Todos los cálculos y valores (pagos,
> importes, duraciones, límites, textos configurables…) vienen del Admin por API.** Lo que hoy
> está fijo en el código de la app se elimina y se carga desde la administración.

| # | Hardcodeo encontrado hoy (archivo) | Valor fijo | Origen correcto (Admin → API) | Prio |
|---|---|---|---|---|
| I1 | `mobile/lib/features/booking/widgets/booking_constants.dart` | `kBookingDurations = [90, 120]` | Duraciones configurables en Ajustes (ver C11) | 🟠 |
| I2 | mismo archivo | `kSlotMinutes = 30` (franja de reserva) | Config de horarios del admin (mismo valor que `SLOT_MINUTES` en backend) | 🟠 |
| I3 | mismo archivo | `kBookingPlayers = [1..8]` | Rango de jugadores configurable en Admin | 🟡 |
| I4 | `lib/features/booking/transfer_proof_screen.dart` | imagen 1920 px, calidad 85, máx. **5 MB** | Límites de imagen configurables (Ajustes) | 🟡 |
| I5 | `lib/core/form_validation.dart` | contraseña mínima **8** | Política de contraseña del Admin (hoy además discrepa con el SRS) | 🟡 |
| I6 | `lib/features/profile/profile_screen.dart` | `_languages = [es, en]` | Idiomas desde el API (`settings.LANGUAGES`) | 🟡 |
| I7 | `lib/features/auth/register_screen.dart` | fecha de nacimiento −90…−10 años (inicial −18) | Política de edad configurable | 🟡 |
| I8 | `lib/features/notifications/notification_preferences_screen.dart` | 14 tipos de notificación hardcodeados | El API devuelve los tipos disponibles (`/notifications/preferences/`) | 🟡 |
| I9 | `lib/features/booking/widgets/time_grid.dart` | rangos mañana `< 12` / tarde `< 18` | Derivados del horario del club o configurables | 🟡 |
| I10 | `lib/features/booking/widgets/court_step.dart`, `payment_method_screen.dart` | símbolo **`$`** fijo en los precios | Moneda y formato desde configuración del club (hoy USD) | 🟠 |
| I11 | `lib/features/auth/auth_state.dart` | `consent_version: '1.0'` | Versión de consentimiento desde el API (GDPR) | 🟡 |

**Ya correcto (sin tocar):** precios y totales calculados en el backend (`/bookings/preview/` →
`price`/`per_person`) ✔ · datos del club desde `/api/club/` ✔ · banners desde `/api/banners/` ✔ ·
el fallback `127.0.0.1:28002` solo en debug (en release lanza error) ✔ · colores de marca y textos
i18n (no son configuración de negocio) ✔.

## J. Galería de fotos del club (NUEVO — reutilizando BANNERS)

> **Decisión: reutilizar el sistema de BANNERS (`PromoBanner`) como galería**, no crear un
> módulo de cero. `PromoBanner` ya tiene `image` + `subtitle_i18n` (la descripción de la
> foto) + admin + API `/banners/` + carrusel en home. Solo se **transforma** esa sección.
> El slider lleva **solo las fotos, SIN título** (igual que el slider de eventos); en el
> admin se pone la **descripción de la foto**. Al pulsar una foto se ve **a pantalla
> completa** y se **navega** entre fotos.
> **POSICIÓN EXACTA en home: DEBAJO del botón grande "RESERVA AHORA"** (al final del
> home). El hero sigue siendo CTA y el botón grande se restaura — nada se elimina.

| # | Requisito | Detalle de implementación | Ámbito | Prio |
|---|---|---|---|---|
| J1 | **Transformar la sección de BANNERS en Galería de Fotos** (reutilizar `PromoBanner`, no rehacer) | Renombrar/reusar modelo+API `/banners/`+admin como galería; `subtitle_i18n` = descripción de la foto | API+ADM+APP | 🟠 |
| J2 | **Slider solo con las fotos, SIN título** (igual que el slider de eventos) | `BannerCarousel`/`feed_slider`: mostrar solo `image`, sin overlay de título | APP | 🟠 |
| J3 | **Visor a pantalla completa**: al pulsar una foto se abre completa y se **navega** (siguiente/anterior) | PageView + zoom sobre las fotos de `/banners/` | APP | 🟠 |
| J4 | **POSICIÓN**: el slider de fotos va **DEBAJO del botón grande "RESERVA AHORA"** (último elemento del home) | `home_screen.dart`: orden final = hero → slider unificado → club info → botón RESERVA AHORA → **slider Fotos del Club** | APP | 🟠 |
| J5 | **Admin**: descripción de la foto (etc.) — reutilizar el admin de `PromoBanner` (campo `subtitle_i18n`) | Sin admin nuevo; se reusa la gestión de banners existente | ADM | 🟠 |
| J6 | *(opcional)* Subida de fotos por usuarios (si se quiere además del admin) | Extender con `POST /gallery/`; hoy con el admin de banners ya hay galería | API+APP | 🟡 |

## iOS / Store

| # | Cambio | Prio |
|---|---|---|
| i1 | Fixes 🔴 + suite completa (Django `make test-dev`, `flutter test`, e2e) | 🔴 |
| i2 | Build **15** (`1.0.0+15`) firmado con el certificado de distribución | 🔴 |
| i3 | TestFlight + envío a revisión vía API `reviewSubmissions` | 🔴 |
| i4 | Release notes, capturas y metadata es-ES/en-US actualizadas | 🟠 |
| i5 | Android (AAB) después, mismo set de fixes | 🟡 |

---

## Decisiones

**Resueltas:**

1. **Canal WhatsApp/Llamada** (C7): **checkbox**, pueden marcarse **uno o los dos**; el dashboard cuenta cada marca. ✔ decidido 2026-12-15
2. **Persona no registrada** (C6): **sí**, cuenta ligera — sin romper la seguridad: sin contraseña conocida, sin verificar, no inicia sesión hasta verificarse, sin saltarse permisos. ✔ decidido 2026-12-15
3. **Duración de reserva manual** (C8/C11): **los valores NO cambian** (solo los que ya existen), pero la lista pasa a **configurarse en el admin y cargarse en la app por API** (una sola fuente; hoy app 90/120 y admin 60/90/120 están desincronizadas). ✔ decidido 2026-12-15
4. **Correo de confirmación al no registrado** (C6b): **sí, siempre al correo del no registrado**. ✔ decidido 2026-12-15
5. **Sesión** (D1): “recordarme” = **NUNCA caduca hasta que el usuario haga LOGOUT** en su app; sin la marca = 7 días. ✔ decidido 2026-12-15
6. **Avisos de ventas por correo** (F9): **casillas por rol** con **superadmin y dueño marcados por defecto**. ✔ decidido 2026-12-15
7. **Slider** (B3): **un solo slider con todo** (quedadas, torneos, ligas, eventos y noticias), cada card independiente. ✔ decidido 2026-12-15
8. ~~Duraciones en la app~~ — **cerrada**: no cambian, solo las existentes (decidido 2026-12-15).

**Abiertas: NINGUNA — el diseño queda cerrado.**

## Orden de ejecución propuesto

1. **Fase 1 (🔴):** E1/E2 precio · C6–C8 reserva manual · B3 slider · F1/F2 notificaciones · C1 calendario.
2. **Fase 2:** A1–A4 nivel/categoría + B1/B1b/B2/B12 torneos y ligas.
3. **Fase 3 (admin):** C2–C5 calendario/bloqueos · C10 dashboard · H1–H3 · F3–F8 correos/políticas.
4. **Fase 4 (pulido app):** G1/G2 · B4–B10 · E3 · D1.
5. **Fase 5 (publicación):** iOS build 15 → TestFlight → revisión → Android.
