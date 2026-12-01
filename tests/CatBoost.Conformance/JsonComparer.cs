using System.Text;
using System.Text.Json;

namespace CatBoost.Conformance;

/// <summary>Walks a reference value and a result value together and records every difference.</summary>
internal sealed class JsonComparer
{
    private readonly List<Segment> path = [];
    private readonly List<Divergence> divergences;
    private readonly string file;
    private readonly string prefix;
    private readonly Func<IReadOnlyList<Segment>, Rule> rules;

    public JsonComparer(
        List<Divergence> divergences,
        string file,
        string prefix,
        Func<IReadOnlyList<Segment>, Rule> rules)
    {
        this.divergences = divergences;
        this.file = file;
        this.prefix = prefix;
        this.rules = rules;
    }

    /// <summary>Whether the strings "NaN" and "Infinity" are numbers.</summary>
    public bool NamedStrings { get; init; }

    /// <summary>Whether a path holds a string with JSON that is compared as JSON.</summary>
    public Func<IReadOnlyList<Segment>, bool> IsEmbeddedJson { get; init; } = _ => false;

    /// <summary>Whether a different length of the array at a path is a different shape of the model.</summary>
    public bool ModelShapes { get; init; }

    public void Compare(JsonElement expected, JsonElement actual)
    {
        if (expected.ValueKind == JsonValueKind.Object && actual.ValueKind == JsonValueKind.Object)
        {
            CompareObjects(expected, actual);
        }
        else if (expected.ValueKind == JsonValueKind.Array && actual.ValueKind == JsonValueKind.Array)
        {
            CompareArrays(expected, actual);
        }
        else if (!TryCompareEmbedded(expected, actual))
        {
            CompareValues(expected, actual);
        }
    }

    private void CompareObjects(JsonElement expected, JsonElement actual)
    {
        foreach (var property in expected.EnumerateObject())
        {
            path.Add(Segment.Of(property.Name));
            if (actual.TryGetProperty(property.Name, out var other))
            {
                Compare(property.Value, other);
            }
            else
            {
                Add(Divergence.Present, Divergence.Absent);
            }

            path.RemoveAt(path.Count - 1);
        }

        foreach (var name in actual.EnumerateObject().Select(property => property.Name))
        {
            if (!expected.TryGetProperty(name, out _))
            {
                path.Add(Segment.Of(name));
                Add(Divergence.Absent, Divergence.Present);
                path.RemoveAt(path.Count - 1);
            }
        }
    }

    private void CompareArrays(JsonElement expected, JsonElement actual)
    {
        var expectedLength = expected.GetArrayLength();
        var actualLength = actual.GetArrayLength();
        if (expectedLength != actualLength)
        {
            var position = ModelShapes && ArtifactRules.IsModelShape(path)
                ? ArtifactRules.ModelShape(path, expectedLength, actualLength)
                : rules(path).Position;
            divergences.Add(new Divergence(
                position,
                file,
                Format() + " (length)",
                Invariant.Text(expectedLength),
                Invariant.Text(actualLength)));
            if (ModelShapes && ArtifactRules.IsLeafArray(path))
            {
                return;
            }
        }

        var index = 0;
        foreach (var (left, right) in expected.EnumerateArray().Zip(actual.EnumerateArray()))
        {
            path.Add(Segment.Of(index++));
            Compare(left, right);
            path.RemoveAt(path.Count - 1);
        }
    }

    private bool TryCompareEmbedded(JsonElement expected, JsonElement actual)
    {
        if (expected.ValueKind != JsonValueKind.String
            || actual.ValueKind != JsonValueKind.String
            || !IsEmbeddedJson(path)
            || !JsonValues.TryParse(expected.GetString()!, out var left)
            || !JsonValues.TryParse(actual.GetString()!, out var right))
        {
            return false;
        }

        Compare(left, right);
        return true;
    }

    private void CompareValues(JsonElement expected, JsonElement actual)
    {
        var rule = rules(path);
        if (rule.Tolerant
            && JsonValues.TryNumber(expected, NamedStrings, out var left)
            && JsonValues.TryNumber(actual, NamedStrings, out var right))
        {
            if (!Ad22.Matches(left, right))
            {
                divergences.Add(new Divergence(
                    rule.Position,
                    file,
                    Format(),
                    JsonValues.Text(expected),
                    JsonValues.Text(actual),
                    NumericError.Of(left, right),
                    BeyondTolerance: true));
            }
        }
        else if (!JsonElement.DeepEquals(expected, actual))
        {
            Add(JsonValues.Text(expected), JsonValues.Text(actual));
        }
    }

    private void Add(string expected, string actual) =>
        divergences.Add(new Divergence(rules(path).Position, file, Format(), expected, actual));

    private string Format()
    {
        var text = new StringBuilder(prefix);
        foreach (var segment in path)
        {
            if (segment.Key is null)
            {
                text.Append('[').Append(Invariant.Text(segment.Index)).Append(']');
            }
            else
            {
                if (segment.Key.All(character => char.IsAsciiLetterOrDigit(character) || character == '_'))
                {
                    text.Append(text.Length > 0 ? "." : string.Empty).Append(segment.Key);
                }
                else
                {
                    // A key that is not a name, such as the identifier of a CTR table, is written as text.
                    text.Append("[\"").Append(JsonEncodedText.Encode(segment.Key, JsonValues.Relaxed)).Append("\"]");
                }
            }
        }

        return text.ToString();
    }
}
