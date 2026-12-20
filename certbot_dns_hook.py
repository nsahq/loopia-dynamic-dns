#!/usr/bin/python3
# -*- coding: utf-8 -*-

"""
Certbot DNS-01 authentication and cleanup hook for Loopia XML-RPC API.

This application is for educational purposes only.
Do no evil, do not break local or international laws!
By using this code, you take full responsibility for your actions.
The author has granted code access for educational purposes and is
not liable for any misuse.
"""

__author__ = "Jonas Werme"
__copyright__ = "Copyright (c) 2026 Jonas Werme"
__credits__: list = ["nsahq"]
__license__ = "MIT"
__version__ = "0.0.1"
__maintainer__ = "Jonas Werme"
__email__ = "jonas[dot]werme[at]hoofbite[dot]com"
__status__ = "Prototype"

import argparse
import os
import sys
import time
import xmlrpc.client
from pathlib import Path

from config import yaml_config_to_dict
from logger import get_logger

LOOPIA_API_URL = "https://api.loopia.se/RPCSERV"
DEFAULT_TXT_TTL = 300
DEFAULT_WAIT_SECONDS = 60
LOOPIA_ERRORS = {
    "AUTH_ERROR",
    "BAD_INDATA",
    "DOMAIN_OCCUPIED",
    "RATE_LIMITED",
    "UNKNOWN_ERROR",
}


class LoopiaError(RuntimeError):
    """Raised when Loopia XML-RPC returns an API error status."""


def check_response(action: str, response: object) -> None:
    """Raise LoopiaError if Loopia returned an error status string or error list."""
    if isinstance(response, str):
        if response != "OK":
            raise LoopiaError(f"{action} failed: {response}")
        return

    if isinstance(response, list) and len(response) == 1 and response[0] in LOOPIA_ERRORS:
        raise LoopiaError(f"{action} failed: {response[0]}")


def resolve_zone_and_subdomain(
    certbot_domain: str,
    explicit_zone: str | None = None,
    account_domains: list[str] | None = None,
) -> tuple[str, str]:
    """Split CERTBOT_DOMAIN into (Loopia zone, _acme-challenge subdomain)."""
    domain = certbot_domain.strip().lower().rstrip(".")
    if not domain or "." not in domain:
        raise ValueError(f"Invalid CERTBOT_DOMAIN: {certbot_domain!r}")

    zone: str | None = None
    if explicit_zone:
        zone = explicit_zone.strip().lower().rstrip(".")
    elif account_domains is not None:
        normalized = [d.strip().lower().rstrip(".") for d in account_domains]
        matches = [d for d in normalized if domain == d or domain.endswith(f".{d}")]
        if not matches:
            raise ValueError(f"Domain {domain!r} is not managed by this Loopia account")
        zone = max(matches, key=len)

    if zone is None:
        zone = ".".join(domain.split(".")[-2:])

    if domain == zone:
        return zone, "_acme-challenge"

    suffix = f".{zone}"
    if not domain.endswith(suffix):
        raise ValueError(f"CERTBOT_DOMAIN {domain!r} does not belong to zone {zone!r}")

    relative = domain.removesuffix(suffix)
    return zone, f"_acme-challenge.{relative}"


def get_account_domains(client: xmlrpc.client.ServerProxy, cfg: dict) -> list[str]:
    """Fetch registered domains from the Loopia account."""
    response = client.getDomains(cfg["username"], cfg["password"])
    check_response("getDomains", response)
    return [entry["domain"] for entry in response if isinstance(entry, dict) and "domain" in entry]


def ensure_subdomain(
    client: xmlrpc.client.ServerProxy, cfg: dict, zone: str, subdomain: str, log
) -> None:
    """Create the ACME challenge subdomain in Loopia if it does not exist yet."""
    response = client.getSubdomains(cfg["username"], cfg["password"], zone)
    check_response(f"getSubdomains({zone})", response)
    if subdomain in response:
        return

    status = client.addSubdomain(cfg["username"], cfg["password"], zone, subdomain)
    if status not in ("OK", "DOMAIN_OCCUPIED"):
        raise LoopiaError(f"addSubdomain({subdomain}.{zone}) failed: {status}")
    log.info(f"Created subdomain {subdomain}.{zone}")


