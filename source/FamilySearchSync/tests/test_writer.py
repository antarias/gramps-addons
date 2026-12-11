"""Tests of the Gramps writer and the status table (skipped without Gramps)."""
import unittest

from gramps_helpers import GrampsDbCase, HAVE_GRAMPS

if HAVE_GRAMPS:
  from gramps.gen.db import DbTxn
  from gramps.gen.lib import Date as GrampsDate, EventType, Person, Tag
  from fssync import model
  from fssync.compare import tags_for, compare
  from fssync.compare.tags import change_tags
  from fssync.gramps_adapter import read_person, get_fsid
  from fssync.gramps_adapter import writer
  from fssync.gramps_adapter.status import StatusStore, Status


class TestWriter(GrampsDbCase):

  def setUp(self):
    super().setUp()
    with DbTxn('setup', self.db) as txn:
      self.me = self.add_person(txn, 'Felisa', ['Gómez'], Person.FEMALE, 'AAAA-001',
                                [(EventType(EventType.BIRTH), 1815, None)])
      self.other = self.add_person(txn, 'Juan', ['Pavón'], Person.MALE)
    self.handle = self.me.get_handle()

  def person(self, handle=None):
    return self.db.get_person_from_handle(handle or self.handle)

  def test_link_and_unlink(self):
    handle = self.other.get_handle()
    change = self.person(handle).get_change_time()
    self.assertTrue(writer.link_person(self.db, handle, 'BBBB-002'))
    self.assertFalse(writer.link_person(self.db, handle, 'BBBB-002'))
    self.assertEqual(get_fsid(self.person(handle)), 'BBBB-002')
    self.assertEqual(self.person(handle).get_change_time(), change)
    self.assertEqual(StatusStore(self.db).get(handle).fsid, 'BBBB-002')
    # a merge in FamilySearch: the link is replaced, not duplicated
    writer.link_person(self.db, handle, 'BBBB-009')
    attributes = [a for a in self.person(handle).get_attribute_list()
                  if a.get_type() == '_FSFTID']
    self.assertEqual([a.get_value() for a in attributes], ['BBBB-009'])
    writer.set_tags(self.db, handle, {'FS_Familio': True})
    self.assertTrue(writer.unlink_person(self.db, handle))
    person = self.person(handle)
    self.assertIsNone(get_fsid(person))
    self.assertEqual(writer.current_tags(self.db, person), set())
    self.assertIsNone(StatusStore(self.db).get(handle).fsid)

  def test_tags(self):
    change = self.person().get_change_time()
    computed = tags_for(compare(read_person(self.db, self.person()),
                                read_person(self.db, self.person())), None, True)
    self.assertTrue(writer.set_tags(self.db, self.handle, computed))
    self.assertEqual(writer.current_tags(self.db, self.person()), {'FS_Identa', 'FS_Dok'})
    self.assertFalse(writer.set_tags(self.db, self.handle, computed))      # nothing to do
    writer.set_tags(self.db, self.handle, {'FS_Identa': False, 'FS_Gepatro': True,
                                           'FS_Dok': None})
    self.assertEqual(writer.current_tags(self.db, self.person()), {'FS_Gepatro', 'FS_Dok'})
    self.assertTrue(writer.has_contradiction_tag(self.db, self.person()))
    self.assertEqual(self.person().get_change_time(), change)

  def test_tag_order(self):
    # the user's tags first, then the FamilySearch ones, the most important last
    with DbTxn('mine', self.db) as txn:
      mine = Tag()
      mine.set_name('Mine')
      self.db.add_tag(mine, txn)
      person = self.person()
      person.add_tag(mine.get_handle())
      self.db.commit_person(person, txn)
    writer.set_tags(self.db, self.handle, {'FS_Esenco': True})
    writer.set_tags(self.db, self.handle, {'FS_FS': True, 'FS_Dup': True})
    names = [self.db.get_tag_from_handle(h).get_name() for h in self.person().get_tag_list()]
    self.assertEqual(names, ['Mine', 'FS_Duplicates', 'FS_ChangedInFS', 'FS_Essentials'])

  def test_old_tag_names_renamed(self):
    with DbTxn('old', self.db) as txn:
      tag = Tag()
      tag.set_name('FS_Esenco')
      self.db.add_tag(tag, txn)
      person = self.person()
      person.add_tag(tag.get_handle())
      self.db.commit_person(person, txn)
    handles = writer.ensure_tags(self.db)
    self.assertEqual(handles['FS_Esenco'], tag.get_handle())
    self.assertEqual(self.db.get_tag_from_handle(tag.get_handle()).get_name(), 'FS_Essentials')
    self.assertEqual(writer.current_tags(self.db, self.person()), {'FS_Esenco'})

  def test_status_round_trip(self):
    store = StatusStore(self.db)
    status = Status(self.handle, fsid='AAAA-001', compared=100, matched=90,
                    gramps_modified=80, fs_modified=70, essentials_ok=True)
    with DbTxn('status', self.db):
      store.put(status)
    self.assertEqual(StatusStore(self.db).get(self.handle), status)
    status.confirmed = True
    with DbTxn('status', self.db):
      store.put(status)
    self.assertTrue(StatusStore(self.db).get(self.handle).confirmed)

  def test_add_event_name_and_place(self):
    fact = model.Fact(model.DEATH, date=model.Date.from_formal('A+1875-06-28'),
                      place='Villa Uno', value='', id='fact-9')
    handle = writer.add_event(self.db, self.handle, fact)
    event = self.db.get_event_from_handle(handle)
    self.assertEqual(int(event.get_type()), EventType.DEATH)
    self.assertEqual(event.get_date_object().get_modifier(), GrampsDate.MOD_ABOUT)
    self.assertEqual(event.get_date_object().get_ymd(), (1875, 6, 28))
    self.assertEqual(get_fsid(event), 'fact-9')
    self.assertEqual(self.person().get_death_ref().ref, handle)
    # same place text again: the place is reused
    second = writer.add_event(self.db, self.handle, model.Fact(
        'data:,Municipal Census', date=model.Date.from_formal('+1880'), place='Villa Uno'))
    self.assertEqual(self.db.get_event_from_handle(second).get_place_handle(),
                     event.get_place_handle())
    self.assertEqual(str(self.db.get_event_from_handle(second).get_type()), 'Municipal Census')
    view = read_person(self.db, self.person())
    self.assertEqual(view.facts_of(model.DEATH)[0].date.formal, 'A+1875-06-28')
    # names are added as alternate names, once
    name = model.Name('Felisa María', ['Gómez', 'Pérez'], type='http://gedcomx.org/BirthName')
    self.assertTrue(writer.add_alternate_name(self.db, self.handle, name))
    self.assertFalse(writer.add_alternate_name(self.db, self.handle, name))
    person = self.person()
    self.assertEqual(person.get_primary_name().get_first_name(), 'Felisa')
    self.assertEqual(read_person(self.db, person).names[1].surname, 'Gómez Pérez')

  def test_place_hierarchy(self):
    with DbTxn('places', self.db) as txn:
      valladolid = writer.find_or_add_place(self.db, 'Valladolid, España', txn)
    self.assertEqual(writer.find_place(self.db, 'Valladolid'), valladolid)
    self.assertEqual(self.db.get_number_of_places(), 2)
    top = [p for p in self.db.iter_places() if not p.get_placeref_list()]
    self.assertEqual([p.get_name().get_value() for p in top], ['España'])
    self.assertEqual(top[0].get_type().xml_str(), 'Country')
    # FamilySearch writes more levels and English names: only the missing ones are created
    fact = model.Fact(model.BIRTH, place='Robladillo, Valladolid, Castilla y León, Spain')
    handle = writer.add_event(self.db, self.handle, fact)
    place = self.db.get_place_from_handle(self.db.get_event_from_handle(handle).get_place_handle())
    self.assertEqual(place.get_name().get_value(), 'Robladillo')
    self.assertEqual(place.get_placeref_list()[0].ref, valladolid)
    self.assertEqual(self.db.get_number_of_places(), 3)
    self.assertEqual(writer.existing_place(self.db, 'Robladillo, Valladolid, Spain'),
                     place.get_handle())
    self.assertIsNone(writer.existing_place(self.db, 'Puras, Valladolid, España'))
    self.assertEqual(self.db.get_number_of_places(), 3)
    # a FamilySearch place id: the new place keeps its URL, as PersonFS did,
    # and is found by it whatever the text
    fact = model.Fact(model.DEATH, place='Puras, Valladolid, España', place_id='8152867')
    handle = writer.add_event(self.db, self.handle, fact)
    puras = self.db.get_event_from_handle(handle).get_place_handle()
    self.assertEqual(self.db.get_place_from_handle(puras).get_url_list()[0].get_path(),
                     writer.FS_PLACE_URL % '8152867')
    self.assertEqual(writer.existing_place(self.db, 'Puras (Valladolid)', '8152867'), puras)
    self.assertEqual(self.db.get_number_of_places(), 4)

  def test_dates_never_lost(self):
    birth = self.person().get_birth_ref().ref
    with self.assertRaises(writer.WouldLoseData):
      writer.set_event_date(self.db, birth, model.Date.from_formal('+1816'))
    self.assertTrue(writer.set_event_date(self.db, birth, model.Date.from_formal('+1816'),
                                          replace=True))
    event = self.db.get_event_from_handle(birth)
    self.assertEqual(event.get_date_object().get_year(), 1816)
    note = self.db.get_note_from_handle(event.get_note_list()[0])
    self.assertIn('1815-03-02', note.get())
    self.assertTrue(writer.set_event_place(self.db, birth, 'Villa Uno'))
    with self.assertRaises(writer.WouldLoseData):
      writer.set_event_place(self.db, birth, 'Villa Dos')
    self.assertEqual(self.db.get_number_of_places(), 1)   # the refused write created nothing
    self.assertTrue(writer.set_event_place(self.db, birth, 'Villa Dos', replace=True))
    event = self.db.get_event_from_handle(birth)
    notes = [self.db.get_note_from_handle(h).get() for h in event.get_note_list()]
    self.assertTrue(any('Villa Uno' in n for n in notes))

  def test_dates(self):
    def gd(formal, original=''):
      return writer.to_gramps_date(model.Date.from_formal(formal, original))
    self.assertEqual(gd('/+1820').get_modifier(), GrampsDate.MOD_BEFORE)
    self.assertEqual(gd('+1820/').get_modifier(), GrampsDate.MOD_AFTER)
    span = gd('+1800-01-01/+1810-12-31')
    self.assertEqual(span.get_modifier(), GrampsDate.MOD_RANGE)
    self.assertEqual(span.get_stop_year(), 1810)
    self.assertEqual(gd('', 'hacia la guerra').get_text(), 'hacia la guerra')
    self.assertIsNone(gd(''))


@unittest.skipUnless(HAVE_GRAMPS, 'Gramps is not importable')
class TestChangeTags(unittest.TestCase):

  def test_like_personfs(self):
    status = Status('h')
    self.assertEqual(change_tags(status, True, 100, 50, now=1000),
                     {'FS_Gramps': False, 'FS_FS': False})
    self.assertEqual(status.matched, 1000)
    # later: changed in Gramps, now different from FamilySearch
    self.assertEqual(change_tags(status, False, 1500, 50, now=2000),
                     {'FS_Gramps': True, 'FS_FS': False})
    self.assertEqual(status.matched, 1000)
    self.assertEqual(change_tags(status, False, 1500, None, now=3000)['FS_FS'], None)
    self.assertEqual(status.fs_modified, 50)


if __name__ == '__main__':
  unittest.main()
