"""Iframe facts, structured prices and media manifests, through `web-teardown analyze`."""
import base64
import json
import unittest

from web_teardown_run import SITE, Run, document, entry, script

SECRET = 'Fixture-Value-9x7'
OFFER = {'@context': 'https://schema.org', '@type': 'Product', 'name': 'Lamp',
         'offers': [{'@type': 'Offer', 'price': '19.99', 'priceCurrency': 'USD'},
                    {'@type': 'Offer', 'price': 24, 'priceCurrency': 'USD'}]}
HTML = ('<html><body>\n'
        f'<script type="application/ld+json">{json.dumps(OFFER)}</script>\n'
        '<div itemscope itemtype="https://schema.org/Offer"><meta itemprop="priceCurrency" content="EUR">'
        '<span itemprop="price" content="7.50">7,50</span></div>\n'
        f'<iframe src="https://pay.invalid/card?session={SECRET}" sandbox="allow-scripts allow-forms" allow="payment"></iframe>\n'
        '<iframe src="/help-widget"></iframe>\n'
        '</body></html>')
MASTER = ('#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",NAME="English",URI="audio.m3u8"\n'
          '#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360,CODECS="avc1.4d401e,mp4a.40.2"\nlow.m3u8\n'
          f'#EXT-X-STREAM-INF:BANDWIDTH=5000000,RESOLUTION=1920x1080,CODECS="avc1.640028,mp4a.40.2"\nhigh.m3u8?token={SECRET}\n')
MEDIA = ('#EXTM3U\n#EXT-X-TARGETDURATION:6\n#EXT-X-MAP:URI="init.mp4"\n'
         f'#EXT-X-KEY:METHOD=SAMPLE-AES,URI="skd://{SECRET}"\n#EXTINF:6.0,\ns1.m4s\n#EXTINF:6.0,\ns2.m4s\n#EXT-X-ENDLIST\n')
MPD = ('<MPD type="static"><Period><AdaptationSet><ContentProtection '
       'schemeIdUri="urn:uuid:edef8ba9-79d6-4ace-a3c8-27dcd51d21ed"/>'
       f'<Representation height="720" codecs="avc1.64001f"><BaseURL>{SECRET}</BaseURL></Representation>'
       '<Representation height="1080" codecs="avc1.640028"/></AdaptationSet></Period></MPD>')


def by_name(items, kind):
    return {item['name']: item for item in items if item['kind'] == kind}


