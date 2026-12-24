#!/usr/bin/env python3
"""Erzeugt drei RSS-2.0-Feeds aus den offiziellen OpenCms-Terminlisten."""
from __future__ import annotations

import argparse
import hashlib
import html as esc
import json
import logging
import os
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from lxml import html

BERLIN = ZoneInfo('Europe/Berlin')
DAYS = ('Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So')
SOURCES = {
    'pfarrei': 'https://pfarrei-lichtenfels.de/gottesdienste/Gottesdienstordnung/',
    'basilika': 'https://vierzehnheiligen.de/gottesdienste/aktuelle-gottesdienstordnung/',
}
PLACES = {
    'mistelfeld': ('Mistelfeld', 'Mistelfeld St. Andreas', 'pfarrei'),
    'klosterlangheim': ('Klosterlangheim', 'Klosterlangheim St. Michael', 'pfarrei'),
    'vierzehnheiligen': ('Vierzehnheiligen', 'Basilika Vierzehnheiligen', 'basilika'),
}
ATOM = 'http://www.w3.org/2005/Atom'
ET.register_namespace('atom', ATOM)
LOG = logging.getLogger('feeds')


class SourceError(RuntimeError):
    pass


@dataclass(frozen=True)
class Event:
    start: str
    place: str
    title: str
    detail: str
    url: str

    @property
    def when(self):
        return datetime.fromisoformat(self.start).astimezone(BERLIN)

    @property
    def guid(self):
        return 'urn:sha256:' + hashlib.sha256(f'{self.url}|{self.start}|{self.place}'.encode()).hexdigest()


def clean(value):
    return ' '.join(value.split())


def by_class(node, name):
    return node.xpath(f'.//*[contains(concat(" ",normalize-space(@class)," "), " {name} ")]')


def node_text(node, name, optional=False):
    matches = by_class(node, name)
    if matches:
        value = clean(matches[0].text_content())
        if value or optional:
            return value
    if optional:
        return ''
    raise SourceError(f'Pflichtfeld fehlt: {name}')


def page_url(source, page):
    base = SOURCES[source]
    return base if page == 1 else urljoin(base, 'index.html') + '?' + urlencode({'reloaded': '', 'sort': 'date_asc', 'page': page})


def fetch(url):
    for attempt in range(3):
        try:
            req = Request(url, headers={'User-Agent': 'GottesdiensteRSS/1.0 (public church schedule reader)', 'Accept': 'text/html'})
            with urlopen(req, timeout=25) as response:
                if response.status != 200 or 'html' not in response.headers.get('Content-Type', '').lower():
                    raise SourceError('Unerwartete HTTP-Antwort')
                raw = response.read(4_000_001)
                if len(raw) > 4_000_000:
                    raise SourceError('Antwort zu groß')
                return raw
        except (OSError, SourceError) as error:
            if attempt == 2:
                raise SourceError(f'Abruf fehlgeschlagen: {url}: {error}') from error
            time.sleep(2 ** attempt)
    raise AssertionError('unreachable')


