"""
Pruebas reproducibles de autorización, aislamiento (BOLA/IDOR), demos e invitados (4.3).
Usa únicamente la biblioteca estándar de Python para ejecutarse sin dependencias extra.

Uso:
  set API_BASE_URL=https://52.202.139.21:8000
  python tests/test_admin_security.py
"""

import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request

BASE_URL = os.getenv("API_BASE_URL", "https://52.202.139.21:8000").rstrip("/")
ADMIN_USER = os.getenv("TEST_ADMIN_USER", "admin")
ADMIN_PASS = os.getenv("TEST_ADMIN_PASS", "AdminIoT2026#")
USER_A = os.getenv("TEST_USER_A", "comprador1")
PASS_A = os.getenv("TEST_PASS_A", "ClienteIoT2026#")
USER_B = os.getenv("TEST_USER_B", "comprador2")
PASS_B = os.getenv("TEST_PASS_B", "Cliente2IoT2026#")

SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE


def request_json(method: str, path: str, body=None, headers=None):
    url = f"{BASE_URL}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req_headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, context=SSL_CTX, timeout=10) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        try:
            parsed = json.loads(raw) if raw else None
        except Exception:
            parsed = {"detail": raw}
        return err.code, parsed


def assert_status(name: str, got: int, expected: int, body=None):
    if got != expected:
        raise AssertionError(f"[{name}] Esperado HTTP {expected}, obtenido {got}: {body}")
    print(f"[PASS] {name} (HTTP {got})")


