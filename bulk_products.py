"""Grouped product uploads with server-assigned category numbering."""
import hmac
import json
import re
import secrets
import shutil
import tempfile
import uuid
import warnings
import os
from pathlib import Path

from flask import Blueprint, current_app, jsonify, redirect, render_template, request, session, url_for
from werkzeug.exceptions import RequestEntityTooLarge
from cloud_backend import put_media

CATEGORY_RULES = {
    'ban-van-phong': ('BVP', 'Bàn văn phòng'),
    'ghe-van-phong': ('GVP', 'Ghế văn phòng'),
    'tu-van-phong': ('TVP', 'Tủ văn phòng'),
    'ban-hoc-sinh': ('BHS', 'Bàn học sinh'),
    'bo-giuong-tu': ('BGT', 'Bộ giường tủ cao cấp'),
    'ke-vach-tivi': ('KTV', 'Kệ vách tivi'),
    'phong-bep': ('PB', 'Nội thất phòng bếp'),
    'giuong-tang': ('GT', 'Giường tầng đa năng'),
}
MAX_GROUPS = 30
MAX_IMAGES = 10
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_BATCH_BYTES = 80 * 1024 * 1024
FORMATS = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp'}


def next_number(codes, prefix):
    pattern = re.compile(re.escape(prefix) + r'(\d+)$', re.I)
    return 1 + max((int(m.group(1)) for code in codes if (m := pattern.fullmatch(code or ''))), default=0)


