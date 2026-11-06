"""Give each `requests` call of the MolmoSpaces asset download a timeout and retries; the stock calls can hang."""

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

_request = requests.Session.request


def _request_with_timeout(self, *args, **kwargs):
    kwargs.setdefault('timeout', (15, 180))
    return _request(self, *args, **kwargs)


requests.Session.request = _request_with_timeout
_init = requests.Session.__init__


def _init_with_retries(self, *args, **kwargs):
    _init(self, *args, **kwargs)
    adapter = HTTPAdapter(max_retries=Retry(total=8, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504)))
    self.mount('https://', adapter)
    self.mount('http://', adapter)


requests.Session.__init__ = _init_with_retries
