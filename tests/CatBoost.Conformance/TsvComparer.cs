using System.Globalization;

namespace CatBoost.Conformance;

/// <summary>Compares the tables <c>predictions.tsv</c> and <c>leaf_indexes.tsv</c> cell by cell.</summary>
internal static class TsvComparer
{
    private const string TreeColumn = "Tree=";

    /// <summary>A table: its header, its rows and whether the last line is ended.</summary>
    internal sealed record Table(string[] Header, string[][] Rows, bool Ended)
    {
        public static Table Parse(string text)
        {
            var ended = text.EndsWith('\n');
            var lines = (ended ? text[..^1] : text).Split('\n');
            return new Table(lines[0].Split('\t'), [.. lines.Skip(1).Select(line => line.Split('\t'))], ended);
        }
    }

    public static void Compare(List<Divergence> divergences, string file, Table expected, Table actual)
    {
        var columns = CompareHeaders(divergences, file, expected.Header, actual.Header);
        if (expected.Rows.Length != actual.Rows.Length)
        {
            Add(divergences, file, "rows (length)", Count(expected.Rows.Length), Count(actual.Rows.Length));
        }

        if (expected.Ended != actual.Ended)
        {
            Add(divergences, file, "end of file", Ending(expected), Ending(actual));
        }

        for (var row = 0; row < Math.Min(expected.Rows.Length, actual.Rows.Length); row++)
        {
            CompareRow(divergences, file, row, expected, actual, columns);
        }
    }

    /// <summary>Matches the columns by name and returns the result column of every reference column.</summary>
    private static int[] CompareHeaders(List<Divergence> divergences, string file, string[] expected, string[] actual)
    {
        var columns = expected.Select(name => Array.IndexOf(actual, name)).ToArray();
        if (expected.SequenceEqual(actual, StringComparer.Ordinal))
        {
            return columns;
        }

        var missing = expected.Except(actual, StringComparer.Ordinal).ToList();
        var extra = actual.Except(expected, StringComparer.Ordinal).ToList();

        // The header at the position of its first missing or extra column, then each of them by name.
        Add(
            divergences,
            file,
            "header",
            Divergence.Shorten(string.Join('\t', expected)),
            Divergence.Shorten(string.Join('\t', actual)),
            missing.Concat(extra).FirstOrDefault(string.Empty));
        foreach (var name in missing)
        {
            Add(divergences, file, name, Divergence.Present, Divergence.Absent, name);
        }

        foreach (var name in extra)
        {
            Add(divergences, file, name, Divergence.Absent, Divergence.Present, name);
        }

        return columns;
    }

    private static void CompareRow(
        List<Divergence> divergences,
        string file,
        int row,
        Table expected,
        Table actual,
        int[] columns)
    {
        var left = expected.Rows[row];
        var right = actual.Rows[row];
        var suffix = "[" + Count(row) + "]";
        if (right.Length != actual.Header.Length)
        {
            Add(divergences, file, "rows" + suffix + " (length)", Count(left.Length), Count(right.Length));
        }

        for (var column = 0; column < expected.Header.Length; column++)
        {
            var name = expected.Header[column];
            var other = columns[column];
            if (other < 0 || column >= left.Length)
            {
                continue;
            }

            if (other >= right.Length)
            {
                Add(divergences, file, name + suffix, Divergence.Present, Divergence.Absent, name);
            }
            else
            {
                CompareCell(divergences, file, name, name + suffix, left[column], right[other]);
            }
        }
    }

    private static void CompareCell(
        List<Divergence> divergences,
        string file,
        string column,
        string path,
        string expected,
        string actual)
    {
        if (file == Artifacts.Predictions
            && ArtifactRules.IsPredictionColumn(column)
            && TryNumber(expected, out var left)
            && TryNumber(actual, out var right))
        {
            if (!Ad22.Matches(left, right))
            {
                divergences.Add(new Divergence(
                    At(file, column),
                    file,
                    path,
                    expected,
                    actual,
                    NumericError.Of(left, right),
                    BeyondTolerance: true));
            }
        }
        else if (!string.Equals(expected, actual, StringComparison.Ordinal))
        {
            Add(divergences, file, path, Divergence.Shorten(expected), Divergence.Shorten(actual), column);
        }
    }

    /// <summary>A number as the reference prints it, with <c>nan</c> and <c>inf</c> in any case.</summary>
    private static bool TryNumber(string text, out double number)
    {
        var name = text.ToUpperInvariant() switch
        {
            "NAN" or "-NAN" => "NaN",
            "INF" or "+INF" => "Infinity",
            "-INF" => "-Infinity",
            _ => text,
        };
        const NumberStyles styles = NumberStyles.AllowLeadingSign | NumberStyles.AllowDecimalPoint
            | NumberStyles.AllowExponent;
        number = 0;
        // .NET accepts NUL characters after a number.
        return !name.Contains('\0') && double.TryParse(name, styles, CultureInfo.InvariantCulture, out number);
    }

    private static Position At(string file, string column)
    {
        if (file != Artifacts.LeafIndexes)
        {
            return new Position(Artifacts.StageOfFile(file));
        }

        // The column of a tree belongs to the iteration that built the tree.
        return column.StartsWith(TreeColumn, StringComparison.Ordinal)
            && int.TryParse(column.AsSpan(TreeColumn.Length), NumberStyles.None, CultureInfo.InvariantCulture, out var tree)
            ? new Position(Stage.Tree, tree + 1)
            : new Position(Stage.Tree);
    }

    private static void Add(
        List<Divergence> divergences,
        string file,
        string path,
        string expected,
        string actual,
        string column = "") =>
        divergences.Add(new Divergence(At(file, column), file, path, expected, actual));

    private static string Count(int value) => Invariant.Text(value);

    private static string Ending(Table table) => table.Ended ? "newline" : "no newline";
}