def register_bulk_products(app, get_connection, default_description, hotline_display):
    bp = Blueprint('bulk_products', __name__)

    @bp.before_request
    def authorize():
        if not session.get('user_id') or not session.get('is_admin'):
            if request.method == 'POST':
                return jsonify(error='Phiên quản trị đã hết hạn. Hãy đăng nhập lại ở tab khác rồi thử lưu.'), 401
            return redirect(url_for('login'))
        request.max_content_length = MAX_BATCH_BYTES

    @bp.errorhandler(RequestEntityTooLarge)
    def too_large(error):
        return jsonify(error='Tổng dung lượng mỗi lần tải lên tối đa 80 MB. Hãy chia thành lô nhỏ hơn.'), 413

    def load_categories():
        conn = get_connection()
        try:
            cursor = conn.cursor(as_dict=True)
            cursor.execute('SELECT id, name, slug FROM Categories WHERE parent_id IS NOT NULL ORDER BY name')
            categories = [c for c in cursor.fetchall() if c['slug'] in CATEGORY_RULES]
            cursor.execute('SELECT code FROM Products')
            codes = [p['code'] for p in cursor.fetchall()]
            for c in categories:
                prefix, title = CATEGORY_RULES[c['slug']]
                c.update(prefix=prefix, title=title, next_number=next_number(codes, prefix))
            return categories
        finally:
            conn.close()

    @bp.route('/admin/products/bulk', methods=['GET'])
    def page():
        session.setdefault('bulk_csrf', secrets.token_urlsafe(32))
        try:
            categories = load_categories()
        except Exception:
            current_app.logger.exception('Unable to load bulk-upload categories')
            return render_template('admin_bulk_products.html', categories=[], csrf_token=session['bulk_csrf'], load_error=True), 503
        return render_template('admin_bulk_products.html', categories=categories, csrf_token=session['bulk_csrf'], load_error=False)

    @bp.route('/admin/products/bulk', methods=['POST'])
    def save():
        from PIL import Image, UnidentifiedImageError
        token = request.headers.get('X-CSRF-Token', '')
        if not token or not hmac.compare_digest(token, session.get('bulk_csrf', '')):
            return jsonify(error='Phiên biểu mẫu không hợp lệ. Mở lại trang quản trị rồi thử lại.'), 403
        try:
            category_id = int(request.form.get('category_id', ''))
            manifest = json.loads(request.form.get('groups', '[]'))
            if not isinstance(manifest, list) or not 1 <= len(manifest) <= MAX_GROUPS:
                raise ValueError('Mỗi lần thêm từ 1 đến 30 sản phẩm.')
            keys = [g['key'] for g in manifest if isinstance(g, dict) and isinstance(g.get('key'), str)]
            if len(keys) != len(manifest) or len(set(keys)) != len(keys) or any(not re.fullmatch(r'g\d+', k) for k in keys):
                raise ValueError('Danh sách nhóm ảnh không hợp lệ.')
            if set(request.files.keys()) != set(keys):
                raise ValueError('Mỗi nhóm sản phẩm cần có ảnh. Hãy kiểm tra lại danh sách.')
        except (ValueError, TypeError, KeyError) as exc:
            return jsonify(error=str(exc) if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError) else 'Dữ liệu tải lên không hợp lệ.'), 400

        staging = Path(tempfile.mkdtemp(prefix='bk-products-'))
        conn = None
        saved_paths = []
        committed = False
        commit_attempted = False
        try:
            staged_groups = []
            total = 0
            for index, key in enumerate(keys, 1):
                uploads = request.files.getlist(key)
                if not 1 <= len(uploads) <= MAX_IMAGES:
                    raise ValueError(f'Sản phẩm {index}: chọn từ 1 đến 10 ảnh.')
                images = []
                for image_index, upload in enumerate(uploads, 1):
                    data = upload.stream.read(MAX_FILE_BYTES + 1)
                    total += len(data)
                    if not data or len(data) > MAX_FILE_BYTES or total > MAX_BATCH_BYTES:
                        raise ValueError(f'Sản phẩm {index}: mỗi ảnh tối đa 8 MB, cả lô tối đa 80 MB.')
                    path = staging / f'{index}-{image_index}'
                    path.write_bytes(data)
                    try:
                        with warnings.catch_warnings():
                            warnings.simplefilter('error', Image.DecompressionBombWarning)
                            with Image.open(path) as image:
                                extension = FORMATS.get(image.format)
                                if not extension or image.width * image.height > 30_000_000:
                                    raise ValueError('Chỉ nhận JPG, PNG, WebP tối đa 30 triệu điểm ảnh.')
                                image.verify()
                    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
                        raise ValueError(f'Sản phẩm {index}, ảnh {image_index}: tệp không phải ảnh hợp lệ.') from None
                    images.append((path, extension))
                staged_groups.append(images)

            conn = get_connection()
            conn.autocommit(False)
            cursor = conn.cursor(as_dict=True)
            cursor.execute('SET XACT_ABORT ON')
            cursor.execute("""DECLARE @result int;
                EXEC @result = sys.sp_getapplock @Resource='bk-product-numbering',
                     @LockMode='Exclusive', @LockOwner='Transaction', @LockTimeout=10000;
                SELECT @result AS lock_result;""")
            if cursor.fetchone()['lock_result'] < 0:
                raise ValueError('Đang có lượt thêm sản phẩm khác. Vui lòng thử lại sau vài giây.')
            cursor.execute('SELECT id, name, slug FROM Categories WITH (HOLDLOCK) WHERE id=%s AND parent_id IS NOT NULL', (category_id,))
            category = cursor.fetchone()
            if not category or category['slug'] not in CATEGORY_RULES:
                raise ValueError('Danh mục không hợp lệ. Hãy chọn lại danh mục.')
            prefix, title = CATEGORY_RULES[category['slug']]
            cursor.execute('SELECT code FROM Products WITH (UPDLOCK, HOLDLOCK) WHERE code LIKE %s', (prefix + '%',))
            number = next_number([row['code'] for row in cursor.fetchall()], prefix)
            uploads_dir = Path(app.root_path) / 'data' / 'uploads'
            if not os.environ.get('BLOB_READ_WRITE_TOKEN'):
                uploads_dir.mkdir(parents=True, exist_ok=True)
            created = []
            batch_id = uuid.uuid4().hex
            for index, images in enumerate(staged_groups):
                code = f'{prefix}{number + index:03d}'
                name = f'{title} {code}'
                cursor.execute('''INSERT INTO Products
                    (code,name,category_id,price_text,original_price,sale_price,description,is_sale)
                    OUTPUT INSERTED.id
                    VALUES (%s,%s,%s,%s,NULL,NULL,%s,0)''',
                    (code, name, category_id, f'Liên hệ Hotline / Zalo: {hotline_display}', default_description))
                product_id = int(cursor.fetchone()['id'])
                for image_index, (staged_path, extension) in enumerate(images, 1):
                    filename = f'{code}_{batch_id}_{image_index:03d}.{extension}'
                    destination = uploads_dir / filename
                    if os.environ.get('BLOB_READ_WRITE_TOKEN'):
                        with open(staged_path, 'rb') as source:
                            put_media(f'data/uploads/{filename}', source)
                    else:
                        saved_paths.append(destination)
                        shutil.copyfile(staged_path, destination)
                    cursor.execute('INSERT INTO ProductImages (product_id,image_path) VALUES (%s,%s)',
                                   (product_id, f'data/uploads/{filename}'))
                created.append(dict(id=product_id, code=code, name=name, images=len(images)))
            commit_attempted = True
            conn.commit()
            committed = True
            return jsonify(products=created, message=f'Đã thêm {len(created)} sản phẩm.', next_number=number + len(created))
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        except Exception:
            current_app.logger.exception('Bulk product upload failed')
            return jsonify(error='Chưa thể lưu lô sản phẩm. Hãy kiểm tra danh sách quản lý trước khi thử lại.'), 500
        finally:
            if conn is not None:
                if not committed:
                    try:
                        conn.rollback()
                    except Exception:
                        current_app.logger.exception('Bulk upload rollback failed')
                try:
                    conn.close()
                except Exception:
                    current_app.logger.exception('Bulk upload connection close failed')
            # Preserve images when the commit outcome is unknown after a lost connection.
            if not committed and not commit_attempted:
                for path in saved_paths:
                    path.unlink(missing_ok=True)
            shutil.rmtree(staging, ignore_errors=True)

    app.register_blueprint(bp)
