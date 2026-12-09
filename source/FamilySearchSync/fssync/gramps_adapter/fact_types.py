#
# FamilySearch Sync - Copyright © 2026 Antonio Arias
# Fact table from PersonFS fs_constants.py, Copyright © 2022 Jean Michault
# License «GPL-3.0-or-later»
#
"""
GEDCOM X fact types <-> Gramps EventType.
See https://www.familysearch.org/developers/docs/guides/facts
"""
from gramps.gen.lib import EventType

from .. import model

GEDCOMX_TO_GRAMPS = {
  "http://gedcomx.org/Adoption": EventType.ADOPT,
  "http://gedcomx.org/AdultChristening": EventType.ADULT_CHRISTEN,
  "http://gedcomx.org/Annulment": EventType.ANNULMENT,
  "http://gedcomx.org/Baptism": EventType.BAPTISM,
  "http://gedcomx.org/BarMitzvah": EventType.BAR_MITZVAH,
  "http://gedcomx.org/BatMitzvah": EventType.BAS_MITZVAH,
  "http://gedcomx.org/Birth": EventType.BIRTH,
  "http://gedcomx.org/Blessing": EventType.BLESS,
  "http://gedcomx.org/Burial": EventType.BURIAL,
  "http://gedcomx.org/Census": EventType.CENSUS,
  "http://gedcomx.org/Christening": EventType.CHRISTEN,
  "http://gedcomx.org/CommonLawMarriage": EventType.MARR_ALT,
  "http://gedcomx.org/Confirmation": EventType.CONFIRMATION,
  "http://gedcomx.org/Cremation": EventType.CREMATION,
  "http://gedcomx.org/Death": EventType.DEATH,
  "http://gedcomx.org/Divorce": EventType.DIVORCE,
  "http://gedcomx.org/DivorceFiling": EventType.DIV_FILING,
  "http://gedcomx.org/Education": EventType.EDUCATION,
  "http://gedcomx.org/Emigration": EventType.EMIGRATION,
  "http://gedcomx.org/Engagement": EventType.ENGAGEMENT,
  "http://gedcomx.org/FirstCommunion": EventType.FIRST_COMMUN,
  "http://gedcomx.org/Graduation": EventType.GRADUATION,
  "http://gedcomx.org/Immigration": EventType.IMMIGRATION,
  "http://gedcomx.org/MilitaryService": EventType.MILITARY_SERV,
  "http://gedcomx.org/Marriage": EventType.MARRIAGE,
  "http://gedcomx.org/MarriageBanns": EventType.MARR_BANNS,
  "http://gedcomx.org/MarriageContract": EventType.MARR_CONTR,
  "http://gedcomx.org/MarriageLicense": EventType.MARR_LIC,
  "http://gedcomx.org/Medical": EventType.MED_INFO,
  "http://gedcomx.org/Naturalization": EventType.NATURALIZATION,
  "http://gedcomx.org/NumberOfMarriages": EventType.NUM_MARRIAGES,
  "http://gedcomx.org/Occupation": EventType.OCCUPATION,
  "http://gedcomx.org/Ordination": EventType.ORDINATION,
  "http://gedcomx.org/Probate": EventType.PROBATE,
  "http://gedcomx.org/Property": EventType.PROPERTY,
  "http://gedcomx.org/Religion": EventType.RELIGION,
  "http://gedcomx.org/Residence": EventType.RESIDENCE,
  "http://gedcomx.org/Retirement": EventType.RETIREMENT,
  "http://gedcomx.org/Stillbirth": EventType.STILLBIRTH,
  "http://gedcomx.org/Will": EventType.WILL,
  "http://familysearch.org/v1/TitleOfNobility": EventType.NOB_TITLE,
}
GRAMPS_TO_GEDCOMX = {value: key for key, value in GEDCOMX_TO_GRAMPS.items()}


def to_gedcomx(event_type):
  """ Gramps EventType -> GEDCOM X type (custom types as 'data:,<name>') """
  value = int(event_type)
  if value in GRAMPS_TO_GEDCOMX:
    return GRAMPS_TO_GEDCOMX[value]
  if value == EventType.CUSTOM or event_type.string:
    return model.fact_type('data:,' + (event_type.string or str(event_type)))
  return model.fact_type('data:,' + event_type.xml_str())


def to_gramps(gedcomx_type):
  """ GEDCOM X type -> Gramps EventType (custom: an EventType with that name) """
  gedcomx_type = model.fact_type(gedcomx_type)
  if gedcomx_type in GEDCOMX_TO_GRAMPS:
    return EventType(GEDCOMX_TO_GRAMPS[gedcomx_type])
  event_type = EventType()
  event_type.set_from_xml_str(model.Fact(gedcomx_type).label)
  return event_type
