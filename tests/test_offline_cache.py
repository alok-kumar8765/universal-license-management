
from pathlib import Path
from datetime import datetime, timedelta, timezone
import tempfile

from python_license_sdk.offline_cache import OfflineLicenseCache


def test_offline_cache():
    with tempfile.TemporaryDirectory() as temp:
        cache_path = Path(temp) / "offline_cache.json"

        cache = OfflineLicenseCache(
            cache_path=cache_path,
            signing_secret="test-secret-key",
            grace_hours=72,
        )

        expiry = (
            datetime.now(timezone.utc) + timedelta(days=30)
        ).isoformat()

        cache.write_cache(
            license_key="TEST-123",
            product_slug="my-product",
            machine_id="MACHINE-001",
            expires_at=expiry,
            plan_days=30,
        )

        result = cache.load_valid_grace(
            license_key="TEST-123",
            product_slug="my-product",
            machine_id="MACHINE-001",
        )

        assert result is not None
        assert result["locked"] is False

        print("PASS: Offline cache works")

        # Wrong machine must be rejected.
        invalid = cache.load_valid_grace(
            license_key="TEST-123",
            product_slug="my-product",
            machine_id="MACHINE-002",
        )

        assert invalid is None

        print("PASS: Machine ID validation works")


if __name__ == "__main__":
    test_offline_cache()
