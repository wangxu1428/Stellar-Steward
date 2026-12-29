"""Pure checks for the influence schema and contact flag parser."""
import unittest
from .influence56 import COEFFICIENTS,FIELDS,SCHEMA,_completed_contacts
class InfluenceSchemaTests(unittest.TestCase):
 def test_schema(self):
  self.assertEqual(SCHEMA,"influence56.v1")
  self.assertEqual(FIELDS[:3],("arm","transition_month","country_index"))
  self.assertEqual(COEFFICIENTS,{"BASE50":50,"STARBASE25":25,"COLONY25":25,"DISTANCE25":25,"RIVAL_PERCENT":-20,"OFFENSIVE_WAR_PERCENT":100})
 def test_contact_flags(self):
  self.assertEqual(_completed_contacts(b"flags={ first_contact_completed42=yes }"),{b"42"})
 def test_contact_flags_top_level_and_valid_values(self):
  self.assertEqual(_completed_contacts(b'''flags={
    first_contact_completed42 = yes
    first_contact_completed7 = 1
    nested={ first_contact_completed8=yes }
    # first_contact_completed9=yes
    note="first_contact_completed10=yes"
    first_contact_completed11=no
    first_contact_completedx=yes
    first_contact_completed12=word
  }
  first_contact_completed13=yes
  '''),{b"42",b"7"})
 def test_contact_flags_ignores_nested_flags_before_outer_flags(self):
  self.assertEqual(_completed_contacts(b"other={flags={first_contact_completed4=yes}} flags={first_contact_completed5=yes}"),{b"5"})
if __name__=="__main__": unittest.main()
