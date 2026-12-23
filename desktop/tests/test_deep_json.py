# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
"""Brackets in brackets without end from a TV (or something posing as one): an answer that isn't JSON, no more."""
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fling_nettv as NT
import fling_nettv_brands as BR
import fling_samsung as SV
import fling_tvagent as AG

DEEP = ("[" * 200_000, '{"a":' * 200_000)


class DeepJson(unittest.TestCase):
    def test_reader(self):
        self.assertEqual(NT.loads('{"a": [1]}'), {"a": [1]})
        for bad in (*DEEP, "nonsense", ""):
            self.assertRaises(ValueError, BR.loads, bad)

    def test_philips(self):
        for bad in DEEP:
            self.assertIsNone(NT.philips_system(bad))
            self.assertEqual(NT.philips_macs(bad), [])
            self.assertIsNone(NT.philips_power(bad))
            self.assertIsNone(NT.philips_volume(bad))

    def test_samsung_slot(self):
        """Called by Qt: anything raised here would end the program."""
        src = Path(SV.__file__).read_text("utf-8")
        name = next(l for l in reversed(src[:src.index("msg = NT.loads(text)")].splitlines()) if l.startswith("    def "))
        cls = next(c for c in vars(SV).values() if isinstance(c, type) and name.split("def ")[1].split("(")[0] in vars(c))
        me = mock.Mock(_pending_pings=None)
        me.sender.return_value = me.ws
        for bad in DEEP:
            getattr(cls, name.split("def ")[1].split("(")[0])(me, bad)

    def test_agent_link(self):
        """Skipped lines, however deep or long, and what follows them still arrives."""
        cls = next(c for c in vars(AG).values() if isinstance(c, type) and "_read" in vars(c))
        got, me = [], mock.MagicMock()
        me.on_event = got.append
        lines = [d.encode() for d in DEEP] + [b"7", b'"ev"', b"x" * (3 * AG.MAX_LINE), b'{"ev":"now"}']
        cls._read(me, mock.Mock(), io.BytesIO(b"\n".join(lines) + b"\n"))
        self.assertEqual(got, [{"ev": "now"}])


if __name__ == "__main__":
    unittest.main()
