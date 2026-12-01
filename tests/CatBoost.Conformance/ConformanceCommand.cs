namespace CatBoost.Conformance;

/// <summary>
/// The conformance command: compares C# results with the golden fixtures of the reference by AD-22.
/// Arguments, exit codes, output and the report are described in the README.md of this project.
/// </summary>
public static class ConformanceCommand
{
    /// <summary>Runs the command: <c>[--results &lt;dir&gt;] [--out &lt;dir&gt;] [&lt;case&gt;...]</c>.</summary>
    /// <param name="arguments">The command line arguments.</param>
    /// <param name="repositoryRoot">
    /// The directory that holds <c>reference/cases/</c> and <c>tests/TestData/</c>.
    /// </param>
    /// <param name="output">Receives the lines of passed cases and the final success line.</param>
    /// <param name="error">Receives divergences and errors.</param>
    /// <returns>0 when every case passes, 1 on a divergence, 2 when the run cannot be done.</returns>
    public static int Run(IReadOnlyList<string> arguments, string repositoryRoot, TextWriter output, TextWriter error)
    {
        throw new NotImplementedException();
    }
}
