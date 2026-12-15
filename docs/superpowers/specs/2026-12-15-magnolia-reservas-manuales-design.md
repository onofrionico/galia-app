# Cena Magnolia: reservas cargadas a mano (WhatsApp, teléfono, en persona)

## Por qué
Hay gente que reserva la cena por WhatsApp u otros medios y no por la landing. Hasta ahora no había forma de
registrarlas en Galia, así que no ocupaban lugar en los cupos, no aparecían en Cocina y no se les podía tomar el menú.

## Qué se puede hacer
En **Galia › Eventos › Reservas**, el botón **Nueva reserva** (permiso `Eventos`) abre un formulario con:
- Nombre (único dato obligatorio), teléfono y mail (opcionales), nota interna (opcional, no la ve el cliente).
- Horario (con los lugares libres de cada uno) y cantidad de comensales.
- Por comensal, lo mismo que la landing: menú infantil, sin TACC, vegetariano, maridaje, entrada, principal, postre
  (cuando corresponde) y alergias.
- **Seña**, elegida por reserva:
  - **Link de pago de Mercado Pago** (por defecto): la reserva queda `pendiente` con los lugares apartados las horas que
    elija el admin (6 a 72, por defecto 24). Galia muestra el link para copiarlo o mandarlo directo por WhatsApp, y se
    confirma sola al acreditarse el pago, igual que las de la landing (mismo `external_reference`, aviso y respaldo).
  - **Sin seña**: queda `confirmada` con seña $0; el total se cobra entero la noche de la cena con la venta normal del POS.

## Reglas
- El backend valida y calcula todo igual que en la landing (menú, precios, seña, cupo con lock). **No se sobrevende:**
  si no entran en el horario, 409 con los lugares que quedan.
- No hace falta que las reservas estén abiertas al público: se puede cargar con la landing cerrada o después de la
  fecha de cierre. Sí tiene que haber menú (entrada y principal activos) y la cena no puede haber pasado.
- La reserva queda con `source = 'manual'`, quién la cargó (`created_by`) y en el historial
  (`reservation_created_manually`). En la lista se ve "Cargada a mano".
- **Sin mail:** no se mandan mails (confirmación, cambio de horario, cancelación) y no entra en la invitación a Mis
  cafecitos. "Reenviar mail" no aparece. Al cliente se le avisa por WhatsApp.
- **Sin teléfono:** no aparece el botón "Mandar por WhatsApp"; queda "Copiar link" / "Copiar mensaje".
- **Sin seña:** el mail de confirmación no muestra "Seña pagada" y dice "A pagar en la cena". En el POS no aparece en
  "Aplicar seña de reserva" (no hay nada para aplicar).
- Si Mercado Pago no genera el link: la reserva queda `vencida` (libera los lugares) y se avisa para reintentar o
  cargarla sin seña.

## Datos
Migración `c6a8_dinner_manual_reservations`: `dinner_reservations.source` (NOT NULL, default `web`), `created_by` (FK
users), `notes` (255), y `email` y `phone` pasan a ser opcionales (la landing los sigue exigiendo).

## Fuera de alcance (posibles siguientes pasos)
- Seña cobrada por fuera (transferencia o efectivo) registrada como pagada: hoy se usa el link de MP o "sin seña".
  Si se agrega, hay que definir con qué medio entra en el POS y cómo impacta en caja.
- Editar los platos de una reserva ya cargada.
- Sobrepasar el cupo a propósito ("lugar extra").
