"""PostgreSQL and object storage support for the isolated Vercel deployment."""
import os
import re
import ssl
import mimetypes
import queue
import time
from functools import lru_cache
from urllib.parse import urlparse, unquote, quote

import pg8000.dbapi
import requests
import sqlglot

_connections = queue.LifoQueue(maxsize=4)


@lru_cache(maxsize=256)
def translate_sql(sql):
    sql = re.sub(r'\s+WITH\s*\((?:UPDLOCK,\s*)?HOLDLOCK\)', '', sql, flags=re.I)
    sql = sql.replace('@@IDENTITY', 'LASTVAL()')
    index = 0
    def placeholder(_):
        nonlocal index
        name = f'__bk_parameter_{index}__'
        index += 1
        return name
    sql = re.sub(r'%s', placeholder, sql)
    result = sqlglot.transpile(sql, read='tsql', write='postgres')[0]
    result = re.sub(r'\bINSERTED\.', '', result, flags=re.I)
    result = re.sub(r'__bk_parameter_\d+__', '%s', result)
    # The existing catalog search is case insensitive on SQL Server.
    result = re.sub(r'\bLIKE\b', 'ILIKE', result)
    if re.match(r'\s*INSERT\s', result, re.I) and not re.search(r'\bRETURNING\b', result, re.I):
        result += ' RETURNING id'
    return result


class Cursor:
    def __init__(self, connection, as_dict=False):
        self.connection = connection
        self.raw = connection.raw.cursor()
        self.as_dict = as_dict
        self.virtual = None

    def execute(self, sql, params=None):
        self.virtual = None
        if sql.strip().upper() == 'SET XACT_ABORT ON':
            self.virtual = []
            return
        if 'sp_getapplock' in sql:
            self.raw.execute('SELECT pg_advisory_xact_lock(724180391)')
            self.raw.fetchall()
            self.virtual = [{'lock_result': 0} if self.as_dict else (0,)]
            return
        if re.fullmatch(r'\s*SELECT\s+@@IDENTITY\s*;?\s*', sql, re.I):
            # pymssql callers also index this result numerically on dict cursors.
            self.virtual = [(self.connection.last_id,)]
            return
        translated = translate_sql(sql)
        if params is None:
            self.raw.execute(translated)
        else:
            self.raw.execute(translated, tuple(params))
        if re.match(r'\s*INSERT\s', translated, re.I):
            row = self.raw.fetchone()
            self.connection.last_id = row[0]
            names = [d[0] for d in self.raw.description]
            self.virtual = [dict(zip(names, row)) if self.as_dict else tuple(row)]

    def fetchone(self):
        if self.virtual is not None:
            return self.virtual.pop(0) if self.virtual else None
        row = self.raw.fetchone()
        if row is None:
            return None
        return dict(zip([d[0] for d in self.raw.description], row)) if self.as_dict else tuple(row)

    def fetchall(self):
        if self.virtual is not None:
            rows, self.virtual = self.virtual, []
            return rows
        rows = self.raw.fetchall()
        if self.as_dict:
            names = [d[0] for d in self.raw.description]
            return [dict(zip(names, row)) for row in rows]
        return [tuple(row) for row in rows]


class Connection:
    def __init__(self, url):
        self.closed = False
        self.url = url
        self.raw = None
        while True:
            try:
                cached_url, expires, raw = _connections.get_nowait()
            except queue.Empty:
                break
            if cached_url == url and expires > time.monotonic():
                try:
                    raw.cursor().execute('SELECT 1')
                    self.raw = raw
                    break
                except Exception:
                    raw.close()
            else:
                raw.close()
        if self.raw is None:
            u = urlparse(url)
            self.raw = pg8000.dbapi.connect(user=unquote(u.username), password=unquote(u.password),
                host=u.hostname, port=u.port or 5432, database=u.path.lstrip('/'),
                ssl_context=ssl.create_default_context(), timeout=20)
        self.raw.autocommit = True
        self.last_id = None

    def cursor(self, as_dict=False): return Cursor(self, as_dict)
    def autocommit(self, value): self.raw.autocommit = value
    def commit(self): self.raw.commit()
    def rollback(self): self.raw.rollback()
    def close(self):
        if self.closed: return
        self.closed = True
        try:
            if not self.raw.autocommit:
                self.raw.rollback()
            self.raw.autocommit = True
            _connections.put_nowait((self.url, time.monotonic() + 90, self.raw))
        except Exception:
            self.raw.close()


def media_url(path):
    base = os.environ.get('MEDIA_BASE_URL', '').rstrip('/')
    return (base if base else '') + '/' + quote(str(path).lstrip('/'), safe='/')


class ChatPresence:
    """Share admin chat activity across independent serverless instances."""
    def __init__(self, database_url):
        self.database_url = database_url

    def __setitem__(self, session_id, timestamp):
        connection = Connection(self.database_url)
        try:
            cursor = connection.raw.cursor()
            cursor.execute('INSERT INTO chat_admin_presence(session_id,last_active) VALUES (%s,%s) '
                'ON CONFLICT(session_id) DO UPDATE SET last_active=EXCLUDED.last_active',
                (session_id, timestamp))
        finally:
            connection.close()

    def get(self, session_id, default=0):
        connection = Connection(self.database_url)
        try:
            cursor = connection.raw.cursor()
            cursor.execute('SELECT last_active FROM chat_admin_presence WHERE session_id=%s', (session_id,))
            row = cursor.fetchone()
            return float(row[0]) if row else default
        finally:
            connection.close()


def put_media(path, body, content_type=None):
    token = os.environ['BLOB_READ_WRITE_TOKEN']
    content_type = content_type or mimetypes.guess_type(path)[0] or 'application/octet-stream'
    response = requests.put('https://vercel.com/api/blob/', params={'pathname': path}, data=body,
        headers={'Authorization': 'Bearer ' + token, 'x-api-version': '13',
            'x-vercel-blob-store-id': token.split('_')[3], 'x-vercel-blob-access': 'public',
            'x-add-random-suffix': '0', 'x-content-type': content_type,
            'Content-Type': content_type}, timeout=120)
    if not response.ok:
        raise RuntimeError('Object storage upload failed (HTTP %s)' % response.status_code)
    return response.json()['url']
