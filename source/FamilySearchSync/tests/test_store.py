"""Tests of the persistent FamilySearch cache (no Gramps, no network)."""
import os
import shutil
import tempfile
import unittest

from fssync.fsclient import (CachedSource, NotCached, PersonNotFound, ResponseStore, Response,
                             Source, StoredSource, source_for)


class FakeSource(Source):
  """ answers every request with a numbered response and counts them """

  def __init__(self):
    self.calls = []

  def get(self, name, fsid):
    self.calls.append((name, fsid))
    if fsid == 'GONE-000':
      raise PersonNotFound(fsid)
    headers = {'X-Entity-Forwarded-Id': 'NEW-001'} if fsid == 'OLD-001' else {}
    return Response(status=200, url='/%s/%s' % (name, fsid), final_url='',
                    headers=headers, body={'call': len(self.calls), 'name': 'Ñandú'})


class TestStore(unittest.TestCase):

  def setUp(self):
    self.folder = tempfile.mkdtemp()
    self.path = os.path.join(self.folder, 'sub', 'tree.sqlite')
    self.store = ResponseStore(self.path)

  def tearDown(self):
    self.store.close()
    shutil.rmtree(self.folder)

  def test_round_trip(self):
    response = Response(status=204, url='u', final_url='f',
                        headers={'X-Entity-Forwarded-Id': 'NEW-001'}, body=None)
    self.store.put('person', 'OLD-001', response, fetched=100)
    stored, fetched = self.store.get('person', 'OLD-001')
    self.assertEqual(fetched, 100)
    self.assertEqual(stored.status, 204)
    self.assertIsNone(stored.body)
    self.assertEqual(stored.forwarded_id, 'NEW-001')
    self.assertIsNone(self.store.get('parents', 'OLD-001'))
    self.assertEqual(self.store.count(), 1)

  def test_survives_reopening_and_forget(self):
    self.store.put('person', 'AAAA-001', Response(200, 'u', body={'x': [1, 'ü']}), 5)
    self.store.put('person', 'BBBB-002', Response(200, 'u', body={}), 5)
    self.store.close()
    self.store = ResponseStore(self.path)
    self.assertEqual(self.store.get('person', 'AAAA-001')[0].body, {'x': [1, 'ü']})
    self.store.forget('AAAA-001')
    self.assertIsNone(self.store.get('person', 'AAAA-001'))
    self.assertEqual(self.store.count(), 1)
    self.store.forget()
    self.assertEqual(self.store.count(), 0)


