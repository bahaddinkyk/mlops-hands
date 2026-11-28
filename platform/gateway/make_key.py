"""Yeni API anahtari uretir. Kullanim: python platform/gateway/make_key.py team-x
Duz anahtari sadece bir kez gosterir; config'e yalnizca sha256 ozeti yazilir."""
import hashlib
import secrets
import sys

name = sys.argv[1] if len(sys.argv) > 1 else "new-team"
plain = "mk_" + secrets.token_urlsafe(32)
print(f"Anahtar (bir yere kaydet, tekrar gosterilmez): {plain}\n")
print("config.yaml icin:")
print(f"  - name: {name}\n    sha256: {hashlib.sha256(plain.encode()).hexdigest()}\n"
      "    roles: [predict]\n    models: [wine-classifier]\n    rate_per_min: 60")
