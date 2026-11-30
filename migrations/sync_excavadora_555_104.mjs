/**
 * Sincroniza de forma idempotente los 12 comandos reales de la excavadora NO. 555-104
 * más DETENER (código 9 obligatorio) para el vehículo #1 en Amazon RDS vía API REST.
 *
 * Uso (PowerShell):
 *   $env:NODE_TLS_REJECT_UNAUTHORIZED='0'
 *   $env:ADMIN_USER='admin'; $env:ADMIN_PASS='<tu_password>' # opcional para sincronizar modelos
 *   node C:\Users\gaels\OneDrive\Desktop\websocket_iot\migrations\sync_excavadora_555_104.mjs
 */

const BASE_URL = (process.env.API_BASE_URL || 'https://52.202.139.21:8000').replace(/\/+$/, '');
const VEHICLE_ID = Number(process.env.VEHICLE_ID || 1);
const REQUEST_TIMEOUT_MS = 5000;

const COMANDOS_555_104 = [
  { codigo: 1, nombre: 'AVANZAR', descripcion: 'Avance frontal de orugas (Forward)', invitado: true },
  { codigo: 2, nombre: 'RETROCEDER', descripcion: 'Retroceso de orugas (Backward)', invitado: true },
  { codigo: 3, nombre: 'GIRAR_IZQUIERDA', descripcion: 'Giro de orugas a la izquierda (Track left)', invitado: true },
  { codigo: 4, nombre: 'GIRAR_DERECHA', descripcion: 'Giro de orugas a la derecha (Track right)', invitado: true },
  { codigo: 5, nombre: 'SUBIR_GARRA', descripcion: 'Subir / descargar garra (Uninstall)', invitado: false },
  { codigo: 6, nombre: 'BAJAR_GARRA', descripcion: 'Cavar / bajar garra (Dig)', invitado: false },
  { codigo: 7, nombre: 'LUZ', descripcion: 'Encender o apagar luces (Light ON/OFF)', invitado: false },
  { codigo: 8, nombre: 'SONIDO', descripcion: 'Encender o apagar música (Music ON/OFF)', invitado: false },
  { codigo: 9, nombre: 'DETENER', descripcion: 'Parada prioritaria obligatoria (STOP)', invitado: true },
  { codigo: 10, nombre: 'CABINA_IZQUIERDA', descripcion: 'Girar cabina a la izquierda (Turntable left)', invitado: false },
  { codigo: 11, nombre: 'CABINA_DERECHA', descripcion: 'Girar cabina a la derecha (Turntable right)', invitado: false },
  { codigo: 12, nombre: 'VELOCIDAD', descripcion: 'Alternar velocidad 50% / 100% (Speed)', invitado: false },
  { codigo: 13, nombre: 'DEMO_AUTO', descripcion: 'Demostración automática 1 tecla (One-key demo)', invitado: false }
];

async function req(path, opts = {}) {
  const res = await fetch(`${BASE_URL}${path}`, {
    ...opts,
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      ...(opts.headers || {})
    }
  });
  const text = await res.text();
  let data = text;
  try {
    data = JSON.parse(text);
  } catch (_) {}
  if (!res.ok) {
    throw new Error(`${opts.method || 'GET'} ${path} -> HTTP ${res.status}: ${JSON.stringify(data)}`);
  }
  return data;
}

async function main() {
  console.log(`[SYNC] Consultando comandos de vehículo #${VEHICLE_ID} en ${BASE_URL}...`);
  const actuales = await req(`/vehiculos/${VEHICLE_ID}/comandos`);
  const porCodigo = new Map(actuales.map(c => [Number(c.codigo), c]));

  for (const spec of COMANDOS_555_104) {
    const existente = porCodigo.get(spec.codigo);
    if (existente) {
      const difiere =
        existente.nombre !== spec.nombre ||
        (existente.descripcion || '') !== spec.descripcion ||
        !existente.activo;
      if (difiere) {
        await req(`/comandos/${existente.id_comando}/actualizar`, {
          method: 'POST',
          body: JSON.stringify({
            nombre: spec.nombre,
            codigo: spec.codigo,
            descripcion: spec.descripcion,
            activo: true
          })
        });
        console.log(`[ACTUALIZADO] id=${existente.id_comando} cod=${spec.codigo} -> ${spec.nombre}`);
      }
    } else {
      const creado = await req('/comandos', {
        method: 'POST',
        body: JSON.stringify({
          id_vehiculo: VEHICLE_ID,
          nombre: spec.nombre,
          codigo: spec.codigo,
          descripcion: spec.descripcion
        })
      });
      console.log(`[CREADO] id=${creado?.id_comando} cod=${spec.codigo} -> ${spec.nombre}`);
    }
  }

  const adminUser = process.env.ADMIN_USER;
  const adminPass = process.env.ADMIN_PASS;
  if (adminUser && adminPass) {
    const login = await req('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username: adminUser, password: adminPass })
    });
    const authHeaders = { Authorization: `Bearer ${login.access_token}` };
    try {
      const payloadModelo1 = COMANDOS_555_104.map(c => ({
        codigo_comando: c.codigo,
        nombre_comando: c.nombre,
        descripcion: c.descripcion,
        permitido_invitado: c.invitado,
        habilitado: true
      }));
      await req('/api/v1/admin/modelos/1/comandos', {
        method: 'PUT',
        headers: authHeaders,
        body: JSON.stringify({ comandos: payloadModelo1 })
      });
      console.log('[ADMIN] Modelo #1 actualizado con los 13 comandos de NO. 555-104.');

      const payloadModelo2 = COMANDOS_555_104
        .filter(c => [1, 2, 3, 4, 9].includes(c.codigo))
        .map(c => ({
          codigo_comando: c.codigo,
          nombre_comando: c.nombre,
          descripcion: c.descripcion,
          permitido_invitado: true,
          habilitado: true
        }));
      await req('/api/v1/admin/modelos/2/comandos', {
        method: 'PUT',
        headers: authHeaders,
        body: JSON.stringify({ comandos: payloadModelo2 })
      });
      console.log('[ADMIN] Modelo #2 sincronizado (1, 2, 3, 4, 9).');
    } finally {
      await req('/api/v1/auth/logout', { method: 'POST', headers: authHeaders }).catch(() => {});
    }
  } else {
    console.log('[INFO] ADMIN_USER/ADMIN_PASS no definidos; se omitió actualizar capacidades de modelo.');
  }

  const finales = await req(`/vehiculos/${VEHICLE_ID}/comandos`);
  console.log(`[OK] Catálogo final (${finales.length} comandos):`);
  console.log(JSON.stringify(finales.map(c => ({
    id_comando: c.id_comando,
    codigo: c.codigo,
    nombre: c.nombre,
    activo: c.activo
  })), null, 2));
}

main().catch((err) => {
  console.error(`[ERROR SYNC] ${err?.cause?.code || err?.name || ''} ${err?.message || err}`);
  process.exit(1);
});
