"""Run the existing benchmark against isolated loopback with authenticated ML requests."""

import importlib.util
from pathlib import Path
from urllib.parse import urlsplit


def main():
    source = Path(__file__).resolve().parents[1] / 'load' / 'benchmark.py'
    spec = importlib.util.spec_from_file_location('original_benchmark', source)
    benchmark = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(benchmark)
    phase = benchmark.phase

    async def authenticated_phase(client, users, rate, duration):
        class LocalClient:
            def __init__(self):
                self.headers = iter(headers for _, headers in users)

            async def request(self, method, path, **kwargs):
                if path == '/api/ml/summary':
                    headers = next(self.headers, None)
                    if headers is None:
                        self.headers = iter(headers for _, headers in users)
                        headers = next(self.headers)
                    kwargs['headers'] = headers
                return await client.request(method, path, **kwargs)

        return await phase(LocalClient(), users, rate, duration)

    run = benchmark.run

    async def local_run(args):
        for target in (args.url, args.quota_peer):
            if target and urlsplit(target).hostname not in ('127.0.0.1', '::1'):
                raise SystemExit('Use an isolated loopback instance')
        return await run(args)

    benchmark.phase = authenticated_phase
    benchmark.run = local_run
    benchmark.main()


if __name__ == '__main__':
    main()
