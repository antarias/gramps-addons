"""
Capture FamilySearch responses for the persons linked in a Gramps database,
so that FamilySearch Sync can be developed and tested offline.

Run it yourself in a terminal (it never prints the session token):

    python -I fs_capture.py <sqlite.db> <output folder>

1. It opens the FamilySearch sign-in page in your browser.
2. Sign in (two-step verification included). On the page titled
   "FamilySearch Authenticator", copy the whole block under
   "User Info (JWT)".
3. Come back and press Enter: the script reads the token from the
   clipboard, then empties the clipboard.

Each response is saved as <output>/persons/<FSID>/<name>.json with the URL,
status, useful headers and body. Running it again skips what is already
saved, so it can be resumed after an expired session or a cancel (Ctrl+C).
The output contains personal data: keep it out of git.
"""
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
import webbrowser

APP_KEY = 'a02j000000KTRjpAAH'
REDIRECT = 'https://misbach.github.io/fs-auth/index_raw.html'
AUTH_URL = ('https://ident.familysearch.org/cis-web/oauth2/v3/authorization'
            '?response_type=code'
            '&scope=openid%20profile%20email%20qualifies_for_affiliate_account%20country'
            '&client_id=' + APP_KEY + '&redirect_uri=' + REDIRECT)
API = 'https://api.familysearch.org'
FS_JSON = 'application/x-fs-v1+json'
ATOM = 'application/x-gedcomx-atom+json'

# name -> (url template, Accept)
ENDPOINTS = {
    'person': (API + '/platform/tree/persons/{id}', FS_JSON),
    'parents': (API + '/platform/tree/persons/{id}/parents', FS_JSON),
    'spouses': (API + '/platform/tree/persons/{id}/spouses', FS_JSON),
    'children': (API + '/platform/tree/persons/{id}/children', FS_JSON),
    'sources': (API + '/platform/tree/persons/{id}/sources', FS_JSON),
    'notes': (API + '/platform/tree/persons/{id}/notes', FS_JSON),
    'matches': (API + '/platform/tree/persons/{id}/matches', ATOM),
    'record-matches': ('https://www.familysearch.org/service/tree/tree-data/'
                       'record-matches/{id}', 'application/json'),
}
KEEP_HEADERS = ('Last-Modified', 'Etag', 'X-Entity-Forwarded-Id', 'Location',
                'Content-Type', 'Link')
PAUSE = 0.25          # seconds between requests


class SessionExpired(Exception):
  pass


def read_clipboard():
  import tkinter
  root = tkinter.Tk()
  root.withdraw()
  try:
    text = root.clipboard_get()
  except tkinter.TclError:
    text = ''
  root.clipboard_clear()          # do not leave the token in the clipboard
  root.update()
  root.destroy()
  return text


def token_from_text(text):
  text = (text or '').strip()
  try:
    data = json.loads(text)
    if isinstance(data, dict) and data.get('sessionId'):
      return data['sessionId']
  except ValueError:
    pass
  match = re.search(r'"sessionId"\s*:\s*"([^"]+)"', text)
  if match:
    return match.group(1)
  if re.fullmatch(r'[A-Za-z0-9._\-]{20,}', text):
    return text
  return None


def get(url, accept, token):
  request = urllib.request.Request(url, headers={
      'Accept': accept,
      'Authorization': 'Bearer ' + token,
      'User-Agent': 'FamilySearchSync-dev-capture',
  })
  while True:
    try:
      with urllib.request.urlopen(request, timeout=60) as r:
        return r.status, r.geturl(), dict(r.headers), r.read()
    except urllib.error.HTTPError as error:
      if error.code == 401:
        raise SessionExpired()
      if error.code == 429:
        wait = int(error.headers.get('Retry-After') or 10)
        print('  FamilySearch asks to slow down: waiting %d s' % wait)
        time.sleep(wait)
        continue
      return error.code, url, dict(error.headers), error.read()


def linked_persons(db_path):
  c = sqlite3.connect('file:' + db_path + '?mode=ro', uri=True)
  res = []
  for data, in c.execute('select json_data from person'):
    p = json.loads(data)
    fsid = next((a['value'] for a in p.get('attribute_list', [])
                 if a['type'].get('string') == '_FSFTID'), None)
    if fsid:
      res.append((p['gramps_id'], fsid))
  return sorted(res)


def main():
  if len(sys.argv) != 3:
    print(__doc__)
    sys.exit(1)
  db_path, out = sys.argv[1], sys.argv[2]
  persons = linked_persons(db_path)
  os.makedirs(os.path.join(out, 'persons'), exist_ok=True)
  with open(os.path.join(out, 'linked.json'), 'w', encoding='utf-8') as f:
    json.dump([{'gramps_id': g, 'fsid': i} for g, i in persons], f, indent=1)
  print('%d linked persons in %s' % (len(persons), db_path))

  print('Opening the FamilySearch sign-in page in your browser...')
  webbrowser.open(AUTH_URL)
  input('After signing in, copy the whole "User Info (JWT)" block and press Enter: ')
  token = token_from_text(read_clipboard())
  if not token:
    print('No sign-in found in the clipboard. Run the script again.')
    sys.exit(2)
  status, _url, _headers, _body = get(API + '/platform/users/current', FS_JSON, token)
  if status != 200:
    print('FamilySearch did not accept the sign-in (HTTP %s).' % status)
    sys.exit(2)
  print('Signed in. Downloading...')

  done = skipped = 0
  try:
    for n, (gramps_id, fsid) in enumerate(persons, 1):
      folder = os.path.join(out, 'persons', fsid)
      os.makedirs(folder, exist_ok=True)
      for name, (template, accept) in ENDPOINTS.items():
        path = os.path.join(folder, name + '.json')
        if os.path.exists(path):
          skipped += 1
          continue
        url = template.format(id=fsid)
        status, final_url, headers, body = get(url, accept, token)
        try:
          parsed = json.loads(body) if body else None
        except ValueError:
          parsed = body.decode('utf-8', 'replace')
        record = {
            'gramps_id': gramps_id, 'fsid': fsid, 'url': url,
            'final_url': final_url, 'status': status,
            'headers': {k: v for k, v in headers.items() if k in KEEP_HEADERS},
            'captured': time.strftime('%Y-%m-%dT%H:%M:%S'),
            'body': parsed,
        }
        with open(path + '.part', 'w', encoding='utf-8') as f:
          json.dump(record, f, ensure_ascii=False, indent=1)
        os.replace(path + '.part', path)
        done += 1
        time.sleep(PAUSE)
      print('  %3d/%d %s %s' % (n, len(persons), gramps_id, fsid))
  except SessionExpired:
    print('The FamilySearch session expired. Run the script again to resume.')
    sys.exit(3)
  except KeyboardInterrupt:
    print('\nCancelled. Run the script again to resume.')
    sys.exit(130)
  print('Done: %d responses saved, %d already there.' % (done, skipped))


if __name__ == '__main__':
  main()
