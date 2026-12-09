import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

pytest_plugins = ["pytest_homeassistant_custom_component"]

# The plugin ships its own `custom_components` package (testing_config); make ours discoverable too.
import custom_components  # noqa: E402

if str(ROOT / "custom_components") not in list(custom_components.__path__):
    custom_components.__path__.insert(0, str(ROOT / "custom_components"))


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield
