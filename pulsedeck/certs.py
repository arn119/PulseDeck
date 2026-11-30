"""LAN IP detection and self-signed TLS certificate generation for HTTPS PWA camera access."""

from __future__ import annotations

import datetime
import ipaddress
import socket
import ssl
from pathlib import Path

import psutil
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

VIRTUAL_ADAPTER_HINTS = ("vethernet", "wsl", "vmware", "virtualbox", "vbox", "hyper-v", "docker", "tailscale", "zerotier", "loopback")


def get_lan_ips() -> list[str]:
    """Return sorted local IPv4 addresses, prioritizing physical Wi-Fi/Ethernet adapters."""
    preferred: list[str] = []
    secondary: list[str] = []

    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        primary_ip = sock.getsockname()[0]
        sock.close()
        if primary_ip and not primary_ip.startswith("127."):
            preferred.append(primary_ip)
    except OSError:
        pass

    for iface, addrs in psutil.net_if_addrs().items():
        lower_iface = iface.lower()
        is_virtual = any(hint in lower_iface for hint in VIRTUAL_ADAPTER_HINTS)
        for addr in addrs:
            if addr.family != socket.AF_INET:
                continue
            ip = addr.address
            if ip.startswith("127.") or ip.startswith("169.254."):
                continue
            if is_virtual:
                if ip not in preferred and ip not in secondary:
                    secondary.append(ip)
            else:
                if ip not in preferred:
                    preferred.append(ip)

    result = preferred + secondary
    return result or ["127.0.0.1"]


def _cert_covers_ips(cert_path: Path, ips: list[str]) -> bool:
    """Check whether an existing certificate already contains all required SAN IPs."""
    if not cert_path.exists():
        return False
    try:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        if cert.not_valid_after_utc < datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=7):
            return False
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        existing_ips = {str(ip) for ip in san.get_values_for_type(x509.IPAddress)}
        return all(ip in existing_ips for ip in ips)
    except Exception:
        return False


def ensure_tls_cert(cert_dir: Path, extra_ips: list[str] | None = None) -> tuple[Path, Path]:
    """Generate or reuse a self-signed TLS certificate valid for localhost and LAN IPs."""
    cert_dir.mkdir(parents=True, exist_ok=True)
    cert_path = cert_dir / "pulsedeck_cert.pem"
    key_path = cert_dir / "pulsedeck_key.pem"

    all_ips = ["127.0.0.1"]
    for ip in (extra_ips or []) + get_lan_ips():
        if ip not in all_ips:
            all_ips.append(ip)

    if cert_path.exists() and key_path.exists() and _cert_covers_ips(cert_path, all_ips):
        return cert_path, key_path

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, "PulseDeck Local Server"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "PulseDeck"),
        ]
    )

    san_entries: list[x509.GeneralName] = [
        x509.DNSName("localhost"),
        x509.DNSName(socket.gethostname()),
    ]
    for ip_str in all_ips:
        san_entries.append(x509.IPAddress(ipaddress.ip_address(ip_str)))

    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=825))
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(private_key, hashes.SHA256())
    )

    key_path.write_bytes(
        private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return cert_path, key_path


def create_ssl_context(cert_dir: Path, extra_ips: list[str] | None = None) -> ssl.SSLContext:
    """Create an SSLContext configured with PulseDeck's local certificate."""
    cert_path, key_path = ensure_tls_cert(cert_dir, extra_ips=extra_ips)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    return ctx
