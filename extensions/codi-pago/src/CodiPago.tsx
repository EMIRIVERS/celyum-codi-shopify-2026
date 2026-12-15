import {useEffect, useRef, useState} from 'preact/hooks';

import {BACKEND_URL} from './config';

/** Respuesta de GET /api/checkout/cobro (backend/src/codi/charges.py: buyer_view). */
interface Cobro {
  estado:
    | 'PREPARANDO'
    | 'PENDIENTE'
    | 'PAGADO'
    | 'EN_REVISION'
    | 'CANCELADO'
    | 'NO_DISPONIBLE'
    | 'NO_APLICA';
  pedido?: string;
  montoCentavos?: number;
  ahora?: number;
  qr?: string;
  venceEn?: number;
  vigencia?: number;
  envios?: number;
  enviosMaximos?: number;
  celular?: string | null;
  link?: string | null;
  puedeUsarLink?: boolean;
}

type Vista = Cobro['estado'] | 'SIN_ACCESO';

export interface CodiPagoProps {
  orderId: string | undefined;
  /** Checkout token de la compra (solo en la página de gracias): prueba que eres el comprador. */
  checkoutToken?: string;
  getToken: () => Promise<string>;
  t: (key: string, replacements?: Record<string, string>) => string;
  formatMoney: (amount: number) => string;
}

class ErrorDeApi extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

const FINALES: Vista[] = ['PAGADO', 'EN_REVISION', 'CANCELADO', 'NO_DISPONIBLE', 'NO_APLICA', 'SIN_ACCESO'];
const CADA_MS = 3000;
const MAXIMO_CONSULTAS = 1200; // ~1 hora

