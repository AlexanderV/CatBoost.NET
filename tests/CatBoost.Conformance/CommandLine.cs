namespace CatBoost.Conformance;

/// <summary>The arguments of the command. There is deliberately none for a tolerance.</summary>
internal sealed record CommandLine(string? Results, string? Output, IReadOnlyList<string> Cases)
{
    /// <exception cref="InvalidDataException">The arguments are not valid.</exception>
    public static CommandLine Parse(IReadOnlyList<string> arguments)
    {
        var options = new Dictionary<string, string>(StringComparer.Ordinal);
        var cases = new List<string>();
        var index = 0;
        while (index < arguments.Count)
        {
            var argument = arguments[index++];
            if (argument is "--results" or "--out")
            {
                if (index == arguments.Count || arguments[index].Length == 0 || arguments[index].StartsWith('-'))
                {
                    throw new InvalidDataException($"{argument} needs a directory");
                }

                if (!options.TryAdd(argument, Path.GetFullPath(arguments[index++])))
                {
                    throw new InvalidDataException($"{argument} is given twice");
                }
            }
            else if (!CaseDescription.IsName(argument))
            {
                throw new InvalidDataException($"unknown argument '{argument}'");
            }
            else if (cases.Contains(argument, StringComparer.Ordinal))
            {
                throw new InvalidDataException($"case '{argument}' is selected twice");
            }
            else
            {
                cases.Add(argument);
            }
        }

        return new CommandLine(options.GetValueOrDefault("--results"), options.GetValueOrDefault("--out"), cases);
    }
}
