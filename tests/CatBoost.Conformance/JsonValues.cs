using System.Globalization;
using System.Text;
using System.Text.Json;

namespace CatBoost.Conformance;

/// <summary>
/// Reading of the JSON of the artifacts. The reference writes NaN and the infinities as bare literals
/// in <c>model.json</c> and as strings in a dump; both are read here.
/// </summary>
internal static class JsonValues
{
    /// <summary>Marks a string that stands for a bare literal of a non-finite number.</summary>
    private const char Marker = '\u0001';

    private static readonly string[] Literals = ["NaN", "Infinity", "-Infinity"];

    // Keeps quotes and non-ASCII text as they are, so a compact value reads like the file.
    public static readonly System.Text.Encodings.Web.JavaScriptEncoder Relaxed =
        System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping;

    private static readonly JsonDocumentOptions Options = new() { AllowDuplicateProperties = false };

    /// <summary>Parses a JSON text; repeated keys are an error.</summary>
    /// <exception cref="JsonException">The text is not JSON.</exception>
    public static JsonElement Parse(string text)
    {
        using var document = JsonDocument.Parse(QuoteLiterals(text), Options);
        return document.RootElement.Clone();
    }

    public static bool TryParse(string text, out JsonElement value)
    {
        try
        {
            value = Parse(text);
            return true;
        }
        catch (JsonException)
        {
            value = default;
            return false;
        }
    }

    /// <summary>The number a value stands for, if it stands for one.</summary>
    /// <param name="element">The value.</param>
    /// <param name="namedStrings">Whether the strings "NaN" and "Infinity" are numbers, as in a dump.</param>
    /// <param name="number">The number.</param>
    public static bool TryNumber(JsonElement element, bool namedStrings, out double number)
    {
        number = 0;
        if (element.ValueKind == JsonValueKind.Number)
        {
            number = double.Parse(element.GetRawText(), CultureInfo.InvariantCulture);
            return true;
        }

        if (element.ValueKind != JsonValueKind.String)
        {
            return false;
        }

        var text = element.GetString()!;
        if (text.StartsWith(Marker))
        {
            text = text[1..];
        }
        else if (!namedStrings)
        {
            return false;
        }

        if (!Literals.Contains(text, StringComparer.Ordinal))
        {
            return false;
        }

        number = double.Parse(text, CultureInfo.InvariantCulture);
        return true;
    }

    /// <summary>The text of a value as the file has it.</summary>
    public static string Text(JsonElement element)
    {
        if (element.ValueKind == JsonValueKind.String && element.GetString()!.StartsWith(Marker))
        {
            return element.GetString()![1..];
        }

        return Divergence.Shorten(element.ValueKind is JsonValueKind.Object or JsonValueKind.Array
            ? Compact(element)
            : element.GetRawText());
    }

    /// <summary>An object or array on one line, without the line breaks and indentation of the file.</summary>
    private static string Compact(JsonElement element)
    {
        using var stream = new MemoryStream();
        using (var writer = new Utf8JsonWriter(stream, new JsonWriterOptions { Encoder = Relaxed }))
        {
            element.WriteTo(writer);
        }

        var text = Encoding.UTF8.GetString(stream.ToArray());
        foreach (var literal in Literals)
        {
            text = text.Replace($"\"\\u0001{literal}\"", literal, StringComparison.Ordinal);
        }

        return text;
    }

    private static string QuoteLiterals(string text)
    {
        var result = new StringBuilder(text.Length);
        var inString = false;
        var position = 0;
        while (position < text.Length)
        {
            var current = text[position];
            var literal = inString ? null : LiteralAt(text, position);
            if (literal is not null)
            {
                result.Append("\"\\u0001").Append(literal).Append('"');
                position += literal.Length;
                continue;
            }

            result.Append(current);
            position++;
            if (current == '"')
            {
                inString = !inString;
            }
            else if (inString && current == '\\' && position < text.Length)
            {
                result.Append(text[position]);
                position++;
            }
        }

        return result.ToString();
    }

    private static string? LiteralAt(string text, int position) =>
        Array.Find(Literals, literal => text.AsSpan(position).StartsWith(literal, StringComparison.Ordinal));
}
