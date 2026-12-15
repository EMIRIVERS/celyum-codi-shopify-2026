import '@shopify/ui-extensions/preact';
import {render} from 'preact';

import {CodiPago} from './CodiPago';

// Estado del pedido (cuentas de cliente): el pedido siempre está disponible.
export default function extension() {
  render(<Extension />, document.body);
}

function Extension() {
  const orderId = shopify.order.value?.id;
  return (
    <CodiPago
      orderId={orderId}
      getToken={() => shopify.sessionToken.get()}
      t={(key, replacements) => shopify.i18n.translate(key, replacements)}
      formatMoney={(amount) => shopify.i18n.formatCurrency(amount, {currency: 'MXN'})}
    />
  );
}
