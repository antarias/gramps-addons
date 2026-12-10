#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
""" errors raised by the FamilySearch client """


class FsError(Exception):
  """ FamilySearch could not answer (network, server error, unexpected status) """
  quiet = True            # expected: shown to the user, no traceback in the log

  def __init__(self, message, status=None, url=None):
    super().__init__(message)
    self.status = status
    self.url = url


class SessionExpired(FsError):
  """ 401: the sign-in is no longer valid; the user must sign in again """


class PersonNotFound(FsError):
  """ 404: there is no FamilySearch person with this id """


class PersonDeleted(FsError):
  """ 410: the FamilySearch person was deleted """


class NotCaptured(FsError):
  """ a CaptureSource has no saved response for this request """


class NotCached(FsError):
  """ a StoredSource (offline cache) has no response for this request """
