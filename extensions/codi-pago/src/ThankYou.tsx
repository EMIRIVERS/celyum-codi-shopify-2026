import '@shopify/ui-extensions/preact';
import {render} from 'preact';

import {CodiPago} from './CodiPago';

// Página de gracias: el id del pedido viene de la confirmación de compra.
export default function extension() {
  render(<Extension />, document.body);
}

function Extension() {
  const orderId = shopify.orderConfirmation.value?.order?.id;
  // El checkout token liga esta pantalla con la compra del invitado (ver backend/buyer_auth.py).
  const checkoutToken = shopify.checkoutToken.value;
  return (
    <CodiPago
      orderId={orderId}
      checkoutToken={checkoutToken}
      getToken={() => shopify.sessionToken.get()}
      t={(key, replacements) => shopify.i18n.translate(key, replacements)}
      formatMoney={(amount) => shopify.i18n.formatCurrency(amount, {currency: 'MXN'})}
    />
  );
}
