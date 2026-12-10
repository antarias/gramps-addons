#
# FamilySearch Sync - a Gramps addon for the FamilySearch Family Tree
#
# Copyright © 2026 Antonio Arias
# License «GPL-3.0-or-later»
#
"""
FamilySearch sources in Gramps, the way PersonFS kept them so its citations
are reused:

- one Repository "FamilySearch" (a website);
- one Source per FamilySearch collection (Gramps id FS_coll_<number>, title
  the collection name), or per title when there is no collection;
- one Citation per FamilySearch source description, with the attribute
  _FSFTID = its id, the record URL, the date, the title as page and a
  citation note; it is attached to the person and to the events the source
  supports (Birth, Death…).

An existing citation is attached, never changed.
"""
from gramps.gen.lib import (Citation, Note, NoteType, RepoRef, Repository, RepositoryType,
                            Source, SourceMediaType, SrcAttribute, StyledText,
                            StyledTextTag, StyledTextTagType, Url, UrlType)

from .reader import FSID_ATTRIBUTE
from .writer import to_gramps_date, transaction

REPOSITORY = 'FamilySearch'
REPOSITORY_URL = 'https://www.familysearch.org/'
COLLECTION_ID = 'FS_coll_%s'
COLLECTION_URL = 'https://www.familysearch.org/search/collection/%s'
URL_ATTRIBUTE = 'Internet Address'


def _fsid(obj):
  for attribute in obj.get_attribute_list():
    if attribute.get_type() == FSID_ATTRIBUTE:
      return attribute.get_value()
  return None


def citation_index(db):
  """ FamilySearch source id -> citation handle, for the citations linked by _FSFTID """
  index = {}
  for citation in db.iter_citations():
    fsid = _fsid(citation)
    if fsid:
      index.setdefault(fsid, citation.get_handle())
  return index


def person_source_ids(db, person, index=None):
  """ FamilySearch source ids of the citations on the person and its events """
  handles = set(person.get_citation_list())
  for ref in person.get_event_ref_list():
    event = db.get_event_from_handle(ref.ref)
    if event is not None:
      handles.update(event.get_citation_list())
  result = set()
  for handle in handles:
    citation = db.get_citation_from_handle(handle)
    fsid = _fsid(citation) if citation is not None else None
    if fsid:
      result.add(fsid)
  return result


def _repository(db, txn):
  for repository in db.iter_repositories():
    if repository.get_name() == REPOSITORY:
      return repository.get_handle()
  repository = Repository()
  repository.set_name(REPOSITORY)
  repository.set_type(RepositoryType(RepositoryType.WEBSITE))
  url = Url()
  url.set_path(REPOSITORY_URL)
  url.set_type(UrlType(UrlType.WEB_HOME))
  repository.add_url(url)
  db.add_repository(repository, txn)
  return repository.get_handle()


def _source(db, fs_source, txn):
  """ the Gramps source of the collection (or title) of fs_source, created if needed """
  title = fs_source.collection_title or fs_source.title or REPOSITORY
  if fs_source.collection:
    source = db.get_source_from_gramps_id(COLLECTION_ID % fs_source.collection)
    if source is not None:
      return source.get_handle()
  for source in db.iter_sources():
    if source.get_title() == title:
      return source.get_handle()
  source = Source()
  source.set_title(title)
  if fs_source.collection:
    gramps_id = COLLECTION_ID % fs_source.collection
    if not db.has_source_gramps_id(gramps_id):
      source.set_gramps_id(gramps_id)
    attribute = SrcAttribute()
    attribute.set_type(URL_ATTRIBUTE)
    attribute.set_value(COLLECTION_URL % fs_source.collection)
    source.add_attribute(attribute)
  ref = RepoRef()
  ref.set_reference_handle(_repository(db, txn))
  ref.set_media_type(SourceMediaType(SourceMediaType.ELECTRONIC))
  source.add_repo_reference(ref)
  db.add_source(source, txn)
  return source.get_handle()


def _attribute(citation, kind, value):
  attribute = SrcAttribute()
  attribute.set_type(kind)
  attribute.set_value(value)
  citation.add_attribute(attribute)


def _new_citation(db, fs_source, txn):
  citation = Citation()
  citation.set_reference_handle(_source(db, fs_source, txn))
  if fs_source.title:
    citation.set_page(fs_source.title)
  date = to_gramps_date(fs_source.date)
  if date is not None:
    citation.set_date_object(date)
  _attribute(citation, FSID_ATTRIBUTE, fs_source.id)
  if fs_source.url:
    _attribute(citation, URL_ATTRIBUTE, fs_source.url)
  heading = fs_source.title or fs_source.collection_title or fs_source.id
  body = '\n\n'.join(t for t in (fs_source.citation, fs_source.place, fs_source.notes) if t)
  text = StyledText(heading + ('\n\n' + body if body else ''),
                    [StyledTextTag(StyledTextTagType.BOLD, True, [(0, len(heading))])])
  note = Note()
  note.set_styledtext(text)
  note.set_type(NoteType(NoteType.CITATION))
  db.add_note(note, txn)
  citation.add_note(note.get_handle())
  db.add_citation(citation, txn)
  return citation.get_handle()


def add_source(db, person_handle, fs_source, event_handles=(), index=None, txn=None):
  """
  attach the citation of fs_source (found by _FSFTID or created) to the
  person and to the events given -> True if anything changed
  """
  index = citation_index(db) if index is None else index
  changed = False
  with transaction(db, 'FamilySearch: source', txn) as t:
    handle = index.get(fs_source.id)
    if handle is None:
      handle = _new_citation(db, fs_source, t)
      index[fs_source.id] = handle
      changed = True
    person = db.get_person_from_handle(person_handle)
    if handle not in person.get_citation_list():
      person.add_citation(handle)
      db.commit_person(person, t)
      changed = True
    for event_handle in dict.fromkeys(event_handles):
      event = db.get_event_from_handle(event_handle)
      if event is not None and handle not in event.get_citation_list():
        event.add_citation(handle)
        db.commit_event(event, t)
        changed = True
  return changed


__all__ = ['citation_index', 'person_source_ids', 'add_source']
