import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fling_keepawake as K


class Done:
    def __init__(self, out="ok", code=0):
        self.stdout, self.stderr, self.returncode = out, "", code


class Keep(unittest.TestCase):
    def test_both_xiaomi_suspend_switches_are_turned_off(self):
        sent = []
        K.keep(lambda args, timeout: sent.append(args) or Done(), "192.168.50.238")
        text = " ".join(a[-1] for a in sent)
        self.assertIn("settings put global sleep_mode_mitv_go_suspend 0", text)   # Mi TV Stick
        self.assertIn("settings put global mitv_go_suspend 0", text)              # Mi Box S

    def test_only_where_the_switch_is_on(self):
        for args in K.KEEP_CMDS[2:]:
            self.assertIn('[ "$v" = "1" ] &&', args[-1])

    def test_a_refused_command_is_not_reported_as_done(self):
        done = K.keep(lambda args, timeout: Done("Exception: no such setting", 1), "192.168.50.238")
        self.assertEqual(done, [])


if __name__ == "__main__":
    unittest.main()
