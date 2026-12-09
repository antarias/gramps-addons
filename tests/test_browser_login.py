"""Unit tests for PersonFS._token_from_pasted_text (no Gramps needed: the
function is copied out of PersonFS.py so the module's Gramps imports are not
executed)."""
import ast
import os
import unittest

SOURCE = os.path.join(os.path.dirname(__file__), '..', 'PersonFS.py')


def _load_function(name):
  with open(SOURCE, encoding='utf-8') as source_file:
    module = ast.parse(source_file.read())
  node = next(n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == name)
  namespace = {}
  exec(compile(ast.Module(body=[node], type_ignores=[]), SOURCE, 'exec'), namespace)
  return namespace[name]


token_from_pasted_text = _load_function('_token_from_pasted_text')

# what the redirect page shows: JSON.stringify(token).replace(/,/g, ",\n")
PAGE_BLOCK = ('{"sub":"cis.user.XXXX",\n"sessionId":"abc123-SESSION-token_456",\n'
              '"name":"Someone",\n"email":"someone@example.com"}')


class TestTokenFromPastedText(unittest.TestCase):

  def test_page_block(self):
    self.assertEqual(token_from_pasted_text(PAGE_BLOCK), ('abc123-SESSION-token_456', None))

  def test_partial_block(self):
    partial = '"sessionId":"abc123-SESSION-token_456",\n"name":"Someone"'
    self.assertEqual(token_from_pasted_text(partial), ('abc123-SESSION-token_456', None))

  def test_redirect_url_with_code(self):
    url = 'https://misbach.github.io/fs-auth/index_raw.html?code=CODE-789&state=x'
    self.assertEqual(token_from_pasted_text(url), (None, 'CODE-789'))

  def test_bare_token(self):
    self.assertEqual(token_from_pasted_text('  p0-AbCdEfGhIjKlMnOpQrStUv.1  '),
                     ('p0-AbCdEfGhIjKlMnOpQrStUv.1', None))

  def test_garbage(self):
    self.assertEqual(token_from_pasted_text(''), (None, None))
    self.assertEqual(token_from_pasted_text('hello world'), (None, None))
    self.assertEqual(token_from_pasted_text('{"name":"no session"}'), (None, None))


if __name__ == '__main__':
  unittest.main()
