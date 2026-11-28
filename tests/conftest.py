"""platform/gateway/app.py dosyasini 'platform_gateway.app' adiyla yukler.
(Klasor adi 'platform', Python'un standart 'platform' modulunu golgelemesin diye paket yapilmadi.)"""
import importlib.util
import sys
import types
from pathlib import Path

_app_path = Path(__file__).resolve().parents[1] / "platform" / "gateway" / "app.py"
_spec = importlib.util.spec_from_file_location("platform_gateway.app", _app_path)
_mod = importlib.util.module_from_spec(_spec)
_pkg = types.ModuleType("platform_gateway")
_pkg.app = _mod
sys.modules["platform_gateway"] = _pkg
sys.modules["platform_gateway.app"] = _mod
_spec.loader.exec_module(_mod)