def add_txt_record(
    client: xmlrpc.client.ServerProxy,
    cfg: dict,
    zone: str,
    subdomain: str,
    token: str,
    ttl: int,
    wait_seconds: int,
    log,
) -> None:
    """Add ACME DNS-01 TXT record and wait for DNS propagation."""
    try:
        ensure_subdomain(client, cfg, zone, subdomain, log)
    except LoopiaError as exc:
        log.debug(f"Skipping subdomain pre-check for {subdomain}.{zone}: {exc}")

    record = {
        "type": "TXT",
        "ttl": ttl,
        "priority": 0,
        "rdata": token,
    }
    status = client.addZoneRecord(cfg["username"], cfg["password"], zone, subdomain, record)
    check_response(f"addZoneRecord({subdomain}.{zone})", status)
    log.info(f"Added TXT record for {subdomain}.{zone} (ttl={ttl})")

    if wait_seconds > 0:
        log.debug(f"Waiting {wait_seconds}s for DNS propagation")
        time.sleep(wait_seconds)


def remove_txt_record(
    client: xmlrpc.client.ServerProxy,
    cfg: dict,
    zone: str,
    subdomain: str,
    token: str,
    log,
) -> int:
    """Remove TXT records matching the current Certbot validation token."""
    records = client.getZoneRecords(cfg["username"], cfg["password"], zone, subdomain)
    check_response(f"getZoneRecords({subdomain}.{zone})", records)

    removed = 0
    for rec in records:
        if rec.get("type") == "TXT" and rec.get("rdata") == token:
            status = client.removeZoneRecord(
                cfg["username"], cfg["password"], zone, subdomain, rec["record_id"]
            )
            check_response(f"removeZoneRecord({subdomain}.{zone}, id={rec['record_id']})", status)
            removed += 1
            log.info(f"Removed TXT record id={rec['record_id']} for {subdomain}.{zone}")

    return removed


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    default_config = Path(__file__).resolve().parent / "config.yml"
    parser = argparse.ArgumentParser(
        description="Certbot DNS-01 auth/cleanup hook using Loopia XML-RPC API."
    )
    parser.add_argument("action", choices=("auth", "cleanup"), help="Certbot hook phase")
    parser.add_argument(
        "--config",
        default=str(default_config),
        help="Path to loopia-dynamic-dns config.yml (default: alongside script)",
    )
    parser.add_argument(
        "--zone",
        default=None,
        help="Explicit Loopia DNS zone (auto-detected if omitted)",
    )
    parser.add_argument(
        "--wait",
        type=int,
        default=DEFAULT_WAIT_SECONDS,
        help=f"Seconds to wait after auth record creation (default: {DEFAULT_WAIT_SECONDS})",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run the Certbot manual auth or cleanup hook."""
    args = parse_args(argv)

    certbot_domain = os.environ.get("CERTBOT_DOMAIN", "").strip()
    validation_token = os.environ.get("CERTBOT_VALIDATION", "").strip()
    if not certbot_domain or not validation_token:
        raise ValueError("CERTBOT_DOMAIN and CERTBOT_VALIDATION must be set")

    config_path = Path(args.config)
    if not config_path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    cfg = yaml_config_to_dict(
        config_file=str(config_path),
        expected_keys=["username", "password"],
    )
    log = get_logger(
        name=__name__,
        log_level_console=cfg.get("log_level_console", 20),
        log_level_file=cfg.get("log_level_file", 0),
        log_file=cfg.get("log_file", str(config_path.parent / "application.log")),
    )

    client = xmlrpc.client.ServerProxy(uri=LOOPIA_API_URL, encoding="utf-8")

    account_domains: list[str] | None = None
    if not args.zone:
        try:
            account_domains = get_account_domains(client, cfg)
        except LoopiaError as exc:
            log.debug(f"getDomains unavailable ({exc}); inferring zone from CERTBOT_DOMAIN")

    zone, subdomain = resolve_zone_and_subdomain(
        certbot_domain=certbot_domain,
        explicit_zone=args.zone,
        account_domains=account_domains,
    )
    ttl = int(cfg.get("ttl", DEFAULT_TXT_TTL))

    if args.action == "auth":
        add_txt_record(client, cfg, zone, subdomain, validation_token, ttl, args.wait, log)
    else:
        remove_txt_record(client, cfg, zone, subdomain, validation_token, log)

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        sys.exit(f"{exc}")
