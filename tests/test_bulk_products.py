import io
import json
import tempfile
import unittest
from pathlib import Path
from flask import Flask
from PIL import Image
from bulk_products import next_number, register_bulk_products


def picture():
    out = io.BytesIO()
    Image.new('RGB', (20, 20), 'red').save(out, 'PNG')
    out.seek(0)
    return out, 'photo.png'


class Connection:
    def __init__(self):
        self.products = []
        self.images = []
        self.committed = self.rolled_back = self.closed = False
        self.fail_image = self.fail_commit = False
        self.lock_result = 0
        self.category = {'id': 1, 'name': 'Bàn học sinh', 'slug': 'ban-hoc-sinh'}
    def autocommit(self, value):
        assert value is False
    def cursor(self, **kwargs):
        return self
    def execute(self, sql, args=None):
        self.rows = []
        if 'sp_getapplock' in sql:
            self.rows = [{'lock_result': self.lock_result}]
        elif sql.startswith('SELECT id, name, slug FROM Categories'):
            self.rows = [dict(self.category)] if self.category else []
        elif sql.startswith('SELECT code FROM Products'):
            self.rows = [{'code': x} for x in ['BHS001', 'BHS038', 'BHS007', 'BHSfoo']]
        elif 'INSERT INTO Products' in sql:
            self.products.append(args)
            self.rows = [{'id': len(self.products)}]
        elif 'INSERT INTO ProductImages' in sql:
            if self.fail_image:
                raise RuntimeError('Image insertion failed')
            self.images.append(args)
    def fetchone(self):
        return self.rows[0] if self.rows else None
    def fetchall(self):
        return self.rows
    def commit(self):
        if self.fail_commit:
            raise RuntimeError('Commit response lost')
        self.committed = True
    def rollback(self):
        self.rolled_back = True
    def close(self):
        self.closed = True


class BulkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Connection()
        self.calls = 0
        root = Path(__file__).resolve().parents[1]
        self.app = Flask(__name__, root_path=self.temp.name, template_folder=str(root/'templates'))
        self.app.secret_key = 'test-only'
        self.app.config['TESTING'] = True
        self.app.logger.disabled = True
        self.app.add_url_rule('/login', 'login', lambda: 'login')
        self.app.add_url_rule('/admin/products', 'admin_products', lambda: 'products')
        def connection():
            self.calls += 1
            return self.db
        register_bulk_products(self.app, connection, 'Description', '0903 979 525')
        self.client = self.app.test_client()
        with self.client.session_transaction() as s:
            s.update(user_id=1, is_admin=True, bulk_csrf='token')
    def post(self, data=None, token='token'):
        if data is None:
            data = {'category_id': '1', 'groups': json.dumps([{'key':'g0'},{'key':'g1'}]),
                    'g0': [picture(), picture()], 'g1': picture()}
        return self.client.post('/admin/products/bulk', data=data, headers={'X-CSRF-Token': token})
    def files(self):
        return list(Path(self.temp.name).glob('data/uploads/*'))
    def test_numbering_uses_max_suffix(self):
        self.assertEqual(next_number(['BHS009','bhs038','BHS-no','KTV900',None], 'BHS'),39)
        self.assertEqual(next_number([], 'PB'),1)
        self.assertEqual(next_number(['PB999'], 'PB'),1000)
    def test_grouping_and_names(self):
        response = self.post()
        self.assertEqual(response.status_code,200)
        self.assertEqual([p['code'] for p in response.json['products']],['BHS039','BHS040'])
        self.assertEqual([p['images'] for p in response.json['products']],[2,1])
        self.assertEqual(self.db.products[0][1],'Bàn học sinh BHS039')
        self.assertEqual([i[0] for i in self.db.images],[1,1,2])
        self.assertEqual(len(self.files()),3)
        self.assertTrue(self.db.committed)
    def test_page_preview(self):
        response=self.client.get('/admin/products/bulk')
        self.assertEqual(response.status_code,200)
        self.assertIn(b'"next_number": 39',response.data)
    def test_auth_and_csrf(self):
        self.assertEqual(self.post(token='wrong').status_code,403)
        with self.client.session_transaction() as s:
            s.clear()
        self.assertEqual(self.post().status_code,401)
        self.assertEqual(self.client.get('/admin/products/bulk').status_code,302)
        self.assertEqual(self.calls,0)
    def test_invalid_image(self):
        self.assertEqual(self.post({'category_id':'1','groups':'[{"key":"g0"}]','g0':(io.BytesIO(b'bad'),'fake.jpg')}).status_code,400)
        self.assertEqual(self.calls,0)
    def test_missing_group_image(self):
        self.assertEqual(self.post({'category_id':'1','groups':'[{"key":"g0"}]'}).status_code,400)
    def test_duplicate_group(self):
        self.assertEqual(self.post({'category_id':'1','groups':'[{"key":"g0"},{"key":"g0"}]','g0':picture()}).status_code,400)
    def test_too_many_images(self):
        self.assertEqual(self.post({'category_id':'1','groups':'[{"key":"g0"}]','g0':[picture() for _ in range(11)]}).status_code,400)
        self.assertEqual(self.calls,0)
    def test_rollback_removes_images(self):
        self.db.fail_image=True
        self.assertEqual(self.post().status_code,500)
        self.assertTrue(self.db.rolled_back)
        self.assertFalse(self.db.committed)
        self.assertEqual(self.files(),[])
    def test_unknown_commit_keeps_images(self):
        self.db.fail_commit=True
        self.assertEqual(self.post().status_code,500)
        self.assertEqual(len(self.files()),3)
    def test_lock_timeout(self):
        self.db.lock_result=-1
        self.assertEqual(self.post().status_code,400)
        self.assertEqual(self.db.products,[])
        self.assertTrue(self.db.rolled_back)
    def test_invalid_category(self):
        self.db.category=None
        self.assertEqual(self.post().status_code,400)
        self.assertEqual(self.db.products,[])

if __name__ == '__main__':
    unittest.main()
