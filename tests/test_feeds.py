import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import feeds

NOW = datetime(2026, 12, 24, 10, 0, tzinfo=feeds.BERLIN)


def row(day, clock, place, title='Testgottesdienst', detail='', suffix='x', basilica=False):
    link = f'/event/{suffix}/?instancedate=123'
    if basilica:
        body = f'<div class="heading"><a href="{link}"><h3><span class="headline"><span class="time">{clock}</span>{title}</span></h3></a></div><div class="teaser-place">{place}</div>'
    else:
        body = f'<a class="gd-link" href="{link}"><span class="time">{clock}</span><div class="gd-location">{place}</div><div class="gd-type">{title}</div><div class="gd-desc">{detail}</div></a>'
    return f'<li><div data-listgroup="event-{day}">{body}</div></li>'


def page(rows, source, last=1):
    path = urlsplit(feeds.SOURCES[source]).path + 'index.html'
    return (f'<html><div class="type-dynamic-list list-teaser-gdtable"><ul>{"".join(rows)}</ul><a href="{path}?page={last}">{last}</a></div></html>').encode()


def loader(url):
    source = 'pfarrei' if 'pfarrei-' in url else 'basilika'
    n = int(parse_qs(urlsplit(url).query).get('page', ['1'])[0])
    if source == 'pfarrei':
        if n == 1:
            return page([row('24-12-2026','09:00','Mistelfeld St. Andreas',suffix='past'), row('24-12-2026','14:30','Klosterlangheim St. Michael',suffix='kl'), row('25-12-2026','08:45','Mistelfeld St. Andreas','Test &amp; Feier','Mit Chor',suffix='mi'),row('26-12-2026','10:00','Trieb Pfarrkirche',suffix='foreign')], source, 2)
        return page([row('06-01-2027','10:00','Mistelfeld St. Andreas',suffix='last'),row('07-01-2027','10:00','Mistelfeld St. Andreas',suffix='outside')],source,2)
    return page([row('24-12-2026','20:00','Basilika Vierzehnheiligen','Orgelkonzert',suffix='concert',basilica=True),row('24-12-2026','22:00','Basilika Vierzehnheiligen','Testmette',suffix='vi',basilica=True)],source)


class Tests(unittest.TestCase):
    def test_pagination_locality_window(self):
        records = feeds.collect('pfarrei', NOW, loader)
        self.assertEqual(len(records), 6)
        mist = feeds.select_events(records, 'mistelfeld', NOW)
        self.assertEqual([e.when.day for e in mist], [25,6])
        self.assertEqual(mist[0].title,'Test & Feier')
        self.assertEqual(len(feeds.select_events(records,'klosterlangheim',NOW)),1)
        self.assertEqual(len(feeds.select_events(records,'vierzehnheiligen',NOW)),0)

    def test_basilika_and_concert(self):
        rs = feeds.select_events(feeds.collect('basilika',NOW,loader),'vierzehnheiligen',NOW)
        self.assertEqual([e.title for e in rs],['Testmette'])

    def test_strict_place_matching(self):
        a = feeds.Event('2026-12-25T10:00:00+01:00','Mistelfeld anderer Ort','Test','','https://example.com/a')
        self.assertFalse(feeds.select_events([a],'mistelfeld',NOW))

    def test_duplicate_page_is_failure(self):
        original = loader(feeds.page_url('pfarrei',1))
        with self.assertRaises(feeds.SourceError):
            feeds.collect('pfarrei',NOW,lambda url: original)

    def test_invalid_markup(self):
        with self.assertRaises(feeds.SourceError):
            feeds.parse_page(b'<html>Access denied</html>','pfarrei')

    def test_rss_outputs_and_cache(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); dest=root/'site'; state=root/'state'
            result=feeds.build_site(dest,state,NOW,'https://example.com/project',loader)
            self.assertEqual([result[s]['count'] for s in feeds.PLACES],[2,1,1])
            first = ET.parse(dest/'mistelfeld.xml').getroot()
            self.assertEqual(first.attrib['version'],'2.0')
            channel=first.find('channel')
            self.assertEqual(channel.findtext('language'),'de-DE')
            self.assertEqual(channel.find('{http://www.w3.org/2005/Atom}link').get('href'),'https://example.com/project/mistelfeld.xml')
            items=channel.findall('item')
            self.assertTrue(items[0].findtext('title').startswith('Fr 25.12. 08:45'))
            self.assertIn('Test & Feier',items[0].findtext('title'))
            guid=items[1].findtext('guid')
            def partial_failure(url):
                if 'pfarrei-' in url and 'page=2' in url:
                    raise feeds.SourceError('simulated outage')
                return loader(url)
            result2=feeds.build_site(dest,state,datetime(2026,12,26,10, tzinfo=feeds.BERLIN),'',partial_failure)
            self.assertTrue(result2['mistelfeld']['degraded'])
            self.assertFalse(result2['vierzehnheiligen']['degraded'])
            cached=ET.parse(dest/'mistelfeld.xml').findall('channel/item')
            self.assertEqual(len(cached),2)
            self.assertEqual(cached[0].findtext('guid'),guid)
            self.assertIn('WARNUNG',cached[0].findtext('description'))
            self.assertEqual(json.loads((state/'pfarrei.json').read_text())['last_success'],NOW.isoformat())

    def test_first_failure_no_invented_events(self):
        def fail(url): raise feeds.SourceError('offline')
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            result=feeds.build_site(p/'site',p/'state',NOW,'',fail)
            for slug in feeds.PLACES:
                self.assertEqual(result[slug]['count'],0)
                self.assertIn('WARNUNG', ET.parse(p/'site'/f'{slug}.xml').findtext('channel/description'))

    def test_dst(self):
        data=page([row('29-03-2027','10:00','Mistelfeld St. Andreas')],'pfarrei')
        events,_=feeds.parse_page(data,'pfarrei')
        self.assertTrue(events[0].start.endswith('+02:00'))

if __name__ == '__main__': unittest.main()
