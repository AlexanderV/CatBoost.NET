using AwesomeAssertions;
using CatBoost.Conformance;
using NUnit.Framework;

namespace CatBoost.Tests.Unit.Conformance;

/// <summary>
/// GATE-CONFORMANCE-001: the numeric rule of AD-22, <c>|a - b| &lt;= 1e-9 * max(|a|, |b|)</c> with a zero
/// absolute tolerance; NaN and the infinities match by kind. The pairs are inputs of the rule, not values
/// of a model.
/// </summary>
[TestFixture]
public sealed class Ad22_Matches_Tests
{
    /// <summary>Equal values and values within the relative tolerance match.</summary>
    [TestCase(0.0, 0.0)]
    [TestCase(0.0, -0.0)]
    [TestCase(1.0, 1.0)]
    [TestCase(1.0, 1.0000000005)]
    [TestCase(1.0000000005, 1.0)]
    [TestCase(-1.0, -1.0000000005)]
    [TestCase(1e9, 1000000001.0)]
    [TestCase(1000000001.0, 1e9)]
    [TestCase(1e-300, 1.0000000005e-300)]
    [TestCase(double.MaxValue, double.MaxValue)]
    [TestCase(double.NaN, double.NaN)]
    [TestCase(double.PositiveInfinity, double.PositiveInfinity)]
    [TestCase(double.NegativeInfinity, double.NegativeInfinity)]
    public void Matches_PairWithinTheRule_ReturnsTrue(double expected, double actual)
    {
        // Act
        var matches = Ad22.Matches(expected, actual);

        // Assert
        matches.Should().BeTrue();
    }

    /// <summary>Values beyond the relative tolerance and values of different kinds do not match.</summary>
    [TestCase(1.0, 1.000000002)]
    [TestCase(1.000000002, 1.0)]
    [TestCase(-1.0, -1.000000002)]
    [TestCase(1.0, -1.0)]
    [TestCase(1e9, 1000000002.0)]
    [TestCase(1e-300, 1.000000002e-300)]
    [TestCase(0.0, 1e-300)]
    [TestCase(1e-300, 0.0)]
    [TestCase(0.0, double.Epsilon)]
    [TestCase(double.MaxValue, -double.MaxValue)]
    [TestCase(double.NaN, 1.0)]
    [TestCase(1.0, double.NaN)]
    [TestCase(double.NaN, double.PositiveInfinity)]
    [TestCase(double.NegativeInfinity, double.NaN)]
    [TestCase(double.PositiveInfinity, double.NegativeInfinity)]
    [TestCase(double.NegativeInfinity, double.PositiveInfinity)]
    [TestCase(double.PositiveInfinity, double.MaxValue)]
    [TestCase(double.MaxValue, double.PositiveInfinity)]
    [TestCase(double.NegativeInfinity, -double.MaxValue)]
    public void Matches_PairOutsideTheRule_ReturnsFalse(double expected, double actual)
    {
        // Act
        var matches = Ad22.Matches(expected, actual);

        // Assert
        matches.Should().BeFalse();
    }
}
