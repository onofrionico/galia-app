# Pantalla de cocina

La pantalla de cocina muestra las comandas en una tablet o monitor táctil, en vez de (o además de) imprimirlas.
Sirve para cocina, barra o cualquier estación de preparación.

## Configurarla (admin)

1. **Ajustes del POS → Estaciones de preparación:** en la estación, tildá **Pantalla de cocina**. Si ya no querés
   que imprima, destildá **Imprime comandas** (se pueden dejar las dos).
2. Ajustá cuándo se pone amarilla y roja una comanda (en minutos). Por defecto, 8 y 15.
3. Creá un usuario para la tablet con el permiso **Cocina** (Permisos → módulo Cocina).

## Preparar la tablet

1. Abrí Galia en el navegador de la tablet, entrá con el usuario de cocina y andá a **/cocina** (o al menú
   **Pantalla de cocina**).
2. Elegí la estación. La tablet la recuerda. Para cambiarla, mantené apretado el nombre de la estación 3 segundos.
3. Tocá **Tocá para empezar**: así la pantalla puede sonar cuando entra una comanda. Hay que hacerlo cada vez que se
   abre la página.

Una estación que no tiene impresora propia imprime sus comandas en la impresora de caja marcada como cocina (con el
nombre de la estación arriba, por ejemplo **COCINA MOSTRADOR**). Así, si hoy todo sale por la impresora de la caja,
podés asignarle categorías a una estación nueva y las comandas siguen saliendo en la misma impresora.

## Mirarla sin tocar nada (solo mirar)

Para ver cómo se ve la pantalla con las comandas reales sin cambiar nada de la operación:

1. En la estación que ya imprime sus comandas, tildá **Pantalla de cocina** y dejá tildado **Imprime comandas**.
   Las comandas siguen saliendo por la impresora como siempre. Si todo sale por la impresora de la caja, asignale a la
   estación las categorías que querés ver (**Categorías de Productos** → **Estación (comandas)**): las comandas siguen saliendo en la caja,
   solo que con el nombre de la estación como título.
2. Entrá a **Pantalla de cocina** (en el menú, o /cocina) con un usuario admin o con el permiso Cocina. En la lista de
   estaciones, tocá **Solo mirar** debajo de la estación. Si el dispositivo ya tenía una estación elegida y entra
   directo, mantené apretado el nombre de la estación 3 segundos para volver a la lista. También se puede abrir
   directo **/cocina?solo_mirar=1**.
3. Arriba aparece la franja amarilla **Solo mirar**. Las tarjetas no se pueden tocar: no se marca nada en
   preparación ni lista, y no le llega ningún aviso a la caja ni a los mozos. **Todo el día** funciona igual.
   **Salir** vuelve a la lista de estaciones. Solo mirar no deja recordada la estación en ese dispositivo.
4. Al terminar, destildá **Pantalla de cocina** en la estación.

Mientras la estación también imprime, la caja no avisa en rojo si la pantalla no está abierta.

## Uso en la cocina

- Cada tarjeta es una comanda: mesa (o mostrador o PedidosYa), mozo, tanda y cuánto hace que entró.
- **Tocá arriba de la tarjeta** para empezarla (azul) y volvé a tocar cuando está lista.
- **Tocá un ítem** para marcar solo ese ítem.
- **Deshacer** aparece 10 segundos después de cada toque.
- Las listas pasan a la franja de abajo, **Listas para retirar**. Si se marcó por error, tocala y vuelve a preparación.
- Una tarjeta con borde rojo tiene un aviso (un ítem anulado o una nota nueva): tocala para darlo por visto.
- **Todo el día** suma lo que falta hacer entre todas las comandas.

## En el salón y la caja

- El mozo ve arriba, en el celular, **Para retirar** con sus mesas, y el teléfono vibra. Al llevar el plato, entra a
  la mesa y toca **Entregado**.
- La caja ve **Para retirar** en la barra de arriba (mostrador y PedidosYa los entrega la caja). Si se pone rojo, una
  pantalla de cocina de una estación que no imprime perdió la conexión: revisá la tablet o volvé a activar la
  impresora de esa estación. Si la estación también imprime, no se avisa, porque las comandas igual salen en papel.