function mmss(segundos: number): string {
  const s = Math.max(0, Math.floor(segundos));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

export function CodiPago({orderId, checkoutToken, getToken, t, formatMoney}: CodiPagoProps) {
  const [cobro, setCobro] = useState<Cobro | null>(null);
  const [vista, setVista] = useState<Vista | null>(null);
  const [sinConexion, setSinConexion] = useState(false);
  const [intento, setIntento] = useState(0);
  const [ahora, setAhora] = useState(Date.now() / 1000);
  const [celular, setCelular] = useState('');
  const [otroNumero, setOtroNumero] = useState(false);
  const [aviso, setAviso] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [pidiendoLink, setPidiendoLink] = useState(false);
  const [renovando, setRenovando] = useState(false);
  const desfase = useRef(0);
  // Si el pago llega mientras la página está abierta, se celebra distinto.
  const vioPendiente = useRef(false);

  async function llamar(ruta: string, cuerpo?: object): Promise<any> {
    const headers: Record<string, string> = {
      Authorization: `Bearer ${await getToken()}`,
      'Content-Type': 'application/json',
    };
    if (checkoutToken) headers['X-Checkout-Token'] = checkoutToken;
    const res = await fetch(`${BACKEND_URL}${ruta}`, {
      method: cuerpo ? 'POST' : 'GET',
      headers,
      body: cuerpo ? JSON.stringify(cuerpo) : undefined,
    });
    const datos = await res.json().catch(() => ({}));
    if (!res.ok) throw new ErrorDeApi(datos.error || t('errorGeneral'), res.status);
    return datos;
  }

  function recibir(datos: Cobro) {
    if (datos.ahora) desfase.current = datos.ahora - Date.now() / 1000;
    if (datos.estado === 'PENDIENTE') vioPendiente.current = true;
    setCobro(datos);
    setVista(datos.estado);
    setSinConexion(false);
  }

  useEffect(() => {
    if (!orderId) return;
    let detenido = false;
    let temporizador: ReturnType<typeof setTimeout> | undefined;
    let consultas = 0;

    const consultar = async () => {
      consultas += 1;
      let siguiente: Vista | undefined;
      try {
        const datos: Cobro = await llamar(
          `/api/checkout/cobro?pedido=${encodeURIComponent(orderId)}`,
        );
        if (detenido) return;
        recibir(datos);
        siguiente = datos.estado;
      } catch (error) {
        if (detenido) return;
        if (error instanceof ErrorDeApi && error.status === 403) {
          setSinConexion(false);
          setVista('SIN_ACCESO');
          return;
        }
        setSinConexion(true);
      }
      if (detenido || (siguiente && FINALES.includes(siguiente)) || consultas >= MAXIMO_CONSULTAS) {
        return;
      }
      temporizador = setTimeout(consultar, siguiente === 'PREPARANDO' ? 2000 : CADA_MS);
    };

    consultar();
    return () => {
      detenido = true;
      if (temporizador) clearTimeout(temporizador);
    };
  }, [orderId, intento]);

  useEffect(() => {
    if (vista !== 'PENDIENTE') return;
    const id = setInterval(() => setAhora(Date.now() / 1000 + desfase.current), 1000);
    return () => clearInterval(id);
  }, [vista]);

  if (!orderId || vista === 'NO_APLICA') return null;

  // Cargando: todavía no sabemos nada del cobro.
  if (!cobro || vista === 'PREPARANDO') {
    if (sinConexion) {
      return (
        <s-banner tone="warning" heading={t('sinConexionTitulo')}>
          <s-stack gap="base">
            <s-text>{t('sinConexionTexto')}</s-text>
            <s-button variant="secondary" onClick={() => setIntento((n) => n + 1)}>
              {t('reintentar')}
            </s-button>
          </s-stack>
        </s-banner>
      );
    }
    if (vista === 'SIN_ACCESO') {
      return (
        <s-banner tone="info" heading={t('sinAccesoTitulo')}>
          <s-text>{t('sinAccesoTexto')}</s-text>
        </s-banner>
      );
    }
    return (
      <s-section heading={t('titulo')}>
        <s-stack gap="base">
          <s-stack direction="inline" gap="small-200" alignItems="center">
            <s-spinner accessibilityLabel={t('preparando')} />
            <s-text>{t('preparando')}</s-text>
          </s-stack>
          <s-skeleton-paragraph />
        </s-stack>
      </s-section>
    );
  }

  const pedido = cobro.pedido ?? '';
  const monto = formatMoney((cobro.montoCentavos ?? 0) / 100);

  if (vista === 'PAGADO') {
    return (
      <s-banner
        tone="success"
        heading={vioPendiente.current ? t('pagadoEnVivoTitulo') : t('pagadoTitulo')}
      >
        <s-stack gap="small-200">
          {cobro.montoCentavos != null && <s-heading>{monto}</s-heading>}
          {pedido && <s-text>{t('pedidoRef', {pedido})}</s-text>}
          <s-text type="small" color="subdued">{t('pagadoTexto')}</s-text>
        </s-stack>
      </s-banner>
    );
  }
  if (vista === 'SIN_ACCESO') {
    return (
      <s-banner tone="info" heading={t('sinAccesoTitulo')}>
        <s-text>{t('sinAccesoTexto')}</s-text>
      </s-banner>
    );
  }
  if (vista === 'EN_REVISION') {
    return (
      <s-banner tone="warning" heading={t('revisionTitulo')}>
        <s-text>{t('revisionTexto')}</s-text>
      </s-banner>
    );
  }
  if (vista === 'CANCELADO') {
    return (
      <s-banner tone="info" heading={t('canceladoTitulo')}>
        <s-text>{t('canceladoTexto')}</s-text>
      </s-banner>
    );
  }
  if (vista !== 'PENDIENTE') {
    return (
      <s-banner tone="critical" heading={t('noDisponibleTitulo')}>
        <s-text>{t('noDisponibleTexto')}</s-text>
      </s-banner>
    );
  }

  const vigencia = Math.max(cobro.vigencia ?? 1800, 1);
  const restante = Math.max((cobro.venceEn ?? 0) - ahora, 0);
  const vencido = restante <= 0;
  const porVencer = !vencido && restante < 120;
  const sinEnvios = (cobro.envios ?? 0) >= (cobro.enviosMaximos ?? 3);
  const yaEnviado = Boolean(cobro.celular) && !otroNumero;

  async function enviarAlCelular() {
    const digitos = celular.replace(/\D/g, '');
    if (digitos.length !== 10) {
      setAviso(t('celularInvalido'));
      return;
    }
    setEnviando(true);
    setAviso(null);
    try {
      recibir(await llamar('/api/checkout/cobro/celular', {pedido: orderId, celular: digitos}));
      setOtroNumero(false);
      setCelular('');
    } catch (error) {
      setAviso((error as Error).message);
    } finally {
      setEnviando(false);
    }
  }

  async function pedirLink() {
    setPidiendoLink(true);
    setAviso(null);
    try {
      const {url} = await llamar('/api/checkout/cobro/link', {pedido: orderId});
      setCobro({...cobro!, link: url});
    } catch (error) {
      setAviso((error as Error).message);
    } finally {
      setPidiendoLink(false);
    }
  }

  async function renovar() {
    setRenovando(true);
    setAviso(null);
    try {
      recibir(await llamar('/api/checkout/cobro/nuevo-qr', {pedido: orderId}));
    } catch (error) {
      setAviso((error as Error).message);
    } finally {
      setRenovando(false);
    }
  }

  const mostrarLink = Boolean(cobro.puedeUsarLink) && !vencido;

  return (
    <s-section heading={t('titulo')}>
      <s-stack gap="base">
        <s-stack gap="none">
          <s-heading>{monto}</s-heading>
          <s-text color="subdued">
            {vencido ? t('pedidoRef', {pedido}) : t('pedidoVence', {pedido, tiempo: mmss(restante)})}
          </s-text>
        </s-stack>

        {vencido ? (
          <s-banner tone="warning" heading={t('vencidoTitulo')}>
            <s-button variant="primary" loading={renovando} onClick={renovar}>
              {t('nuevoCodigo')}
            </s-button>
          </s-banner>
        ) : (
          <s-stack gap="base">
            {/* Acción principal: el cobro llega a la app del banco, sin escanear nada. */}
            {yaEnviado ? (
              <s-banner tone="info" heading={t('celularEnviadoTitulo')}>
                <s-stack gap="base">
                  <s-text>{t('celularEnviado', {digitos: cobro.celular ?? ''})}</s-text>
                  {sinEnvios ? null : (
                    <s-button variant="secondary" onClick={() => setOtroNumero(true)}>
                      {t('otroNumero')}
                    </s-button>
                  )}
                </s-stack>
              </s-banner>
            ) : sinEnvios ? (
              <s-text color="subdued">{t('celularLimite')}</s-text>
            ) : (
              <s-stack gap="base">
                <s-phone-field
                  label={t('celularCampo')}
                  autocomplete="tel-national"
                  value={celular}
                  error={aviso === t('celularInvalido') ? aviso : undefined}
                  onInput={(event) => {
                    const campo = event.currentTarget as unknown as {value?: string} | null;
                    setCelular(campo?.value ?? '');
                    if (aviso) setAviso(null);
                  }}
                />
                <s-button
                  variant="primary"
                  inlineSize="fill"
                  loading={enviando}
                  onClick={enviarAlCelular}
                >
                  {t('celularBoton')}
                </s-button>
              </s-stack>
            )}

            {/* Alternativa: el QR queda plegado para no competir con el cobro al celular. */}
            <s-details>
              <s-summary>{t('qrTitulo')}</s-summary>
              <s-stack gap="base">
                <s-text color="subdued">{t('instrucciones')}</s-text>
                <s-box
                  padding="base"
                  border="base"
                  borderRadius="large"
                  background="base"
                  inlineSize="100%"
                  maxInlineSize="260px"
                >
                  <s-qr-code
                    content={cobro.qr ?? ''}
                    size="fill"
                    border="none"
                    accessibilityLabel={t('qrEtiqueta', {pedido})}
                  />
                </s-box>
                <s-progress
                  value={restante}
                  max={vigencia}
                  tone={porVencer ? 'critical' : 'auto'}
                  accessibilityLabel={t('vence', {tiempo: mmss(restante)})}
                />
                {mostrarLink ? (
                  cobro.link ? (
                    <s-button variant="secondary" href={cobro.link} target="_blank">
                      {t('linkAbrir')}
                    </s-button>
                  ) : (
                    <s-button variant="secondary" loading={pidiendoLink} onClick={pedirLink}>
                      {t('linkBoton')}
                    </s-button>
                  )
                ) : null}
              </s-stack>
            </s-details>
          </s-stack>
        )}

        {aviso && aviso !== t('celularInvalido') ? (
          <s-banner tone="critical">
            <s-text>{aviso}</s-text>
          </s-banner>
        ) : null}

        {vencido ? null : (
          <s-stack direction="inline" gap="small-200" alignItems="center">
            {sinConexion ? <s-icon type="alert-circle" tone="warning" size="small" /> : <s-spinner size="small" accessibilityLabel={t('esperando')} />}
            <s-text type="small" color="subdued">
              {sinConexion ? t('reconectando') : t('esperando')}
            </s-text>
          </s-stack>
        )}
      </s-stack>
    </s-section>
  );
}