class Extras(unittest.TestCase):
    def setUp(self):
        self.teardown = Run(self)
        self.teardown.page('/lamp', [document(f'{SITE}/lamp', HTML), script(f'{SITE}/main.js', 'boot()')], rendered=HTML)
        self.step = self.teardown.step('press play', [
            entry(f'https://cdn.invalid/v/master.m3u8?token={SECRET}', text=MASTER, mime='application/vnd.apple.mpegurl'),
            entry('https://cdn.invalid/v/high.m3u8', text=MEDIA, mime='application/x-mpegurl'),
            entry('https://cdn.invalid/v/film.mpd', text=MPD, mime='application/dash+xml')],
            frames=[{'src': f'https://checkout.invalid/pay?key={SECRET}', 'sandbox': None, 'allow': 'payment *'}])
        self.questions = self.teardown.analyze()

    def test_iframes_have_origin_sandbox_and_allow(self):
        frames = by_name(self.questions['security-headers'], 'iframe')
        pay = frames['https://pay.invalid']
        self.assertEqual(pay['flags']['sandbox'], ['allow-forms', 'allow-scripts'])
        self.assertEqual(pay['flags']['allow'], ['payment'])
        self.assertEqual(pay['flags']['party'], 'third party')
        self.assertEqual(frames['https://shop.invalid']['flags']['sandbox'], 'not set')
        step = frames['https://checkout.invalid']
        self.assertEqual(step['source']['load'], f'journey step {self.step}')
        self.assertIn('no sandbox', step['value'])

    def test_frames_of_one_origin_keep_their_own_attributes(self):
        html = ('<html><body><iframe src="https://pay.invalid/controller" sandbox=""></iframe>'
                '<iframe src="https://pay.invalid/card" sandbox="allow-scripts"></iframe></body></html>')
        run = Run(self)
        run.page('/pay', [document(f'{SITE}/pay', html)], rendered=html)
        step = run.step('check out', [], frames=[
            {'src': 'https://pay.invalid/controller', 'sandbox': '', 'allow': None},
            {'src': 'https://pay.invalid/field', 'sandbox': None, 'allow': 'payment'}])
        found = [(i['page'], i['source']['load'], i['flags']['sandbox'], i['flags']['allow'])
                 for i in run.analyze()['security-headers'] if i['kind'] == 'iframe']
        self.assertEqual(sorted(found, key=repr), sorted([
            ('p01', 'first', [], 'not set'), ('p01', 'first', ['allow-scripts'], 'not set'),
            ('', f'journey step {step}', 'not set', ['payment'])], key=repr))

    def test_frames_pair_with_like_frames_across_a_templates_pages(self):
        controller = '<iframe src="https://pay.invalid/controller" sandbox=""></iframe>'
        card = '<iframe src="https://pay.invalid/card" sandbox="allow-scripts"></iframe>'
        run = Run(self)
        for number, frames in enumerate((controller + card, card, card + controller), 1):
            html = f'<html><body>{frames}</body></html>'
            run.page(f'/product/{number}', [document(f'{SITE}/product/{number}', html)], rendered=html)
        found = {tuple(i['flags']['sandbox']): i for i in run.analyze()['security-headers'] if i['kind'] == 'iframe'}
        self.assertEqual(set(found), {(), ('allow-scripts',)})
        self.assertEqual((found[()]['pages'], found[()]['on']), (2, ['p01', 'p03']))
        self.assertEqual(found['allow-scripts',]['pages'], 3)
        self.assertFalse([i for i in found.values() if 'differs' in i])

    def test_allow_accepts_commas_and_digits(self):
        html = ('<html><body><iframe src="https://a.invalid/" allow="autoplay, fullscreen"></iframe>'
                '<iframe src="https://b.invalid/" allow="ch-ua-wow64 *"></iframe></body></html>')
        run = Run(self)
        run.page('/p', [document(f'{SITE}/p', html)], rendered=html)
        found = by_name(run.analyze()['security-headers'], 'iframe')
        self.assertEqual(found['https://a.invalid']['flags']['allow'], ['autoplay', 'fullscreen'])
        self.assertEqual(found['https://b.invalid']['flags']['allow'], ['ch-ua-wow64 *'])

    def test_allow_is_read_directive_by_directive(self):
        html = ('<html><body><iframe src="https://pay.invalid/card" '
                f'allow="payment https://pay.invalid/p?k={SECRET}; camera \'self\'"></iframe></body></html>')
        run = Run(self)
        run.page('/pay', [document(f'{SITE}/pay', html)], rendered=html)
        frame = by_name(run.analyze()['security-headers'], 'iframe')['https://pay.invalid']
        self.assertEqual(frame['flags']['allow'], ["camera 'self'", 'payment https://pay.invalid'])
        self.assertIn("allow: camera 'self'; payment https://pay.invalid", frame['value'])
        self.assertNotIn(SECRET, run.written())

    def test_prices_with_separators_and_currency_signs(self):
        offers = {'@type': 'Product', 'offers': [
            {'price': '1,299.00', 'priceCurrency': 'USD'}, {'price': '1.299,50', 'priceCurrency': 'EUR'},
            {'price': '1,299', 'priceCurrency': 'EUR'}, {'price': 1.299, 'priceCurrency': 'KWD'},
            {'price': 'call us'}]}
        offer = '<div itemscope><meta itemprop="priceCurrency" content="{}"><span itemprop="price">{}</span></div>'
        html = (f'<html><body><script type="application/ld+json">{json.dumps(offers)}</script>'
                + offer.format('GBP', '$19.99') + offer.format('CHF', 'CHF 24') + '</body></html>')
        run = Run(self)
        run.page('/p', [document(f'{SITE}/p', html)], rendered=html)
        found = by_name(run.analyze()['seo'], 'price')
        self.assertEqual(found['JSON-LD']['flags']['prices'], [
            '1299.00 USD (written "1,299.00")', '1299.50 EUR (written "1.299,50")',
            '"1,299" EUR (decimal or thousands separator: not stated)', '1.299 KWD'])
        self.assertEqual(found['JSON-LD']['flags']['ambiguous'], 1)
        self.assertEqual(found['microdata']['flags']['prices'], ['19.99 GBP (written "$19.99")', '24 CHF (written "CHF 24")'])

    def test_json_ld_and_microdata_prices(self):
        prices = by_name(self.questions['seo'], 'price')
        self.assertEqual(prices['JSON-LD']['flags']['prices'], ['19.99 USD', '24 USD'])
        self.assertTrue(prices['JSON-LD']['flags']['in server HTML'])
        self.assertEqual(prices['microdata']['flags']['prices'], ['7.50 EUR'])
        commerce = next(r for r in self.teardown.product()['product']['ranking'] if r['type'] == 'commerce')
        self.assertIn('structured-prices', {m['marker'] for m in commerce['markers']})

    def test_manifests_fetched_in_a_step(self):
        found = by_name(self.questions['api'], 'media-manifest')
        master = found['https://cdn.invalid/v/master.m3u8']
        self.assertIn('HLS multivariant playlist: 2 variants, 360p to 1080p', master['value'])
        self.assertEqual(master['flags']['codecs'], ['avc1', 'mp4a'])
        self.assertEqual(master['flags']['audio tracks'], 1)
        self.assertEqual(master['source']['load'], f'journey step {self.step}')
        media = found['https://cdn.invalid/v/high.m3u8']['flags']
        self.assertEqual((media['segments'], media['target seconds'], media['encryption'], media['ended']),
                         (2, 6, 'SAMPLE-AES', True))
        dash = found['https://cdn.invalid/v/film.mpd']
        self.assertIn('DASH manifest (static): 2 representations, 720p to 1080p', dash['value'])
        self.assertEqual(dash['flags']['protection'], ['Widevine'])
        media_type = next(r for r in self.teardown.product()['product']['ranking'] if r['type'] == 'media')
        self.assertIn('manifest', {m['marker'] for m in media_type['markers']})

    def test_a_manifest_kept_as_base64_is_read(self):
        run = Run(self)
        run.page('/v', [document(f'{SITE}/v', '<html></html>')])
        kept = entry('https://cdn.invalid/v/b.m3u8', text=base64.b64encode(MEDIA.encode()).decode(),
                     mime='application/x-mpegurl')
        kept['response']['content']['encoding'] = 'base64'
        run.step('play', [kept])
        found = by_name(run.analyze()['api'], 'media-manifest')['https://cdn.invalid/v/b.m3u8']
        self.assertEqual(found['flags']['segments'], 2)

    def test_no_fixture_value_leaks(self):
        self.assertNotIn(SECRET, self.teardown.written())

    def test_a_signed_in_run_quotes_no_price(self):
        signed = Run(self, sign_in=True)
        signed.page('/lamp', [document(f'{SITE}/lamp', HTML)], rendered=HTML)
        price = by_name(signed.analyze()['seo'], 'price')['JSON-LD']
        self.assertNotIn('prices', price['flags'])
        self.assertNotIn('19.99', signed.written())


if __name__ == '__main__':
    unittest.main()