def parse_page(raw, source):
    tree = html.fromstring(raw, parser=html.HTMLParser(encoding='utf-8'))
    lists = by_class(tree, 'list-teaser-gdtable' if source == 'pfarrei' else 'list-teaser-elaborate')
    # Basilika: je nach Template ist die äußere Klasse anders; Liste über ihre Ereignisse identifizieren.
    if source == 'basilika':
        lists = [n for n in by_class(tree, 'type-dynamic-list') if n.xpath('.//*[@data-listgroup]')]
    if len(lists) != 1:
        raise SourceError(f'Terminliste nicht eindeutig ({len(lists)})')
    listing = lists[0]
    rows = listing.xpath('.//*[@data-listgroup]')
    if not rows:
        raise SourceError('Keine lesbaren Termindatensätze vorhanden')
    events = []
    for row in rows:
        match = re.fullmatch(r'event-(\d{1,2})-(\d{1,2})-(\d{4})', row.get('data-listgroup', ''))
        if not match:
            raise SourceError('Unbekanntes Datumsformat')
        day, month, year = map(int, match.groups())
        clock = node_text(row, 'time')
        # Bei einer Zeitspanne ist die erste Uhrzeit der Beginn.
        t = re.fullmatch(r'(\d{1,2}):(\d{2})(?:\s*[-–—]\s*\d{1,2}:\d{2})?', clock)
        if not t:
            raise SourceError(f'Unbekannte Uhrzeit: {clock!r}')
        when = datetime(year, month, day, int(t[1]), int(t[2]), tzinfo=BERLIN)
        if source == 'pfarrei':
            place = node_text(row, 'gd-location')
            title = node_text(row, 'gd-type')
            detail = node_text(row, 'gd-desc', optional=True)
            links = by_class(row, 'gd-link')
        else:
            place = node_text(row, 'teaser-place')
            headline = node_text(row, 'headline')
            if not headline.startswith(clock):
                raise SourceError('Uhrzeit nicht am Anfang des Titels')
            title = clean(headline[len(clock):])
            detail = ''
            links = row.xpath('.//a[h3]')
        if not title or not links or not links[0].get('href'):
            raise SourceError('Titel oder Detail-Link fehlt')
        url = urljoin(SOURCES[source], links[0].get('href'))
        if urlsplit(url).scheme != 'https' or urlsplit(url).netloc != urlsplit(SOURCES[source]).netloc:
            raise SourceError('Unerwartete Domain im Detail-Link')
        events.append(Event(when.isoformat(), place, title, detail, url))
    pages = {1}
    for link in listing.xpath('.//a[@href]'):
        href = urlsplit(link.get('href'))
        query = parse_qs(href.query)
        if 'page' in query and href.path.rstrip('/') in (urlsplit(SOURCES[source]).path.rstrip('/'), urlsplit(SOURCES[source]).path + 'index.html'):
            pages.add(int(query['page'][0]))
    if any(n < 1 or n > 100 for n in pages):
        raise SourceError('Unerwartete Seitennummer')
    return events, max(pages)


def collect(source, now, loader=fetch):
    end = now.date() + timedelta(days=14)
    result = []
    page, last_page = 1, 1
    fingerprints = set()
    while page <= last_page:
        events, found_last = parse_page(loader(page_url(source, page)), source)
        fingerprint = tuple(e.guid for e in events)
        if fingerprint in fingerprints:
            raise SourceError(f'Seite {page} wiederholt eine frühere Seite')
        fingerprints.add(fingerprint)
        if any(a.when > b.when for a, b in zip(events, events[1:])) or (result and result[-1].when > events[0].when):
            raise SourceError('Terminliste nicht chronologisch sortiert')
        result.extend(events)
        last_page = max(last_page, found_last)
        LOG.info('%s Seite %d/%d: %d Termine (%s bis %s)', source, page, last_page, len(events), events[0].when.date(), events[-1].when.date())
        # Auch die Seite am Stichtag vollständig lesen, wenn ihr letzter Termin noch im Fenster liegt.
        if events[-1].when.date() >= end:
            break
        page += 1
    return list({e.guid: e for e in result}.values())


def worship(event):
    # Die Basilika listet auch reine Musikveranstaltungen; Liturgie mit Musik bleibt enthalten.
    return not re.search(r'\b(?:Orgelkonzert|Konzert)\b|^Weihnachtliche Klänge\b', event.title, re.I)


def select_events(events, slug, now):
    place = PLACES[slug][1].casefold()
    end = now.date() + timedelta(days=14)
    return sorted((e for e in events if clean(e.place).casefold() == place and now <= e.when and e.when.date() < end and worship(e)), key=lambda e: (e.when, e.title, e.url))


def stamp(now):
    return now.astimezone(BERLIN).strftime('%d.%m.%Y %H:%M Uhr')


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_bytes(data)
    tmp.replace(path)


def build_rss(path, slug, events, now, base_url, status):
    name, place, source = PLACES[slug]
    root = ET.Element('rss', version='2.0')
    channel = ET.SubElement(root, 'channel')
    def add(parent, key, value, **attrs):
        ET.SubElement(parent, key, attrs).text = value
    add(channel, 'title', f'Gottesdienste {name}')
    add(channel, 'link', SOURCES[source])
    add(channel, 'description', f'{place} – kommende 14 Kalendertage. {status}')
    add(channel, 'language', 'de-DE')
    add(channel, 'lastBuildDate', format_datetime(now.astimezone(timezone.utc), usegmt=True))
    add(channel, 'ttl', '360')
    if base_url:
        ET.SubElement(channel, f'{{{ATOM}}}link', {'href': f'{base_url.rstrip("/")}/{slug}.xml', 'rel': 'self', 'type': 'application/rss+xml'})
    for event in events:
        item = ET.SubElement(channel, 'item')
        w = event.when
        date = f'{DAYS[w.weekday()]} {w:%d.%m. %H:%M}'
        add(item, 'title', f'{date} - {event.title}')
        desc = f'{w:%d.%m.%Y, %H:%M} Uhr | {place} | {event.title}'
        if event.detail:
            desc += f' | {event.detail}'
        if status.startswith('WARNUNG'):
            desc += ' | ' + status
        add(item, 'description', desc)
        add(item, 'link', event.url)
        add(item, 'guid', event.guid, isPermaLink='false')
        # Kein pubDate: Gottesdienstbeginn ist kein Veröffentlichungsdatum. Stabile GUIDs statt täglich neuer Meldungen.
    ET.indent(root, space='  ')
    data = ET.tostring(root, encoding='utf-8', xml_declaration=True)
    ET.fromstring(data)  # Kein kaputtes XML veröffentlichen.
    atomic_write(path, data)


