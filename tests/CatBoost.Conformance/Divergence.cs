namespace CatBoost.Conformance;

/// <summary>The stages of section 6.2 of the specification for which the reference gives data.</summary>
internal enum Stage
{
    Preprocessing,
    Quantization,
    Ctr,
    Split,
    LeafEstimation,
    Tree,
    Prediction,
    Metric,
}

/// <summary>The artifact files of a case, in the order that breaks ties between equal positions.</summary>
internal static class Artifacts
{
    public const string Error = "error.json";
    public const string Dump = "dump.jsonl.gz";
    public const string Model = "model.json";
    public const string LeafIndexes = "leaf_indexes.tsv";
    public const string Predictions = "predictions.tsv";
    public const string Manifest = "manifest.json";

    private static readonly string[] Order = [Error, Dump, Model, LeafIndexes, Predictions];

    public static int Rank(string file)
    {
        var rank = Array.IndexOf(Order, file);
        return rank < 0 ? Order.Length : rank;
    }

    /// <summary>The stage of a file that is missing or must not be there.</summary>
    public static Stage StageOfFile(string file) => file switch
    {
        LeafIndexes => Stage.Tree,
        Predictions => Stage.Prediction,
        _ => Stage.Preprocessing,
    };
}

/// <summary>Where a divergence is and which stage computes the value.</summary>
/// <param name="Stage">The stage.</param>
/// <param name="Iteration">The iteration from 1, or <see langword="null"/>.</param>
/// <param name="Depth">The depth of the split choice the value belongs to, or <see langword="null"/>.</param>
/// <param name="AfterTrees">
/// Whether the value is derived from the splits of all trees and so comes after the last iteration.
/// </param>
internal readonly record struct Position(
    Stage Stage,
    int? Iteration = null,
    int? Depth = null,
    bool AfterTrees = false)
{
    /// <summary>0 shared by the model, 1 inside an iteration, 2 after all trees.</summary>
    private int Phase
    {
        get
        {
            if (AfterTrees)
            {
                return 2;
            }

            if (Stage <= Stage.Ctr)
            {
                return 0;
            }

            return Iteration is null || Stage >= Stage.Prediction ? 2 : 1;
        }
    }

    /// <summary>Iteration first, then stage (decision of the product owner, 2026-12-01).</summary>
    public static int Compare(Position first, Position second)
    {
        var result = first.Phase.CompareTo(second.Phase);
        if (result == 0 && first.Phase == 1)
        {
            result = Nullable.Compare(first.Iteration, second.Iteration);
        }

        return result != 0 ? result : first.Stage.CompareTo(second.Stage);
    }
}

/// <summary>How far a finite number is from the finite number of the reference.</summary>
internal sealed record NumericError(double Absolute, double Relative, ulong Ulp)
{
    public static NumericError? Of(double expected, double actual)
    {
        if (!double.IsFinite(expected) || !double.IsFinite(actual))
        {
            return null;
        }

        var absolute = Math.Abs(expected - actual);
        var magnitude = Math.Max(Math.Abs(expected), Math.Abs(actual));
        var distance = (Int128)Ordinal(expected) - Ordinal(actual);
        return new NumericError(absolute, magnitude > 0 ? absolute / magnitude : 0, (ulong)Int128.Abs(distance));
    }

    /// <summary>Maps doubles to integers in the same order, adjacent doubles to adjacent integers.</summary>
    private static long Ordinal(double value)
    {
        var bits = BitConverter.DoubleToInt64Bits(value);
        return bits >= 0 ? bits : long.MinValue - bits;
    }
}

/// <summary>One difference between an artifact of the reference and of the results.</summary>
/// <param name="Position">The stage, iteration and depth.</param>
/// <param name="File">The artifact file.</param>
/// <param name="Path">The place in the file; empty for the whole file.</param>
/// <param name="Expected">The text of the reference value.</param>
/// <param name="Actual">The text of the result value.</param>
/// <param name="Error">The errors of two finite numbers compared with the tolerance.</param>
/// <param name="BeyondTolerance">Whether two numbers compared with the tolerance do not match.</param>
internal sealed record Divergence(
    Position Position,
    string File,
    string Path,
    string Expected,
    string Actual,
    NumericError? Error = null,
    bool BeyondTolerance = false)
{
    public const string Present = "<present>";
    public const string Absent = "<absent>";
    public const string Unreadable = "<unreadable>";

    private const int LongestValue = 200;

    public static string Shorten(string value) =>
        value.Length <= LongestValue ? value : string.Concat(value.AsSpan(0, LongestValue), "...");
}
