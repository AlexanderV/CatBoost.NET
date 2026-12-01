using System.Globalization;

namespace CatBoost.Conformance;

/// <summary>Numbers as text that does not depend on the culture of the machine.</summary>
internal static class Invariant
{
    public static string Text(IFormattable value) => value.ToString(null, CultureInfo.InvariantCulture);
}
