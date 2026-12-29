"""
Utilitário para geração e gerenciamento de certificados SSL/TLS para acesso seguro na rede local.
Permite habilitar HTTPS para que navegadores mobile e Android WebView tratem a conexão
como Secure Context (obrigatório para captura de áudio via microfone/WebRTC).
Inclui suporte automático para IPs de Wi-Fi, Ethernet e Tailscale.
"""
import os
import socket
import datetime
import ipaddress
import logging
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa

logger = logging.getLogger("jarvis.ssl")

_here = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CERT_PATH = os.path.join(_here, "cert.pem")
DEFAULT_KEY_PATH = os.path.join(_here, "key.pem")


def get_all_host_ips() -> list[str]:
    """Retorna lista de todos os IPs IPv4 da máquina local (incluindo Tailscale, Wi-Fi, LAN)."""
    ips = set(["127.0.0.1"])
    try:
        # Tenta descobrir o IP padrão de rota
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ips.add(s.getsockname()[0])
        s.close()
    except Exception:
        pass

    try:
        # Descobre IPs de todas as interfaces disponíveis
        for info in socket.getaddrinfo(socket.gethostname(), None):
            ip = info[4][0]
            if ":" not in ip and not ip.startswith("169.254"):
                ips.add(ip)
    except Exception:
        pass

    return list(ips)


def get_or_create_ssl_cert(cert_path: str = None, key_path: str = None, local_ip: str = "127.0.0.1") -> tuple[str, str]:
    """Retorna caminhos do certificado e chave privada. Gera novos se não existirem."""
    cert_path = cert_path or DEFAULT_CERT_PATH
    key_path = key_path or DEFAULT_KEY_PATH

    if os.path.isfile(cert_path) and os.path.isfile(key_path):
        return cert_path, key_path

    logger.info("Gerando certificado SSL autoassinado para HTTPS local...")
    try:
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = issuer = x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, u"Friday Jarvis Local"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, u"Friday Jarvis Project"),
        ])

        alt_names = [
            x509.DNSName(u"localhost"),
            x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
        ]

        # Inclui todos os IPs detectados da máquina (incluindo Tailscale)
        all_ips = get_all_host_ips()
        if local_ip and local_ip not in all_ips:
            all_ips.append(local_ip)

        for ip_str in all_ips:
            try:
                parsed_ip = ipaddress.IPv4Address(ip_str)
                if parsed_ip not in [ipaddress.IPv4Address("127.0.0.1"), ipaddress.IPv4Address("0.0.0.0")]:
                    alt_names.append(x509.IPAddress(parsed_ip))
            except ValueError:
                pass

        san = x509.SubjectAlternativeName(alt_names)
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(san, critical=False)
            .sign(key, hashes.SHA256())
        )

        with open(key_path, "wb") as f:
            f.write(
                key.private_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PrivateFormat.TraditionalOpenSSL,
                    encryption_algorithm=serialization.NoEncryption(),
                )
            )

        with open(cert_path, "wb") as f:
            f.write(cert.public_bytes(serialization.Encoding.PEM))

        logger.info("Certificado SSL gerado com sucesso: %s", cert_path)
    except Exception as e:
        logger.error("Falha ao gerar certificado SSL: %s", e)
        raise

    return cert_path, key_path
