using AwesomeAssertions;
using NUnit.Framework;

namespace CatBoost.Tests.Architecture;

/// <summary>Throwaway probe: proves that CI turns red and names a broken test.</summary>
[TestFixture]
public sealed class ProbeTests
{
    /// <summary>Fails on purpose.</summary>
    [Test]
    public void Probe_DeliberatelyBrokenTest_TurnsTheCheckRed()
    {
        // Arrange
        var value = 1;

        // Act
        var result = value + value;

        // Assert
        result.Should().Be(3);
    }
}
