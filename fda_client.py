"""Search the openFDA drug label API."""

import os
from typing import NamedTuple

import requests

API_URL = "https://api.fda.gov/drug/label.json"
TIMEOUT_SECONDS = 15

OTC = "HUMAN OTC DRUG"
PRESCRIPTION = "HUMAN PRESCRIPTION DRUG"


class FDAError(Exception):
    """The search failed. The message is safe to show to users."""


class SearchResult(NamedTuple):
    records: list[dict]  # label records, exactly as openFDA returned them
    total: int  # all matches, which can be more than len(records)


def build_query(name: str, product_type: str | None = None) -> str:
    """Build an openFDA query matching a brand or generic name."""
    # Quotes and backslashes would end the quoted phrase early and change the query.
    cleaned = " ".join(name.replace('"', " ").replace("\\", " ").split())
    if not cleaned:
        raise ValueError("Enter a medicine name.")

    query = f'(openfda.brand_name:"{cleaned}" OR openfda.generic_name:"{cleaned}")'
    if product_type:
        query += f' AND openfda.product_type:"{product_type}"'
    return query


def search_labels(
    name: str, product_type: str | None = None, limit: int = 25
) -> SearchResult:
    """Find labels by brand or generic name.

    No match returns an empty result. Raises ValueError for a blank name and
    FDAError if the search could not be completed.
    """
    params = {"search": build_query(name, product_type), "limit": limit}
    api_key = os.environ.get("OPENFDA_API_KEY")
    if api_key:
        params["api_key"] = api_key

    # "from None" drops the original error, whose text can include the URL and key.
    try:
        response = requests.get(API_URL, params=params, timeout=TIMEOUT_SECONDS)
    except requests.Timeout:
        raise FDAError("openFDA took too long to respond. Try again.") from None
    except requests.RequestException:
        raise FDAError(
            "Could not reach openFDA. Check your internet connection and try again."
        ) from None

    if response.status_code == 429:
        raise FDAError("Too many searches right now. Wait a minute and try again.")
    if response.status_code >= 500:
        raise FDAError("openFDA is having problems. Try again later.")

    try:
        data = response.json()
        # openFDA reports an empty search as a 404 with this code.
        if response.status_code == 404 and data["error"]["code"] == "NOT_FOUND":
            return SearchResult([], 0)
        if response.status_code == 200:
            return SearchResult(data["results"], data["meta"]["results"]["total"])
    except (ValueError, KeyError, TypeError):
        raise FDAError("openFDA sent a reply this app could not read.") from None

    raise FDAError(f"openFDA rejected the search (error {response.status_code}).")
