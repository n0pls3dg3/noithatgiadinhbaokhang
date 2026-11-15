"""Crawl settings for the public custom domain and the separate preview URL."""
import os
import time
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

from flask import request, Response

PRIMARY_SITE = 'https://www.noithatgiadinhbaokhang.com'
PRIMARY_HOST = 'www.noithatgiadinhbaokhang.com'
PRIVATE_PATHS = ('/admin', '/api/', '/cart', '/checkout', '/login', '/logout', '/register')


def register_seo(app, get_connection):
    sitemap_cache = [0, b'']

    def preview_host():
        return os.environ.get('PREVIEW_MODE') == '1' or request.host.split(':', 1)[0].lower() != PRIMARY_HOST

    @app.context_processor
    def canonical_context():
        args = {}
        if request.path == '/category':
            for key in ('slug', 'sale', 'page'):
                value = request.args.get(key, '').strip()
                if value and not (key == 'page' and value == '1') and not (key == 'sale' and value == '0'):
                    args[key] = value
        url = PRIMARY_SITE + request.path
        if args:
            url += '?' + urlencode(args)
        return {'canonical_url': url}

    @app.after_request
    def crawl_headers(response):
        if preview_host() or request.path.startswith(PRIVATE_PATHS) or request.args.get('search'):
            response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        else:
            response.headers.pop('X-Robots-Tag', None)
        return response

    @app.get('/robots.txt')
    def robots_txt():
        if preview_host():
            content = 'User-agent: *\nDisallow: /\n'
        else:
            content = 'User-agent: *\nAllow: /\n'
            content += '\n'.join('Disallow: ' + path for path in PRIVATE_PATHS)
            content += '\nSitemap: ' + PRIMARY_SITE + '/sitemap.xml\n'
        return Response(content, content_type='text/plain; charset=utf-8')

    @app.get('/sitemap.xml')
    def sitemap_xml():
        if sitemap_cache[0] < time.monotonic():
            connection = get_connection()
            try:
                cursor = connection.cursor()
                cursor.execute('SELECT id FROM Products ORDER BY id')
                product_ids = [row[0] for row in cursor.fetchall()]
                cursor.execute('SELECT slug FROM Categories ORDER BY id')
                slugs = [row[0] for row in cursor.fetchall()]
            finally:
                connection.close()
            paths = ['/', '/category', '/category?sale=1', '/cong-trinh-thuc-te']
            paths += ['/category?' + urlencode({'slug': slug}) for slug in slugs]
            paths += ['/product/' + str(product_id) for product_id in product_ids]
            namespace = 'http://www.sitemaps.org/schemas/sitemap/0.9'
            ET.register_namespace('', namespace)
            tree = ET.Element('{' + namespace + '}urlset')
            for path in paths:
                node = ET.SubElement(tree, '{' + namespace + '}url')
                ET.SubElement(node, '{' + namespace + '}loc').text = PRIMARY_SITE + path
            sitemap_cache[:] = [time.monotonic() + 300, ET.tostring(tree, encoding='utf-8', xml_declaration=True)]
        return Response(sitemap_cache[1], content_type='application/xml; charset=utf-8', headers={'Cache-Control': 'public, max-age=300'})
