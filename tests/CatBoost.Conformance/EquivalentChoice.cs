using System.Text.Json;

namespace CatBoost.Conformance;

/// <summary>
/// AD-22: another split whose score in the reference differs from the chosen one by less than the
/// tolerance still fails, and is marked as a candidate for the register of exceptions.
/// </summary>
internal static class EquivalentChoice
{
    /// <summary>A scored bin of the reference that has the description of a split.</summary>
    private sealed record Found(JsonElement Candidate, JsonElement Bin, bool Best);

    /// <summary>
    /// Whether the first different split choice of the dumps is equivalent by the scores of the
    /// reference and nothing diverges before it.
    /// </summary>
    public static bool Explains(
        IReadOnlyList<DumpRecord> expected,
        IReadOnlyList<DumpRecord> actual,
        IReadOnlyList<Divergence> divergences)
    {
        var others = actual.ToDictionary(record => record.Name, StringComparer.Ordinal);
        foreach (var record in expected.Where(record => record.Kind == DumpRecord.Split))
        {
            if (!others.TryGetValue(record.Name, out var other))
            {
                continue;
            }

            var chosen = record.Value.GetProperty("chosen");
            if (!other.Value.TryGetProperty("chosen", out var instead) || JsonElement.DeepEquals(chosen, instead))
            {
                continue;
            }

            return !divergences.Any(divergence => Precedes(divergence, record))
                && Equivalent(record.Value, chosen, instead);
        }

        return false;
    }

    /// <summary>Whether a divergence is a cause of its own: earlier, or a wrong score of this choice.</summary>
    private static bool Precedes(Divergence divergence, DumpRecord choice)
    {
        var order = Position.Compare(divergence.Position, choice.Position);
        if (order != 0)
        {
            return order < 0;
        }

        return divergence.Position.Depth < choice.Depth
            || (divergence.Position.Depth == choice.Depth && divergence.BeyondTolerance);
    }

    private static bool Equivalent(JsonElement record, JsonElement chosen, JsonElement instead)
    {
        var first = Find(record, chosen);
        var second = Find(record, instead);
        if (first is null || second is null)
        {
            return false;
        }

        // Between the bins of one candidate the drawn score of each bin decides.
        if (JsonElement.DeepEquals(first.Candidate, second.Candidate))
        {
            return Match(first.Bin[4], second.Bin[4]);
        }

        // Between candidates the gain of their best bins decides.
        var best = first.Candidate.GetProperty("best");
        var other = second.Candidate.GetProperty("best");
        if (best.ValueKind != JsonValueKind.Object || other.ValueKind != JsonValueKind.Object
            || !Match(best.GetProperty("gain"), other.GetProperty("gain")))
        {
            return false;
        }

        return second.Best || second.Candidate.GetProperty("features").EnumerateArray()
            .SelectMany(feature => feature.GetProperty("bins").EnumerateArray())
            .Any(bin => JsonElement.DeepEquals(bin[0], other.GetProperty("bin")) && Match(bin[4], second.Bin[4]));
    }

    private static bool Match(JsonElement expected, JsonElement actual) =>
        JsonValues.TryNumber(expected, true, out var left)
        && JsonValues.TryNumber(actual, true, out var right)
        && Ad22.Matches(left, right);

    /// <summary>The bin of the reference candidates that a split description names.</summary>
    private static Found? Find(JsonElement record, JsonElement split)
    {
        if (split.ValueKind != JsonValueKind.Object
            || !split.TryGetProperty("bin", out var bin)
            || !split.TryGetProperty("border", out var border))
        {
            return null;
        }

        var found = new List<Found>();
        foreach (var candidate in record.GetProperty("candidates").EnumerateArray())
        {
            var best = candidate.GetProperty("best");
            var isBest = best.ValueKind == JsonValueKind.Object
                && JsonElement.DeepEquals(best.GetProperty("split"), split);
            found.AddRange(candidate.GetProperty("features").EnumerateArray()
                .Where(feature => Describes(feature, split))
                .SelectMany(feature => feature.GetProperty("bins").EnumerateArray())
                .Where(entry => JsonElement.DeepEquals(entry[1], bin) && JsonElement.DeepEquals(entry[2], border))
                .Select(entry => new Found(candidate, entry, isBest)));
        }

        return found.Find(item => item.Best) ?? found.FirstOrDefault();
    }

    /// <summary>A feature of a candidate has every field of its splits but the bin and the border.</summary>
    private static bool Describes(JsonElement feature, JsonElement split)
    {
        var fields = split.EnumerateObject().Where(field => field.Name is not ("bin" or "border")).ToList();
        return fields.Count == feature.EnumerateObject().Count(field => field.Name != "bins")
            && fields.TrueForAll(field => feature.TryGetProperty(field.Name, out var value)
                && JsonElement.DeepEquals(value, field.Value));
    }
}
