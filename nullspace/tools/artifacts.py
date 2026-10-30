"""List a submission's artifacts, and download the keys that match a pattern. Never prints the API key."""
import json, os, re, sys, urllib.request
from platform_client.client import PlatformClient
from platform_client.ids import SubmissionId  # noqa

sub, pattern, out = sys.argv[1], sys.argv[2], sys.argv[3]
key = json.load(open(os.path.expanduser('~/.config/positronic-platform/config.json')))['api_key']
pc = PlatformClient('https://platform.positronic.ro', api_key=key)
after, n, got = None, 0, 0
while True:
    page = pc.list_artifacts(SubmissionId.parse(sub), after=after, limit=1000)
    for a in page.artifacts:
        n += 1
        k = getattr(a, 'key', None) or getattr(a, 'path', None)
        if re.search(pattern, k):
            dst = os.path.join(out, k.lstrip('/'))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            urllib.request.urlretrieve(str(a.url), dst); got += 1
    after = page.next
    if not after: break
print(f'{n} artifacts, downloaded {got}')