def refresh_source(source, now, state_dir, loader=fetch):
    cache = state_dir / f'{source}.json'
    try:
        events = collect(source, now, loader)
        coverage = max(e.when for e in events).date().isoformat()
        allowed = {place.casefold() for _, place, src in PLACES.values() if src == source}
        events = [e for e in events if clean(e.place).casefold() in allowed and worship(e)]
        payload = {'last_success': now.isoformat(), 'coverage': coverage, 'events': [asdict(e) for e in events]}
        atomic_write(cache, (json.dumps(payload, ensure_ascii=False, indent=2) + '\n').encode())
        return events, f'Datenstand {stamp(now)}; Abgerufene Termine bis {datetime.fromisoformat(coverage):%d.%m.%Y}.', False
    except Exception as error:
        LOG.error('%s: %s', source, error)
        try:
            cached = json.loads(cache.read_text(encoding='utf-8'))
            events = [Event(**e) for e in cached['events']]
            last = datetime.fromisoformat(cached['last_success'])
            # Im Fehlerfall ausschließlich den letzten vollständig gelesenen Terminbestand nutzen.
            return events, f'WARNUNG: Abruf fehlgeschlagen; letzter gültiger Datenstand {stamp(last)}. Änderungen möglich.', True
        except Exception as cache_error:
            LOG.error('%s: kein verwendbarer Cache: %s', source, cache_error)
            return [], 'WARNUNG: Quelle nicht abrufbar; kein gültiger Datenstand vorhanden.', True


def build_site(output, state, now, base_url='', loader=fetch):
    output.mkdir(parents=True, exist_ok=True)
    results = {s: refresh_source(s, now, state, loader) for s in SOURCES}
    summary = {}
    rows = []
    for slug, (name, place, source) in PLACES.items():
        events, status, degraded = results[source]
        filtered = select_events(events, slug, now)
        build_rss(output / f'{slug}.xml', slug, filtered, now, base_url, status)
        summary[slug] = {'count': len(filtered), 'status': status, 'degraded': degraded}
        rows.append(f'<section><h2>{esc.escape(name)}</h2><p>{esc.escape(place)} · {len(filtered)} Termine</p><p><a href="{slug}.xml">RSS-Feed {esc.escape(name)}</a></p><p>{esc.escape(status)}</p><ul>' + ''.join(f'<li>{e.when:%d.%m.%Y %H:%M} – {esc.escape(e.title)}</li>' for e in filtered) + '</ul></section>')
        LOG.info('%s: %d Termine', slug, len(filtered))
    page = '<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Gottesdienste</title><style>body{font:18px system-ui;max-width:760px;margin:2rem auto;padding:0 1rem;line-height:1.55}section{border-top:1px solid #ccc;padding:1rem 0}a{color:#14549c}li{margin:.35rem 0}</style><h1>Gottesdienste</h1><p>Die kommenden 14 Kalendertage. Stand: '+stamp(now)+'. Termine ohne Gewähr.</p>'+''.join(rows)+'</html>'
    atomic_write(output / 'index.html', page.encode('utf-8'))
    atomic_write(output / '.nojekyll', b'')
    atomic_write(output / 'status.json', (json.dumps(summary, ensure_ascii=False, indent=2)+'\n').encode())
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('site'))
    parser.add_argument('--state', type=Path, default=Path('state'))
    parser.add_argument('--base-url', default='')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    summary = build_site(args.output, args.state, datetime.now(BERLIN), args.base_url)
    degraded = any(s['degraded'] for s in summary.values())
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as f:
            f.write(f'degraded={str(degraded).lower()}\n')
        # Workflow veröffentlicht auch den gekennzeichneten Cache; danach wird er als fehlerhaft markiert.
        return 0
    return 2 if degraded else 0


if __name__ == '__main__':
    raise SystemExit(main())
