#
# FamilySearch Sync - Copyright © 2026 Antonio Arias
# Table created by PersonFS fs_db.py, Copyright © 2022 Jean Michault
# License «GPL-3.0-or-later»
#
"""
The comparison status of each linked person, in the table personfs_stato
that PersonFS created in the family tree. The table and its columns are kept
as they are, so trees compared with PersonFS keep their history:

  p_handle        Gramps person handle (primary key)
  fsid            FamilySearch id
  estas_radiko    '1' if the person is a root (unused)
  stat_dato       time of the last comparison
  konf_dato       time of the last comparison in which it matched FamilySearch
  gramps_datomod  Gramps "last changed" time at the last comparison
  fs_datomod      FamilySearch Last-Modified time at the last comparison
  konf_esenco     '1' if the essential data matched
  konf            '1' if confirmed by hand (FS_Confirmed)

Times are Unix seconds. Writes go through db.dbapi, so they must happen
inside a Gramps transaction (DbTxn) to be committed.
"""
from dataclasses import dataclass
from typing import Optional

TABLE = 'personfs_stato'
COLUMNS = ('p_handle', 'fsid', 'estas_radiko', 'stat_dato', 'konf_dato',
           'gramps_datomod', 'fs_datomod', 'konf_esenco', 'konf')


@dataclass
class Status:
  handle: str
  fsid: Optional[str] = None
  is_root: bool = False
  compared: Optional[int] = None          # stat_dato
  matched: Optional[int] = None           # konf_dato
  gramps_modified: Optional[int] = None   # gramps_datomod
  fs_modified: Optional[int] = None       # fs_datomod
  essentials_ok: bool = False             # konf_esenco
  confirmed: bool = False                 # konf


def _flag(value):
  return str(value).strip() in ('1', 'True', 'true')


class StatusStore:
  """ read and write personfs_stato; the table is created when missing """

  def __init__(self, db):
    self.db = db
    self.dbapi = getattr(db, 'dbapi', None)
    if self.dbapi is None:
      raise RuntimeError('this family tree backend has no SQL access')
    self._checked = False

  def ensure_table(self):
    if self._checked:
      return
    if not self.dbapi.table_exists(TABLE):
      self.dbapi.execute('CREATE TABLE %s (p_handle VARCHAR(50) PRIMARY KEY NOT NULL, '
                         'fsid CHAR(8), estas_radiko CHAR(1), stat_dato integer, '
                         'konf_dato integer, gramps_datomod integer, fs_datomod integer, '
                         'konf_esenco CHAR(1), konf CHAR(1))' % TABLE)
    self._checked = True

  def get(self, handle):
    """ Status of the person (an empty one if there is no row) """
    self.ensure_table()
    self.dbapi.execute('SELECT %s FROM %s WHERE p_handle = ?' % (', '.join(COLUMNS), TABLE),
                       [handle])
    row = self.dbapi.fetchone()
    if not row:
      return Status(handle)
    return Status(handle=row[0], fsid=row[1], is_root=_flag(row[2]), compared=row[3],
                  matched=row[4], gramps_modified=row[5], fs_modified=row[6],
                  essentials_ok=_flag(row[7]), confirmed=_flag(row[8]))

  def put(self, status):
    self.ensure_table()
    values = [status.fsid, '1' if status.is_root else '0', status.compared, status.matched,
              status.gramps_modified, status.fs_modified,
              '1' if status.essentials_ok else '0', '1' if status.confirmed else '0']
    self.dbapi.execute('SELECT 1 FROM %s WHERE p_handle = ?' % TABLE, [status.handle])
    if self.dbapi.fetchone():
      self.dbapi.execute('UPDATE %s SET fsid = ?, estas_radiko = ?, stat_dato = ?, '
                         'konf_dato = ?, gramps_datomod = ?, fs_datomod = ?, '
                         'konf_esenco = ?, konf = ? WHERE p_handle = ?' % TABLE,
                         values + [status.handle])
    else:
      self.dbapi.execute('INSERT INTO %s (%s) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)'
                         % (TABLE, ', '.join(COLUMNS)), [status.handle] + values)

  def delete(self, handle):
    self.ensure_table()
    self.dbapi.execute('DELETE FROM %s WHERE p_handle = ?' % TABLE, [handle])
