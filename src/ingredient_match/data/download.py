"""Download a checksum-pinned USDA release without API credentials."""

import argparse
import hashlib
import json
import logging
import re
import tempfile
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

LOGGER = logging.getLogger(__name__)
MAX_BYTES = 20 * 1024 * 1024


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download(url: str, expected_sha256: str, destination: Path) -> Path:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.netloc != "fdc.nal.usda.gov":
        raise ValueError("Download URL must use HTTPS on fdc.nal.usda.gov")
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("Expected SHA-256 must contain 64 lowercase hexadecimal characters")
    if destination.exists():
        if sha256(destination) != expected_sha256:
            raise ValueError(f"Cached checksum mismatch: remove {destination} and retry")
        LOGGER.info("Verified cached archive: %s", destination)
        return destination

    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with urlopen(url, timeout=60) as response, temporary.open("wb") as stream:
            total = 0
            while chunk := response.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_BYTES:
                    raise ValueError("Archive exceeds the 20 MiB download limit")
                stream.write(chunk)
        if sha256(temporary) != expected_sha256:
            raise ValueError("Downloaded checksum mismatch; destination was not changed")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    LOGGER.info("Downloaded and verified: %s", destination)
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/data.json"))
    parser.add_argument("--output", type=Path, default=Path("data/raw/foundation.zip"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    config = json.loads(args.config.read_text(encoding="utf-8"))
    download(config["url"], config["sha256"], args.output)


if __name__ == "__main__":
    main()
