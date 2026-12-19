"""PulseNews staging browser smoke (#71). Run with Python and Playwright installed."""

import argparse
import json
import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stand_access', type=Path)
    args = parser.parse_args()
    text = args.stand_access.read_text(encoding='utf-8-sig')
    base = 'https://bbamr0las4024ajii69q.containers.yandexcloud.net'
    accounts = {}
    for role in ('user', 'premium', 'admin'):
        accounts[role] = re.search(rf'`({role}@pulsenews\.local)`\s*\|\s*`([^`]+)`', text).groups()

    results = {}

    def check(name, run):
        try:
            results[name] = {'status': 'PASS', 'detail': run()}
        except Exception as error:
            # Do not log raw browser exception text: it can contain form values.
            results[name] = {'status': 'FAIL', 'detail': type(error).__name__}

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(base_url=base)
        page = context.new_page()
        js_errors = []
        api_errors = []

        def observe(page):
            page.on('pageerror', lambda _: js_errors.append(1))

            def on_response(response):
                if response.url.startswith(base + '/api/') and response.status >= 500:
                    api_errors.append(response.status)

            page.on('response', on_response)

        observe(page)

        def guest_feed():
            page.goto('/', wait_until='domcontentloaded')
            expect(page.locator('article').first).to_be_visible(timeout=15000)
            expect(page.get_by_text('Фильтры ленты')).to_be_visible()
            page.get_by_role('link', name='Читать материал').first.click()
            page.wait_for_url(re.compile(r'/news/\d+'))
            expect(page.get_by_role('heading', level=1)).not_to_be_empty()
            expect(page.get_by_role('link', name='Первоисточник').first).to_be_visible()
            return 'Feed rendered; opened article and saw its source link.'

        def guest_boundary():
            page.goto('/bookmarks', wait_until='domcontentloaded')
            page.wait_for_url(re.compile(r'/auth\?next='))
            expect(page.locator('input[type=email]')).to_be_visible()
            return 'Guest redirected to login from bookmarks.'

        check('guest-feed', guest_feed)
        check('guest-boundary', guest_boundary)
        context.close()

        for role, (email, password) in accounts.items():
            context = browser.new_context(base_url=base)
            page = context.new_page()
            observe(page)

            def login():
                page.goto('/auth', wait_until='domcontentloaded')
                page.locator('input[type=email]').fill(email)
                page.locator('#auth-password').fill(password)
                page.get_by_role('button', name='Войти в аккаунт', exact=True).click()
                expect(page.get_by_role('button', name=re.compile(re.escape(email))).first).to_be_visible(timeout=15000)
                return 'Signed in through the browser.'

            check(f'{role}-login', login)
            if results[f'{role}-login']['status'] != 'PASS':
                context.close()
                continue

            def section(path, heading):
                page.goto(path, wait_until='domcontentloaded')
                expect(page.get_by_role('heading', name=heading).first).to_be_visible(timeout=15000)
                return f'{path} rendered.'

            if role == 'user':
                check('user-profile', lambda: section('/profile', 'Профиль и настройки'))
                check('user-bookmarks', lambda: section('/bookmarks', 'Избранное'))
                check('user-history', lambda: section('/history', re.compile('История')))
            elif role == 'premium':
                check('premium-page', lambda: section('/premium', re.compile(r'подписк|премиум|premium', re.I)))
            else:
                check('admin-dashboard', lambda: section('/admin', 'Панель управления'))
            context.close()
        browser.close()

    results['browser-errors'] = {
        'status': 'FAIL' if js_errors or api_errors else 'PASS',
        'detail': {'uncaught_js': len(js_errors), 'api_5xx': len(api_errors)},
    }
    print(json.dumps(results, indent=2))
    return int(any(item['status'] != 'PASS' for item in results.values()))


if __name__ == '__main__':
    raise SystemExit(main())
