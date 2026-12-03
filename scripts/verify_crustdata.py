"""Manual live check for Crustdata; tests never run this script."""

import argparse
import json

from services.crustdata_client import (
    CrustdataClientError,
    enrich_company,
    identify_company,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Identify one company and enrich it with Crustdata."
    )
    identifier = parser.add_mutually_exclusive_group(required=True)
    identifier.add_argument("--name", help="Company name to identify")
    identifier.add_argument("--domain", help="Company website domain to identify")
    args = parser.parse_args()

    try:
        identification = identify_company(
            name=args.name,
            domain=args.domain,
            exact_match=bool(args.domain),
        )
        print("Identification response:")
        print(json.dumps(identification, indent=2, ensure_ascii=False))

        matches = identification[0].get("matches", []) if identification else []
        if len(matches) != 1:
            print(
                "Enrichment skipped: identification did not return exactly one match. "
                "For an ambiguous company name, verify the candidate and rerun with --domain."
            )
            return 0

        company_data = matches[0].get("company_data") or {}
        company_id = company_data.get("crustdata_company_id")
        if not isinstance(company_id, int):
            print("Enrichment skipped: the match did not include a company ID.")
            return 0

        enriched = enrich_company(company_id)
        print("Enrichment response:")
        print(json.dumps(enriched, indent=2, ensure_ascii=False))
        return 0
    except CrustdataClientError as error:
        print(f"Crustdata check failed: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