def main():
    suffix = str(int(time.time()))[-5:]

    # 1. Salud API + RDS
    st, health = request_json("GET", "/health")
    assert_status("P00 Salud API y RDS", st, 200, health)

    # 2. P01 Login Administrador y cuentas de prueba
    st, adm = request_json("POST", "/api/v1/auth/login", {"username": ADMIN_USER, "password": ADMIN_PASS})
    assert_status("P01 Login Admin", st, 200, adm)
    adm_hdr = {"Authorization": f"Bearer {adm['access_token']}"}

    st, ua = request_json("POST", "/api/v1/auth/login", {"username": USER_A, "password": PASS_A})
    assert_status("Login Usuario A", st, 200, ua)
    ua_hdr = {"Authorization": f"Bearer {ua['access_token']}"}

    st, ub = request_json("POST", "/api/v1/auth/login", {"username": USER_B, "password": PASS_B})
    assert_status("Login Usuario B", st, 200, ub)
    ub_hdr = {"Authorization": f"Bearer {ub['access_token']}"}

    # 3. P12 Rechazo a usuario/invitado en rutas Admin (401/403)
    st, res = request_json("GET", "/api/v1/admin/dashboard")
    assert_status("P12a Anónimo rechazado en Admin (401)", st, 401, res)
    st, res = request_json("GET", "/api/v1/admin/dashboard", headers=ua_hdr)
    assert_status("P12b Usuario rechazado en Admin (403)", st, 403, res)

    # 4. P02 Alta de unidad física + P04 Asignación al Usuario A
    st, u_a = request_json(
        "POST",
        "/api/v1/admin/unidades",
        {
            "id_modelo": 1,
            "numero_serie": f"EXC-TEST-{suffix}A",
            "nombre": f"Excavadora Prueba {suffix}",
            "estado_comercial": "disponible",
        },
        headers=adm_hdr,
    )
    assert_status("P02 Alta de unidad física", st, 201, u_a)
    vid_a = u_a["id_vehiculo"]

    st, asig = request_json(
        "POST",
        "/api/v1/admin/asignaciones",
        {"id_vehiculo": vid_a, "id_usuario": ua["usuario"]["id_usuario"], "soporte_autorizado": False},
        headers=adm_hdr,
    )
    assert_status("P04 Asignación a Usuario A", st, 200, asig)

    # 5. P05 & P13 Aislamiento BOLA/IDOR: Usuario B no consulta ni opera unidad de A
    st, res = request_json("GET", f"/vehiculos/{vid_a}/historial", headers=ub_hdr)
    assert_status("P13a Usuario B no lee historial de Usuario A (403)", st, 403, res)

    st, res = request_json(
        "POST",
        f"/vehiculos/{vid_a}/movimiento",
        {"id_comando": 9, "origen": "TEST_BOLA"},
        headers=ub_hdr,
    )
    assert_status("P13b Usuario B no controla unidad de Usuario A (403)", st, 403, res)

    # 6. Admin sin consentimiento de soporte no controla unidad vendida
    st, res = request_json(
        "POST",
        f"/vehiculos/{vid_a}/movimiento",
        {"id_comando": 9, "origen": "TEST_ADMIN_SIN_CONSENT"},
        headers=adm_hdr,
    )
    assert_status("Admin sin consentimiento rechazado en unidad vendida (403)", st, 403, res)

    # 7. Usuario A sí controla su propia unidad + P09 Editor de DEMO
    st, cmds = request_json("GET", f"/vehiculos/{vid_a}/comandos", headers=ua_hdr)
    assert_status("Usuario A consulta comandos de su unidad", st, 200, cmds)
    cmd_stop = next((c["id_comando"] for c in cmds if c["codigo"] == 9), cmds[0]["id_comando"])

    st, mov = request_json(
        "POST",
        f"/vehiculos/{vid_a}/movimiento",
        {"id_comando": cmd_stop, "origen": "TEST_OWNER_A"},
        headers=ua_hdr,
    )
    assert_status("P06 Usuario A ejecuta DETENER en su unidad", st, 200, mov)

    st, demo = request_json(
        "POST",
        "/api/v1/demos-editor",
        {
            "id_vehiculo": vid_a,
            "nombre": f"Demo Privada {suffix}",
            "descripcion": "Prueba automatizada",
            "tipo_demo": "PRIVADA_USUARIO",
            "pasos": [{"id_comando": cmd_stop, "orden": 1, "duracion_ms": 500, "pausa_ms": 0}],
        },
        headers=ua_hdr,
    )
    assert_status("P09 Usuario A crea DEMO persistente en RDS", st, 201, demo)

    # 8. P11 & P14 Invitado: exhibición exclusiva y bloqueo concurrente (409)
    st, cat = request_json("GET", "/api/v1/invitado/catalogo")
    assert_status("P11a Catálogo público Invitado", st, 200, cat)
    exhib = [u for u in cat.get("unidades_exhibicion", []) if not u.get("ocupada_exhibicion")]
    if exhib:
        ex_id = exhib[0]["id_vehiculo"]
        st, r1 = request_json("POST", "/api/v1/invitado/reservas", {"id_vehiculo": ex_id, "duracion_segundos": 60})
        assert_status("P11b Invitado 1 reserva exhibición", st, 201, r1)
        guest_token = r1["reserva"]["token_sesion"]

        st, r2 = request_json("POST", "/api/v1/invitado/reservas", {"id_vehiculo": ex_id, "duracion_segundos": 60})
        assert_status("P14 Segunda sesión simultánea bloqueada (409)", st, 409, r2)

        # Invitado no puede controlar unidad vendida a Usuario A
        st, r_priv = request_json(
            "POST",
            f"/vehiculos/{vid_a}/movimiento",
            {"id_comando": cmd_stop, "origen": "TEST_GUEST_BOLA"},
            headers={"X-Guest-Token": guest_token},
        )
        assert_status("Invitado bloqueado en unidad privada de comprador (403)", st, 403, r_priv)

        st, fin = request_json("POST", "/api/v1/invitado/reservas/finalizar", headers={"X-Guest-Token": guest_token})
        assert_status("Liberación y DETENER seguro de exhibición", st, 200, fin)
    else:
        print("[SKIP] P11b/P14: No hay unidad en exhibición desocupada en este momento.")

    # 9. P17 Auditoría consultable por Admin
    st, aud = request_json("GET", "/api/v1/admin/auditoria?limit=10", headers=adm_hdr)
    assert_status("P17 Consulta bitácora de auditoría Admin", st, 200, aud)

    print("\nTodas las verificaciones de seguridad y flujo 4.3 pasaron correctamente.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[FAIL] {exc}")
        sys.exit(1)
