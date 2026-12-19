"""Draft: read a private EUR price list using a dedicated Google service identity."""
from __future__ import annotations
import asyncio
from decimal import Decimal, InvalidOperation
import json
import logging
import os
import re
from time import monotonic
from urllib.parse import quote

_LOGGER = logging.getLogger(__name__)
_SCOPE = 'https://www.googleapis.com/auth/spreadsheets.readonly'
_FIELDS = ('Catalog ID', 'Collection', 'Product', 'Canonical price (EUR)',
           'Payhip price observed (EUR)', 'Price type', 'Telegram keys')
_REFRESH = 60
_MAX_STALENESS = 300
_PENDING = 'Price to be confirmed'
_UNAVAILABLE = 'Current price unavailable'


def label(value):
    if value is None or value == '' or value == 'PRICE TO BE CONFIRMED':
        return _PENDING
    if value == '0+':
        return 'Free or pay more'
    if type(value) not in (int, float):
        return _UNAVAILABLE
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or not 0 <= amount <= Decimal('9999999.99'):
            return _UNAVAILABLE
        if amount.quantize(Decimal('0.01')) != amount:
            return _UNAVAILABLE
        return 'Free' if not amount else f'€{amount:.2f}'
    except InvalidOperation:
        return _UNAVAILABLE


def parse(values, expected, planner_id):
    """Reject missing/reassigned mapping; reject invalid amounts on the affected row."""
    if not values or tuple(values[0]) != _FIELDS:
        raise ValueError('price header changed')
    ids = {}
    aliases = {}
    for row in values[1:]:
        if not row or not any(x != '' for x in row):
            continue
        if len(row) > 7:
            raise ValueError('unexpected column count')
        padded = list(row) + [''] * (7 - len(row))
        catalog_id, _, _, price, _, _, keys = padded
        if not isinstance(catalog_id, str) or not re.fullmatch(r'[A-Za-z0-9_]+', catalog_id) or catalog_id in ids:
            raise ValueError('missing/duplicate catalog ID')
        ids[catalog_id] = label(price)
        if not isinstance(keys, str):
            raise ValueError('invalid Telegram keys')
        for key in (k.strip() for k in keys.split(';') if k.strip()):
            if not re.fullmatch(r'[a-z0-9_]+', key) or key in aliases:
                raise ValueError('invalid/duplicate Telegram key')
            aliases[key] = catalog_id
    if planner_id not in ids or any(aliases.get(key) != expected_id for key, expected_id in expected.items()):
        raise ValueError('missing/changed Payhip mapping')
    return {key: ids[cid] for key, cid in expected.items()} | {'study_planner':ids[planner_id]}


class SheetPrices:
    def __init__(self, expected: dict[str, str], planner_id: str, *, clock=monotonic):
        self.expected = expected.copy()
        self.planner_id = planner_id
        self.clock = clock
        self.lock = asyncio.Lock()
        self.checked = float('-inf')
        self.good = float('-inf')
        self.prices = {}
        self.session = None

    def _read(self):
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2 import service_account
        if self.session is None:
            key_path = os.environ.get('CATALOG_GOOGLE_CREDENTIALS_FILE', '/etc/secrets/atpl-price-reader.json')
            with open(key_path, encoding='utf-8') as handle:
                private_config = json.load(handle)
            spreadsheet = private_config.get('catalog_sheet_id', '')
            if not isinstance(spreadsheet, str) or not re.fullmatch(r'[A-Za-z0-9_-]{10,256}', spreadsheet):
                raise ValueError('missing/invalid spreadsheet configuration')
            credentials = service_account.Credentials.from_service_account_info(private_config, scopes=(_SCOPE,))
            self.spreadsheet = spreadsheet
            self.session = AuthorizedSession(credentials, refresh_timeout=6)
        spreadsheet = self.spreadsheet
        data_range = quote('Catalog!A1:G1500', safe='')
        url = f'https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet}/values/{data_range}'
        response = self.session.get(url, params={'valueRenderOption':'UNFORMATTED_VALUE', 'majorDimension':'ROWS'}, timeout=(4, 6), allow_redirects=False)
        if response.status_code != 200:
            raise RuntimeError('Google Sheets read failed')
        return parse(response.json()['values'], self.expected, self.planner_id)

    async def get(self):
        if self.clock() - self.checked >= _REFRESH:
            async with self.lock:
                if self.clock() - self.checked >= _REFRESH:
                    try:
                        self.prices = await asyncio.to_thread(self._read)
                        self.good = self.clock()
                    except Exception as err:
                        # A fresh bad range or changed mapping must not serve old amounts.
                        if isinstance(err, (ValueError, KeyError, TypeError)):
                            self.good = float('-inf')
                        _LOGGER.warning('Price catalog refresh failed (%s)', type(err).__name__)
                    finally:
                        self.checked = self.clock()
        return self.prices.copy() if self.clock() - self.good <= _MAX_STALENESS else {}
