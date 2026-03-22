"""Generate self-signed TLS certificate for Hysteria 2 testing."""

import datetime
import ipaddress
import os
import sys

try:
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
except ImportError:
    sys.exit("Install cryptography: pip install cryptography")

out_dir = os.path.dirname(os.path.abspath(__file__))
key_path = os.path.join(out_dir, "key.pem")
cert_path = os.path.join(out_dir, "cert.pem")

key = ec.generate_private_key(ec.SECP256R1())

subject = issuer = x509.Name([
    x509.NameAttribute(NameOID.COMMON_NAME, "qq-tunnel"),
])

cert = (
    x509.CertificateBuilder()
    .subject_name(subject)
    .issuer_name(issuer)
    .public_key(key.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(datetime.datetime.now(datetime.timezone.utc))
    .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=3650))
    .add_extension(
        x509.SubjectAlternativeName([
            x509.DNSName("qq-tunnel"),
            x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
        ]),
        critical=False,
    )
    .sign(key, hashes.SHA256())
)

with open(key_path, "wb") as f:
    f.write(key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ))

with open(cert_path, "wb") as f:
    f.write(cert.public_bytes(serialization.Encoding.PEM))

print(f"Generated:\n  {cert_path}\n  {key_path}")
