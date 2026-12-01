namespace CatBoost.Conformance;

/// <summary>
/// The numeric rule of AD-22 for the quantities it names as tolerant. This is the only place that
/// states the tolerance: no case description, command argument or method accepts another one.
/// </summary>
public static class Ad22
{
    /// <summary>The relative tolerance of AD-22. The absolute tolerance is zero in S0.</summary>
    public const double RelativeTolerance = 1e-9;

    /// <summary>
    /// Whether two tolerant quantities match: <c>|a - b| &lt;= 1e-9 * max(|a|, |b|)</c>. NaN matches
    /// only NaN, and an infinity matches only the infinity of the same sign.
    /// </summary>
    /// <param name="expected">The value of the reference.</param>
    /// <param name="actual">The value of the results.</param>
    /// <returns><see langword="true"/> when the values match.</returns>
    public static bool Matches(double expected, double actual)
    {
        if (!double.IsFinite(expected) || !double.IsFinite(actual))
        {
            // CompareTo, unlike ==, treats two NaN values as equal.
            return expected.CompareTo(actual) == 0;
        }

        return Math.Abs(expected - actual) <= RelativeTolerance * Math.Max(Math.Abs(expected), Math.Abs(actual));
    }
}