class TestCachedSource(unittest.TestCase):

  def setUp(self):
    self.folder = tempfile.mkdtemp()
    self.store = ResponseStore(os.path.join(self.folder, 'tree.sqlite'))
    self.inner = FakeSource()
    self.clock = [1000]

  def tearDown(self):
    self.store.close()
    shutil.rmtree(self.folder)

  def source(self, fresh_after):
    return CachedSource(self.inner, self.store, fresh_after, now=lambda: self.clock[0])

  def test_downloads_once_while_fresh(self):
    source = self.source(fresh_after=500)
    first = source.get('person', 'AAAA-001')
    second = source.get('person', 'AAAA-001')
    self.assertEqual(first.body, second.body)
    self.assertEqual(len(self.inner.calls), 1)
    self.assertEqual((source.hits, source.downloads), (1, 1))

  def test_old_data_is_downloaded_again(self):
    self.source(fresh_after=0).get('person', 'AAAA-001')      # stored at 1000
    self.clock[0] = 2000
    source = self.source(fresh_after=1500)                    # "days" ago < 1000
    self.assertEqual(source.get('person', 'AAAA-001').body['call'], 2)
    self.assertEqual(self.store.get('person', 'AAAA-001')[1], 2000)
    # later in the same run the new copy is reused
    source.get('person', 'AAAA-001')
    self.assertEqual(len(self.inner.calls), 2)

  def test_refresh_reuses_only_this_run(self):
    self.source(fresh_after=0).get('parents', 'AAAA-001')     # an earlier run
    self.clock[0] = 3000
    source = self.source(fresh_after=3000)                    # 0 days = refresh
    source.get('parents', 'AAAA-001')
    source.get('parents', 'AAAA-001')
    self.assertEqual(len(self.inner.calls), 2)

  def test_errors_are_not_stored(self):
    source = self.source(fresh_after=0)
    with self.assertRaises(PersonNotFound):
      source.get('person', 'GONE-000')
    with self.assertRaises(PersonNotFound):
      source.get('person', 'GONE-000')
    self.assertIsNone(self.store.get('person', 'GONE-000'))

  def test_merge_is_kept(self):
    source = self.source(fresh_after=0)
    source.get('person', 'OLD-001')
    self.assertEqual(self.source(fresh_after=0).get('person', 'OLD-001').forwarded_id, 'NEW-001')
    self.assertEqual(len(self.inner.calls), 1)



  def test_person_with_duplicates_is_asked_again(self):
    duplicates = Response(200, 'u', body={'entries': [{'id': 'DUPL-001'}]})
    self.store.put('matches', 'AAAA-001', duplicates, 900)
    self.store.put('person', 'AAAA-001', Response(200, 'u', body={}), 900)
    self.store.put('parents', 'AAAA-001', Response(200, 'u', body={}), 900)
    self.store.put('person', 'BBBB-002', Response(200, 'u', body={}), 900)
    source = self.source(fresh_after=0)
    source.get('person', 'AAAA-001')      # possible duplicates: asked again
    source.get('person', 'AAAA-001')      # only once per run
    source.get('parents', 'AAAA-001')     # the person did not change: from the store
    source.get('person', 'BBBB-002')      # no duplicates: from the store
    self.assertEqual(self.inner.calls, [('person', 'AAAA-001')])

  def test_merged_person_data_is_asked_again(self):
    duplicates = Response(200, 'u', body={'entries': [{'id': 'OLD-001'}]})
    self.store.put('matches', 'OLD-001', duplicates, 900)
    self.store.put('person', 'OLD-001', Response(200, 'u', body={}), 900)
    self.store.put('parents', 'OLD-001', Response(200, 'u', body={}), 900)
    source = self.source(fresh_after=0)
    source.get('person', 'OLD-001')       # now answers that it was merged into NEW-001
    source.get('parents', 'OLD-001')      # the person changed: asked again
    self.assertEqual(self.inner.calls, [('person', 'OLD-001'), ('parents', 'OLD-001')])


class TestSourceFor(unittest.TestCase):

  def setUp(self):
    self.folder = tempfile.mkdtemp()
    self.store = ResponseStore(os.path.join(self.folder, 'tree.sqlite'))
    self.inner = FakeSource()

  def tearDown(self):
    self.store.close()
    shutil.rmtree(self.folder)

  def test_offline_reads_any_age_and_never_downloads(self):
    self.store.put('person', 'AAAA-001', Response(200, 'u', body={'old': True}), fetched=1)
    source = source_for(self.store, None)
    self.assertIsInstance(source, StoredSource)
    self.assertEqual(source.get('person', 'AAAA-001').body, {'old': True})
    with self.assertRaises(NotCached):
      source.get('person', 'BBBB-002')

  def test_days_and_refresh(self):
    now = 100 * 24 * 3600
    self.store.put('person', 'AAAA-001', Response(200, 'u', body={'old': True}),
                   fetched=now - 3 * 24 * 3600)
    self.assertEqual(source_for(self.store, self.inner, days=7, now=now)
                     .get('person', 'AAAA-001').body, {'old': True})
    self.assertEqual(self.inner.calls, [])
    fresh = source_for(self.store, self.inner, days=7, refresh=True, now=now)
    self.assertEqual(fresh.get('person', 'AAAA-001').body['call'], 1)
    self.assertEqual(source_for(self.store, self.inner, days=2, now=now)
                     .get('person', 'AAAA-001').body['call'], 1)   # stored by the refresh


if __name__ == '__main__':
  unittest.main()
