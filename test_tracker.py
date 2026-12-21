import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import tracker as t

TITLE = '<span id="productTitle">The Hunger Games</span>'
BUY = '<input id="add-to-cart-button">'


class Tests(unittest.TestCase):
    def test_stock(self):
        for label, expected in [('Stokta var.', 'in'), ('Stokta sadece 2 adet kaldı.', 'in'),
                                ('Şu anda stokta yok.', 'out'), ('Currently unavailable.', 'out')]:
            html = TITLE + f'<div id="availability"><span>{label}</span></div>'
            self.assertEqual(t.classify(html + (BUY if expected == 'in' else '')), expected)

    def test_unknown(self):
        for page in ['captcha', TITLE, TITLE + BUY, TITLE + '<div id="availability">Stokta yok</div>' + BUY,
                     TITLE + '<div id="availability">Stokta</div><div hidden>' + BUY + '</div>']:
            with self.assertRaises(ValueError):
                t.classify(page)

    @patch('tracker.notify')
    def test_alerts(self, send):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'state'
            for stock in ('in', 'in', 'out', 'out', 'in'):
                t.update(stock, path)
            self.assertEqual(send.call_count, 2)
            t.update('out', path)
            send.side_effect = RuntimeError
            with self.assertRaises(RuntimeError):
                t.update('in', path)
            self.assertEqual(path.read_text().strip(), 'out')

    @patch('tracker.notify')
    def test_prices(self, send):
        html = TITLE + BUY + f'<span id="{t.LABEL}">6.485,00 TL</span>'
        self.assertEqual(t.classify(html, t.PRICE), 648500)
        with self.assertRaises(ValueError):
            t.classify(TITLE + BUY + '99,00 TL', t.PRICE)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'history'
            for amount in (648500, 648500, 500000, 600000):
                t.record_price(amount, path)
            self.assertEqual(send.call_count, 3)
            self.assertEqual(len(path.read_text().splitlines()), 4)

    @patch('tracker.record_price')
    @patch('tracker.update')
    @patch('tracker.check', side_effect=[ValueError('blocked'), 'out', 'in', 100])
    def test_partial_failure(self, check, update, price):
        with self.assertRaises(SystemExit):
            t.monitor(False)
        self.assertEqual(update.call_count, 2)
        price.assert_called_once_with(100)
