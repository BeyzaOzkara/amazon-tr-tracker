import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import tracker as t
from watchlist import validate

A = "0702332984"
P = "070233300X"


def stock(html):
    return t.classify(html, A, "stock")

TITLE = '<span id="productTitle">The Hunger Games</span>'
BUY = '<input id="add-to-cart-button">'


@patch.dict(t.ITEMS, validate([dict(url=x, alert="stock") for x in (A, "0702332992", "0702333018")] + [dict(url=P, alert="price")]), clear=True)
class Tests(unittest.TestCase):
    @patch("tracker.notify")
    def test_browser_partial_state(self, send):
        from contextlib import chdir
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as folder, chdir(folder):
            old = Path(f"stock-{A}.txt")
            old.write_text("in")
            read = Mock(side_effect=[ValueError("CAPTCHA"), "in", "out", 12300])
            t.monitor(False, reader=read)
            self.assertEqual(read.call_count, 4)
            self.assertEqual(old.read_text(), "in")
            self.assertTrue(Path(f"price-{P}.csv").exists())
            self.assertEqual(send.call_count, 2)
            self.assertEqual(list(t.json.loads(t.HEALTH.read_text())), [A])

    @patch("tracker.notify")
    def test_browser_read_only(self, send):
        from contextlib import chdir
        with tempfile.TemporaryDirectory() as folder, chdir(folder):
            t.monitor(True, reader=lambda asin: 12300 if asin == P else "in")
            with self.assertRaises(SystemExit):
                t.monitor(True, reader=lambda asin: self.fail("blocked"))
            self.assertEqual(list(Path(".").iterdir()), [])
            send.assert_not_called()

    @patch('tracker.time.sleep')
    @patch('tracker.fetch')
    def test_retry(self, fetch, sleep):
        error = t.HTTPError('', 503, 'Unavailable', {}, None)
        fetch.side_effect = [error, 'out']
        self.assertEqual(t.check(A), 'out')
        sleep.assert_called_once_with(12)
        fetch.side_effect = [error, error]
        with self.assertRaises(t.HTTPError):
            t.check(A)
        self.assertEqual(fetch.call_count, 4)

    @patch('tracker.time.sleep')
    @patch('tracker.fetch')
    def test_long_delay(self, fetch, sleep):
        fetch.side_effect = t.HTTPError('', 503, '', {'Retry-After': '300'}, None)
        with self.assertRaises(t.HTTPError):
            t.check(A)
        sleep.assert_not_called()

    def test_stock(self):
        for label, expected in [('Stokta var.', 'in'), ('Stokta sadece 2 adet kaldı.', 'in'),
                                ('Şu anda stokta yok.', 'out'), ('Currently unavailable.', 'out')]:
            html = TITLE + f'<div id="availability"><span>{label}</span></div>'
            self.assertEqual(stock(html + (BUY if expected == 'in' else '')), expected)

    def test_unknown(self):
        for page in ['captcha', TITLE, TITLE + BUY, TITLE + '<div id="availability">Stokta yok</div>' + BUY,
                     TITLE + '<div id="availability">Stokta</div><div hidden>' + BUY + '</div>']:
            with self.assertRaises(ValueError):
                stock(page)

    @patch('tracker.notify')
    def test_alerts(self, send):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'state'
            for stock in ('in', 'in', 'out', 'out', 'in'):
                t.update(stock, path, A)
            self.assertEqual(send.call_count, 2)
            t.update('out', path, A)
            send.side_effect = RuntimeError
            with self.assertRaises(RuntimeError):
                t.update('in', path, A)
            self.assertEqual(path.read_text().strip(), 'out')

    @patch('tracker.notify')
    def test_prices(self, send):
        html = TITLE + BUY + f'<span id="{t.LABEL}">6.485,00 TL</span>'
        self.assertEqual(t.classify(html, P, "price"), 648500)
        with self.assertRaises(ValueError):
            t.classify(TITLE + BUY + '99,00 TL', P, "price")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'history'
            for amount in (648500, 648500, 500000, 600000):
                t.record_price(amount, path, P, None)
            self.assertEqual(send.call_count, 3)
            self.assertEqual(len(path.read_text().splitlines()), 4)

    @patch('tracker.track_failures', return_value=None)
    @patch('tracker.record_price')
    @patch('tracker.update')
    @patch('tracker.check', side_effect=[ValueError('blocked'), 'out', 'in', 100])
    def test_partial_failure(self, check, update, price, health):
        with self.assertRaises(SystemExit):
            t.monitor(False)
        self.assertEqual(update.call_count, 2)
        price.assert_called_once_with(100, Path(f"price-{P}.csv"), P, None)

    @patch.dict(t.os.environ, {"AMAZON_ONLY": "true"})
    def test_sellers(self):
        page = TITLE + BUY + '<div id="availability">Stokta</div>'
        with self.assertRaisesRegex(ValueError, "seller"):
            stock(page)
        self.assertEqual(stock(page + '<a id="sellerProfileTriggerId">Other</a>'), "third-party")
        self.assertEqual(stock(page + '<div id="merchant-info">Amazon.com.tr tarafından satılır ve gönderilir</div>'), "in")

    def test_unknown_pages(self):
        with self.assertRaisesRegex(ValueError, "CAPTCHA"):
            stock('<title>Robot Check</title>')
        with self.assertRaisesRegex(ValueError, "Redirected"):
            stock(TITLE + '<input id="ASIN" value="OTHER">')
        self.assertEqual(stock(TITLE + BUY + '<div id="availability">Ön sipariş</div>'), "out")

    @patch('tracker.notify')
    def test_failure_warning(self, send):
        with tempfile.TemporaryDirectory() as folder, patch.object(t, 'HEALTH', Path(folder)/'health'):
            for second in (0, 1799, 1800, 2400, 2500, 2700, 4500):
                with patch('tracker.time.time', return_value=second):
                    t.track_failures({} if second == 2500 else {A: "503"})
                self.assertEqual(send.call_count, int(second >= 1800) + int(second >= 4500))

    def test_watchlist(self):
        html = TITLE + BUY + '<span class="a-price priceToPay"><span class="a-offscreen">99,50 TL</span></span>'
        self.assertEqual(t.classify(html, "B123456789", "price"), 9950)
        row = dict(url="https://www.amazon.com.tr/example/dp/B123456789?ref=1", alert="price", target_tl="99,50")
        self.assertEqual(validate([row])["B123456789"][2], 9950)
        for rows in ([row, row], [dict(row, alert="stock")], [dict(row, target_tl=-1)], [dict(row, url="https://example.org/dp/B123456789")]):
            with self.assertRaises(ValueError):
                validate(rows)

    @patch('tracker.notify')
    def test_target(self, send):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'history.csv'
            for amount in (501, 500, 490, 480, 501, 499, None, 499):
                t.record_price(amount, path, P, 500)
            self.assertEqual(send.call_count, 3)
            t.record_price(499, path, P, 600)
            self.assertEqual(send.call_count, 4)
