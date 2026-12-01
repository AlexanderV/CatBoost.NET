"""Tests that compare.py detects divergences instead of passing them."""

import copy
import math
import unittest

from compare import compare_models, compare_predictions, printed_digits

MODEL = {
    "features_info": {"float_features": [{"borders": [0.5, 1.5]}]},
    "model_info": {"model_guid": "release-guid", "params": {"random_seed": 0}},
    "oblivious_trees": [
        {"leaf_values": [0.25, -0.5], "leaf_weights": [3, 7],
         "splits": [{"border": 0.5, "float_feature_index": 0}]},
        {"leaf_values": [0.125, 1.0], "leaf_weights": [4, 6],
         "splits": [{"border": 1.5, "float_feature_index": 0}]},
    ],
    "scale_and_bias": [1, [0.0]],
}

PREDICTIONS = "SampleId\tRawFormulaVal\tClass\n0\t2.5\t1\n1\t-1.25\t0\n"


class CompareModelsTests(unittest.TestCase):
    def setUp(self):
        self.actual = copy.deepcopy(MODEL)

    def assert_first_divergence(self, location, expected, actual):
        comparison = compare_models(MODEL, self.actual)

        self.assertFalse(comparison.matches)
        self.assertEqual({"location": location, "expected": expected, "actual": actual},
                         comparison.first_divergence)

    def test_identical_models_match_and_count_every_value(self):
        comparison = compare_models(MODEL, self.actual)

        self.assertTrue(comparison.matches)
        self.assertEqual(17, comparison.values)
        self.assertEqual(0.0, comparison.max_relative_difference)

    def test_changed_split_border_diverges_even_within_tolerance(self):
        self.actual["oblivious_trees"][1]["splits"][0]["border"] = 1.5000000001

        self.assert_first_divergence("oblivious_trees[1].splits[0].border", 1.5, 1.5000000001)

    def test_changed_split_feature_diverges(self):
        self.actual["oblivious_trees"][0]["splits"][0]["float_feature_index"] = 1

        self.assert_first_divergence("oblivious_trees[0].splits[0].float_feature_index", 0, 1)

    def test_leaf_value_out_of_tolerance_diverges(self):
        self.actual["oblivious_trees"][0]["leaf_values"][1] = -0.500000001

        self.assert_first_divergence("oblivious_trees[0].leaf_values[1]", -0.5, -0.500000001)

    def test_leaf_value_within_tolerance_matches(self):
        self.actual["oblivious_trees"][0]["leaf_values"][1] = -0.5000000001

        comparison = compare_models(MODEL, self.actual)

        self.assertTrue(comparison.matches)
        self.assertEqual(abs(-0.5 - -0.5000000001) / 0.5000000001, comparison.max_relative_difference)

    def test_different_tree_count_diverges(self):
        del self.actual["oblivious_trees"][1]

        self.assert_first_divergence("oblivious_trees (length)", 2, 1)

    def test_nan_against_number_diverges(self):
        self.actual["oblivious_trees"][0]["leaf_values"][0] = math.nan

        comparison = compare_models(MODEL, self.actual)

        self.assertEqual("oblivious_trees[0].leaf_values[0]", comparison.first_divergence["location"])
        self.assertEqual(0.25, comparison.first_divergence["expected"])
        self.assertTrue(math.isnan(comparison.first_divergence["actual"]))

    def test_nan_against_nan_matches(self):
        expected = copy.deepcopy(MODEL)
        expected["oblivious_trees"][0]["leaf_values"][0] = math.nan
        self.actual["oblivious_trees"][0]["leaf_values"][0] = math.nan

        self.assertTrue(compare_models(expected, self.actual).matches)

    def test_missing_field_diverges(self):
        del self.actual["scale_and_bias"]

        self.assert_first_divergence("scale_and_bias", "present", "absent")

    def test_volatile_metadata_is_not_compared(self):
        self.actual["model_info"]["model_guid"] = "reference-guid"

        self.assertTrue(compare_models(MODEL, self.actual).matches)


class ComparePredictionsTests(unittest.TestCase):
    def assert_first_divergence(self, actual, location, expected_value, actual_value):
        comparison = compare_predictions(PREDICTIONS, actual)

        self.assertFalse(comparison.matches)
        self.assertEqual({"location": location, "expected": expected_value, "actual": actual_value},
                         comparison.first_divergence)

    def test_identical_predictions_match(self):
        comparison = compare_predictions(PREDICTIONS, PREDICTIONS)

        self.assertTrue(comparison.matches)
        self.assertEqual(6, comparison.values)

    def test_value_out_of_tolerance_diverges(self):
        self.assert_first_divergence(PREDICTIONS.replace("-1.25", "-1.250000003"),
                                     "predictions row 1, column RawFormulaVal", -1.25, -1.250000003)

    def test_changed_class_diverges(self):
        self.assert_first_divergence(PREDICTIONS.replace("2.5\t1", "2.5\t0"),
                                     "predictions row 0, column Class", "1", "0")

    def test_infinity_against_number_diverges(self):
        self.assert_first_divergence(PREDICTIONS.replace("2.5", "inf"),
                                     "predictions row 0, column RawFormulaVal", 2.5, math.inf)

    def test_nan_against_number_diverges(self):
        comparison = compare_predictions(PREDICTIONS, PREDICTIONS.replace("2.5", "nan"))

        self.assertEqual("predictions row 0, column RawFormulaVal", comparison.first_divergence["location"])
        self.assertTrue(math.isnan(comparison.first_divergence["actual"]))

    def test_missing_row_diverges(self):
        self.assert_first_divergence("SampleId\tRawFormulaVal\tClass\n0\t2.5\t1\n",
                                     "predictions row count", 2, 1)

    def test_short_row_diverges(self):
        self.assert_first_divergence("SampleId\tRawFormulaVal\tClass\n0\t2.5\t1\n1\n",
                                     "predictions row 1 (columns)", 3, 1)

    def test_empty_output_diverges(self):
        self.assert_first_divergence("", "predictions header", ["SampleId", "RawFormulaVal", "Class"], None)


class PrintedDigitsTests(unittest.TestCase):
    def test_counts_significant_digits_of_tolerant_columns(self):
        self.assertEqual(3, printed_digits(PREDICTIONS))

    def test_short_row_is_skipped(self):
        self.assertEqual(2, printed_digits("SampleId\tRawFormulaVal\tClass\n0\t2.5\t1\n1\n"))

    def test_empty_output_has_no_digits(self):
        self.assertEqual(0, printed_digits(""))


if __name__ == "__main__":
    unittest.main()
