"""Tests for volunteer-facing spatial concentration summary (top-3 percentages)."""

import math
import unittest

from app.video.schemas import (
    VolunteerSpatialConcentrationSummary,
    compute_top3_spatial_percentages,
)


class VolunteerSpatialConcentrationTests(unittest.TestCase):
    """Tests for the compute_top3_spatial_percentages helper."""

    def test_full_16x16_grid_returns_top3(self) -> None:
        """A full 16x16 grid with varied values returns the top 3 percentages."""
        # Create a 16x16 grid with known values that sum to ~1.0
        # Use values that give clean percentages when multiplied by 100
        grid = [[0.001 * (r * 16 + c + 1) for c in range(16)] for r in range(16)]
        # Highest values: 0.256, 0.255, 0.254 -> 25.6%, 25.5%, 25.4%
        summary = compute_top3_spatial_percentages(grid)
        self.assertAlmostEqual(summary.highest_percentage, 25.6)
        self.assertAlmostEqual(summary.second_highest_percentage, 25.5)
        self.assertAlmostEqual(summary.third_highest_percentage, 25.4)

    def test_ties_deterministic_by_row_then_col(self) -> None:
        """Ties are broken deterministically by row then column."""
        grid = [
            [0.1, 0.1, 0.05],
            [0.1, 0.05, 0.02],
            [0.05, 0.02, 0.01],
        ]
        summary = compute_top3_spatial_percentages(grid)
        # Three cells with 0.1 at (0,0), (0,1), (1,0) -> sorted by row then col
        self.assertAlmostEqual(summary.highest_percentage, 10.0)
        self.assertAlmostEqual(summary.second_highest_percentage, 10.0)
        self.assertAlmostEqual(summary.third_highest_percentage, 10.0)

    def test_fewer_than_three_valid_cells(self) -> None:
        """If fewer than 3 valid cells exist, only available values are set."""
        grid = [
            [0.05, float("nan"), -0.1],
            [float("inf"), None, 0.03],
        ]
        summary = compute_top3_spatial_percentages(grid)
        self.assertAlmostEqual(summary.highest_percentage, 5.0)
        self.assertAlmostEqual(summary.second_highest_percentage, 3.0)
        self.assertIsNone(summary.third_highest_percentage)

    def test_no_valid_cells_returns_all_none(self) -> None:
        """If no valid cells exist, all percentages are None."""
        grid = [
            [float("nan"), float("inf"), -1.0],
            [None, "invalid", -0.5],
        ]
        summary = compute_top3_spatial_percentages(grid)
        self.assertIsNone(summary.highest_percentage)
        self.assertIsNone(summary.second_highest_percentage)
        self.assertIsNone(summary.third_highest_percentage)

    def test_empty_grid_returns_all_none(self) -> None:
        """Empty grid returns all None."""
        summary = compute_top3_spatial_percentages([])
        self.assertIsNone(summary.highest_percentage)
        self.assertIsNone(summary.second_highest_percentage)
        self.assertIsNone(summary.third_highest_percentage)

    def test_none_grid_returns_all_none(self) -> None:
        """None grid returns all None."""
        summary = compute_top3_spatial_percentages(None)
        self.assertIsNone(summary.highest_percentage)
        self.assertIsNone(summary.second_highest_percentage)
        self.assertIsNone(summary.third_highest_percentage)

    def test_rejects_boolean_values(self) -> None:
        """Boolean values in grid are rejected."""
        grid = [[True, False, 0.05], [0.03, True, 0.01]]
        summary = compute_top3_spatial_percentages(grid)
        self.assertAlmostEqual(summary.highest_percentage, 5.0)
        self.assertAlmostEqual(summary.second_highest_percentage, 3.0)
        self.assertAlmostEqual(summary.third_highest_percentage, 1.0)

    def test_rejects_non_numeric_values(self) -> None:
        """Non-numeric values in grid are rejected."""
        grid = [["0.05", 0.04, 0.03], [0.02, None, 0.01]]
        summary = compute_top3_spatial_percentages(grid)
        self.assertAlmostEqual(summary.highest_percentage, 4.0)
        self.assertAlmostEqual(summary.second_highest_percentage, 3.0)
        self.assertAlmostEqual(summary.third_highest_percentage, 2.0)

    def test_negative_values_rejected(self) -> None:
        """Negative values are rejected."""
        grid = [[-0.1, -0.05, 0.03], [0.02, -1.0, 0.01]]
        summary = compute_top3_spatial_percentages(grid)
        self.assertAlmostEqual(summary.highest_percentage, 3.0)
        self.assertAlmostEqual(summary.second_highest_percentage, 2.0)
        self.assertAlmostEqual(summary.third_highest_percentage, 1.0)

    def test_non_finite_values_rejected(self) -> None:
        """Non-finite values (inf, nan) are rejected."""
        grid = [[float("inf"), float("-inf"), float("nan"), 0.05], [0.03, 0.02, 0.01, 0.04]]
        summary = compute_top3_spatial_percentages(grid)
        self.assertAlmostEqual(summary.highest_percentage, 5.0)
        self.assertAlmostEqual(summary.second_highest_percentage, 4.0)
        self.assertAlmostEqual(summary.third_highest_percentage, 3.0)

    def test_percentage_conversion_correct(self) -> None:
        """Normalized fractions are correctly converted to percentages (×100)."""
        grid = [[0.062, 0.055, 0.050], [0.040, 0.030, 0.020]]
        summary = compute_top3_spatial_percentages(grid)
        self.assertAlmostEqual(summary.highest_percentage, 6.2)
        self.assertAlmostEqual(summary.second_highest_percentage, 5.5)
        self.assertAlmostEqual(summary.third_highest_percentage, 5.0)

    def test_rounding_to_one_decimal(self) -> None:
        """Percentages are rounded to one decimal place (banker's rounding)."""
        # Use values that don't have floating-point precision issues
        grid = [[0.0625, 0.055, 0.05]]
        summary = compute_top3_spatial_percentages(grid)
        # Python's round uses banker's rounding (round half to even)
        self.assertAlmostEqual(summary.highest_percentage, 6.2)  # 6.25 -> 6.2
        self.assertAlmostEqual(summary.second_highest_percentage, 5.5)  # 5.50 -> 5.5
        self.assertAlmostEqual(summary.third_highest_percentage, 5.0)  # 5.00 -> 5.0

    def test_malformed_rows_skipped(self) -> None:
        """Non-list rows are skipped."""
        grid = [[0.05, 0.04], "not a row", [0.03, 0.02], None, [0.01]]
        summary = compute_top3_spatial_percentages(grid)
        self.assertAlmostEqual(summary.highest_percentage, 5.0)
        self.assertAlmostEqual(summary.second_highest_percentage, 4.0)
        self.assertAlmostEqual(summary.third_highest_percentage, 3.0)

    def test_summary_has_correct_label_and_disclaimer(self) -> None:
        """The returned summary has the correct label and disclaimer."""
        grid = [[0.05, 0.04, 0.03]]
        summary = compute_top3_spatial_percentages(grid)
        self.assertEqual(summary.label, "volunteer_spatial_concentration_summary")
        self.assertIn("relative distribution", summary.disclaimer)
        self.assertIn("not physical crowd-density", summary.disclaimer)


class VolunteerSpatialConcentrationModelTests(unittest.TestCase):
    """Tests for the VolunteerSpatialConcentrationSummary model."""

    def test_default_values_are_none(self) -> None:
        """Default model has all percentages as None."""
        summary = VolunteerSpatialConcentrationSummary()
        self.assertIsNone(summary.highest_percentage)
        self.assertIsNone(summary.second_highest_percentage)
        self.assertIsNone(summary.third_highest_percentage)

    def test_can_set_percentages(self) -> None:
        """Model accepts percentage values."""
        summary = VolunteerSpatialConcentrationSummary(
            highest_percentage=6.2,
            second_highest_percentage=5.5,
            third_highest_percentage=5.0,
        )
        self.assertEqual(summary.highest_percentage, 6.2)
        self.assertEqual(summary.second_highest_percentage, 5.5)
        self.assertEqual(summary.third_highest_percentage, 5.0)

    def test_label_and_disclaimer_are_defaults(self) -> None:
        """Label and disclaimer have correct default values."""
        summary = VolunteerSpatialConcentrationSummary()
        self.assertEqual(summary.label, "volunteer_spatial_concentration_summary")
        self.assertIn("relative distribution", summary.disclaimer)


if __name__ == "__main__":
    unittest.main()