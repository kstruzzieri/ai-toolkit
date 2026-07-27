import unittest

from calc import average


class AverageTests(unittest.TestCase):
    def test_typical_values(self):
        self.assertEqual(average([2, 4, 6]), 4)


if __name__ == "__main__":
    unittest.main()
