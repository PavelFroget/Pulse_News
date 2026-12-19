from uuid import uuid4

import httpx
import pytest

from backend.db import database
from backend.db.models import Source
from backend.parsers import runner, telegram_parser, web_parser


@pytest.mark.parametrize('kind', ['html', 'rss', 'atom', 'telegram'])
def test_source_content_reaches_feed(kind, client, admin_headers, monkeypatch):
    key = uuid4().hex[:10]
    headline, text = {
        'html': ('Local rail service expands', 'The new rail service connects nearby towns and reduces travel time.'),
        'rss': ('Museum exhibits ancient ceramics', 'Curators restored clay vessels recovered during excavations.'),
        'atom': ('Astronomers observe distant comet', 'The telescope captured images of an icy tail beyond Jupiter.'),
        'telegram': ('Garden volunteers plant seedlings', 'Neighbors planted carrots and watered the community vegetable beds.'),
    }[kind]
    title = f'{headline} {key}'
    handle = f'qa_{key}'
    article = f'https://example.com/news/{key}'
    url = article if kind == 'html' else f'https://example.com/{key}.{kind}'
    expected_url = article
    payload = {'type': 'web', 'name': f'QA65 {key}', 'url': url, 'legal_consent_flag': True}

    if kind == 'telegram':
        expected_url = f'https://t.me/{handle}/7'
        payload.update(type='telegram', url=f'https://t.me/{handle}',
                       telegram_channel_id=handle, access_method='preview')
        html = (f'<div class="tgme_widget_message" data-post="{handle}/7">'
                f'<div class="tgme_widget_message_text">{title}<br>{text}</div></div>')

        def preview_response(_client, requested_url):
            assert requested_url == f'https://t.me/s/{handle}'
            return httpx.Response(200, text=html)

        monkeypatch.setattr(telegram_parser.url_guard, 'safe_http_get', preview_response)
    else:
        html = (f'<html><head><meta property="og:type" content="article">'
                f'<title>{title}</title></head><body><article><h1>{title}</h1>'
                f'<p>{text}</p></article></body></html>')
        rss = (f'<rss version="2.0"><channel><item><title>{title}</title>'
               f'<link>{article}</link><description>{text}</description></item></channel></rss>')
        atom = (f'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>{title}</title>'
                f'<link href="{article}"/><content>{text}</content></entry></feed>')
        fixtures = {url: {'html': html, 'rss': rss, 'atom': atom}[kind], article: html}

        def web_response(requested_url, *_args, **_kwargs):
            return httpx.Response(200, text=fixtures[requested_url])

        monkeypatch.setattr(web_parser, '_fetch', web_response)

    source = client.post('/api/sources', headers=admin_headers, json=payload)
    assert source.status_code == 201, source.text
    source_id = source.json()['id']
    with database.SessionLocal() as db:
        result = runner.parse_source(db, db.get(Source, source_id), allow_telegram=True)
        assert result['created'] == 1, result
        db.commit()

    feed = client.get('/api/news', params={'source_id': source_id})
    assert feed.status_code == 200, feed.text
    item, = feed.json()['items']
    assert item['title'] == title
    assert text in item['content']
    assert item['original_url'] == expected_url
    assert item['source']['id'] == source_id
    assert item['content_status'] == 'active'
